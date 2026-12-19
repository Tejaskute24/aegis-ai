"""Evaluation script for deterministic verification accuracy across scripted scenarios."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.verification import compute_verification

SCENARIOS = [
    ("single_audio", [{"source": "audio", "hazard_type": "flood"}], "unverified"),
    (
        "audio_plus_sensor",
        [
            {"source": "audio", "hazard_type": "flood"},
            {"source": "sensor", "hazard_type": "flood"},
        ],
        "verified",
    ),
    (
        "audio_plus_video",
        [
            {"source": "audio", "hazard_type": "flood"},
            {"source": "video", "hazard_type": "flood"},
        ],
        "verified",
    ),
    (
        "conflict_hazard",
        [
            {"source": "audio", "hazard_type": "flood"},
            {"source": "video", "hazard_type": "fire"},
        ],
        "conflicting",
    ),
]


def main() -> int:
    passed = 0
    for name, events, expected in SCENARIOS:
        actual, _ = compute_verification(events)
        ok = actual == expected
        passed += int(ok)
        print(f"{name}: expected={expected} actual={actual} {'PASS' if ok else 'FAIL'}")
    print(f"Verification accuracy: {passed}/{len(SCENARIOS)} ({passed / len(SCENARIOS):.0%})")
    return 0 if passed == len(SCENARIOS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
