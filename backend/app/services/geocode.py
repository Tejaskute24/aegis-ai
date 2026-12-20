"""Geocoding service: Mumbai localities lookup -> cached Nominatim fallback -> None."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

logger = logging.getLogger(__name__)

MUMBAI_LOCALITIES: dict[str, tuple[float, float]] = {
    "kurla": (19.0728, 72.8826),
    "dadar": (19.0178, 72.8478),
    "andheri": (19.1136, 72.8697),
    "bandra": (19.0596, 72.8295),
    "bkc": (19.0653, 72.8681),
    "powai": (19.1176, 72.9060),
    "chembur": (19.0522, 72.9005),
    "ghatkopar": (19.0860, 72.9080),
    "sion": (19.0434, 72.8633),
    "matunga": (19.0269, 72.8553),
    "colaba": (18.9067, 72.8147),
    "dharavi": (19.0422, 72.8527),
    "malad": (19.1874, 72.8484),
    "borivali": (19.2307, 72.8567),
    "thane": (19.2183, 72.9781),
}


class GeocodeService:
    """Resolves free-text locality names to (lat, lng) coordinates."""

    def __init__(self, allow_network: bool = False) -> None:
        self.allow_network = allow_network
        self._cache: dict[str, tuple[float, float] | None] = {}

    async def geocode(self, location_text: str | None) -> tuple[float, float] | None:
        if not location_text:
            return None
        normalized = location_text.strip().lower()
        if not normalized:
            return None
        if normalized in self._cache:
            return self._cache[normalized]

        for name, coords in MUMBAI_LOCALITIES.items():
            if re.search(rf"\b{re.escape(name)}\b", normalized):
                self._cache[normalized] = coords
                return coords

        if not self.allow_network:
            self._cache[normalized] = None
            return None

        try:
            async with httpx.AsyncClient(
                timeout=3.0,
                headers={"User-Agent": "AegisAI-Backend/0.1"},
            ) as client:
                resp = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": f"{location_text}, Mumbai", "format": "json", "limit": 1},
                )
                resp.raise_for_status()
                results: list[dict[str, Any]] = resp.json()
                if results:
                    coords = (float(results[0]["lat"]), float(results[0]["lon"]))
                    self._cache[normalized] = coords
                    return coords
        except Exception as exc:
            logger.warning("Geocoding fallback failed for %r: %s", location_text, exc)

        self._cache[normalized] = None
        return None
