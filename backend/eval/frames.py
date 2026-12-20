"""Frame hazard detection accuracy evaluation over fixture samples."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> int:
    fixtures_path = Path(__file__).resolve().parent / "fixtures.json"
    samples = json.loads(fixtures_path.read_text(encoding="utf-8"))["frame_samples"]
    correct = sum(1 for s in samples if s["expected"] == s["predicted"])
    total = len(samples)
    print(f"Frame accuracy: {correct}/{total} ({(correct / total) if total else 0.0:.0%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
