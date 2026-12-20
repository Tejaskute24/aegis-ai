"""Regression tests for Part A1-A6 and Part B4 backend fixes."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.db.repo import Repository
from app.main import create_app
from app.security.limits import limiter
from app.services.geocode import GeocodeService
from app.services.rag import hash_embed
from tests.conftest import COMMANDER_ID, make_jwt


def test_a1_no_silent_memory_fallback_outside_dev_test(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import supabase

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise ConnectionError("supabase unreachable")

    monkeypatch.setattr(supabase, "create_client", _boom)

    staging_cfg = settings.model_copy(
        update={
            "app_env": "staging",
            "demo_mode": False,
            "llm_api_url": "https://example.invalid/chat",
            "embedding_api_url": "https://example.invalid/embed",
        }
    )
    with pytest.raises(RuntimeError, match="staging"):
        Repository(staging_cfg, use_memory=False)

    dev_cfg = settings.model_copy(update={"app_env": "dev"})
    dev_repo = Repository(dev_cfg, use_memory=False)
    assert dev_repo.use_memory is True


async def test_a2_orchestrator_concurrent_events_no_lost_update(settings: Settings) -> None:
    app = create_app(settings=settings, use_memory_repo=True)
    repo: Repository = app.state.repo
    text = "Flood emergency response protocol deploy rescue boats"
    repo.insert_doc_chunk("NDMA.pdf", 1, text, hash_embed(text, 768))

    # Slow verifier forces overlap between audio and sensor processing
    async def _slow_explain(**_kwargs: object) -> str:
        await asyncio.sleep(0.08)
        return "slow llm reason"

    app.state.verifier.explain = _slow_explain
    now = datetime.now(UTC).isoformat()
    audio_ev = repo.insert_event(
        {
            "source": "audio",
            "hazard_type": "flood",
            "lat": 19.0728,
            "lng": 72.8826,
            "location_name": "Kurla",
            "people_at_risk": 5,
            "summary": "flood call",
            "created_at": now,
            "details": {"fallback_used": False},
        }
    )
    sensor_ev = repo.insert_event(
        {
            "source": "sensor",
            "hazard_type": "flood",
            "lat": 19.0728,
            "lng": 72.8826,
            "location_name": "kurla-wl-01",
            "people_at_risk": 0,
            "summary": "sensor critical",
            "created_at": now,
            "details": {"sensor_critical": True},
        }
    )

    await asyncio.gather(
        app.state.orchestrator.process_event(audio_ev),
        app.state.orchestrator.process_event(sensor_ev),
    )

    incidents = repo.list_incidents()
    assert len(incidents) == 1
    assert incidents[0]["verification"] == "verified"
    assert incidents[0]["severity"] >= 3
    assert repo.get_latest_plan_for_incident(incidents[0]["id"]) is not None


def test_a3_a6_settings_require_urls_in_non_demo_staging_prod(settings: Settings) -> None:
    with pytest.raises(ValidationError, match="LLM_API_URL"):
        Settings(
            **{
                **settings.model_dump(),
                "app_env": "staging",
                "demo_mode": False,
                "llm_api_url": None,
                "embedding_api_url": "https://example.invalid/embed",
            }
        )
    with pytest.raises(ValidationError, match="EMBEDDING_API_URL"):
        Settings(
            **{
                **settings.model_dump(),
                "app_env": "production",
                "demo_mode": False,
                "llm_api_url": "https://example.invalid/chat",
                "embedding_api_url": None,
            }
        )


def test_a4_per_route_1mb_limit_with_cors_and_security_headers(settings: Settings) -> None:
    limiter.reset()
    app = create_app(settings=settings, use_memory_repo=True)
    tc = TestClient(app)
    resp = tc.patch(
        "/plans/some-id",
        headers={
            "Origin": "http://localhost:5173",
            "X-Request-ID": "req-413-test",
        },
        content=b"a" * (1024 * 1024 + 10),
    )
    assert resp.status_code == 413
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-request-id") == "req-413-test"


def test_a5_missing_profile_403_and_non_ascii_sim_key(
    client: TestClient,
    settings: Settings,
) -> None:
    from fastapi import HTTPException
    from starlette.requests import Request

    from app.deps import require_commander_or_simulator

    orphan_id = "99999999-9999-9999-9999-999999999999"
    headers = {"Authorization": f"Bearer {make_jwt(orphan_id, 'orphan@test.local')}"}
    resp = client.get("/incidents", headers=headers)
    assert resp.status_code == 403
    assert "not provisioned" in resp.json()["error"]["message"].lower()

    # Non-ASCII simulator key passed directly must raise 401 (never TypeError / 500)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/ingest/sensor",
        "headers": [],
        "query_string": b"",
    }
    req = Request(scope)
    with pytest.raises(HTTPException) as exc_info:
        require_commander_or_simulator(
            req,
            authorization=None,
            x_simulator_key="héllo-ñon-ascii",
            settings=settings,
            repo=client.app.state.repo,
        )
    assert exc_info.value.status_code == 401


async def test_a6_geocoder_word_boundary_and_created_at_preserved(settings: Settings) -> None:
    geo = GeocodeService(allow_network=False)
    assert await geo.geocode("Mission Road") is None
    assert await geo.geocode("Near Sion Hospital") == (19.0434, 72.8633)

    repo = Repository(settings, use_memory=True)
    created = repo.upsert_incident(
        {
            "hazard_type": "flood",
            "status": "open",
            "verification": "unverified",
            "severity": 2,
            "triage_severity": 2,
            "created_at": "2025-01-01T00:00:00+00:00",
        }
    )
    updated = repo.upsert_incident(
        {
            "id": created["id"],
            "hazard_type": "flood",
            "status": "open",
            "verification": "verified",
            "severity": 4,
            "triage_severity": 4,
            "created_at": "2026-12-20T00:00:00+00:00",
        }
    )
    assert updated["created_at"] == "2025-01-01T00:00:00+00:00"


def test_a6_docs_disabled_in_production(settings: Settings) -> None:
    prod_cfg = settings.model_copy(
        update={
            "app_env": "production",
            "demo_mode": False,
            "llm_api_url": "https://example.invalid/chat",
            "embedding_api_url": "https://example.invalid/embed",
        }
    )
    app = create_app(settings=prod_cfg, use_memory_repo=True)
    tc = TestClient(app)
    assert tc.get("/docs").status_code == 404
    assert tc.get("/redoc").status_code == 404
    assert tc.get("/openapi.json").status_code == 404


def test_b4_resolving_incident_frees_reserved_resources(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    repo: Repository = client.app.state.repo
    inc = repo.upsert_incident(
        {
            "hazard_type": "flood",
            "status": "open",
            "verification": "verified",
            "severity": 4,
            "triage_severity": 4,
        }
    )
    plan = repo.insert_plan(
        payload={
            "incident_id": inc["id"],
            "status": "approved",
            "approved": True,
            "approved_by": COMMANDER_ID,
            "plan": {
                "summary": "p1",
                "steps": [
                    {
                        "step": 1,
                        "action": "deploy",
                        "citation_ids": [],
                        "resources": [{"type": "boat", "quantity": 6}],
                    }
                ],
            },
            "shortages": [],
        },
        citations=[],
    )
    assert plan["status"] == "approved"
    assert len(repo.list_approved_plans()) == 1

    # Resolving the incident frees its reserved boats immediately
    resolve = client.patch(
        f"/incidents/{inc['id']}",
        headers=commander_headers,
        json={"status": "resolved"},
    )
    assert resolve.status_code == 200
    assert resolve.json()["data"]["resolved_at"] is not None
    assert len(repo.list_approved_plans()) == 0


async def test_a3_llm_embed_validates_dim_and_logs_hash(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from app.services.llm import LLMService

    cfg = settings.model_copy(
        update={
            "app_env": "staging",
            "demo_mode": False,
            "llm_api_url": "https://example.invalid/chat",
            "embedding_api_url": "https://example.invalid/embed",
            "embedding_dim": 4,
        }
    )
    repo = Repository(cfg, use_memory=True)
    llm = LLMService(cfg, repo)

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"data": [{"embedding": [0.1, 0.2, 0.3, 0.4]}]}

    class _FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def post(self, *_args: object, **_kwargs: object) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    vecs = await llm.embed(["flood protocol"])
    assert len(vecs) == 1
    assert len(vecs[0]) == 4
    assert len(repo.model_logs) == 1
    assert repo.model_logs[0]["fallback_used"] is False
