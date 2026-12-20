"""Phase 2 tests: /metrics JWT + commander check, atomic plan update + audit, concurrent 409."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.config import Settings
from app.db.repo import Repository
from app.main import create_app
from tests.conftest import COMMANDER_ID, VIEWER_ID, make_jwt


def test_metrics_rejects_bogus_and_viewer_tokens_in_staging(settings: Settings) -> None:
    staging_cfg = settings.model_copy(
        update={
            "app_env": "staging",
            "demo_mode": False,
            "llm_api_url": "https://example.invalid/chat",
            "embedding_api_url": "https://example.invalid/embed",
        }
    )
    app = create_app(settings=staging_cfg, use_memory_repo=True)
    repo: Repository = app.state.repo
    repo.set_profile_role(VIEWER_ID, "viewer", "viewer@test.local")
    repo.set_profile_role(COMMANDER_ID, "commander", "commander@test.local")
    tc = TestClient(app)

    # No header -> 401
    assert tc.get("/metrics").status_code == 401
    # Bogus header -> 401 (never 200)
    assert tc.get("/metrics", headers={"Authorization": "Bearer bogus-token"}).status_code == 401
    # Valid viewer token -> 403
    v_hdr = {"Authorization": f"Bearer {make_jwt(VIEWER_ID, 'viewer@test.local')}"}
    assert tc.get("/metrics", headers=v_hdr).status_code == 403
    # Valid commander token -> 200
    c_hdr = {"Authorization": f"Bearer {make_jwt(COMMANDER_ID, 'commander@test.local')}"}
    ok = tc.get("/metrics", headers=c_hdr)
    assert ok.status_code == 200
    assert "aegis_requests_total" in ok.text


async def test_concurrent_plan_approvals_one_succeeds_one_409_and_audit_exists(
    client: TestClient,
    viewer_headers: dict[str, str],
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
            "status": "pending",
            "approved": False,
            "plan": {"summary": "test", "steps": []},
            "shortages": [],
        },
        citations=[],
    )
    pid = plan["id"]

    # Viewer gets 403
    v_resp = client.patch(
        f"/plans/{pid}",
        headers=viewer_headers,
        json={"action": "approve"},
    )
    assert v_resp.status_code == 403

    # Fire two concurrent commander approvals directly against repo atomic method
    # (and verify API path also maps conflict to 409)
    async def _approve() -> dict | None:
        return await asyncio.to_thread(
            repo.update_plan_with_audit,
            pid,
            ["pending", "edited"],
            {
                "status": "approved",
                "approved": True,
                "approved_by": COMMANDER_ID,
            },
            COMMANDER_ID,
            "plan.approve",
        )

    res1, res2 = await asyncio.gather(_approve(), _approve())
    successes = [r for r in (res1, res2) if r is not None]
    conflicts = [r for r in (res1, res2) if r is None]
    assert len(successes) == 1
    assert len(conflicts) == 1

    # Exactly one audit row exists with explicit commander actor
    audit_rows = [r for r in repo.audit_log if r["entity_id"] == pid]
    assert len(audit_rows) == 1
    assert audit_rows[0]["actor"] == COMMANDER_ID
    assert audit_rows[0]["action"] == "plan.approve"

    # Conditional status conflict on repo returns None -> 409 path verified
    # (Already-approved returns 400 on pre-check; simulate race between get_plan and update)
    orig_get = repo.get_plan

    def _stale_get(plan_id: str) -> dict | None:
        row = orig_get(plan_id)
        if row is not None:
            row["status"] = "pending"
        return row

    repo.get_plan = _stale_get  # type: ignore[method-assign]
    race_resp = client.patch(
        f"/plans/{pid}",
        headers=commander_headers,
        json={"action": "approve"},
    )
    assert race_resp.status_code == 409
