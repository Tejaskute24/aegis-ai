"""Live WebSocket endpoint with single-use tickets, JWT fallback, role check, and caps (C8/B4.3)."""

from __future__ import annotations

import secrets
import time
from collections import deque
from typing import Any

import jwt
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from starlette.concurrency import run_in_threadpool

from app.deps import get_current_user, verify_jwt_token
from app.schemas.models import AuthenticatedUser
from app.security.limits import enforce_rate_limit

router = APIRouter(tags=["ws"])

MAX_INBOUND_BYTES = 1024
MAX_INBOUND_PER_10S = 10
TICKET_TTL_SECONDS = 30.0

_ws_tickets: dict[str, tuple[str, int | None, float]] = {}


def _prune_tickets(now: float) -> None:
    expired = [k for k, (_, _, exp) in _ws_tickets.items() if exp <= now]
    for k in expired:
        del _ws_tickets[k]


@router.post("/ws/ticket")
async def issue_ws_ticket(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Issue a short-lived (30s) single-use WebSocket ticket so JWTs stay out of URLs."""
    enforce_rate_limit(request, max_per_minute=30)
    if not request.app.state.settings.ws_enabled:
        raise HTTPException(status_code=503, detail="Live updates are disabled.")
    now = time.time()
    _prune_tickets(now)
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = (user.id, user.exp, now + TICKET_TTL_SECONDS)
    return {"ok": True, "data": {"ticket": ticket, "expires_in": int(TICKET_TTL_SECONDS)}}


@router.websocket("/ws/live")
async def ws_live(
    websocket: WebSocket,
    ticket: str | None = Query(default=None),
    token: str | None = Query(default=None),
) -> None:
    settings = websocket.app.state.settings
    repo = websocket.app.state.repo
    user_id: str | None = None
    exp: int | None = None

    if not settings.ws_enabled:
        await websocket.close(code=1013, reason="Live updates are disabled")
        return

    if ticket:
        now = time.time()
        _prune_tickets(now)
        entry = _ws_tickets.pop(ticket, None)  # single-use consumption
        if entry is None or entry[2] <= now:
            await websocket.close(code=4401, reason="Invalid or expired ticket")
            return
        user_id, exp, _ = entry
    elif token:
        try:
            claims = verify_jwt_token(token, settings)
        except jwt.PyJWTError:
            await websocket.close(code=4401, reason="Invalid or expired token")
            return
        user_id = str(claims["sub"])
        exp = int(claims["exp"]) if claims.get("exp") is not None else None
    else:
        await websocket.close(code=4401, reason="Missing token")
        return

    profile = await run_in_threadpool(repo.get_profile, user_id)
    if profile is None or profile.get("role") not in {"viewer", "commander"}:
        await websocket.close(code=4403, reason="Profile not provisioned")
        return

    manager = websocket.app.state.realtime
    accepted = await manager.connect(websocket, user_id=user_id, exp=exp)
    if not accepted:
        await websocket.close(code=4429, reason="Connection limit exceeded")
        return

    recent_msgs: deque[float] = deque()
    try:
        while True:
            message = await websocket.receive_text()
            if len(message.encode("utf-8")) > MAX_INBOUND_BYTES:
                await websocket.close(code=1009, reason="Message too large")
                break
            now_mono = time.monotonic()
            cutoff = now_mono - 10.0
            while recent_msgs and recent_msgs[0] <= cutoff:
                recent_msgs.popleft()
            if len(recent_msgs) >= MAX_INBOUND_PER_10S:
                await websocket.close(code=4429, reason="Message rate exceeded")
                break
            recent_msgs.append(now_mono)
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)
