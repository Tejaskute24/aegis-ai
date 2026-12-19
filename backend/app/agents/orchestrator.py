"""Plain-Python orchestration pipeline (decision C1 enforced here)."""

from __future__ import annotations

from typing import Any

from app.agents.planner import PlannerAgent
from app.agents.verifier import VerifierAgent
from app.config import Settings
from app.db.repo import Repository
from app.services.fusion import find_matching_incident
from app.services.realtime import ConnectionManager
from app.services.severity import compute_severity, compute_triage_severity
from app.services.verification import compute_verification


class Orchestrator:
    """Runs fusion -> severity -> verification -> verifier reason -> optional auto-draft."""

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

    async def process_event(self, event: dict[str, Any]) -> dict[str, Any]:
        open_incidents = self.repo.list_open_incidents()
        matched = find_matching_incident(event, open_incidents)

        if matched is None:
            incident_id = self.repo.upsert_incident(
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
                }
            )["id"]
        else:
            incident_id = str(matched["id"])

        self.repo.update_event(str(event["id"]), {"incident_id": incident_id})
        events = self.repo.list_events_for_incident(incident_id)

        hazard_type = str(matched["hazard_type"] if matched else event["hazard_type"])
        severity, breakdown = compute_severity(hazard_type, events)
        verification, default_reason = compute_verification(events)
        triage_severity = compute_triage_severity(severity, verification)
        people_at_risk = max((int(e.get("people_at_risk") or 0) for e in events), default=0)

        reason = await self.verifier.explain(
            severity=severity,
            breakdown=breakdown,
            verification=verification,
            default_reason=default_reason,
        )

        incident = self.repo.upsert_incident(
            {
                "id": incident_id,
                "hazard_type": hazard_type,
                "status": "open",
                "verification": verification,
                "verification_reason": reason,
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
            }
        )

        await self.realtime.broadcast("event.created", event)
        await self.realtime.broadcast("incident.updated", incident)

        auto_plan: dict[str, Any] | None = None
        # Decision C1: auto-draft ONLY when severity >= 3 AND verification == 'verified'
        if (
            self.settings.auto_draft_plans
            and severity >= 3
            and verification == "verified"
            and self.repo.get_latest_plan_for_incident(incident_id) is None
        ):
            auto_plan = await self.planner.draft_plan(incident, created_by=event.get("created_by"))
            await self.realtime.broadcast("plan.updated", auto_plan)

        return {"incident": incident, "auto_plan": auto_plan}
