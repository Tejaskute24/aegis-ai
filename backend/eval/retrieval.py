"""Retrieval quality evaluation (recall@k and similarity distribution)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.db.repo import Repository
from app.services.llm import LLMService
from app.services.rag import RagService
from scripts.seed_demo import aseed_protocols

LABELED_QUERIES = [
    ("flood rescue boats water level protocol", "NDMA_Flood_Guidelines.pdf", 14),
    ("emergency medical triage ambulance staging flood", "NDMA_Flood_Guidelines.pdf", 22),
    ("urban waterlogging mobile generators electrical substations", "SDMA_Urban_Rescue_SOP.pdf", 9),
]


async def main() -> int:
    cfg = Settings(
        app_env="test",
        frontend_origin="http://localhost:5173",
        supabase_url="http://localhost:54321",
        supabase_service_role_key="test-not-a-real-key",
        jwt_mode="hs256",
        supabase_jwt_secret="test-secret-test-secret-test-secret-00",  # noqa: S106
        llm_api_key="test",
        llm_model="test-model",
        groq_api_key="test",
        embedding_model="test-embed",
        demo_mode=True,
    )
    repo = Repository(cfg, use_memory=True)
    await aseed_protocols(repo, cfg)
    rag = RagService(cfg, repo, LLMService(cfg, repo))

    hits = 0
    for query, exp_doc, exp_page in LABELED_QUERIES:
        chunks, best = await rag.aretrieve(query, k=3)
        matched = any(c["doc_name"] == exp_doc and int(c["page"]) == exp_page for c in chunks)
        hits += int(matched)
        print(f"sim={best:.4f} hit={matched} query={query!r}")
    print(f"recall@3: {hits}/{len(LABELED_QUERIES)} ({hits / len(LABELED_QUERIES):.0%})")
    return 0 if hits == len(LABELED_QUERIES) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
