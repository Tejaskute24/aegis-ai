"""Regression tests for P0/P1/P2 static-review bug fixes."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.agents.triage import sort_incidents_for_triage
from app.config import Settings
from app.db.repo import Repository
from app.deps import SIMULATOR_USER_ID
from app.main import create_app
from app.pipelines.audio import AudioPipeline
from app.pipelines.sensor import SensorPipeline
from app.pipelines.video import VideoPipeline
from app.schemas.models import SensorReadingIn
from app.security.limits import limiter
from app.services.geocode import GeocodeService
from app.services.llm import LLMService
from app.services.severity import compute_severity, compute_triage_severity
from app.services.verification import compute_verification
from app.services.whisper import WhisperService


def _non_demo_settings(base: Settings) -> Settings:
    return base.model_copy(
        update={
            "app_env": "staging",
            "demo_mode": False,
            "llm_api_url": None,
            "max_request_body_mb": 0.001,  # ~1 KB for 413 test
        }
    )


async def test_fix1_video_fallback_does_not_corroborate_in_non_demo(settings: Settings) -> None:
    nd_settings = _non_demo_settings(settings)
    repo = Repository(nd_settings, use_memory=True)
    llm = LLMService(nd_settings, repo)
    pipe = VideoPipeline(nd_settings, repo, llm)
    mp4_bytes = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 32
    out = await pipe.process("drone.mp4", mp4_bytes, 19.0728, 72.8826, created_by=SIMULATOR_USER_ID)
    vid_ev = out["event"]
    assert vid_ev["hazard_type"] == "other"
    assert vid_ev["details"]["fallback_used"] is True

    audio_ev = {"id": "a1", "source": "audio", "hazard_type": "flood", "people_at_risk": 1}
    ver, _ = compute_verification([audio_ev, vid_ev])
    assert ver == "unverified"
    score_with_fb, bd_fb = compute_severity("flood", [audio_ev, vid_ev])
    score_only_audio, _ = compute_severity("flood", [audio_ev])
    assert score_with_fb == score_only_audio
    assert bd_fb["video_confirmed_bonus"] == 0


def test_fix2_simulator_user_id_is_valid_uuid(client: TestClient) -> None:
    parsed = uuid.UUID(SIMULATOR_USER_ID)
    assert str(parsed) == SIMULATOR_USER_ID
    resp = client.post(
        "/ingest/sensor",
        headers={"X-Simulator-Key": "test-sim-key"},
        json={
            "sensor_id": "sim-uuid-1",
            "sensor_type": "water_level",
            "value": 3.9,
            "unit": "m",
            "lat": 19.0728,
            "lng": 72.8826,
        },
    )
    assert resp.status_code == 200
    alert = resp.json()["data"]["alert"]
    assert alert is not None
    assert str(uuid.UUID(alert["created_by"])) == SIMULATOR_USER_ID


def test_fix3_conflicting_capped_at_3_in_triage() -> None:
    assert compute_triage_severity(5, "conflicting") == 3
    assert compute_triage_severity(5, "unverified") == 3
    assert compute_triage_severity(5, "verified") == 5
    ordered = sort_incidents_for_triage(
        [
            {"id": "conf-5", "severity": 5, "people_at_risk": 100, "verification": "conflicting"},
            {"id": "ver-4", "severity": 4, "people_at_risk": 5, "verification": "verified"},
        ]
    )
    assert ordered[0]["id"] == "ver-4"


def test_fix4_edit_guardrails_and_double_approve_blocked(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 64
    audio = client.post(
        "/ingest/audio",
        headers=commander_headers,
        files={"file": ("guard.wav", wav_bytes, "audio/wav")},
    )
    inc_id = audio.json()["data"]["incident"]["id"]
    plan_id = client.post(f"/incidents/{inc_id}/plan", headers=commander_headers).json()["data"][
        "plan"
    ]["id"]

    # Empty citation_ids rejected (400)
    bad_no_cit = client.patch(
        f"/plans/{plan_id}",
        headers=commander_headers,
        json={
            "action": "edit",
            "plan": {
                "summary": "Edited plan",
                "steps": [{"step": 1, "action": "Deploy boats", "citation_ids": []}],
            },
        },
    )
    assert bad_no_cit.status_code == 400

    # Fake chunk ID rejected (400)
    bad_fake_cit = client.patch(
        f"/plans/{plan_id}",
        headers=commander_headers,
        json={
            "action": "edit",
            "plan": {
                "summary": "Edited plan",
                "steps": [{"step": 1, "action": "Deploy boats", "citation_ids": ["fake-id"]}],
            },
        },
    )
    assert bad_fake_cit.status_code == 400

    # First approve OK, second approve rejected (400)
    assert (
        client.patch(
            f"/plans/{plan_id}",
            headers=commander_headers,
            json={"action": "approve"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/plans/{plan_id}",
            headers=commander_headers,
            json={"action": "approve"},
        ).status_code
        == 400
    )


def test_fix6_rate_limit_uses_route_template(
    client: TestClient,
    viewer_headers: dict[str, str],
) -> None:
    limiter.reset()
    statuses = [
        client.get(f"/incidents/{uuid.uuid4()}", headers=viewer_headers).status_code
        for _ in range(101)
    ]
    assert 429 in statuses


def test_fix7_fix8_413_includes_cors_header(settings: Settings) -> None:
    limiter.reset()
    small_settings = _non_demo_settings(settings)
    app = create_app(settings=small_settings, use_memory_repo=True)
    tc = TestClient(app)
    resp = tc.post(
        "/ingest/sensor",
        headers={"Origin": "http://localhost:5173", "X-Simulator-Key": "test-sim-key"},
        content=b"x" * 2048,
    )
    assert resp.status_code == 413
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


async def test_fix11_non_demo_audio_fallback_no_hardcoded_kurla(settings: Settings) -> None:
    nd_settings = _non_demo_settings(settings)
    repo = Repository(nd_settings, use_memory=True)
    llm = LLMService(nd_settings, repo)

    class _FakeWhisper(WhisperService):
        async def transcribe(self, content: bytes, filename: str, content_type: str) -> dict:
            return {"text": "Water near Kurla station", "language": "en"}

    pipe = AudioPipeline(nd_settings, repo, _FakeWhisper(nd_settings), llm, GeocodeService())
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
    out = await pipe.process("call.wav", wav_bytes, created_by=SIMULATOR_USER_ID)
    assert out["event"]["hazard_type"] == "other"
    assert out["event"]["location_name"] is None


def test_fix12_sensor_drop_does_not_trigger_flood_alert(settings: Settings) -> None:
    repo = Repository(settings, use_memory=True)
    pipe = SensorPipeline(repo, debounce_seconds=60.0)
    # Seed stable readings around 2.0 m (below critical threshold 3.0 m)
    for val in [2.0, 2.01, 1.99, 2.0, 2.02, 1.98]:
        pipe.process(
            SensorReadingIn(sensor_id="wl-drop", sensor_type="water_level", value=val, unit="m"),
            created_by=SIMULATOR_USER_ID,
        )
    # Sharp DROP to 0.1 m must NOT fire a flood alert
    drop = pipe.process(
        SensorReadingIn(sensor_id="wl-drop", sensor_type="water_level", value=0.1, unit="m"),
        created_by=SIMULATOR_USER_ID,
    )
    assert drop["alert"] is None


def test_fix16_incidents_pagination(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    for i, lng in enumerate([72.80, 72.90]):
        client.post(
            "/ingest/sensor",
            headers={"X-Simulator-Key": "test-sim-key"},
            json={
                "sensor_id": f"pg-{i}",
                "sensor_type": "water_level",
                "value": 3.5,
                "unit": "m",
                "lat": 19.07,
                "lng": lng,
            },
        )
    page = client.get("/incidents?limit=1&offset=0", headers=commander_headers)
    assert page.status_code == 200
    assert len(page.json()["data"]) == 1
