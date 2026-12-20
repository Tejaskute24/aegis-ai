"""Deterministic verification status engine (zero LLM calls)."""

from __future__ import annotations

from typing import Any

from app.schemas.models import VerificationStatus


def _is_corroborating(event: dict[str, Any]) -> bool:
    """Outside DEMO_MODE, fallback_used events must not corroborate incidents."""
    details = event.get("details") or {}
    return not bool(details.get("fallback_used"))


def compute_verification(events: list[dict[str, Any]]) -> tuple[VerificationStatus, str]:
    """Compute incident verification status from corroborating events.

    - conflicting: events disagree on hazard_type
    - verified: >= 2 independent corroborating source types agree on hazard_type
    - unverified: only 1 corroborating source type (or zero corroborating events)
    """
    corroborating = [e for e in events if _is_corroborating(e)]
    if not corroborating:
        return "unverified", "No corroborating events recorded yet."

    hazards = {str(e.get("hazard_type", "other")) for e in corroborating}
    if len(hazards) > 1:
        return (
            "conflicting",
            f"Conflicting hazard reports detected: {', '.join(sorted(hazards))}.",
        )

    sources = {str(e.get("source", "")) for e in corroborating if e.get("source")}
    if len(sources) >= 2:
        return (
            "verified",
            f"Corroborated by {len(sources)} independent source types: "
            f"{', '.join(sorted(sources))}.",
        )

    only_src = next(iter(sources), "unknown")
    return "unverified", f"Reported by a single source type ({only_src}); awaiting corroboration."
