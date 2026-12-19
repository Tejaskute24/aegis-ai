"""Shared pytest fixtures for Aegis-AI backend tests."""

from __future__ import annotations

import os
import time

# Populate dummy test env BEFORE importing app modules
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:5173")
os.environ.setdefault("SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-not-a-real-key")
os.environ.setdefault("JWT_MODE", "hs256")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-secret-test-secret-test-secret-00")
os.environ.setdefault("LLM_API_KEY", "test")
os.environ.setdefault("LLM_MODEL", "test-model")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("EMBEDDING_MODEL", "test-embed")
os.environ.setdefault("EMBEDDING_DIM", "768")
os.environ.setdefault("MAX_AUDIO_MB", "15")
os.environ.setdefault("MAX_VIDEO_MB", "100")
os.environ.setdefault("RAG_MIN_SIMILARITY", "0.2")
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("SIMULATOR_API_KEY", "test-sim-key")

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security.limits import limiter
from app.services.rag import hash_embed

TEST_JWT_SECRET = "test-secret-test-secret-test-secret-00"
VIEWER_ID = "11111111-1111-1111-1111-111111111111"
COMMANDER_ID = "22222222-2222-2222-2222-222222222222"


def make_jwt(sub: str, email: str, exp_offset_s: int = 3600, secret: str = TEST_JWT_SECRET) -> str:
    payload = {
        "sub": sub,
        "email": email,
        "aud": "authenticated",
        "exp": int(time.time()) + exp_offset_s,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        app_env="test",
        frontend_origin="http://localhost:5173",
        supabase_url="http://localhost:54321",
        supabase_service_role_key="test-not-a-real-key",
        jwt_mode="hs256",
        supabase_jwt_secret=TEST_JWT_SECRET,
        llm_api_key="test",
        llm_model="test-model",
        groq_api_key="test",
        embedding_model="test-embed",
        embedding_dim=768,
        max_audio_mb=1.0,
        max_video_mb=5.0,
        rag_min_similarity=0.2,
        auto_draft_plans=True,
        demo_mode=True,
        simulator_api_key="test-sim-key",
    )


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    limiter.reset()
    app = create_app(settings=settings, use_memory_repo=True)
    repo = app.state.repo
    repo.set_profile_role(VIEWER_ID, "viewer", "viewer@test.local")
    repo.set_profile_role(COMMANDER_ID, "commander", "commander@test.local")
    # Seed protocol chunk for RAG/Planner tests
    text = (
        "Flood emergency response protocol: deploy rescue boats immediately when water level "
        "exceeds 3 meters and evacuate trapped civilians to elevated shelters."
    )
    repo.insert_doc_chunk(
        doc_name="NDMA_Flood_Guidelines.pdf",
        page=14,
        text=text,
        embedding=hash_embed(text, dim=768),
    )
    return TestClient(app)


@pytest.fixture()
def viewer_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(VIEWER_ID, 'viewer@test.local')}"}


@pytest.fixture()
def commander_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(COMMANDER_ID, 'commander@test.local')}"}
