"""Plan approval, edit, and reject endpoints (decision C3 explicit audit writes)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.deps import require_commander
from app.schemas.models import AuthenticatedUser, PlanPatchIn
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/plans", tags=["plans"])


@router.patch("/{plan_id}")
async def patch_plan(
    request: Request,
    plan_id: str,
    body: PlanPatchIn,
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=30)
    repo = request.app.state.repo
    existing = repo.get_plan(plan_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Plan not found.")

    current_status = existing.get("status")
    patch: dict[str, Any] = {}

    if body.action == "approve":
        if current_status == "no_protocol_found":
            raise HTTPException(
                status_code=400,
                detail="Cannot approve a plan with status 'no_protocol_found'.",
            )
        if current_status == "rejected":
            raise HTTPException(
                status_code=400,
                detail="Cannot approve a plan that has already been rejected.",
            )
        patch = {
            "status": "approved",
            "approved": True,
            "approved_by": user.id,
            "approved_at": datetime.now(UTC).isoformat(),
            "note": body.note if body.note is not None else existing.get("note"),
        }
    elif body.action == "edit":
        if current_status == "rejected":
            raise HTTPException(status_code=400, detail="Cannot edit a rejected plan.")
        patch = {
            "status": "edited",
            "approved": False,
            "plan": body.plan if body.plan is not None else existing.get("plan"),
            "note": body.note if body.note is not None else existing.get("note"),
        }
    elif body.action == "reject":
        patch = {
            "status": "rejected",
            "approved": False,
            "approved_by": user.id,
            "approved_at": datetime.now(UTC).isoformat(),
            "note": body.note if body.note is not None else existing.get("note"),
        }

    updated = repo.update_plan(plan_id, patch)
    # Decision C3: explicitly record commander actor from verified JWT
    repo.write_audit(
        actor=user.id,
        action=f"plan.{body.action}",
        entity_type="plans",
        entity_id=plan_id,
        before_state=existing,
        after_state=updated,
    )
    await request.app.state.realtime.broadcast("plan.updated", updated)
    return {"ok": True, "data": updated}
