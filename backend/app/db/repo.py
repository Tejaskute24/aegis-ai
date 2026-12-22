"""Sole Supabase data-access boundary (principle #5).

Uses the real `supabase` client when configured and installed; falls back to a
thread-safe in-memory repository for unit tests and offline DEMO_MODE runs.
"""

from __future__ import annotations

import logging
import math
import threading
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


class InsufficientInventoryError(Exception):
    """Approving the plan would reserve more than the available inventory."""


class ActivePlanExistsError(Exception):
    """The incident already has a pending or edited plan."""


ACTIVE_PLAN_STATUSES = ("pending", "edited")


class Repository:
    """Data access layer wrapping Supabase service-role client or in-memory store."""

    def __init__(self, settings: Settings, use_memory: bool = False) -> None:
        self.settings = settings
        self.use_memory = use_memory
        self._client: Any = None
        self._lock = threading.Lock()

        # In-memory tables (used in unit tests / offline DEMO_MODE)
        self.profiles: dict[str, dict[str, Any]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}
        self.events: dict[str, dict[str, Any]] = {}
        self.sensor_readings: list[dict[str, Any]] = []
        self.resources: dict[str, dict[str, Any]] = {}
        self.doc_chunks: dict[str, dict[str, Any]] = {}
        self.protocol_gaps: list[dict[str, Any]] = []
        self.plans: dict[str, dict[str, Any]] = {}
        self.plan_citations: list[dict[str, Any]] = []
        self.model_logs: list[dict[str, Any]] = []
        self.audit_log: list[dict[str, Any]] = []
        self.jobs: dict[str, dict[str, Any]] = {}
        self.storage: dict[str, bytes] = {}
        self._role_cache: dict[str, tuple[str, float]] = {}
        self._role_cache_ttl_s = 30.0

        if not use_memory:
            self._init_supabase_client()
        else:
            self._seed_memory_defaults()

    def _init_supabase_client(self) -> None:
        try:
            from supabase import create_client  # type: ignore[import-not-found]

            self._client = create_client(
                self.settings.supabase_url,
                self.settings.supabase_service_role_key,
            )
        except Exception as exc:
            if self.settings.app_env not in {"dev", "test"}:
                raise RuntimeError(
                    f"Supabase client initialization failed in {self.settings.app_env}: {exc}"
                ) from exc
            logger.warning(
                "Supabase client unavailable (%s) in %s; falling back to in-memory store.",
                exc,
                self.settings.app_env,
            )
            self.use_memory = True
            self._seed_memory_defaults()

    def _seed_memory_defaults(self) -> None:
        defaults = [
            ("Rescue Boat Alpha", "boat", 4, "boats", "Kurla Depot", 19.0728, 72.8826),
            ("Rescue Boat Bravo", "boat", 2, "boats", "Dadar Depot", 19.0178, 72.8478),
            ("Ambulance Fleet", "ambulance", 6, "vehicles", "KEM Hub", 19.0020, 72.8414),
            ("NDRF Team", "rescue_team", 3, "teams", "Andheri Base", 19.1136, 72.8697),
            (
                "Emergency Medical Kits",
                "medical_kit",
                50,
                "kits",
                "BKC Warehouse",
                19.0653,
                72.8681,
            ),
            ("Mobile Generators", "generator", 5, "units", "Powai Depot", 19.1176, 72.9060),
        ]
        for name, rtype, qty, unit, loc, lat, lng in defaults:
            rid = str(uuid.uuid4())
            self.resources[rid] = {
                "id": rid,
                "name": name,
                "type": rtype,
                "quantity": qty,
                "unit": unit,
                "location_name": loc,
                "lat": lat,
                "lng": lng,
                "updated_at": _now_iso(),
            }

    # --- Health & startup checks ---

    def ping(self) -> bool:
        if self.use_memory:
            return True
        try:
            self._client.table("resources").select("id").limit(1).execute()
            return True
        except Exception:
            return False

    def get_embedding_dim(self) -> int:
        if self.use_memory:
            return self.settings.embedding_dim
        resp = self._client.rpc("get_doc_chunks_embedding_dim", {}).execute()
        if isinstance(resp.data, int):
            return resp.data
        raise RuntimeError("Unable to verify doc_chunks.embedding dimension in DB.")

    def mark_stale_jobs_failed(self) -> int:
        """Decision C7: on startup mark in-process 'running' jobs as failed."""
        now = _now_iso()
        if self.use_memory:
            count = 0
            with self._lock:
                for job in list(self.jobs.values()):
                    if job["status"] == "running":
                        job["status"] = "failed"
                        job["error"] = "Worker restarted while job was running."
                        job["updated_at"] = now
                        count += 1
            return count
        resp = (
            self._client.table("jobs")
            .update(
                {
                    "status": "failed",
                    "error": "Worker restarted while job was running.",
                    "updated_at": now,
                },
                count="exact",
            )
            .eq("status", "running")
            .execute()
        )
        return int(resp.count) if getattr(resp, "count", None) is not None else len(resp.data or [])

    # --- Profiles ---

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        """Return profile row or None if not provisioned (A5)."""
        if self.use_memory:
            profile = self.profiles.get(user_id)
            return dict(profile) if profile else None
        resp = (
            self._client.table("profiles")
            .select("id,email,role")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def get_role(self, user_id: str) -> str:
        now = time.monotonic()
        cached = self._role_cache.get(user_id)
        if cached is not None and (now - cached[1]) < self._role_cache_ttl_s:
            return cached[0]
        profile = self.get_profile(user_id)
        role = str(profile.get("role", "viewer")) if profile else "viewer"
        self._role_cache[user_id] = (role, now)
        return role

    def set_profile_role(self, user_id: str, role: str, email: str | None = None) -> None:
        self._role_cache.pop(user_id, None)
        if self.use_memory:
            self.profiles[user_id] = {"id": user_id, "role": role, "email": email}
            return
        self._client.table("profiles").upsert(
            {"id": user_id, "role": role, "email": email}
        ).execute()

    # --- Storage ---

    def upload_media(self, bucket: str, filename: str, content: bytes, content_type: str) -> str:
        path = f"{bucket}/{filename}"
        if self.use_memory:
            with self._lock:
                self.storage[path] = content
            return path
        self._client.storage.from_(bucket).upload(
            path=filename,
            file=content,
            file_options={"content-type": content_type},
        )
        return path

    # --- Events ---

    def find_event_by_hash(self, file_hash: str) -> dict[str, Any] | None:
        if self.use_memory:
            for ev in list(self.events.values()):
                if ev.get("file_hash") == file_hash:
                    return dict(ev)
            return None
        resp = (
            self._client.table("events").select("*").eq("file_hash", file_hash).limit(1).execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def insert_event(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": payload.get("id") or str(uuid.uuid4()),
            "created_at": payload.get("created_at") or _now_iso(),
            **payload,
        }
        if self.use_memory:
            with self._lock:
                self.events[row["id"]] = dict(row)
            return dict(row)
        resp = self._client.table("events").insert(row).execute()
        return dict(resp.data[0])

    def update_event(self, event_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        if self.use_memory:
            with self._lock:
                self.events[event_id].update(patch)
                return dict(self.events[event_id])
        resp = self._client.table("events").update(patch).eq("id", event_id).execute()
        return dict(resp.data[0])

    def list_events_for_incident(self, incident_id: str) -> list[dict[str, Any]]:
        if self.use_memory:
            return [
                dict(e) for e in list(self.events.values()) if e.get("incident_id") == incident_id
            ]
        resp = (
            self._client.table("events")
            .select("*")
            .eq("incident_id", incident_id)
            .order("created_at", desc=False)
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    # --- Incidents ---

    def list_open_incidents(self) -> list[dict[str, Any]]:
        if self.use_memory:
            return [dict(i) for i in list(self.incidents.values()) if i.get("status") == "open"]
        resp = self._client.table("incidents").select("*").eq("status", "open").execute()
        return [dict(r) for r in (resp.data or [])]

    def list_incidents(self) -> list[dict[str, Any]]:
        if self.use_memory:
            return [dict(i) for i in list(self.incidents.values())]
        resp = self._client.table("incidents").select("*").execute()
        return [dict(r) for r in (resp.data or [])]

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        if self.use_memory:
            inc = self.incidents.get(incident_id)
            return dict(inc) if inc else None
        resp = self._client.table("incidents").select("*").eq("id", incident_id).limit(1).execute()
        return dict(resp.data[0]) if resp.data else None

    def upsert_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Insert a new incident or update an existing one without resetting created_at (A6)."""
        now = _now_iso()
        inc_id = payload.get("id")
        if self.use_memory:
            with self._lock:
                if inc_id and inc_id in self.incidents:
                    existing = self.incidents[inc_id]
                    updated = {
                        **existing,
                        **{k: v for k, v in payload.items() if k != "created_at"},
                        "id": inc_id,
                        "updated_at": now,
                    }
                    self.incidents[inc_id] = dict(updated)
                    return dict(updated)
                new_id = str(inc_id or uuid.uuid4())
                row = {
                    **payload,
                    "id": new_id,
                    "created_at": payload.get("created_at") or now,
                    "updated_at": now,
                }
                self.incidents[new_id] = dict(row)
                return dict(row)
        if inc_id:
            update_payload = {k: v for k, v in payload.items() if k not in {"id", "created_at"}}
            update_payload["updated_at"] = now
            resp = self._client.table("incidents").update(update_payload).eq("id", inc_id).execute()
            if resp.data:
                return dict(resp.data[0])
        new_id = str(inc_id or uuid.uuid4())
        insert_row = {
            **payload,
            "id": new_id,
            "created_at": payload.get("created_at") or now,
            "updated_at": now,
        }
        resp = self._client.table("incidents").insert(insert_row).execute()
        return dict(resp.data[0])

    def update_incident_reason(self, incident_id: str, reason: str) -> dict[str, Any] | None:
        """Narrow update touching only verification_reason + updated_at (A2)."""
        now = _now_iso()
        if self.use_memory:
            with self._lock:
                inc = self.incidents.get(incident_id)
                if inc is None:
                    return None
                inc["verification_reason"] = reason
                inc["updated_at"] = now
                return dict(inc)
        resp = (
            self._client.table("incidents")
            .update({"verification_reason": reason, "updated_at": now})
            .eq("id", incident_id)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def update_incident_status(self, incident_id: str, status: str) -> dict[str, Any] | None:
        """Update incident lifecycle status and set resolved_at when resolved (B4)."""
        now = _now_iso()
        patch: dict[str, Any] = {"status": status, "updated_at": now}
        if status == "resolved":
            patch["resolved_at"] = now
        elif status == "open":
            patch["resolved_at"] = None
        if self.use_memory:
            with self._lock:
                inc = self.incidents.get(incident_id)
                if inc is None:
                    return None
                inc.update(patch)
                return dict(inc)
        resp = self._client.table("incidents").update(patch).eq("id", incident_id).execute()
        return dict(resp.data[0]) if resp.data else None

    # --- Sensors ---

    def insert_sensor_reading(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": str(uuid.uuid4()),
            "recorded_at": payload.get("recorded_at") or _now_iso(),
            **payload,
        }
        if self.use_memory:
            with self._lock:
                self.sensor_readings.append(dict(row))
            return dict(row)
        resp = self._client.table("sensor_readings").insert(row).execute()
        return dict(resp.data[0])

    def get_recent_sensor_readings(self, sensor_id: str, limit: int = 30) -> list[dict[str, Any]]:
        if self.use_memory:
            matches = [r for r in self.sensor_readings if r["sensor_id"] == sensor_id]
            return [dict(r) for r in matches[-limit:]]
        resp = (
            self._client.table("sensor_readings")
            .select("*")
            .eq("sensor_id", sensor_id)
            .order("recorded_at", desc=True)
            .limit(limit)
            .execute()
        )
        return list(reversed([dict(r) for r in (resp.data or [])]))

    # --- Resources ---

    def list_resources(self) -> list[dict[str, Any]]:
        if self.use_memory:
            return [dict(r) for r in list(self.resources.values())]
        resp = self._client.table("resources").select("*").order("name").execute()
        return [dict(r) for r in (resp.data or [])]

    def get_resource(self, resource_id: str) -> dict[str, Any] | None:
        if self.use_memory:
            res = self.resources.get(resource_id)
            return dict(res) if res else None
        resp = self._client.table("resources").select("*").eq("id", resource_id).limit(1).execute()
        return dict(resp.data[0]) if resp.data else None

    def update_resource(self, resource_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        update_data = {**patch, "updated_at": _now_iso()}
        if self.use_memory:
            with self._lock:
                self.resources[resource_id].update(update_data)
                return dict(self.resources[resource_id])
        resp = self._client.table("resources").update(update_data).eq("id", resource_id).execute()
        return dict(resp.data[0])

    # --- RAG doc_chunks & protocol_gaps ---

    def insert_doc_chunk(
        self,
        doc_name: str,
        page: int,
        text: str,
        embedding: list[float],
        embedding_model: str = "hash-local",
        embedding_kind: str = "hash",
    ) -> dict[str, Any]:
        if len(embedding) != self.settings.embedding_dim:
            raise ValueError(
                f"Embedding dim {len(embedding)} != configured {self.settings.embedding_dim}"
            )
        chunk_id = str(uuid.uuid4())
        row: dict[str, Any] = {
            "id": chunk_id,
            "doc_name": doc_name,
            "page": page,
            "text": text,
            "embedding": embedding,
            "embedding_model": embedding_model,
            "embedding_kind": embedding_kind,
            "created_at": _now_iso(),
        }
        if self.use_memory:
            with self._lock:
                self.doc_chunks[chunk_id] = dict(row)
            return dict(row)
        resp = self._client.table("doc_chunks").insert(row).execute()
        return dict(resp.data[0])

    def match_doc_chunks(
        self,
        query_embedding: list[float],
        match_count: int = 6,
    ) -> list[dict[str, Any]]:
        if self.use_memory:
            scored = []
            for chunk in list(self.doc_chunks.values()):
                sim = _cosine_similarity(query_embedding, chunk["embedding"])
                scored.append(
                    {
                        "id": chunk["id"],
                        "doc_name": chunk["doc_name"],
                        "page": chunk["page"],
                        "text": chunk["text"],
                        "similarity": sim,
                    }
                )
            scored.sort(key=lambda c: c["similarity"], reverse=True)
            return scored[:match_count]
        resp = self._client.rpc(
            "match_doc_chunks",
            {"query_embedding": query_embedding, "match_count": match_count},
        ).execute()
        return [dict(r) for r in (resp.data or [])]

    def insert_protocol_gap(
        self,
        query: str,
        best_similarity: float,
        incident_id: str | None = None,
    ) -> dict[str, Any]:
        import hashlib

        # T10 PII hardening: store SHA-256 hash + length instead of raw query text
        q_hash = hashlib.sha256(query.encode("utf-8")).hexdigest()
        stored_query = f"sha256:{q_hash}:len={len(query)}"
        row = {
            "id": str(uuid.uuid4()),
            "query": stored_query,
            "best_similarity": max(0.0, min(1.0, best_similarity)),
            "incident_id": incident_id,
            "created_at": _now_iso(),
        }
        if self.use_memory:
            with self._lock:
                self.protocol_gaps.append(dict(row))
            return dict(row)
        resp = self._client.table("protocol_gaps").insert(row).execute()
        return dict(resp.data[0])

    # --- Plans & Citations ---

    def insert_plan(
        self,
        payload: dict[str, Any],
        citations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = _now_iso()
        plan_id = payload.get("id") or str(uuid.uuid4())
        row = {
            **payload,
            "id": plan_id,
            "created_at": now,
            "updated_at": now,
        }
        if self.use_memory:
            with self._lock:
                # Mirrors the uq_plans_one_active_per_incident partial unique index
                if row.get("status") in ACTIVE_PLAN_STATUSES and self._has_active_plan_memory(
                    str(row.get("incident_id"))
                ):
                    raise ActivePlanExistsError("An active plan already exists for this incident.")
                self.plans[plan_id] = dict(row)
                for cit in citations:
                    self.plan_citations.append(
                        {
                            "id": str(uuid.uuid4()),
                            "plan_id": plan_id,
                            "created_at": now,
                            **cit,
                        }
                    )
            return dict(row)
        try:
            resp = self._client.rpc(
                "create_plan_with_citations",
                {"p_plan": row, "p_citations": citations},
            ).execute()
        except Exception as exc:
            if "uq_plans_one_active_per_incident" in str(exc):
                raise ActivePlanExistsError(
                    "An active plan already exists for this incident."
                ) from exc
            raise
        if isinstance(resp.data, dict):
            return dict(resp.data)
        if isinstance(resp.data, list) and resp.data:
            return dict(resp.data[0])
        return dict(row)

    def _has_active_plan_memory(self, incident_id: str) -> bool:
        return any(
            str(p.get("incident_id")) == incident_id and p.get("status") in ACTIVE_PLAN_STATUSES
            for p in list(self.plans.values())
        )

    def has_active_plan(self, incident_id: str) -> bool:
        """True if the incident has a pending or edited plan."""
        if self.use_memory:
            return self._has_active_plan_memory(incident_id)
        resp = (
            self._client.table("plans")
            .select("id")
            .eq("incident_id", incident_id)
            .in_("status", list(ACTIVE_PLAN_STATUSES))
            .limit(1)
            .execute()
        )
        return bool(resp.data)

    def list_approved_plans(self) -> list[dict[str, Any]]:
        """Return approved plans for currently OPEN incidents only (B4)."""
        if self.use_memory:
            open_ids = {
                str(i["id"]) for i in list(self.incidents.values()) if i.get("status") == "open"
            }
            return [
                dict(p)
                for p in list(self.plans.values())
                if p.get("status") == "approved" and str(p.get("incident_id")) in open_ids
            ]
        open_resp = self._client.table("incidents").select("id").eq("status", "open").execute()
        open_ids = {str(r["id"]) for r in (open_resp.data or [])}
        if not open_ids:
            return []
        resp = (
            self._client.table("plans")
            .select("*")
            .eq("status", "approved")
            .in_("incident_id", list(open_ids))
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        if self.use_memory:
            plan = self.plans.get(plan_id)
            return dict(plan) if plan else None
        resp = self._client.table("plans").select("*").eq("id", plan_id).limit(1).execute()
        return dict(resp.data[0]) if resp.data else None

    def get_latest_plan_for_incident(self, incident_id: str) -> dict[str, Any] | None:
        if self.use_memory:
            matches = [p for p in list(self.plans.values()) if p["incident_id"] == incident_id]
            if not matches:
                return None
            matches.sort(key=lambda p: p["created_at"], reverse=True)
            return dict(matches[0])
        resp = (
            self._client.table("plans")
            .select("*")
            .eq("incident_id", incident_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def get_plan_citations(self, plan_id: str) -> list[dict[str, Any]]:
        if self.use_memory:
            return [dict(c) for c in self.plan_citations if c["plan_id"] == plan_id]
        resp = self._client.table("plan_citations").select("*").eq("plan_id", plan_id).execute()
        return [dict(r) for r in (resp.data or [])]

    def update_plan(self, plan_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        update_data = {**patch, "updated_at": _now_iso()}
        if self.use_memory:
            with self._lock:
                self.plans[plan_id].update(update_data)
                return dict(self.plans[plan_id])
        resp = self._client.table("plans").update(update_data).eq("id", plan_id).execute()
        return dict(resp.data[0])

    def update_plan_with_audit(
        self,
        plan_id: str,
        expected_statuses: list[str],
        patch: dict[str, Any],
        actor: str,
        action: str,
    ) -> dict[str, Any] | None:
        """Atomically update plan only if status matches, and write audit_log row.

        Returns None on status conflict (caller returns 409).
        """
        now = _now_iso()
        if self.use_memory:
            with self._lock:
                existing = self.plans.get(plan_id)
                if existing is None or str(existing.get("status")) not in expected_statuses:
                    return None
                before = dict(existing)
                existing.update({**patch, "updated_at": now})
                after = dict(existing)
                self.audit_log.append(
                    {
                        "id": str(uuid.uuid4()),
                        "actor": actor,
                        "action": action,
                        "entity_type": "plans",
                        "entity_id": plan_id,
                        "before_state": before,
                        "after_state": after,
                        "created_at": now,
                    }
                )
                return after
        try:
            resp = self._client.rpc(
                "update_plan_with_audit",
                {
                    "p_plan_id": plan_id,
                    "p_expected_statuses": expected_statuses,
                    "p_patch": patch,
                    "p_actor": actor,
                    "p_action": action,
                },
            ).execute()
        except Exception as exc:
            if "40001" in str(exc) or "status conflict" in str(exc).lower():
                return None
            raise
        if isinstance(resp.data, dict):
            return dict(resp.data)
        if isinstance(resp.data, list) and resp.data:
            return dict(resp.data[0])
        return None

    def approve_plan(
        self,
        plan_id: str,
        actor: str,
        note: str | None = None,
    ) -> dict[str, Any] | None:
        """Atomically check inventory, approve the plan and audit it.

        Returns None on status conflict; raises InsufficientInventoryError.
        """
        if self.use_memory:
            with self._lock:
                return self._approve_plan_locked(plan_id, actor, note)
        try:
            resp = self._client.rpc(
                "approve_plan",
                {"p_plan_id": plan_id, "p_actor": actor, "p_note": note},
            ).execute()
        except Exception as exc:
            message = str(getattr(exc, "message", None) or exc)
            if "Insufficient inventory" in str(exc):
                raise InsufficientInventoryError(message) from exc
            if "P0001" in str(exc):
                return None
            raise
        if isinstance(resp.data, dict):
            return dict(resp.data)
        if isinstance(resp.data, list) and resp.data:
            return dict(resp.data[0])
        return None

    def _approve_plan_locked(
        self,
        plan_id: str,
        actor: str,
        note: str | None,
    ) -> dict[str, Any] | None:
        existing = self.plans.get(plan_id)
        if existing is None or existing.get("status") not in {"pending", "edited"}:
            return None

        def requested(plan: dict[str, Any]) -> dict[str, int]:
            totals: dict[str, int] = {}
            for step in (plan.get("plan") or {}).get("steps", []):
                for res in step.get("resources", []):
                    rtype = str(res.get("type"))
                    totals[rtype] = totals.get(rtype, 0) + int(res.get("quantity", 0))
            return totals

        open_ids = {str(i["id"]) for i in list(self.incidents.values()) if i["status"] == "open"}
        reserved: dict[str, int] = {}
        for other in list(self.plans.values()):
            if (
                other["id"] != plan_id
                and other.get("status") == "approved"
                and str(other.get("incident_id")) in open_ids
            ):
                for rtype, qty in requested(other).items():
                    reserved[rtype] = reserved.get(rtype, 0) + qty

        for rtype, qty in requested(existing).items():
            total = sum(
                int(r.get("quantity", 0))
                for r in list(self.resources.values())
                if r["type"] == rtype
            )
            available = max(0, total - reserved.get(rtype, 0))
            if qty > available:
                raise InsufficientInventoryError(
                    f"Insufficient inventory for {rtype}: requested {qty}, available {available}"
                )

        now = _now_iso()
        before = dict(existing)
        existing.update(
            {
                "status": "approved",
                "approved": True,
                "approved_by": actor,
                "approved_at": now,
                "note": note if note is not None else existing.get("note"),
                "updated_at": now,
            }
        )
        after = dict(existing)
        self.audit_log.append(
            {
                "id": str(uuid.uuid4()),
                "actor": actor,
                "action": "plan.approve",
                "entity_type": "plans",
                "entity_id": plan_id,
                "before_state": before,
                "after_state": after,
                "created_at": now,
            }
        )
        return after

    # --- Model Logs & Audit ---

    def insert_model_log(self, payload: dict[str, Any]) -> None:
        row = {"id": str(uuid.uuid4()), "created_at": _now_iso(), **payload}
        if self.use_memory:
            with self._lock:
                self.model_logs.append(row)
            return
        self._client.table("model_logs").insert(row).execute()

    def write_audit(
        self,
        actor: str,
        action: str,
        entity_type: str,
        entity_id: str,
        before_state: dict[str, Any] | None,
        after_state: dict[str, Any] | None,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid.uuid4()),
            "actor": actor,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "before_state": before_state,
            "after_state": after_state,
            "created_at": _now_iso(),
        }
        if self.use_memory:
            with self._lock:
                self.audit_log.append(dict(row))
            return dict(row)
        resp = self._client.table("audit_log").insert(row).execute()
        return dict(resp.data[0])

    def list_audit_log(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        if self.use_memory:
            ordered = sorted(list(self.audit_log), key=lambda r: r["created_at"], reverse=True)
            return [dict(r) for r in ordered[offset : offset + limit]]
        resp = (
            self._client.table("audit_log")
            .select("*")
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    # --- Jobs (decision C4 / C7) ---

    def create_job(self, kind: str, created_by: str) -> dict[str, Any]:
        now = _now_iso()
        job_id = str(uuid.uuid4())
        row: dict[str, Any] = {
            "id": job_id,
            "kind": kind,
            "status": "queued",
            "result": None,
            "error": None,
            "created_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        if self.use_memory:
            with self._lock:
                self.jobs[job_id] = dict(row)
            return dict(row)
        resp = self._client.table("jobs").insert(row).execute()
        return dict(resp.data[0])

    def update_job(self, job_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        update_data = {**patch, "updated_at": _now_iso()}
        if self.use_memory:
            with self._lock:
                self.jobs[job_id].update(update_data)
                return dict(self.jobs[job_id])
        resp = self._client.table("jobs").update(update_data).eq("id", job_id).execute()
        return dict(resp.data[0])

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        if self.use_memory:
            job = self.jobs.get(job_id)
            return dict(job) if job else None
        resp = self._client.table("jobs").select("*").eq("id", job_id).limit(1).execute()
        return dict(resp.data[0]) if resp.data else None
