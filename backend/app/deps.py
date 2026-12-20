"""FastAPI dependencies: JWT verification (HS256 / JWKS), role lookup, RBAC."""

from __future__ import annotations

import hmac
from typing import Any

import jwt
from fastapi import Depends, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.db.repo import Repository
from app.schemas.models import AuthenticatedUser, UserRole

SIMULATOR_USER_ID = "00000000-0000-0000-0000-000000000001"
"""Well-known UUID for the IoT sensor simulator service identity (FK-safe in Postgres)."""

_jwks_client_cache: dict[str, Any] = {}


def get_repo(request: Request) -> Repository:
    """Retrieve the shared Repository attached to app.state."""
    repo: Repository | None = getattr(request.app.state, "repo", None)
    if repo is None:
        raise RuntimeError("Repository not initialized on app.state")
    return repo


def verify_jwt_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify JWT signature, exp, aud, and optional iss using HS256 or JWKS (C5)."""
    options = {"require": ["exp", "sub"]}
    decode_kwargs: dict[str, Any] = {
        "audience": settings.supabase_jwt_audience,
        "options": options,
    }
    if settings.supabase_jwt_issuer:
        decode_kwargs["issuer"] = settings.supabase_jwt_issuer

    if settings.jwt_mode == "hs256":
        if not settings.supabase_jwt_secret:
            raise HTTPException(status_code=500, detail="JWT secret not configured.")
        return dict(
            jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                **decode_kwargs,
            )
        )

    # JWKS mode with simple cached PyJWKClient
    jwks_url = settings.supabase_jwks_url
    if not jwks_url:
        raise HTTPException(status_code=500, detail="JWKS URL not configured.")
    client = _jwks_client_cache.get(jwks_url)
    if client is None:
        client = jwt.PyJWKClient(jwks_url)
        _jwks_client_cache[jwks_url] = client
    signing_key = client.get_signing_key_from_jwt(token)
    return dict(
        jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "ES256"],
            **decode_kwargs,
        )
    )


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header.")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header format.")
    return parts[1].strip()


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    repo: Repository = Depends(get_repo),
) -> AuthenticatedUser:
    """Authenticate caller via verified JWT and resolve role from profiles table."""
    token = _extract_bearer(authorization)
    try:
        claims = verify_jwt_token(token, settings)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="Token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid authentication token.") from exc

    user_id = str(claims["sub"])
    profile = repo.get_profile(user_id)
    if profile is None:
        raise HTTPException(status_code=403, detail="Profile not provisioned.")
    role_raw = str(profile.get("role", "viewer"))
    role: UserRole = "commander" if role_raw == "commander" else "viewer"
    user = AuthenticatedUser(
        id=user_id,
        email=claims.get("email"),
        role=role,
        exp=claims.get("exp"),
    )
    request.state.user = user
    return user


def require_commander(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """Primary authorization gate for mutations & commander routes (decision C3)."""
    if user.role != "commander":
        raise HTTPException(status_code=403, detail="Commander role required.")
    return user


def require_commander_or_simulator(
    request: Request,
    authorization: str | None = Header(default=None),
    x_simulator_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    repo: Repository = Depends(get_repo),
) -> AuthenticatedUser:
    """Allow commander JWT or dedicated simulator API key for /ingest/sensor."""
    if (
        settings.simulator_api_key
        and x_simulator_key
        and hmac.compare_digest(
            x_simulator_key.encode("utf-8"),
            settings.simulator_api_key.encode("utf-8"),
        )
    ):
        sim_user = AuthenticatedUser(id=SIMULATOR_USER_ID, role="commander")
        request.state.user = sim_user
        return sim_user
    user = get_current_user(request, authorization, settings, repo)
    if user.role != "commander":
        raise HTTPException(status_code=403, detail="Commander role or simulator key required.")
    return user
