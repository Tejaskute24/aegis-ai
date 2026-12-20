# Aegis-AI Backend Architecture

```mermaid
flowchart LR
  Client[Web / Simulator] --> API[FastAPI App]
  API --> MW[CORS + BodySizeLimit + SecurityHeaders + RequestId/Metrics]
  MW --> R[Routers: ingest, incidents, plans, resources, rag, audit, jobs, ws]
  R --> P[Pipelines: audio, video, sensor]
  P --> O[Orchestrator]
  O --> Det[Deterministic: fusion, severity, verification]
  O --> Ver[VerifierAgent]
  O --> Plan[PlannerAgent]
  Ver --> LLM[app/services/llm.py]
  Plan --> RAG[app/services/rag.py]
  RAG --> LLM
  R --> Repo[app/db/repo.py]
  O --> Repo
  Repo --> Supa[(Supabase Postgres + pgvector + Storage)]
```

## Decision Log
- **C1/C2:** Auto-draft plans only when `severity >= 3` AND `verification == 'verified'`. All non-verified (`unverified`, `conflicting`) incidents are capped at `triage_severity <= 3`.
- **C3:** Backend explicitly writes `approved_by`, `approved_at`, and `audit_log` rows using the verified JWT subject; `guard_plan_update` remains as defence in depth.
- **C4/C7:** Async video jobs tracked in `public.jobs` with `locked_by` and `heartbeat_at`. Single Uvicorn worker (`--workers 1`) while `BackgroundTasks` are in-process.
- **C5:** `JWT_MODE=hs256|jwks` with cached `PyJWKClient`.
- **C6:** Hand-written magic-byte upload checks (`app/security/uploads.py`); no `python-magic` / `libmagic`.
- **C8:** Single-use 30 s WebSocket tickets (`POST /ws/ticket`) plus query-string redaction in JSON logs.
- **C10:** `EMBEDDING_DIM=768` asserted at startup against `doc_chunks.embedding`.
