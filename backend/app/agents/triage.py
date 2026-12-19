"""Deterministic triage ranking."""

from __future__ import annotations

from typing import Any

from app.services.severity import compute_triage_severity

_VERIFICATION_RANK: dict[str, int] = {
    "verified": 0,
    "conflicting": 1,
    "unverified": 2,
}


def sort_incidents_for_triage(incidents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort by (-triage_severity, -people_at_risk, verification_rank).

    Decision C1/C2: unverified incidents are capped at triage_severity <= 3.
    """

    def _key(inc: dict[str, Any]) -> tuple[int, int, int]:
        verification = str(inc.get("verification", "unverified"))
        severity = int(inc.get("severity", 1))
        capped = compute_triage_severity(severity, verification)
        people = int(inc.get("people_at_risk", 0))
        vrank = _VERIFICATION_RANK.get(verification, 2)
        return (-capped, -people, vrank)

    return sorted(incidents, key=_key)
