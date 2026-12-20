# Aegis-AI — Backend Service

FastAPI + Supabase backend for multi-modal disaster incident response (audio, video, and IoT sensor fusion), deterministic severity & verification scoring, citation-grounded RAG planning, and human-in-the-loop approval with CI/CD.

> **Workspace note:** This project is scaffolded inside `aegis-ai/` to keep it cleanly isolated from existing documents in the parent directory.

## Architecture & Precedence

Design precedence: **Security (09) > TRD (02) > Backend Prompt (07) > Architecture (03/05)**.

Key enforced principles:
1. **Deterministic scoring:** Severity and verification status are computed in pure Python (`severity.py`, `verification.py`, `fusion.py`). The LLM never sets severity or verification status.
2. **Untrusted data isolation:** Transcripts, frame notes, and PDF chunks are sanitized and wrapped in XML-style tags with injection flags.
3. **Strict validation:** Every LLM output is Pydantic-validated (1 retry, then safe fallback). All request bodies use `extra="forbid"`.
4. **Grounded planning:** Plans cite only retrieved chunk IDs, never exceed available inventory, are saved with `status="pending"` and `approved=false`, and have **no execution path**.
5. **Single boundaries:** `app/services/llm.py` is the only LLM caller; `app/db/repo.py` is the only Supabase caller.
6. **Fail-fast configuration:** Secrets come exclusively from environment variables; missing or invalid config stops startup.
7. **Auto-draft safety (C1/C2):** Plans auto-draft only when `severity >= 3` **and** `verification == "verified"`. Unverified incidents have `triage_severity = min(severity, 3)`.
8. **Service-role audit accuracy (C3):** Backend explicitly writes `approved_by`, `approved_at`, and `audit_log` rows using the commander's ID from the verified JWT.

## Repository Layout

```text
aegis-ai/
├── .github/
│   ├── workflows/          # ci.yml, security.yml, deploy.yml
│   ├── dependabot.yml
│   ├── CODEOWNERS
│   └── pull_request_template.md
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, deps.py, logging_config.py
│   │   ├── routers/        # ingest, incidents, plans, resources, rag, audit, jobs, ws
│   │   ├── pipelines/      # audio, video, sensor
│   │   ├── services/       # fusion, severity, verification, rag, geocode, llm, whisper, realtime
│   │   ├── agents/         # verifier, triage, planner, orchestrator
│   │   ├── prompts/        # versioned .txt prompts
│   │   ├── schemas/        # Pydantic models (extra='forbid')
│   │   ├── security/       # uploads, sanitize, limits, headers
│   │   └── db/repo.py      # sole Supabase boundary
│   ├── scripts/            # ingest_protocols.py, sensor_simulator.py, seed_demo.py, check_env.py
│   ├── eval/               # verification.py (wer/frames/citations planned)
│   ├── demo_data/          # cached JSON for DEMO_MODE
│   ├── tests/              # unit/, integration/, security/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── pyproject.toml
│   ├── requirements.in / requirements.txt
│   ├── .env.example / .env.ci
│   └── README.md
├── supabase/
│   ├── config.toml
│   ├── migrations/         # 20261219000001_init.sql, 20261219000002_jobs_and_hardening.sql, 20261220000001_bugfixes_rpc_and_simulator.sql
│   ├── seed.sql
│   └── tests/              # pgTAP RLS & trigger tests
├── .pre-commit-config.yaml
├── .gitignore
├── .gitleaks.toml
├── Makefile
└── SECURITY_CHECKLIST.md
```

## Quick Start (Local)

```bash
cd backend
cp .env.example .env
# Edit .env with local/test values (keep DEMO_MODE=true for offline testing)
python scripts/check_env.py
uvicorn app.main:app --reload --port 8000
```

Run checks:
```bash
cd backend
ruff check .
ruff format --check .
pytest -q
```

## Runbook Summary

- **Promote commander (SQL only):**
  `update public.profiles set role = 'commander' where id = '<user-uuid>';`
- **Ingest flood protocols:**
  `python scripts/ingest_protocols.py --pdf path/to/ndma_flood_guidelines.pdf`
- **Simulate flood sensor ramp:**
  `python scripts/sensor_simulator.py --base-url http://localhost:8000 --token <jwt>`
- **Rotate keys:** Rotate in provider dashboard, update GitHub Environment secrets & Render env vars, redeploy. On any gitleaks hit, rotate **first**, then rewrite history.
- **Rollback:** Redeploy previous immutable image tag `ghcr.io/<repo>/backend:<previous-sha>`. Migrations are forward-only and backward-compatible.

## API Overview

All responses use the envelope:
- Success: `{ "ok": true, "data": ... }`
- Error: `{ "ok": false, "error": { "code": "...", "message": "..." } }`

See `backend/README.md` for full endpoint documentation and environment variable reference.
