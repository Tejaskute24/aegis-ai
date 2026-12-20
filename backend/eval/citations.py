"""Citation accuracy evaluation over fixture samples."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> int:
    fixtures_path = Path(__file__).resolve().parent / "fixtures.json"
    samples = json.loads(fixtures_path.read_text(encoding="utf-8"))["citation_samples"]
    hits = sum(
        1
        for s in samples
        if s["expected_doc"] == s["returned_doc"] and s["expected_page"] == s["returned_page"]
    )
    total = len(samples)
    print(f"Citation accuracy: {hits}/{total} ({(hits / total) if total else 0.0:.0%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
