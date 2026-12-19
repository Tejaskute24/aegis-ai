"""Fail-fast environment validator script."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings


def main() -> int:
    try:
        cfg = get_settings()
    except Exception as exc:
        print(f"ENV CHECK FAILED: {exc}", file=sys.stderr)
        return 1
    print(
        f"ENV CHECK OK: env={cfg.app_env} jwt_mode={cfg.jwt_mode} "
        f"embedding_dim={cfg.embedding_dim} demo_mode={cfg.demo_mode}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
