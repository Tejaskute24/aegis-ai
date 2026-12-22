"""Admin-only PDF protocol ingestion script (PyMuPDF -> chunk -> embed -> doc_chunks)."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings, get_settings
from app.db.repo import Repository
from app.services.llm import LLMService
from app.services.rag import embedding_label, hash_embed


def chunk_text(text: str, chunk_words: int = 350, overlap_words: int = 60) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    step = max(1, chunk_words - overlap_words)
    for start in range(0, len(words), step):
        segment = " ".join(words[start : start + chunk_words]).strip()
        if segment:
            chunks.append(segment)
        if start + chunk_words >= len(words):
            break
    return chunks


async def _embed_chunks(
    texts: list[str],
    settings: Settings,
    llm: LLMService,
) -> list[list[float]]:
    if not settings.demo_mode and settings.embedding_api_url:
        return await llm.embed(texts)
    return [hash_embed(t, dim=settings.embedding_dim) for t in texts]


def ingest_pdf(pdf_path: Path, repo: Repository, settings: Settings) -> int:
    import fitz  # PyMuPDF

    llm = LLMService(settings, repo)
    model, kind = embedding_label(settings)
    doc = fitz.open(str(pdf_path))
    inserted = 0
    try:
        for page_index in range(len(doc)):
            page = doc[page_index]
            page_text = page.get_text("text") or ""
            chunks = chunk_text(page_text)
            if not chunks:
                continue
            embeddings = asyncio.run(_embed_chunks(chunks, settings, llm))
            for chunk, emb in zip(chunks, embeddings, strict=True):
                repo.insert_doc_chunk(
                    doc_name=pdf_path.name,
                    page=page_index + 1,
                    text=chunk,
                    embedding=emb,
                    embedding_model=model,
                    embedding_kind=kind,
                )
                inserted += 1
    finally:
        doc.close()
    return inserted


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest disaster protocol PDF into doc_chunks.")
    parser.add_argument("--pdf", required=True, type=Path, help="Path to public PDF file")
    args = parser.parse_args()
    if not args.pdf.exists():
        print(f"PDF not found: {args.pdf}", file=sys.stderr)
        return 1
    cfg = get_settings()
    repo = Repository(cfg)
    count = ingest_pdf(args.pdf, repo, cfg)
    print(f"Ingested {count} chunk(s) from {args.pdf.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
