"""Incident listing, detail view, and commander force-plan generation."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from app.agents.triage import sort_incidents_for_triage
from app.db.repo import ActivePlanExistsError
from app.deps import get_current_user, require_commander
from app.schemas.models import AuthenticatedUser, IncidentPatchIn
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("")
async def list_incidents(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    incidents = await run_in_threadpool(request.app.state.repo.list_incidents)
    sorted_incidents = sort_incidents_for_triage(incidents)
    return {"ok": True, "data": sorted_incidents[offset : offset + limit]}


@router.patch("/{incident_id}")
async def update_incident_status(
    request: Request,
    incident_id: UUID,
    body: IncidentPatchIn,
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=30)
    repo = request.app.state.repo
    iid = str(incident_id)
    existing = await run_in_threadpool(repo.get_incident, iid)
    if existing is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    updated = await run_in_threadpool(repo.update_incident_status, iid, body.status)
    await run_in_threadpool(
        repo.write_audit,
        user.id,
        "incident.status",
        "incidents",
        iid,
        existing,
        updated,
    )
    if updated is not None:
        await request.app.state.realtime.broadcast("incident.updated", updated)
    return {"ok": True, "data": updated}


@router.get("/{incident_id}")
async def get_incident(
    request: Request,
    incident_id: UUID,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    repo = request.app.state.repo
    iid = str(incident_id)
    incident = await run_in_threadpool(repo.get_incident, iid)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    events = await run_in_threadpool(repo.list_events_for_incident, iid)
    plan = await run_in_threadpool(repo.get_latest_plan_for_incident, iid)
    citations = await run_in_threadpool(repo.get_plan_citations, str(plan["id"])) if plan else []
    return {
        "ok": True,
        "data": {
            "incident": incident,
            "events": events,
            "plan": plan,
            "citations": citations,
        },
    }


@router.post("/{incident_id}/plan")
async def generate_incident_plan(
    request: Request,
    incident_id: UUID,
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=5)
    repo = request.app.state.repo
    iid = str(incident_id)
    incident = await run_in_threadpool(repo.get_incident, iid)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    conflict = "A pending or edited plan already exists for this incident."
    if await run_in_threadpool(repo.has_active_plan, iid):
        raise HTTPException(status_code=409, detail=conflict)
    try:
        plan = await request.app.state.planner.draft_plan(incident, created_by=user.id)
    except ActivePlanExistsError as exc:
        raise HTTPException(status_code=409, detail=conflict) from exc
    citations = await run_in_threadpool(repo.get_plan_citations, str(plan["id"]))
    await request.app.state.realtime.broadcast("plan.updated", plan)
    return {"ok": True, "data": {"plan": plan, "citations": citations}}
