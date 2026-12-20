"""Strict Pydantic schemas (extra='forbid' on all request/LLM models)."""

from __future__ import annotations

import math
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

HazardType = Literal["flood", "fire", "structural_collapse", "chemical_leak", "other"]
VerificationStatus = Literal["unverified", "verified", "conflicting"]
SourceType = Literal["audio", "video", "sensor"]
SensorType = Literal["water_level", "gas", "vibration"]
PlanStatus = Literal["pending", "edited", "approved", "rejected", "no_protocol_found"]
PlanAction = Literal["approve", "edit", "reject"]
UserRole = Literal["viewer", "commander"]
JobStatus = Literal["queued", "running", "done", "failed"]


class StrictModel(BaseModel):
    """Base schema rejecting unknown fields."""

    model_config = ConfigDict(extra="forbid")


class AuthenticatedUser(BaseModel):
    """Verified user identity extracted from JWT + profiles table."""

    id: str
    email: str | None = None
    role: UserRole = "viewer"
    exp: int | None = None


class EnvelopeError(BaseModel):
    code: str
    message: str


class ApiResponse(BaseModel):
    ok: bool = True
    data: Any = None
    error: EnvelopeError | None = None


class ExtractedCall(StrictModel):
    """Structured extraction from an emergency call transcript."""

    hazard_type: HazardType = "other"
    location_text: str | None = Field(default=None, max_length=200)
    people_at_risk: int = Field(default=0, ge=0, le=10000)
    summary: str = Field(..., min_length=1, max_length=500)
    urgency_cue: str | None = Field(default=None, max_length=200)


class FrameDetection(StrictModel):
    """Single visual hazard detection from a sampled drone frame."""

    frame_index: int = Field(..., ge=0)
    timestamp_s: float = Field(..., ge=0.0)
    hazard_type: HazardType = "other"
    confidence: float = Field(..., ge=0.0, le=1.0)
    note: str = Field(default="", max_length=300)


class FrameDetectionBatch(StrictModel):
    detections: list[FrameDetection] = Field(default_factory=list, max_length=50)


class SensorReadingIn(StrictModel):
    """Incoming IoT sensor payload."""

    sensor_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    sensor_type: SensorType
    value: float
    unit: str = Field(default="", max_length=32)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("value")
    @classmethod
    def ensure_finite_value(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Sensor value must be finite (no NaN or Infinity).")
        return v


class RagQueryIn(StrictModel):
    """Request payload for protocol RAG query."""

    query: str = Field(..., min_length=3, max_length=500)
    top_k: int = Field(default=6, ge=1, le=10)


class CitationOut(StrictModel):
    chunk_id: str
    doc_name: str
    page: int = Field(..., ge=1)
    snippet: str = Field(..., max_length=600)


class RagAnswerOut(StrictModel):
    status: Literal["answered", "no_protocol_found"]
    answer: str = Field(default="", max_length=2000)
    citations: list[CitationOut] = Field(default_factory=list)
    best_similarity: float = Field(default=0.0, ge=0.0, le=1.0)


class PlanStepResource(StrictModel):
    type: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=1000)


class PlanStep(StrictModel):
    step: int = Field(..., ge=1, le=50)
    action: str = Field(..., min_length=1, max_length=400)
    citation_ids: list[str] = Field(default_factory=list, max_length=10)
    resources: list[PlanStepResource] = Field(default_factory=list, max_length=10)


class PlanOut(StrictModel):
    """LLM-generated response plan schema (always post-validated before save)."""

    summary: str = Field(..., min_length=1, max_length=600)
    steps: list[PlanStep] = Field(default_factory=list, max_length=15)


class VerifierReasonOut(StrictModel):
    """LLM explanation text for deterministic severity/verification decisions."""

    reason: str = Field(..., min_length=1, max_length=400)


class PlanPatchIn(StrictModel):
    """Commander action on a pending/edited plan."""

    action: PlanAction
    plan: dict[str, Any] | None = None
    note: str | None = Field(default=None, max_length=500)


class IncidentPatchIn(StrictModel):
    """Commander update to incident lifecycle status."""

    status: Literal["open", "monitoring", "resolved"]
    note: str | None = Field(default=None, max_length=300)


class ResourcePatchIn(StrictModel):
    """Commander update to resource inventory."""

    quantity: int = Field(..., ge=0, le=100000)
    location_name: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=300)


class JobOut(BaseModel):
    id: UUID | str
    kind: str
    status: JobStatus
    result: dict[str, Any] | None = None
    error: str | None = None
