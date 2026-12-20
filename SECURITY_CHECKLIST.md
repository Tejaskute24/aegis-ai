# Aegis-AI Security Checklist (doc 09 mapping)

| Threat | Control | Location | Status |
|---|---|---|---|
| T1 Secrets | `.env` ignored, `.gitleaks.toml`, CI `secrets` & `no-service-key-in-frontend` jobs | `.gitignore`, `.gitleaks.toml`, `.github/workflows/security.yml` | PASS |
| T2/T3 Auth & Escalation | JWT verification (`HS256`/`JWKS`), `profiles` role lookup (30 s TTL cache), `require_commander`, simulator fixed UUID (`00000000-0000-0000-0000-000000000001`), RLS on all tables, guard trigger, `create_plan_with_citations` atomic RPC | `app/deps.py`, `supabase/migrations/` | PASS |
| T4 Uploads | Allowlist (`.wav`, `.mp3`, `.mp4`), streaming chunked byte cap (`_read_upload_limited` + pure-ASGI `BodySizeLimitMiddleware`), magic-byte checks (no `libmagic`), executable reject, UUID rename | `app/security/uploads.py`, `app/security/headers.py`, `app/routers/ingest.py` | PASS |
| T5 Prompt Injection | Tag-lookalike stripping, `wrap()`, `injection_flag()`, rule-based severity (zero LLM imports), Pydantic `extra='forbid'`, edited plans re-validated through `apply_plan_guardrails` | `app/security/sanitize.py`, `app/services/severity.py`, `app/routers/plans.py` | PASS |
| T6 Hallucination | Retrieve-then-answer, similarity threshold refusal -> `no_protocol_found`, `citation_ids ⊆ retrieved`, non-corroborating video fallback outside `DEMO_MODE` | `app/services/rag.py`, `app/agents/planner.py`, `app/pipelines/video.py` | PASS |
| T7 False Signals | Deterministic verification states (fallback events excluded), **all non-verified** (`unverified` & `conflicting`) triage capped at 3, auto-draft only when `severity >= 3` AND `verified`, signed rising-spike sensor z-score | `app/services/verification.py`, `app/services/severity.py`, `app/pipelines/sensor.py` | PASS |
| T8 DoS | Per-process sliding-window rate limits keyed by `(user_or_ip, route_template)` with periodic eviction (incl. `/health`, `/ready`), streaming body-size cap, video semaphore & `asyncio.to_thread`, WS connection & inbound rate/size caps | `app/security/limits.py`, `app/security/headers.py`, `app/routers/ws.py`, `app/services/realtime.py` | PASS |
| T9 CORS | Single explicit `FRONTEND_ORIGIN`, wildcard rejected at startup, `CORSMiddleware` registered outermost so `413` carries CORS headers | `app/config.py`, `app/main.py` | PASS |
| T10 PII | Hash-only `model_logs`, WS token query redaction in JSON logs, no raw transcripts stored in production (`details.transcript`). **Caveat:** `protocol_gaps.query` (truncated to 500 chars) and `AudioPipeline` API response/summary currently carry user-derived text | `app/services/llm.py`, `app/logging_config.py`, `app/pipelines/audio.py` | PARTIAL |
| T11 XSS | Plain text JSON responses, hardened CSP/`nosniff`/`DENY` headers | `app/security/headers.py` | PASS |
| T12 Auto-Execution | No execution path exists; plans saved `pending`, `approved=false`, only `pending`/`edited` plans may be approved, double-approve blocked | `app/agents/planner.py`, `app/routers/plans.py` | PASS |

> **Limitations:** Rate limits and sensor debounce state are in-memory per Uvicorn worker (single worker per decision C7). `hash_embed` is used for tests/`DEMO_MODE`; live embedding provider integration (Fix 15) and `requirements.txt` hash-locking via `pip-compile --generate-hashes` (Fix 17) are noted in the final summary.
