# Aegis-AI Security Checklist (doc 09 mapping)

| Threat | Control | Verified by | Status |
|---|---|---|---|
| T1 Secrets | `.env` ignored, `.gitleaks.toml`, CI `secrets` & `no-service-key-in-frontend` jobs | CI workflows | PASS |
| T2/T3 Auth & Escalation | JWT (`HS256`/`JWKS`), `PyJWTError` → 401/4401, missing profile → 403, `SIMULATOR_USER_ID` UUID, constant-time byte-encoded simulator key check, fail-fast Supabase init outside `dev`/`test`, RLS + `guard_plan_update`, RPC privileges revoked from `PUBLIC`/`anon`/`authenticated`, append-only `audit_log` | `test_bugfixes_part_ab.py`, `rls_and_schema.sql` (32 pgTAP assertions) | PASS |
| T4 Uploads | Allowlist (`.wav`, `.mp3`, `.mp4`), per-route pure-ASGI streaming byte cap (1 MB default, chunked supported) + `_read_upload_limited`, magic-byte checks (no `libmagic`), executable reject, UUID rename | `test_core.py`, `test_security_suite.py`, `test_bugfixes_part_ab.py` | PASS |
| T5 Prompt Injection | Tag-lookalike stripping, `wrap()`, `injection_flag()`, rule-based severity (zero LLM imports), Pydantic `extra='forbid'`, edited plans re-validated through `apply_plan_guardrails` | `test_security_suite.py`, `test_bugfixes.py` | PASS |
| T6 Hallucination | Retrieve-then-answer, similarity threshold refusal → `no_protocol_found`, `citation_ids ⊆ retrieved`, non-corroborating video fallback outside `DEMO_MODE`, live `LLMService.embed` wired for non-demo RAG | `test_core.py`, `test_bugfixes.py` | PASS |
| T7 False Signals | Deterministic verification states (fallback events excluded), all non-verified (`unverified` & `conflicting`) triage capped at 3, per-incident locked deterministic-first orchestrator, signed rising-spike sensor z-score | `test_bugfixes.py`, `test_bugfixes_part_ab.py` | PASS |
| T8 DoS | Per-process rate limits keyed by `(user_or_ip, route_template)` with eviction (incl. `/health`, `/ready`), per-route streaming caps, video semaphore & `asyncio.to_thread`, WS connection/size/rate caps | `test_bugfixes.py`, `test_bugfixes_part_ab.py` | PASS |
| T9 CORS | Single explicit `FRONTEND_ORIGIN`, wildcard rejected at startup, `CORSMiddleware` registered outermost so `413` carries CORS + security headers + `X-Request-ID` | `test_api.py`, `test_bugfixes.py`, `test_bugfixes_part_ab.py` | PASS |
| T10 PII | Hash-only `model_logs`, WS token query redaction in JSON logs, no raw transcripts stored in production (`details.transcript`). **Caveat:** `protocol_gaps.query` (truncated to 500 chars) and `AudioPipeline` API response/summary carry user-derived text | `test_core.py` | PARTIAL |
| T11 XSS | Plain text JSON responses, hardened CSP/`nosniff`/`DENY` headers, `/docs`/`/redoc`/`/openapi.json` disabled in `production` | `test_api.py`, `test_bugfixes_part_ab.py` | PASS |
| T12 Auto-Execution | No execution path exists; plans saved `pending`/`approved=false`, only `pending`/`edited` may be approved, double-approve blocked, open-incident resource reservations | `test_bugfixes.py`, `test_bugfixes_part_ab.py` | PASS |

> **Limitations:** Rate limits and sensor debounce state are in-memory per Uvicorn worker (single worker per decision C7). `requirements.txt` hash-locking via `pip-compile --generate-hashes` requires running `pip-tools` in the target environment.
