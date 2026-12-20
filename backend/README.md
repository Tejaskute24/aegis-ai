# Aegis-AI Backend Service

FastAPI service implementing Phases 0–10 of the Aegis-AI Backend Implementation Plan.

## Environment Variables

Copy `.env.example` to `.env` and populate values. No secrets have default values in `app/config.py`.

| Variable | Required | Description |
|---|---|---|
| `APP_ENV` | yes | `dev`, `test`, `staging`, or `production` |
| `FRONTEND_ORIGIN` | yes | Single allowed CORS origin |
| `SUPABASE_URL` | yes | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | Backend-only service role key |
| `JWT_MODE` | no | `hs256` (default) or `jwks` |
| `SUPABASE_JWT_SECRET` | if `hs256` | HS256 JWT secret |
| `SUPABASE_JWKS_URL` | if `jwks` | JWKS endpoint URL |
| `SUPABASE_JWT_ISSUER` | no | Optional issuer verification |
| `LLM_API_KEY` | yes | LLM provider API key |
| `LLM_MODEL` | yes | LLM model identifier |
| `LLM_API_URL` | if `DEMO_MODE=false` (staging/prod) | OpenAI-compatible chat completions URL |
| `GROQ_API_KEY` | yes | Groq Whisper API key |
| `EMBEDDING_MODEL` | yes | Embedding model identifier |
| `EMBEDDING_API_URL` | if `DEMO_MODE=false` (staging/prod) | OpenAI-compatible embeddings URL |
| `EMBEDDING_DIM` | no | Default `768` (asserted against DB column) |
| `MAX_AUDIO_MB` | no | Default `15` |
| `MAX_VIDEO_MB` | no | Default `100` |
| `RAG_MIN_SIMILARITY` | no | Default `0.55` (range `[0, 1]`) |
| `AUTO_DRAFT_PLANS` | no | Feature flag, default `true` |
| `DEMO_MODE` | no | Cached demo mode, default `false` (must be `false` in production) |
| `SIMULATOR_API_KEY` | no | Optional dedicated credential for `/ingest/sensor` |

## Endpoints

| Method | Path | Auth | Rate limit |
|---|---|---|---|
| `GET` | `/health` | none | 100/min |
| `GET` | `/ready` | none | 100/min |
| `POST` | `/ingest/audio` | commander | 10/min |
| `POST` | `/ingest/video` | commander | 10/min |
| `POST` | `/ingest/sensor` | commander / simulator key | 100/min |
| `GET` | `/jobs/{id}` | authenticated | 100/min |
| `GET` | `/incidents` | authenticated | 100/min |
| `GET` | `/incidents/{id}` | authenticated | 100/min |
| `PATCH` | `/incidents/{id}` | commander | 30/min |
| `POST` | `/incidents/{id}/plan` | commander | 5/min |
| `PATCH` | `/plans/{id}` | commander | 30/min |
| `GET` | `/resources` | authenticated | 100/min |
| `PATCH` | `/resources/{id}` | commander | 100/min |
| `POST` | `/rag/query` | authenticated | 20/min |
| `GET` | `/audit` | commander | 30/min |
| `WS` | `/ws/live?token=` | JWT on connect | n/a |

## Running Tests & Quality Checks

```bash
ruff check .
ruff format --check .
pytest -q
```

## Running Evaluations

```bash
python eval/wer.py
python eval/frames.py
python eval/citations.py
python eval/retrieval.py
python eval/verification.py
```

## Notes

- Single Uvicorn worker (`--workers 1`) is intentional because `BackgroundTasks` run in-process (decision C7). Stale `running` jobs are marked `failed` on startup.
- Magic-byte upload validation is hand-written in `app/security/uploads.py` (no `libmagic` / `python-magic` dependency, decision C6).
- `app/services/severity.py` must never import LLM modules (verified by unit test).
