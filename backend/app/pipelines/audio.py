"""Audio ingestion pipeline: validate -> store -> transcribe -> sanitize -> extract -> save."""

from __future__ import annotations

import hashlib
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.db.repo import Repository
from app.prompts import load_prompt
from app.schemas.models import ExtractedCall
from app.security.sanitize import injection_flag, wrap
from app.security.uploads import AUDIO_EXTENSIONS, validate_upload
from app.services.geocode import GeocodeService
from app.services.llm import LLMService
from app.services.whisper import WhisperService


class AudioPipeline:
    """Processes uploaded emergency audio calls safely with file-hash caching."""

    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        whisper: WhisperService,
        llm: LLMService,
        geocoder: GeocodeService,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.whisper = whisper
        self.llm = llm
        self.geocoder = geocoder

    async def process(
        self,
        original_filename: str | None,
        content: bytes,
        created_by: str,
    ) -> dict[str, Any]:
        validated = validate_upload(
            original_filename=original_filename,
            content=content,
            allowed_extensions=AUDIO_EXTENSIONS,
            max_mb=self.settings.max_audio_mb,
        )
        file_hash = hashlib.sha256(content).hexdigest()

        # File-hash cache prevents reprocessing identical uploads
        cached = await run_in_threadpool(self.repo.find_event_by_hash, file_hash)
        if cached is not None:
            return {
                "event": cached,
                "transcript": cached.get("details", {}).get("transcript", ""),
                "cached": True,
            }

        storage_path = await run_in_threadpool(
            self.repo.upload_media,
            bucket="audio-uploads",
            filename=validated.safe_filename,
            content=content,
            content_type=validated.content_type,
        )
        transcription = await self.whisper.transcribe(
            content=content,
            filename=validated.safe_filename,
            content_type=validated.content_type,
        )
        raw_text = str(transcription.get("text", ""))
        flagged = injection_flag(raw_text)

        if self.settings.demo_mode:
            fallback = ExtractedCall(
                hazard_type="flood"
                if "water" in raw_text.lower() or "flood" in raw_text.lower()
                else "other",
                location_text="Kurla" if "kurla" in raw_text.lower() else None,
                people_at_risk=0,
                summary=raw_text[:200] or "Emergency audio report received.",
                urgency_cue=None,
            )
        else:
            fallback = ExtractedCall(
                hazard_type="other",
                location_text=None,
                people_at_risk=0,
                summary="Emergency audio report received; automated extraction unavailable.",
                urgency_cue=None,
            )
        extracted, fallback_used = await self.llm.call_json(
            system=load_prompt(
                "extract_call.txt",
                "Extract structured emergency call facts from <transcript>.",
            ),
            user=wrap("transcript", raw_text),
            schema=ExtractedCall,
            fallback=fallback,
        )

        coords = await self.geocoder.geocode(extracted.location_text)
        lat, lng = coords if coords is not None else (None, None)

        event = await run_in_threadpool(
            self.repo.insert_event,
            {
                "source": "audio",
                "hazard_type": extracted.hazard_type,
                "confidence": 0.7 if not fallback_used else 0.5,
                "lat": lat,
                "lng": lng,
                "location_name": extracted.location_text,
                "people_at_risk": extracted.people_at_risk,
                "summary": extracted.summary,
                "created_by": created_by,
                "file_hash": file_hash,
                "details": {
                    "storage_path": storage_path,
                    "language": transcription.get("language", "unknown"),
                    "injection_flag": flagged,
                    "fallback_used": False if self.settings.demo_mode else fallback_used,
                    "urgency_cue": extracted.urgency_cue,
                    "transcript": raw_text[:1000] if self.settings.app_env != "production" else "",
                },
            },
        )
        return {
            "event": event,
            "transcript": "" if self.settings.app_env == "production" else raw_text,
            "cached": False,
        }
