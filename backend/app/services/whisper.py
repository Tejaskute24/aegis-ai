"""Groq Whisper transcription client with DEMO_MODE support."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class WhisperService:
    """Transcribes audio bytes using Groq Whisper (or returns safe demo text)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def transcribe(self, content: bytes, filename: str, content_type: str) -> dict[str, Any]:
        """Return {'text': str, 'language': str}."""
        if self.settings.demo_mode:
            return {
                "text": "Water is rising rapidly near Kurla station, about 12 people trapped.",
                "language": "en",
            }
        headers = {"Authorization": f"Bearer {self.settings.groq_api_key}"}
        files = {"file": (filename, content, content_type)}
        data = {"model": "whisper-large-v3", "response_format": "verbose_json"}
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(GROQ_TRANSCRIBE_URL, headers=headers, files=files, data=data)
            resp.raise_for_status()
            body = resp.json()
            return {
                "text": str(body.get("text", "")).strip(),
                "language": str(body.get("language", "unknown")),
            }
