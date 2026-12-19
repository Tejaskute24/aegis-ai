"""Deterministic incident fusion: haversine <= 500 m AND <= 30 min window."""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

EARTH_RADIUS_M = 6_371_000.0
DEFAULT_MAX_DISTANCE_M = 500.0
DEFAULT_MAX_WINDOW_MINUTES = 30.0


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def _parse_ts(value: str | datetime | None) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return datetime.now(UTC)


def find_matching_incident(
    event: dict[str, Any],
    open_incidents: list[dict[str, Any]],
    max_distance_m: float = DEFAULT_MAX_DISTANCE_M,
    max_window_minutes: float = DEFAULT_MAX_WINDOW_MINUTES,
) -> dict[str, Any] | None:
    """Match an event to the nearest open incident of the same hazard within 500m & 30m.

    Events with unknown location (lat/lng None) do not merge unless a future explicit
    rule is added; this is logged intentionally.
    """
    ev_lat = event.get("lat")
    ev_lng = event.get("lng")
    if ev_lat is None or ev_lng is None:
        logger.info("Event %s has unknown coordinates; creating new incident.", event.get("id"))
        return None

    ev_time = _parse_ts(event.get("created_at"))
    ev_hazard = event.get("hazard_type")

    best_incident: dict[str, Any] | None = None
    best_distance = float("inf")

    for inc in open_incidents:
        if inc.get("status") != "open":
            continue
        if inc.get("hazard_type") != ev_hazard:
            continue
        inc_lat = inc.get("lat")
        inc_lng = inc.get("lng")
        if inc_lat is None or inc_lng is None:
            continue

        inc_time = _parse_ts(inc.get("latest_event_at") or inc.get("updated_at"))
        delta_minutes = abs((ev_time - inc_time).total_seconds()) / 60.0
        if delta_minutes > max_window_minutes:
            continue

        dist_m = haversine_m(float(ev_lat), float(ev_lng), float(inc_lat), float(inc_lng))
        if dist_m <= max_distance_m and dist_m < best_distance:
            best_distance = dist_m
            best_incident = inc

    return best_incident
