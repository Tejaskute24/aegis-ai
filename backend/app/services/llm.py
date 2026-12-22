"""Sole LLM caller (principle #5).

Enforces Pydantic validation, timeout, max output tokens, one retry with the
validation error appended, safe fallback, and hash-only logging to model_logs.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.db.repo import Repository

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMService:
    """Wrapper around an OpenAI-compatible JSON completion endpoint."""

    def __init__(self, settings: Settings, repo: Repository) -> None:
        self.settings = settings
        self.repo = repo

    def _hash_input(self, system: str, user: str) -> str:
        return hashlib.sha256(f"{system}\n---\n{user}".encode()).hexdigest()

    async def _invoke_provider(
        self,
        system: str,
        user: str,
        images: list[bytes] | None = None,
    ) -> dict[str, Any]:
        """Call configured LLM provider. Subclassed or mocked in tests."""
        if self.settings.demo_mode or not self.settings.llm_api_url:
            raise RuntimeError("No live LLM endpoint configured (DEMO_MODE or missing URL).")

        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        user_content: str | list[dict[str, Any]] = user
        if images:
            parts: list[dict[str, Any]] = [{"type": "text", "text": user}]
            for frame_bytes in images:
                b64 = base64.b64encode(frame_bytes).decode("ascii")
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    }
                )
            user_content = parts

        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "max_tokens": self.settings.llm_max_output_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
        }

        async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
            resp = await client.post(self.settings.llm_api_url, headers=headers, json=payload)
            resp.raise_for_status()
            body = resp.json()
            raw_content = body["choices"][0]["message"]["content"]
            parsed: dict[str, Any] = json.loads(raw_content)
            return parsed

    async def call_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        fallback: T,
        images: list[bytes] | None = None,
        max_retries: int = 1,
    ) -> tuple[T, bool]:
        """Call LLM and validate output against `schema`.

        Returns `(validated_model, fallback_used)`.
        """
        input_hash = self._hash_input(system, user)
        prompt_user = user
        last_error: str | None = None

        for attempt in range(max_retries + 1):
            start = time.monotonic()
            try:
                raw_obj = await self._invoke_provider(system, prompt_user, images=images)
                validated = schema.model_validate(raw_obj)
                latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                await run_in_threadpool(
                    self.repo.insert_model_log,
                    {
                        "model": self.settings.llm_model,
                        "input_hash": input_hash,
                        "latency_ms": latency_ms,
                        "output_json": validated.model_dump(mode="json"),
                        "fallback_used": False,
                        "error": None,
                    },
                )
                return validated, False
            except ValidationError as exc:
                last_error = f"ValidationError: {exc.errors()[:3]}"
                latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                await run_in_threadpool(
                    self.repo.insert_model_log,
                    {
                        "model": self.settings.llm_model,
                        "input_hash": input_hash,
                        "latency_ms": latency_ms,
                        "output_json": None,
                        "fallback_used": attempt == max_retries,
                        "error": last_error,
                    },
                )
                prompt_user = (
                    f"{user}\n\nYour previous JSON failed schema validation: {last_error}. "
                    "Return ONLY valid JSON matching the exact schema."
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
                latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                await run_in_threadpool(
                    self.repo.insert_model_log,
                    {
                        "model": self.settings.llm_model,
                        "input_hash": input_hash,
                        "latency_ms": latency_ms,
                        "output_json": None,
                        "fallback_used": attempt == max_retries,
                        "error": last_error,
                    },
                )
                if attempt >= max_retries:
                    break

        logger.warning(
            "LLM fallback used for schema %s (hash=%s, error=%s)",
            schema.__name__,
            input_hash[:12],
            last_error,
        )
        return fallback, True

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Call configured OpenAI-compatible embeddings endpoint with dim assertion."""
        if not texts:
            return []
        if not self.settings.embedding_api_url:
            raise RuntimeError("EMBEDDING_API_URL is not configured.")

        input_hash = self._hash_input("embed", "\n".join(texts))
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.embedding_model,
            "input": texts,
        }
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
                resp = await client.post(
                    self.settings.embedding_api_url,
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                body = resp.json()
            vectors: list[list[float]] = [
                [float(x) for x in item["embedding"]] for item in body["data"]
            ]
            if len(vectors) != len(texts):
                raise RuntimeError(f"Expected {len(texts)} embeddings, got {len(vectors)}.")
            for vec in vectors:
                if len(vec) != self.settings.embedding_dim:
                    raise RuntimeError(
                        f"Embedding dim {len(vec)} != configured {self.settings.embedding_dim}"
                    )
            latency_ms = round((time.monotonic() - start) * 1000.0, 2)
            await run_in_threadpool(
                self.repo.insert_model_log,
                {
                    "model": self.settings.embedding_model,
                    "input_hash": input_hash,
                    "latency_ms": latency_ms,
                    "output_json": {"count": len(vectors), "dim": self.settings.embedding_dim},
                    "fallback_used": False,
                    "error": None,
                },
            )
            return vectors
        except Exception as exc:
            latency_ms = round((time.monotonic() - start) * 1000.0, 2)
            await run_in_threadpool(
                self.repo.insert_model_log,
                {
                    "model": self.settings.embedding_model,
                    "input_hash": input_hash,
                    "latency_ms": latency_ms,
                    "output_json": None,
                    "fallback_used": False,
                    "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                },
            )
            raise
