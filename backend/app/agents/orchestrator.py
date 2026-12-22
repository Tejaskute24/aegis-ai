"""Plain-Python orchestration pipeline with deterministic-first writes and per-incident locks."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.agents.planner import PlannerAgent
from app.agents.verifier import VerifierAgent
from app.config import Settings
from app.db.repo import ActivePlanExistsError, Repository
from app.services.fusion import find_matching_incident
from app.services.realtime import ConnectionManager
from app.services.severity import compute_severity, compute_triage_severity
from app.services.verification import compute_verification

logger = logging.getLogger(__name__)


class Orchestrator:
    """Runs fusion -> deterministic persist -> LLM reason patch -> optional auto-draft."""

    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        verifier: VerifierAgent,
        planner: PlannerAgent,
        realtime: ConnectionManager,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.verifier = verifier
        self.planner = planner
        self.realtime = realtime
        self._match_lock = asyncio.Lock()
        self._incident_locks: dict[str, asyncio.Lock] = {}

    def _get_incident_lock(self, incident_id: str) -> asyncio.Lock:
        lock = self._incident_locks.get(incident_id)
        if lock is None:
            lock = asyncio.Lock()
            self._incident_locks[incident_id] = lock
        return lock

    async def process_event(self, event: dict[str, Any]) -> dict[str, Any]:
        # Step 1: serialize incident lookup/creation so two concurrent events fuse cleanly
        async with self._match_lock:
            open_incidents = await run_in_threadpool(self.repo.list_open_incidents)
            matched = find_matching_incident(event, open_incidents)

            if matched is None:
                created = await run_in_threadpool(
                    self.repo.upsert_incident,
                    {
                        "hazard_type": event["hazard_type"],
                        "status": "open",
                        "verification": "unverified",
                        "verification_reason": "",
                        "severity": 1,
                        "severity_breakdown": {},
                        "triage_severity": 1,
                        "people_at_risk": int(event.get("people_at_risk") or 0),
                        "lat": event.get("lat"),
                        "lng": event.get("lng"),
                        "location_name": event.get("location_name"),
                        "latest_event_at": event.get("created_at"),
                    },
                )
                incident_id = str(created["id"])
            else:
                incident_id = str(matched["id"])

            await run_in_threadpool(
                self.repo.update_event,
                str(event["id"]),
                {"incident_id": incident_id},
            )

        # Step 2: per-incident lock around deterministic read-compute-write (released before LLM)
        async with self._get_incident_lock(incident_id):
            events = await run_in_threadpool(self.repo.list_events_for_incident, incident_id)
            hazard_type = str(matched["hazard_type"] if matched else event["hazard_type"])
            severity, breakdown = compute_severity(hazard_type, events)
            verification, default_reason = compute_verification(events)
            triage_severity = compute_triage_severity(severity, verification)
            people_at_risk = max((int(e.get("people_at_risk") or 0) for e in events), default=0)

            incident = await run_in_threadpool(
                self.repo.upsert_incident,
                {
                    "id": incident_id,
                    "hazard_type": hazard_type,
                    "status": "open",
                    "verification": verification,
                    "verification_reason": default_reason,
                    "severity": severity,
                    "severity_breakdown": breakdown,
                    "triage_severity": triage_severity,
                    "people_at_risk": people_at_risk,
                    "lat": matched.get("lat") if matched else event.get("lat"),
                    "lng": matched.get("lng") if matched else event.get("lng"),
                    "location_name": (
                        matched.get("location_name") if matched else event.get("location_name")
                    ),
                    "latest_event_at": event.get("created_at"),
                },
            )

        # Step 3: await LLM explanation WITHOUT holding lock; patch ONLY verification_reason
        reason = await self.verifier.explain(
            severity=severity,
            breakdown=breakdown,
            verification=verification,
            default_reason=default_reason,
        )
        updated_incident = await run_in_threadpool(
            self.repo.update_incident_reason,
            incident_id,
            reason,
        )
        if updated_incident is not None:
            incident = updated_incident

        await self.realtime.broadcast("event.created", event)
        await self.realtime.broadcast("incident.updated", incident)

        auto_plan: dict[str, Any] | None = None
        # Decision C1: auto-draft uses persisted deterministic values
        if (
            self.settings.auto_draft_plans
            and severity >= 3
            and verification == "verified"
            and await run_in_threadpool(self.repo.get_latest_plan_for_incident, incident_id) is None
        ):
            try:
                auto_plan = await self.planner.draft_plan(
                    incident, created_by=event.get("created_by")
                )
            except ActivePlanExistsError:
                logger.info("Plan for incident %s was drafted concurrently.", incident_id)
            else:
                await self.realtime.broadcast("plan.updated", auto_plan)

        return {"incident": incident, "auto_plan": auto_plan}
