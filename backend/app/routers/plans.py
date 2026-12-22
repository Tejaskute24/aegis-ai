"""Plan approval, edit, and reject endpoints (atomic conditional update + audit)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.agents.planner import apply_plan_guardrails
from app.db.repo import InsufficientInventoryError
from app.deps import require_commander
from app.schemas.models import AuthenticatedUser, PlanOut, PlanPatchIn
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/plans", tags=["plans"])


@router.patch("/{plan_id}")
async def patch_plan(
    request: Request,
    plan_id: UUID,
    body: PlanPatchIn,
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=30)
    repo = request.app.state.repo
    pid = str(plan_id)
    existing = await run_in_threadpool(repo.get_plan, pid)
    if existing is None:
        raise HTTPException(status_code=404, detail="Plan not found.")

    current_status = existing.get("status")
    patch: dict[str, Any] = {}
    expected_statuses: list[str]

    if body.action == "approve":
        if current_status not in {"pending", "edited"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot approve a plan with status '{current_status}'.",
            )
        try:
            approved = await run_in_threadpool(repo.approve_plan, pid, user.id, body.note)
        except InsufficientInventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return await _publish_update(request, approved)
    elif body.action == "edit":
        if current_status not in {"pending", "edited"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot edit a plan with status '{current_status}'.",
            )
        expected_statuses = ["pending", "edited"]
        if body.plan is not None:
            try:
                edited_plan = PlanOut.model_validate(body.plan)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Edited plan failed schema validation: {exc.errors()[:2]}",
                ) from exc

            # Re-run grounding guardrails against stored citation chunks & current inventory
            stored_cits = await run_in_threadpool(repo.get_plan_citations, pid)
            chunk_map = {
                str(c["chunk_id"]): {
                    "id": str(c["chunk_id"]),
                    "doc_name": c["doc_name"],
                    "page": c["page"],
                    "text": c["snippet"],
                }
                for c in stored_cits
            }
            if not edited_plan.steps:
                raise HTTPException(
                    status_code=400,
                    detail="Edited plan must contain at least one grounded step.",
                )
            inventory_by_type: dict[str, int] = {}
            resources = await run_in_threadpool(repo.list_resources)
            for r in resources:
                rtype = str(r["type"])
                inventory_by_type[rtype] = inventory_by_type.get(rtype, 0) + int(
                    r.get("quantity", 0)
                )
            # Subtract quantities reserved by other approved plans on open incidents
            approved_plans = await run_in_threadpool(repo.list_approved_plans)
            for approved_plan in approved_plans:
                if str(approved_plan.get("id")) == pid:
                    continue
                for step in (approved_plan.get("plan") or {}).get("steps", []):
                    for res in step.get("resources", []):
                        rtype = str(res.get("type", ""))
                        if rtype in inventory_by_type:
                            inventory_by_type[rtype] = max(
                                0, inventory_by_type[rtype] - int(res.get("quantity", 0))
                            )
            plan_json, shortages, _ = apply_plan_guardrails(
                plan_out=edited_plan,
                retrieved_chunks=chunk_map,
                inventory_by_type=inventory_by_type,
            )
            if len(plan_json["steps"]) != len(edited_plan.steps):
                raise HTTPException(
                    status_code=400,
                    detail="Every edited step must cite a valid stored protocol chunk ID.",
                )
            patch = {
                "status": "edited",
                "approved": False,
                "plan": plan_json,
                "shortages": shortages,
                "note": body.note if body.note is not None else existing.get("note"),
            }
        else:
            patch = {
                "status": "edited",
                "approved": False,
                "plan": existing.get("plan"),
                "note": body.note if body.note is not None else existing.get("note"),
            }
    elif body.action == "reject":
        expected_statuses = ["pending", "edited", "no_protocol_found"]
        patch = {
            "status": "rejected",
            "approved": False,
            "approved_by": user.id,
            "approved_at": datetime.now(UTC).isoformat(),
            "note": body.note if body.note is not None else existing.get("note"),
        }
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported action '{body.action}'.")

    # Decision C3: atomic conditional update + explicit actor audit row
    updated = await run_in_threadpool(
        repo.update_plan_with_audit,
        pid,
        expected_statuses,
        patch,
        user.id,
        f"plan.{body.action}",
    )
    return await _publish_update(request, updated)


async def _publish_update(request: Request, updated: dict[str, Any] | None) -> dict[str, Any]:
    if updated is None:
        raise HTTPException(
            status_code=409,
            detail="Plan status changed concurrently; please refresh and retry.",
        )
    await request.app.state.realtime.broadcast("plan.updated", updated)
    return {"ok": True, "data": updated}
