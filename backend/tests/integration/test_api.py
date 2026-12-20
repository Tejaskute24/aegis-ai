"""Integration tests: auth matrix, end-to-end audio -> incident -> plan -> approve, audit."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import COMMANDER_ID, make_jwt


def test_health_ready_and_security_headers(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in resp.headers

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["data"]["status"] == "ready"


def test_auth_matrix_and_cors(
    client: TestClient,
    viewer_headers: dict[str, str],
    commander_headers: dict[str, str],
) -> None:
    # No token -> 401
    assert client.get("/incidents").status_code == 401
    # Expired token -> 401
    expired = {"Authorization": f"Bearer {make_jwt(COMMANDER_ID, 'c@t.local', exp_offset_s=-60)}"}
    assert client.get("/incidents", headers=expired).status_code == 401
    # Forged token -> 401
    forged_jwt = make_jwt(
        COMMANDER_ID,
        "c@t.local",
        secret="wrong-secret-01234567890123456789",
    )
    forged = {"Authorization": f"Bearer {forged_jwt}"}
    assert client.get("/incidents", headers=forged).status_code == 401
    # Viewer can read incidents but gets 403 on commander routes
    assert client.get("/incidents", headers=viewer_headers).status_code == 200
    assert client.get("/audit", headers=viewer_headers).status_code == 403
    # Commander can read audit
    assert client.get("/audit", headers=commander_headers).status_code == 200

    # CORS rejects other origin
    cors_resp = client.options(
        "/incidents",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.headers.get("access-control-allow-origin") is None


def test_audio_to_sensor_corroboration_auto_plan_and_approve(
    client: TestClient,
    viewer_headers: dict[str, str],
    commander_headers: dict[str, str],
) -> None:
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 64
    audio_resp = client.post(
        "/ingest/audio",
        headers=commander_headers,
        files={"file": ("call.wav", wav_bytes, "audio/wav")},
    )
    assert audio_resp.status_code == 200
    audio_data = audio_resp.json()["data"]
    incident = audio_data["incident"]
    # Single unverified call MUST NOT auto-draft a plan (decision C1)
    assert incident["verification"] == "unverified"
    assert "auto_plan" not in audio_data

    # Now send a critical flood sensor reading at Kurla -> corroborates & verifies!
    sensor_resp = client.post(
        "/ingest/sensor",
        headers={"X-Simulator-Key": "test-sim-key"},
        json={
            "sensor_id": "kurla-wl-01",
            "sensor_type": "water_level",
            "value": 3.8,
            "unit": "m",
            "lat": 19.0728,
            "lng": 72.8826,
        },
    )
    assert sensor_resp.status_code == 200
    sensor_inc = sensor_resp.json()["data"]["incident"]
    assert sensor_inc["id"] == incident["id"]
    assert sensor_inc["verification"] == "verified"
    assert sensor_inc["severity"] >= 3

    # Detail view should include the auto-drafted plan & citations
    detail = client.get(f"/incidents/{incident['id']}", headers=viewer_headers)
    assert detail.status_code == 200
    plan = detail.json()["data"]["plan"]
    assert plan is not None
    assert plan["status"] == "pending"
    assert plan["approved"] is False
    assert len(detail.json()["data"]["citations"]) >= 1

    # Viewer cannot approve
    assert (
        client.patch(
            f"/plans/{plan['id']}",
            headers=viewer_headers,
            json={"action": "approve"},
        ).status_code
        == 403
    )

    # Commander approves -> sets approved_by explicitly (decision C3) + writes audit row
    approve_resp = client.patch(
        f"/plans/{plan['id']}",
        headers=commander_headers,
        json={"action": "approve", "note": "Approved for immediate deployment"},
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()["data"]
    assert approved["status"] == "approved"
    assert approved["approved"] is True
    assert approved["approved_by"] == COMMANDER_ID
    assert approved["approved_at"] is not None

    audit_rows = client.get("/audit", headers=commander_headers).json()["data"]
    assert len(audit_rows) >= 1
    assert audit_rows[0]["actor"] == COMMANDER_ID
    assert audit_rows[0]["action"] == "plan.approve"


def test_rag_query_answered_and_refused(
    client: TestClient,
    viewer_headers: dict[str, str],
) -> None:
    ok_resp = client.post(
        "/rag/query",
        headers=viewer_headers,
        json={"query": "flood rescue boats water level protocol"},
    )
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()["data"]
    assert ok_data["status"] == "answered"
    assert len(ok_data["citations"]) >= 1

    refuse_resp = client.post(
        "/rag/query",
        headers=viewer_headers,
        json={"query": "quantum baking recipe for chocolate souffle"},
    )
    assert refuse_resp.status_code == 200
    assert refuse_resp.json()["data"]["status"] == "no_protocol_found"


def test_video_ingest_creates_async_job(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    mp4_bytes = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 64
    resp = client.post(
        "/ingest/video",
        headers=commander_headers,
        files={"file": ("drone.mp4", mp4_bytes, "video/mp4")},
        data={"lat": "19.0728", "lng": "72.8826"},
    )
    assert resp.status_code == 200
    job_id = resp.json()["data"]["job_id"]
    job_resp = client.get(f"/jobs/{job_id}", headers=commander_headers)
    assert job_resp.status_code == 200
    assert job_resp.json()["data"]["status"] in {"queued", "running", "done"}


def test_resource_update_audited_and_rate_limit(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    resources = client.get("/resources", headers=commander_headers).json()["data"]
    target_id = resources[0]["id"]
    patch = client.patch(
        f"/resources/{target_id}",
        headers=commander_headers,
        json={"quantity": 1},
    )
    assert patch.status_code == 200
    assert patch.json()["data"]["quantity"] == 1

    # Hit /rag/query over 20/min to verify 429
    statuses = [
        client.post(
            "/rag/query",
            headers=commander_headers,
            json={"query": "flood protocol"},
        ).status_code
        for _ in range(21)
    ]
    assert 429 in statuses


def test_plan_edit_reject_and_force_generate(
    client: TestClient,
    commander_headers: dict[str, str],
) -> None:
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 64
    audio_resp = client.post(
        "/ingest/audio",
        headers=commander_headers,
        files={"file": ("call2.wav", wav_bytes, "audio/wav")},
    )
    inc_id = audio_resp.json()["data"]["incident"]["id"]
    gen = client.post(f"/incidents/{inc_id}/plan", headers=commander_headers)
    assert gen.status_code == 200
    plan_id = gen.json()["data"]["plan"]["id"]

    # Edit plan -> status 'edited', approved False
    edited = client.patch(
        f"/plans/{plan_id}",
        headers=commander_headers,
        json={"action": "edit", "note": "Updated boat count"},
    )
    assert edited.status_code == 200
    assert edited.json()["data"]["status"] == "edited"
    assert edited.json()["data"]["approved"] is False

    # Reject plan -> cannot subsequently approve
    rejected = client.patch(
        f"/plans/{plan_id}",
        headers=commander_headers,
        json={"action": "reject", "note": "False alarm"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "rejected"
    assert (
        client.patch(
            f"/plans/{plan_id}",
            headers=commander_headers,
            json={"action": "approve"},
        ).status_code
        == 400
    )
    # Missing incident -> 404; non-UUID path ID -> 422
    missing_id = "00000000-0000-0000-0000-000000009999"
    assert client.get(f"/incidents/{missing_id}", headers=commander_headers).status_code == 404
    assert client.get("/incidents/does-not-exist", headers=commander_headers).status_code == 422
    # Missing plan -> 404; non-UUID path ID -> 422
    assert (
        client.patch(
            f"/plans/{missing_id}",
            headers=commander_headers,
            json={"action": "approve"},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            "/plans/does-not-exist",
            headers=commander_headers,
            json={"action": "approve"},
        ).status_code
        == 422
    )
