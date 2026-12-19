"""Deterministic verification status engine (zero LLM calls)."""

from __future__ import annotations

from typing import Any

from app.schemas.models import VerificationStatus


def compute_verification(events: list[dict[str, Any]]) -> tuple[VerificationStatus, str]:
    """Compute incident verification status from corroborating events.

    - conflicting: events disagree on hazard_type
    - verified: >= 2 independent source types agree on hazard_type
    - unverified: only 1 source type (or zero events)
    """
    if not events:
        return "unverified", "No corroborating events recorded yet."

    hazards = {str(e.get("hazard_type", "other")) for e in events}
    if len(hazards) > 1:
        return (
            "conflicting",
            f"Conflicting hazard reports detected: {', '.join(sorted(hazards))}.",
        )

    sources = {str(e.get("source", "")) for e in events if e.get("source")}
    if len(sources) >= 2:
        return (
            "verified",
            f"Corroborated by {len(sources)} independent source types: "
            f"{', '.join(sorted(sources))}.",
        )

    only_src = next(iter(sources), "unknown")
    return "unverified", f"Reported by a single source type ({only_src}); awaiting corroboration."
