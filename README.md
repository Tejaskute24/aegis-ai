# Aegis-AI — Multi-Modal Disaster Response Platform

Full-stack disaster incident response platform built with **FastAPI** (backend), **React + TypeScript + Vite + Tailwind CSS v4** (frontend), and **Supabase** (Postgres, Auth, pgvector, RLS).

It fuses multi-modal signals (audio, video, and IoT sensors), computes deterministic severity & verification scores, drafts citation-grounded RAG response plans, and enforces human-in-the-loop commander approval.

## Architecture & Precedence

Design precedence: **Security (09) > TRD (02) > Backend Prompt (07) > Architecture (03/05)**.

Key enforced principles:
1. **Deterministic scoring:** Severity and verification status are computed in pure Python (`severity.py`, `verification.py`, `fusion.py`). The LLM never sets severity or verification status.
2. **Untrusted data isolation:** Transcripts, frame notes, and PDF chunks are sanitized and wrapped in XML-style tags with injection flags.
3. **Strict validation:** Every LLM output is Pydantic-validated (1 retry, then safe fallback). All request bodies use `extra="forbid"`.
4. **Grounded planning:** Plans cite only retrieved chunk IDs, never exceed available inventory, are saved with `status="pending"` and `approved=false`, and have **no execution path**.
5. **Single boundaries:** `app/services/llm.py` is the only LLM caller; `app/db/repo.py` is the only Supabase caller in the backend.
6. **Fail-fast configuration:** Secrets come exclusively from environment variables; missing or invalid config stops startup.
7. **Auto-draft safety (C1/C2):** Plans auto-draft only when `severity >= 3` **and** `verification == "verified"`. Non-verified incidents are capped at `triage_severity = min(severity, 3)`.
8. **Service-role audit accuracy (C3):** Backend explicitly writes `approved_by`, `approved_at`, and `audit_log` rows using the commander's ID from the verified JWT.
9. **Access control & onboarding:** New users submit a **Request Access** form on `/login` (`auth.users` trigger inserts a `pending` row in `public.access_requests`). No `public.profiles` row exists until a commander approves the request at `/access-requests`.

## Repository Layout

```text
aegis-ai/
├── .github/
│   ├── workflows/          # ci.yml, security.yml, deploy.yml, uptime.yml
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
│   ├── eval/               # verification.py, wer.py, frames.py, citations.py
│   ├── demo_data/          # cached JSON for DEMO_MODE
│   ├── tests/              # unit/, integration/, security/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements.in / requirements.txt
│   └── README.md
├── frontend/
│   ├── src/
│   │   ├── components/     # AppShell, IncidentMap (Leaflet), Badges, AegisLogo
│   │   ├── context/        # AuthContext (Supabase Auth + non-blocking role check)
│   │   ├── hooks/          # useLiveSocket (ticket auth + exponential backoff)
│   │   ├── lib/            # api.ts, supabase.ts
│   │   └── pages/          # Landing, Login/RequestAccess, Dashboard, IncidentDetail,
│   │                       # Sensors, Upload, Resources, AuditLog, AccessRequests, RagQuery
│   ├── .env.example
│   ├── package.json
│   ├── vite.config.ts
│   └── README.md
├── supabase/
│   ├── config.toml
│   ├── migrations/         # Forward-only migrations (0001_init .. 20261223000002_access_requests)
│   ├── seed.sql
│   └── tests/              # pgTAP RLS & trigger tests
├── .gitignore
├── .gitleaks.toml
├── Makefile
└── SECURITY_CHECKLIST.md
```

## Quick Start (Local)

### Backend
```bash
cd backend
cp .env.example .env
# Edit .env with local/test values (keep DEMO_MODE=true for offline testing)
python scripts/check_env.py
uvicorn app.main:app --reload --port 8000 --workers 1
```

### Frontend
```bash
cd frontend
cp .env.example .env.local
# Set VITE_API_BASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY
npm install
npm run dev
```
Open `http://localhost:5173`.

## Deployment

- **Backend (Render):** Docker web service (`backend/`). Set `FRONTEND_ORIGIN` to the exact Vercel frontend URL (no trailing slash). For Supabase projects using asymmetric `ES256` tokens, set:
  ```env
  JWT_MODE=jwks
  SUPABASE_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
  SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1
  ```
- **Frontend (Vercel):** Root directory `frontend/`. Add these **build-time** environment variables (Production, Preview, Development) and redeploy:
  - `VITE_API_BASE_URL` — deployed backend URL (e.g. `https://aegis-ai-8f65.onrender.com`)
  - `VITE_SUPABASE_URL` — Supabase project URL
  - `VITE_SUPABASE_ANON_KEY` — Supabase public anon key
- **Database (Supabase):** Apply forward-only migrations in `supabase/migrations/`, including `20261223000002_access_requests.sql` for the Request Access / Commander approval workflow.

## Verification Checks

```bash
# Backend
cd backend
ruff check .
ruff format --check .
mypy app
pytest -q

# Frontend
cd frontend
npm run typecheck
npm run build
```

## Runbook Summary

- **Promote first commander (SQL):**
  ```sql
  insert into public.profiles (id, email, role)
  values ('<auth-user-uuid>', '<email>', 'commander')
  on conflict (id) do update set role = 'commander', email = excluded.email;
  ```
- **Approve additional users:** Sign in as a commander and open `/access-requests`.
- **Ingest flood protocols:**
  `python scripts/ingest_protocols.py --pdf path/to/ndma_flood_guidelines.pdf`
- **Simulate flood sensor ramp:**
  `python scripts/sensor_simulator.py --base-url http://localhost:8000 --token <jwt>`
- **Rollback:** Redeploy the previous deploy in Render / Vercel, or `git revert` on `main`. Migrations are forward-only and backward-compatible.

## API Overview

All responses use the envelope:
- Success: `{ "ok": true, "data": ... }`
- Error: `{ "ok": false, "error": { "code": "...", "message": "..." } }`

See [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) for detailed references.
