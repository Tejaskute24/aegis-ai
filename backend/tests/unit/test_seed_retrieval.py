"""Regression test: seeded protocol chunk is retrievable above RAG_MIN_SIMILARITY."""

from __future__ import annotations

from app.config import Settings
from app.db.repo import Repository
from app.services.llm import LLMService
from app.services.rag import RagService
from scripts.seed_demo import aseed_protocols


async def test_seeded_protocol_chunk_is_retrievable(settings: Settings) -> None:
    repo = Repository(settings, use_memory=True)
    count = await aseed_protocols(repo, settings)
    assert count >= 3

    llm = LLMService(settings, repo)
    rag = RagService(settings, repo, llm)
    out = await rag.answer("flood rescue boats water level protocol", k=3)
    assert out.status == "answered"
    assert out.best_similarity >= settings.rag_min_similarity
    assert len(out.citations) >= 1
    assert out.citations[0].doc_name == "NDMA_Flood_Guidelines.pdf"

    irrelevant = await rag.answer("quantum baking recipe for chocolate souffle", k=3)
    assert irrelevant.status == "no_protocol_found"
