"""Regression tests for the eight backend fixes."""

from __future__ import annotations

import asyncio
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.db.repo import ActivePlanExistsError, InsufficientInventoryError, Repository
from app.main import create_app
from app.pipelines.sensor import SensorPipeline
from app.prompts import load_prompt
from app.schemas.models import (
    FrameDetection,
    FrameDetectionBatch,
    PlanOut,
    PlanStep,
    PlanStepResource,
    SensorReadingIn,
)
from app.services.llm import LLMService
from scripts.ingest_protocols import ingest_pdf
from scripts.seed_demo import aseed_protocols
from tests.conftest import COMMANDER_ID, make_jwt

# --- Fix 1: approval must respect inventory ---


def _boat_plan(repo: Repository, *quantities: int) -> str:
    incident = repo.upsert_incident(
        {"hazard_type": "flood", "status": "open", "severity": 3, "triage_severity": 3}
    )
    steps = [
        {
            "step": i,
            "action": "Deploy boats",
            "citation_ids": [],
            "resources": [{"type": "boat", "quantity": q}],
        }
        for i, q in enumerate(quantities, start=1)
    ]
    plan = repo.insert_plan(
        {
            "incident_id": incident["id"],
            "status": "pending",
            "approved": False,
            "plan": {"summary": "s", "steps": steps},
            "shortages": [],
        },
        citations=[],
    )
    return str(plan["id"])


def _approve(client: TestClient, headers: dict[str, str], plan_id: str, **extra: Any) -> Any:
    return client.patch(f"/plans/{plan_id}", headers=headers, json={"action": "approve", **extra})


def test_fix1_second_approval_beyond_inventory_is_409(
    client: TestClient, commander_headers: dict[str, str]
) -> None:
    repo = client.app.state.repo
    first, second = _boat_plan(repo, 6), _boat_plan(repo, 6)
    assert _approve(client, commander_headers, first, note="go").status_code == 200
    resp = _approve(client, commander_headers, second)
    assert resp.status_code == 409
    assert "Insufficient inventory" in resp.json()["error"]["message"]
    assert repo.get_plan(second)["status"] == "pending"
    assert repo.get_plan(second)["approved"] is False

    assert repo.get_plan(first)["note"] == "go"
    audit = [r for r in repo.audit_log if r["entity_id"] == first]
    assert audit[-1]["action"] == "plan.approve"
    assert audit[-1]["before_state"]["status"] == "pending"


def test_fix1_quantities_are_summed_across_steps(
    client: TestClient, commander_headers: dict[str, str]
) -> None:
    plan_id = _boat_plan(client.app.state.repo, 4, 4)
    assert _approve(client, commander_headers, plan_id).status_code == 409


class _FailingRpc:
    def __init__(self, message: str) -> None:
        self.message = message
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def rpc(self, name: str, params: dict[str, Any]) -> Any:
        self.calls.append((name, params))
        raise RuntimeError(self.message)


def test_fix1_supabase_uses_rpc_and_maps_errors(settings: Settings) -> None:
    repo = Repository(settings, use_memory=True)
    repo.use_memory = False
    pid, actor = str(uuid.uuid4()), str(uuid.uuid4())

    fake = _FailingRpc("{'code': '23514', 'message': 'Insufficient inventory for boat'}")
    repo._client = fake
    with pytest.raises(InsufficientInventoryError):
        repo.approve_plan(pid, actor, note="n")
    assert fake.calls == [("approve_plan", {"p_plan_id": pid, "p_actor": actor, "p_note": "n"})]

    repo._client = _FailingRpc("{'code': 'P0001', 'message': 'Cannot approve a plan'}")
    assert repo.approve_plan(pid, actor) is None

    repo._client = _FailingRpc("connection reset")
    with pytest.raises(RuntimeError):
        repo.approve_plan(pid, actor)


# --- Fix 2: demo sample data must pass the production threshold ---


@pytest.mark.parametrize("hazard", ["flood", "fire", "structural_collapse", "chemical_leak"])
async def test_fix2_demo_hazards_get_pending_cited_plan(settings: Settings, hazard: str) -> None:
    app = create_app(
        settings=settings.model_copy(update={"rag_min_similarity": 0.55}), use_memory_repo=True
    )
    repo = app.state.repo
    await aseed_protocols(repo, app.state.settings)
    incident = repo.upsert_incident({"hazard_type": hazard, "status": "open", "severity": 3})

    plan = await app.state.planner.draft_plan(incident)

    assert plan["status"] == "pending"
    citations = repo.get_plan_citations(plan["id"])
    assert citations
    # The top citation must be about this hazard, not a generic match for another one
    assert hazard.replace("_", " ") in citations[0]["snippet"].lower()


async def test_fix2_unrelated_query_still_refused(settings: Settings) -> None:
    app = create_app(
        settings=settings.model_copy(update={"rag_min_similarity": 0.55}), use_memory_repo=True
    )
    await aseed_protocols(app.state.repo, app.state.settings)
    out = await app.state.rag_service.answer("quantum baking recipe for chocolate souffle")
    assert out.status == "no_protocol_found"


# --- Fix 3: spikes after a flat baseline ---


def _feed(settings: Settings, sensor_type: str, values: list[float]) -> dict[str, Any]:
    pipeline = SensorPipeline(Repository(settings, use_memory=True))
    out: dict[str, Any] = {}
    for value in values:
        out = pipeline.process(
            SensorReadingIn(sensor_id="s1", sensor_type=sensor_type, value=value), created_by="u"
        )
    return out


@pytest.mark.parametrize(
    ("sensor_type", "baseline", "spike"),
    [("vibration", 1.0, 6.9), ("water_level", 1.0, 1.3), ("gas", 10.0, 16.0)],
)
def test_fix3_spike_after_flat_baseline_alerts(
    settings: Settings, sensor_type: str, baseline: float, spike: float
) -> None:
    assert _feed(settings, sensor_type, [baseline] * 6 + [spike])["alert"] is not None


@pytest.mark.parametrize(
    ("sensor_type", "baseline", "value"),
    [
        ("vibration", 1.0, 1.2),
        ("water_level", 1.0, 1.05),
        ("gas", 10.0, 12.0),
        ("vibration", 6.0, 0.5),
        ("gas", 40.0, 1.0),
    ],
)
def test_fix3_noise_and_falls_do_not_alert(
    settings: Settings, sensor_type: str, baseline: float, value: float
) -> None:
    assert _feed(settings, sensor_type, [baseline] * 6 + [value])["alert"] is None


# --- Fix 4: INGEST_ENABLED and WS_ENABLED ---


def _flagged_client(settings: Settings, **flags: bool) -> TestClient:
    app = create_app(settings=settings.model_copy(update=flags), use_memory_repo=True)
    app.state.repo.set_profile_role(COMMANDER_ID, "commander")
    return TestClient(app)


@pytest.mark.parametrize("enabled", [True, False])
def test_fix4_ingest_enabled(
    settings: Settings, commander_headers: dict[str, str], enabled: bool
) -> None:
    tc = _flagged_client(settings, ingest_enabled=enabled)
    responses = [
        tc.post(
            "/ingest/sensor",
            headers=commander_headers,
            json={"sensor_id": "s1", "sensor_type": "gas", "value": 1.0},
        ),
        tc.post("/ingest/audio", headers=commander_headers, files={"file": ("a.wav", b"x")}),
        tc.post(
            "/ingest/video",
            headers=commander_headers,
            files={"file": ("a.mp4", b"x")},
            data={"lat": "1", "lng": "1"},
        ),
    ]
    codes = [r.status_code for r in responses]
    if enabled:
        assert 503 not in codes
        assert codes[0] == 200
    else:
        assert codes == [503, 503, 503]


@pytest.mark.parametrize("enabled", [True, False])
def test_fix4_ws_enabled(
    settings: Settings, commander_headers: dict[str, str], enabled: bool
) -> None:
    tc = _flagged_client(settings, ws_enabled=enabled)
    ticket = tc.post("/ws/ticket", headers=commander_headers)
    url = f"/ws/live?token={make_jwt(COMMANDER_ID, 'c@test.local')}"
    if enabled:
        assert ticket.status_code == 200
        with tc.websocket_connect(url) as socket:
            socket.send_text("ping")
    else:
        assert ticket.status_code == 503
        with pytest.raises(WebSocketDisconnect) as exc_info, tc.websocket_connect(url) as socket:
            socket.receive_text()
        assert exc_info.value.code == 1013


# --- Fix 5: prompts list the output fields ---


@pytest.mark.parametrize(
    ("prompt_name", "schemas"),
    [
        ("planner.txt", [PlanOut, PlanStep, PlanStepResource]),
        ("frame_detect.txt", [FrameDetectionBatch, FrameDetection]),
    ],
)
def test_fix5_prompt_lists_every_field_and_limit(
    prompt_name: str, schemas: list[type[BaseModel]]
) -> None:
    prompt = load_prompt(prompt_name, "")
    assert "untrusted" in prompt
    for schema in schemas:
        for name, spec in schema.model_json_schema()["properties"].items():
            assert f'"{name}"' in prompt
            for key in ("maxLength", "maxItems", "maximum"):
                if key in spec:
                    assert f"{spec[key]:g}" in prompt, (name, key)


async def test_fix5_frames_are_sent_with_index_and_timestamp(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(
        settings=settings.model_copy(update={"demo_mode": False}), use_memory_repo=True
    )
    pipeline = app.state.video_pipeline
    monkeypatch.setattr(pipeline, "_sample_frames", lambda _path: [(0.0, b"a"), (2.0, b"b")])
    seen: dict[str, Any] = {}

    async def fake_call_json(**kwargs: Any) -> tuple[Any, bool]:
        seen.update(kwargs)
        return kwargs["fallback"], True

    monkeypatch.setattr(pipeline.llm, "call_json", fake_call_json)
    content = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32
    await pipeline.process("a.mp4", content, 1.0, 1.0, "u")

    assert seen["images"] == [b"a", b"b"]
    assert "frame_index=0 timestamp_s=0.0" in seen["user"]
    assert "frame_index=1 timestamp_s=2.0" in seen["user"]


# --- Fix 6: one active plan per incident ---


def _incident(repo: Repository, **extra: Any) -> dict[str, Any]:
    return repo.upsert_incident(
        {"hazard_type": "flood", "status": "open", "severity": 3, "triage_severity": 3, **extra}
    )


@pytest.mark.parametrize("status", ["pending", "edited"])
def test_fix6_regenerating_active_plan_is_409(
    client: TestClient, commander_headers: dict[str, str], status: str
) -> None:
    repo = client.app.state.repo
    incident = _incident(repo)
    url = f"/incidents/{incident['id']}/plan"
    first = client.post(url, headers=commander_headers)
    assert first.status_code == 200
    repo.update_plan(first.json()["data"]["plan"]["id"], {"status": status})
    assert client.post(url, headers=commander_headers).status_code == 409


def test_fix6_memory_store_enforces_one_active_plan(settings: Settings) -> None:
    repo = Repository(settings, use_memory=True)
    payload = {"incident_id": str(_incident(repo)["id"]), "status": "pending"}
    repo.insert_plan(payload, citations=[])
    with pytest.raises(ActivePlanExistsError):
        repo.insert_plan(payload, citations=[])


def test_fix6_race_on_manual_draft_is_409(
    client: TestClient, commander_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = client.app.state.repo
    incident = _incident(repo)
    url = f"/incidents/{incident['id']}/plan"
    assert client.post(url, headers=commander_headers).status_code == 200
    # Simulate the other drafter saving after our pre-check ran
    monkeypatch.setattr(repo, "has_active_plan", lambda _iid: False)
    assert client.post(url, headers=commander_headers).status_code == 409


async def test_fix6_race_on_auto_draft_is_ignored(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = client.app.state.repo

    async def lose_race(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise ActivePlanExistsError("x")

    monkeypatch.setattr(client.app.state.planner, "draft_plan", lose_race)
    for source in ("audio", "sensor"):
        event = repo.insert_event(
            {
                "source": source,
                "hazard_type": "flood",
                "confidence": 0.9,
                "lat": 19.0,
                "lng": 72.0,
                "people_at_risk": 50,
                "details": {"sensor_critical": True},
            }
        )
        out = await client.app.state.orchestrator.process_event(event)
    assert out["incident"]["verification"] == "verified"
    assert out["incident"]["severity"] >= 3
    assert out["auto_plan"] is None


# --- Fix 7: embeddings are labelled with their real kind ---


@pytest.mark.parametrize(
    ("demo_mode", "api_url", "kind", "model"),
    [
        (True, None, "hash", "hash-local"),
        (False, None, "hash", "hash-local"),
        (True, "http://embed.test", "hash", "hash-local"),
        (False, "http://embed.test", "live", "test-embed"),
    ],
)
async def test_fix7_seed_and_ingest_save_embedding_kind(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    demo_mode: bool,
    api_url: str | None,
    kind: str,
    model: str,
) -> None:
    async def fake_embed(_self: LLMService, texts: list[str]) -> list[list[float]]:
        return [[1.0] * 768 for _ in texts]

    monkeypatch.setattr(LLMService, "embed", fake_embed)
    cfg = settings.model_copy(update={"demo_mode": demo_mode, "embedding_api_url": api_url})

    seeded = Repository(cfg, use_memory=True)
    await aseed_protocols(seeded, cfg)

    class _Page:
        def get_text(self, _mode: str) -> str:
            return "flood protocol text"

    class _Doc(list):
        def close(self) -> None:
            pass

    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda _p: _Doc([_Page()])))
    ingested = Repository(cfg, use_memory=True)
    await asyncio.to_thread(ingest_pdf, tmp_path / "p.pdf", ingested, cfg)

    for repo in (seeded, ingested):
        assert repo.doc_chunks
        for chunk in repo.doc_chunks.values():
            assert (chunk["embedding_kind"], chunk["embedding_model"]) == (kind, model)


# --- Fix 8: no repository call runs on the event loop ---


def _record_loop_calls(repo: Repository, monkeypatch: pytest.MonkeyPatch) -> set[str]:
    offenders: set[str] = set()
    for name in dir(Repository):
        if name.startswith("_"):
            continue
        original = getattr(repo, name)

        def wrapper(*args: Any, _name: str = name, _fn: Any = original, **kwargs: Any) -> Any:
            try:
                asyncio.get_running_loop()
                offenders.add(_name)
            except RuntimeError:
                pass
            return _fn(*args, **kwargs)

        monkeypatch.setattr(repo, name, wrapper)
    return offenders


def test_fix8_repository_calls_leave_the_event_loop(
    client: TestClient,
    commander_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = client.app.state.repo
    offenders = _record_loop_calls(repo, monkeypatch)
    h = commander_headers
    ftyp = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32
    wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32

    with client:  # runs the lifespan startup checks
        assert client.get("/ready").status_code == 200
        assert client.post("/ingest/audio", headers=h, files={"file": ("a.wav", wav)}).is_success
        assert client.post("/ingest/audio", headers=h, files={"file": ("a.wav", wav)}).is_success
        job = client.post(
            "/ingest/video",
            headers=h,
            files={"file": ("a.mp4", ftyp)},
            data={"lat": "19.07", "lng": "72.88"},
        ).json()["data"]["job_id"]
        assert client.get(f"/jobs/{job}", headers=h).json()["data"]["status"] == "done"
        reading = {"sensor_id": "w1", "sensor_type": "water_level", "value": 4.0}
        assert client.post("/ingest/sensor", headers=h, json=reading).is_success

        incident_id = client.get("/incidents", headers=h).json()["data"][0]["id"]
        for plan in list(repo.plans.values()):
            plan["status"] = "rejected"
        plan_id = client.post(f"/incidents/{incident_id}/plan", headers=h).json()["data"]["plan"][
            "id"
        ]
        assert client.get(f"/incidents/{incident_id}", headers=h).is_success
        assert client.patch(f"/plans/{plan_id}", headers=h, json={"action": "edit"}).is_success
        assert _approve(client, h, plan_id).is_success
        assert client.patch(
            f"/incidents/{incident_id}", headers=h, json={"status": "monitoring"}
        ).is_success
        resources = client.get("/resources", headers=h).json()["data"]
        assert client.patch(
            f"/resources/{resources[0]['id']}", headers=h, json={"quantity": 3}
        ).is_success
        assert client.get("/audit", headers=h).is_success
        for query in ("flood rescue boats water level", "quantum souffle recipe"):
            assert client.post("/rag/query", headers=h, json={"query": query}).is_success
        url = f"/ws/live?token={make_jwt(COMMANDER_ID, 'c@test.local')}"
        with client.websocket_connect(url) as socket:
            socket.send_text("ping")

    assert offenders == set()


def test_fix8_metrics_auth_leaves_the_event_loop(
    settings: Settings, commander_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(
        settings=settings.model_copy(update={"app_env": "staging"}), use_memory_repo=True
    )
    app.state.repo.set_profile_role(COMMANDER_ID, "commander")
    offenders = _record_loop_calls(app.state.repo, monkeypatch)
    assert TestClient(app).get("/metrics", headers=commander_headers).status_code == 200
    assert offenders == set()


def test_fix8_concurrent_readings_emit_one_alert(settings: Settings) -> None:
    repo = Repository(settings, use_memory=True)
    pipeline = SensorPipeline(repo)
    original = repo.insert_sensor_reading

    def slow_insert(payload: dict[str, Any]) -> dict[str, Any]:
        time.sleep(0.02)
        return original(payload)

    repo.insert_sensor_reading = slow_insert  # type: ignore[method-assign]
    reading = SensorReadingIn(sensor_id="w1", sensor_type="water_level", value=4.0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: pipeline.process(reading, created_by="u"), range(4)))
    assert sum(r["alert"] is not None for r in results) == 1
