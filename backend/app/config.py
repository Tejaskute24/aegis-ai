"""Application configuration with fail-fast validation."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings; secrets have no defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["dev", "test", "staging", "production"] = "dev"
    app_version: str = Field(default="dev")
    built_at: str = Field(default="unknown")
    frontend_origin: str = Field(..., min_length=1)
    forwarded_allow_ips: str = Field(default="127.0.0.1")

    supabase_url: str = Field(..., min_length=1)
    supabase_service_role_key: str = Field(..., min_length=1)

    jwt_mode: Literal["hs256", "jwks"] = "hs256"
    supabase_jwt_secret: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"

    llm_api_key: str = Field(..., min_length=1)
    llm_model: str = Field(..., min_length=1)
    llm_api_url: str | None = None
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_output_tokens: int = Field(default=1024, gt=0, le=8192)

    groq_api_key: str = Field(..., min_length=1)

    embedding_model: str = Field(..., min_length=1)
    embedding_api_url: str | None = None
    embedding_dim: int = Field(default=768, gt=0)

    max_audio_mb: float = Field(default=15.0, gt=0)
    max_video_mb: float = Field(default=100.0, gt=0)
    max_image_mb: float = Field(default=10.0, gt=0)
    max_video_duration_seconds: int = Field(default=90, gt=0)
    video_concurrency_limit: int = Field(default=2, gt=0)
    max_request_body_mb: float = Field(default=105.0, gt=0)

    cloudinary_cloud_name: str | None = None
    cloudinary_api_key: str | None = None
    cloudinary_api_secret: str | None = None

    rag_min_similarity: float = Field(default=0.55, ge=0.0, le=1.0)
    auto_draft_plans: bool = True
    ingest_enabled: bool = True
    ws_enabled: bool = True
    demo_mode: bool = False
    simulator_api_key: str | None = None

    @model_validator(mode="after")
    def validate_jwt_and_env_guards(self) -> Settings:
        if self.jwt_mode == "hs256" and not self.supabase_jwt_secret:
            raise ValueError("SUPABASE_JWT_SECRET is required when JWT_MODE=hs256")
        if self.jwt_mode == "jwks" and not self.supabase_jwks_url:
            raise ValueError("SUPABASE_JWKS_URL is required when JWT_MODE=jwks")
        if self.app_env == "production" and self.demo_mode:
            raise ValueError("DEMO_MODE must be false in production")
        if not self.demo_mode and self.app_env in {"staging", "production"}:
            if not self.llm_api_url:
                raise ValueError(
                    "LLM_API_URL is required when DEMO_MODE=false in staging/production"
                )
            if not self.embedding_api_url:
                raise ValueError(
                    "EMBEDDING_API_URL is required when DEMO_MODE=false in staging/production"
                )
        if self.frontend_origin == "*":
            raise ValueError("FRONTEND_ORIGIN cannot be wildcard '*'")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()  # type: ignore[call-arg]
