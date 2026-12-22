"""Resources inventory endpoints (audited commander updates)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.deps import get_current_user, require_commander
from app.schemas.models import AuthenticatedUser, ResourcePatchIn
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("")
async def list_resources(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    return {"ok": True, "data": await run_in_threadpool(request.app.state.repo.list_resources)}


@router.patch("/{resource_id}")
async def update_resource(
    request: Request,
    resource_id: UUID,
    body: ResourcePatchIn,
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    repo = request.app.state.repo
    rid = str(resource_id)
    existing = await run_in_threadpool(repo.get_resource, rid)
    if existing is None:
        raise HTTPException(status_code=404, detail="Resource not found.")

    patch: dict[str, Any] = {"quantity": body.quantity}
    if body.location_name is not None:
        patch["location_name"] = body.location_name
    updated = await run_in_threadpool(repo.update_resource, rid, patch)
    await run_in_threadpool(
        repo.write_audit,
        actor=user.id,
        action="resource.update",
        entity_type="resources",
        entity_id=rid,
        before_state=existing,
        after_state=updated,
    )
    return {"ok": True, "data": updated}
