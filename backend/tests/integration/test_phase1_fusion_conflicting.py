"""Phase 1 tests: cross-hazard fusion -> 'conflicting', no auto-draft, triage capped at 3."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.db.repo import Repository
from app.main import create_app
from app.services.fusion import find_matching_incident
from app.services.rag import hash_embed


async def test_flood_then_fire_merges_as_conflicting_with_no_auto_plan(settings: Settings) -> None:
    app = create_app(settings=settings, use_memory_repo=True)
    repo: Repository = app.state.repo
    text = "Flood emergency response protocol deploy rescue boats"
    repo.insert_doc_chunk("NDMA.pdf", 1, text, hash_embed(text, 768))

    now = datetime.now(UTC).isoformat()
    flood_ev = repo.insert_event(
        {
            "source": "audio",
            "hazard_type": "flood",
            "lat": 19.0728,
            "lng": 72.8826,
            "location_name": "Kurla",
            "people_at_risk": 10,
            "summary": "flood call",
            "created_at": now,
            "details": {"fallback_used": False},
        }
    )
    fire_ev = repo.insert_event(
        {
            "source": "video",
            "hazard_type": "fire",
            "lat": 19.0730,
            "lng": 72.8827,
            "location_name": "Kurla",
            "people_at_risk": 0,
            "summary": "fire spotted",
            "created_at": now,
            "details": {"fallback_used": False},
        }
    )

    out1 = await app.state.orchestrator.process_event(flood_ev)
    out2 = await app.state.orchestrator.process_event(fire_ev)

    assert len(repo.list_incidents()) == 1
    inc = out2["incident"]
    assert inc["id"] == out1["incident"]["id"]
    # Original incident hazard_type preserved
    assert inc["hazard_type"] == "flood"
    assert inc["verification"] == "conflicting"
    assert inc["triage_severity"] <= 3
    assert out2["auto_plan"] is None
    assert repo.get_latest_plan_for_incident(inc["id"]) is None


def test_same_hazard_merges_and_far_or_old_events_do_not() -> None:
    now = datetime.now(UTC)
    open_incs = [
        {
            "id": "inc-base",
            "status": "open",
            "hazard_type": "flood",
            "lat": 19.0728,
            "lng": 72.8826,
            "latest_event_at": now.isoformat(),
        }
    ]
    # Same hazard, nearby, within window -> merges
    same = {
        "id": "e1",
        "hazard_type": "flood",
        "lat": 19.0732,
        "lng": 72.8826,
        "created_at": now.isoformat(),
    }
    assert find_matching_incident(same, open_incs) is not None

    # Far away (>500 m) -> does not merge
    far = {
        "id": "e2",
        "hazard_type": "fire",
        "lat": 19.0900,
        "lng": 72.8826,
        "created_at": now.isoformat(),
    }
    assert find_matching_incident(far, open_incs) is None

    # Too old (>30 min) -> does not merge
    old = {
        "id": "e3",
        "hazard_type": "fire",
        "lat": 19.0728,
        "lng": 72.8826,
        "created_at": (now - timedelta(minutes=45)).isoformat(),
    }
    assert find_matching_incident(old, open_incs) is None
