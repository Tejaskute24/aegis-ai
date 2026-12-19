# Aegis-AI Security Checklist (doc 09 mapping)

| Threat | Control | Location | Status |
|---|---|---|---|
| T1 Secrets | `.env` ignored, `.gitleaks.toml`, CI `secrets` & `no-service-key-in-frontend` jobs | `.gitignore`, `.gitleaks.toml`, `.github/workflows/security.yml` | PASS |
| T2/T3 Auth & Escalation | JWT verification (`HS256`/`JWKS`), `profiles` role lookup, `require_commander`, RLS on all tables, guard trigger | `app/deps.py`, `supabase/migrations/0001_init.sql` | PASS |
| T4 Uploads | Allowlist (`.wav`, `.mp3`, `.mp4`), size cap, magic-byte checks (no `libmagic`), executable reject, UUID rename | `app/security/uploads.py` | PASS |
| T5 Prompt Injection | Tag-lookalike stripping, `wrap()`, `injection_flag()`, rule-based severity (zero LLM imports), Pydantic `extra='forbid'` | `app/security/sanitize.py`, `app/services/severity.py` | PASS |
| T6 Hallucination | Retrieve-then-answer, similarity threshold refusal -> `no_protocol_found`, `citation_ids ⊆ retrieved` | `app/services/rag.py`, `app/agents/planner.py` | PASS |
| T7 False Signals | Deterministic verification states, unverified triage capped at 3, auto-draft only when `severity >= 3` AND `verified` | `app/services/verification.py`, `app/agents/orchestrator.py` | PASS |
| T8 DoS | Sliding-window rate limits, body-size middleware, video concurrency semaphore, LLM timeouts | `app/security/limits.py`, `app/security/headers.py`, `app/pipelines/video.py` | PASS |
| T9 CORS | Single explicit `FRONTEND_ORIGIN`, wildcard rejected at startup | `app/config.py`, `app/main.py` | PASS |
| T10 PII | Hash-only `model_logs`, WS token query redaction in JSON logs, no raw transcripts in production | `app/services/llm.py`, `app/logging_config.py` | PASS |
| T11 XSS | Plain text JSON responses, hardened CSP/`nosniff`/`DENY` headers | `app/security/headers.py` | PASS |
| T12 Auto-Execution | No execution path exists; plans saved `pending`, `approved=false` | `app/agents/planner.py`, `app/routers/plans.py` | PASS |

> Note: Dynamic CI scans (`gitleaks`, `pip-audit`, `bandit`, `trivy`) and `supabase test db` (pgTAP) require GitHub Actions or local Docker/Supabase CLI execution.
