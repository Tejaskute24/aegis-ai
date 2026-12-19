"""Seed demo protocol chunks into the configured repository."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.db.repo import Repository
from app.services.rag import hash_embed


def seed_protocols(repo: Repository, embedding_dim: int) -> int:
    data_path = Path(__file__).resolve().parent.parent / "demo_data" / "sample_protocols.json"
    entries = json.loads(data_path.read_text(encoding="utf-8"))
    for entry in entries:
        emb = hash_embed(entry["text"], dim=embedding_dim)
        repo.insert_doc_chunk(
            doc_name=entry["doc_name"],
            page=int(entry["page"]),
            text=entry["text"],
            embedding=emb,
        )
    return len(entries)


def main() -> int:
    cfg = get_settings()
    repo = Repository(cfg)
    count = seed_protocols(repo, cfg.embedding_dim)
    print(f"Seeded {count} demo protocol chunk(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
