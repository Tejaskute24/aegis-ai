"""Sensor ingestion pipeline: thresholds, rolling z-score (30), 60s debounce."""

from __future__ import annotations

import math
import threading
import time
from typing import Any

from app.db.repo import Repository
from app.schemas.models import HazardType, SensorReadingIn

CRITICAL_THRESHOLDS: dict[str, float] = {
    "water_level": 3.0,  # meters
    "gas": 50.0,  # ppm
    "vibration": 7.0,  # mm/s
}

# Floor for the rolling standard deviation, so a flat baseline cannot hide a spike.
# A spike is z >= 3, i.e. a rise of at least three times these values.
MIN_STD: dict[str, float] = {
    "water_level": 0.1,  # meters
    "gas": 2.0,  # ppm
    "vibration": 0.5,  # mm/s
}

CLAMP_RANGES: dict[str, tuple[float, float]] = {
    "water_level": (0.0, 20.0),
    "gas": (0.0, 5000.0),
    "vibration": (0.0, 100.0),
}

SENSOR_TO_HAZARD: dict[str, HazardType] = {
    "water_level": "flood",
    "gas": "chemical_leak",
    "vibration": "structural_collapse",
}


class SensorPipeline:
    """Validates IoT readings, computes rolling z-score, and debounces alerts."""

    def __init__(self, repo: Repository, debounce_seconds: float = 60.0) -> None:
        self.repo = repo
        self.debounce_seconds = debounce_seconds
        self._last_alert_ts: dict[str, float] = {}
        # process() runs in a threadpool; serialize it so the debounce stays atomic
        self._lock = threading.Lock()

    def _compute_z_score(
        self, history_values: list[float], value: float, min_std: float
    ) -> float | None:
        if len(history_values) < 5:
            return None
        mean = sum(history_values) / len(history_values)
        variance = sum((x - mean) ** 2 for x in history_values) / len(history_values)
        std = max(math.sqrt(variance), min_std)
        return (value - mean) / std

    def process(self, reading: SensorReadingIn, created_by: str) -> dict[str, Any]:
        with self._lock:
            return self._process(reading, created_by)

    def _process(self, reading: SensorReadingIn, created_by: str) -> dict[str, Any]:
        low, high = CLAMP_RANGES[reading.sensor_type]
        clamped_value = max(low, min(high, reading.value))

        recent = self.repo.get_recent_sensor_readings(reading.sensor_id, limit=30)
        history_values = [float(r["value"]) for r in recent]
        z_score = self._compute_z_score(history_values, clamped_value, MIN_STD[reading.sensor_type])

        threshold = CRITICAL_THRESHOLDS[reading.sensor_type]
        is_critical = clamped_value >= threshold
        # Signed rising-spike check: drops in water/gas/vibration must not fire alerts
        is_spike = z_score is not None and z_score >= 3.0
        triggered = is_critical or is_spike

        now_mono = time.monotonic()
        last_alert = self._last_alert_ts.get(reading.sensor_id, -1e9)
        emit_alert = triggered and (now_mono - last_alert) >= self.debounce_seconds

        stored_reading = self.repo.insert_sensor_reading(
            {
                "sensor_id": reading.sensor_id,
                "sensor_type": reading.sensor_type,
                "value": clamped_value,
                "unit": reading.unit,
                "lat": reading.lat,
                "lng": reading.lng,
                "z_score": round(z_score, 3) if z_score is not None else None,
                "is_alert": emit_alert,
            }
        )

        alert_event: dict[str, Any] | None = None
        if emit_alert:
            self._last_alert_ts[reading.sensor_id] = now_mono
            alert_event = self.repo.insert_event(
                {
                    "source": "sensor",
                    "hazard_type": SENSOR_TO_HAZARD[reading.sensor_type],
                    "confidence": 0.9,
                    "lat": reading.lat,
                    "lng": reading.lng,
                    "location_name": reading.sensor_id,
                    "people_at_risk": 0,
                    "summary": (
                        f"Sensor {reading.sensor_id} ({reading.sensor_type}) alert: "
                        f"value={clamped_value} {reading.unit}"
                    ).strip(),
                    "created_by": created_by,
                    "details": {
                        "sensor_id": reading.sensor_id,
                        "sensor_type": reading.sensor_type,
                        "value": clamped_value,
                        "sensor_critical": is_critical,
                        "z_score": round(z_score, 3) if z_score is not None else None,
                        "spike_detected": is_spike,
                    },
                }
            )

        return {"reading": stored_reading, "alert": alert_event}
