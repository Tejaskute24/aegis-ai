"""Seed demo protocol chunks using the same embedding path as RagService."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings, get_settings
from app.db.repo import Repository
from app.services.llm import LLMService
from app.services.rag import embedding_label, hash_embed


async def _embed_entries(
    texts: list[str],
    settings: Settings,
    llm: LLMService,
) -> list[list[float]]:
    if not settings.demo_mode and settings.embedding_api_url:
        return await llm.embed(texts)
    return [hash_embed(t, dim=settings.embedding_dim) for t in texts]


async def aseed_protocols(repo: Repository, settings: Settings) -> int:
    data_path = Path(__file__).resolve().parent.parent / "demo_data" / "sample_protocols.json"
    entries = json.loads(data_path.read_text(encoding="utf-8"))
    texts = [str(entry["text"]) for entry in entries]
    llm = LLMService(settings, repo)
    embeddings = await _embed_entries(texts, settings, llm)
    model, kind = embedding_label(settings)
    for entry, emb in zip(entries, embeddings, strict=True):
        repo.insert_doc_chunk(
            doc_name=entry["doc_name"],
            page=int(entry["page"]),
            text=entry["text"],
            embedding=emb,
            embedding_model=model,
            embedding_kind=kind,
        )
    return len(entries)


def seed_protocols(repo: Repository, settings: Settings) -> int:
    return asyncio.run(aseed_protocols(repo, settings))


def main() -> int:
    cfg = get_settings()
    repo = Repository(cfg)
    count = seed_protocols(repo, cfg)
    print(f"Seeded {count} demo protocol chunk(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
