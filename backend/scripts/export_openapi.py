"""Export FastAPI OpenAPI schema to docs/openapi.json for contract tracking."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:5173")
os.environ.setdefault("SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-not-a-real-key")
os.environ.setdefault("JWT_MODE", "hs256")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-secret-test-secret-test-secret-00")
os.environ.setdefault("LLM_API_KEY", "test")
os.environ.setdefault("LLM_MODEL", "test-model")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("EMBEDDING_MODEL", "test-embed")
os.environ.setdefault("DEMO_MODE", "true")

from app.main import app


def main() -> int:
    out_path = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Wrote OpenAPI schema to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
