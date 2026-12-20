"""Fail-fast environment validator script with optional --strict production checks."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Aegis-AI backend environment variables.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Reject localhost CORS origins and require DEMO_MODE=false in production.",
    )
    args = parser.parse_args()

    try:
        cfg = get_settings()
    except Exception as exc:
        print(f"ENV CHECK FAILED: {exc}", file=sys.stderr)
        return 1

    if args.strict and cfg.app_env == "production":
        if cfg.demo_mode:
            print("ENV CHECK FAILED: DEMO_MODE must be false in production.", file=sys.stderr)
            return 1
        if "localhost" in cfg.frontend_origin or "127.0.0.1" in cfg.frontend_origin:
            print(
                "ENV CHECK FAILED: FRONTEND_ORIGIN cannot be localhost in production.",
                file=sys.stderr,
            )
            return 1

    print(
        f"ENV CHECK OK: env={cfg.app_env} jwt_mode={cfg.jwt_mode} "
        f"embedding_dim={cfg.embedding_dim} demo_mode={cfg.demo_mode}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
