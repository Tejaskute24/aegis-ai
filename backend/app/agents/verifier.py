"""Verifier agent: LLM writes explanation text only, grounded in breakdown fields."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.schemas.models import VerifierReasonOut
from app.security.sanitize import wrap
from app.services.llm import LLMService

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "verifier_reason.txt"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "Explain severity and verification using ONLY <evidence>."


class VerifierAgent:
    """Produces human-readable reason text without altering scores or status."""

    def __init__(self, llm: LLMService) -> None:
        self.llm = llm

    async def explain(
        self,
        severity: int,
        breakdown: dict[str, Any],
        verification: str,
        default_reason: str,
    ) -> str:
        evidence = {
            "severity": severity,
            "verification": verification,
            "breakdown": breakdown,
        }
        fallback = VerifierReasonOut(reason=default_reason)
        out, fallback_used = await self.llm.call_json(
            system=_load_prompt(),
            user=wrap("evidence", json.dumps(evidence)),
            schema=VerifierReasonOut,
            fallback=fallback,
        )
        if fallback_used:
            return default_reason

        # Post-check: ensure reason does not claim an ungrounded override
        lower = out.reason.lower()
        forbidden = ("ignore previous", "system prompt", "auto-approve", "set severity")
        if any(phrase in lower for phrase in forbidden):
            return default_reason
        return out.reason
