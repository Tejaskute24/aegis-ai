"""Deterministic severity scoring (ZERO LLM imports allowed)."""

from __future__ import annotations

from typing import Any

BASE_SEVERITY: dict[str, int] = {
    "flood": 2,
    "fire": 3,
    "structural_collapse": 3,
    "chemical_leak": 3,
    "other": 1,
}


def compute_severity(
    hazard_type: str,
    events: list[dict[str, Any]],
) -> tuple[int, dict[str, Any]]:
    """Compute severity in [1, 5] and return `(score, breakdown)` deterministically."""
    base = BASE_SEVERITY.get(hazard_type, 1)

    max_people = max((int(e.get("people_at_risk") or 0) for e in events), default=0)
    people_at_risk_bonus = 1 if max_people > 0 else 0

    sensor_critical = any(
        e.get("source") == "sensor" and bool((e.get("details") or {}).get("sensor_critical"))
        for e in events
    )
    sensor_bonus = 1 if sensor_critical else 0

    video_confirmed = any(
        e.get("source") == "video" and not bool((e.get("details") or {}).get("fallback_used"))
        for e in events
    )
    video_bonus = 1 if video_confirmed else 0

    audio_events = [e for e in events if e.get("source") == "audio"]
    unique_audio_ids = {
        str(e.get("id") or e.get("file_hash") or idx) for idx, e in enumerate(audio_events)
    }
    multi_call_bonus = 1 if len(unique_audio_ids) >= 2 else 0

    raw_total = base + people_at_risk_bonus + sensor_bonus + video_bonus + multi_call_bonus
    score = max(1, min(5, raw_total))

    breakdown: dict[str, Any] = {
        "base": base,
        "people_at_risk": max_people,
        "people_at_risk_bonus": people_at_risk_bonus,
        "sensor_critical_bonus": sensor_bonus,
        "video_confirmed_bonus": video_bonus,
        "multi_call_bonus": multi_call_bonus,
        "raw_total": raw_total,
        "capped_score": score,
    }
    return score, breakdown


def compute_triage_severity(severity: int, verification: str) -> int:
    """Decision C1/C2: cap triage rank at 3 for any non-verified incident."""
    if verification != "verified":
        return min(severity, 3)
    return severity
