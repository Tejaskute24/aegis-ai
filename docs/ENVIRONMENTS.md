# Environments & Required Variables

| Variable | Required in | Secret? | Notes |
|---|---|---|---|
| `APP_ENV` | all | no | `dev`, `test`, `staging`, `production` |
| `FRONTEND_ORIGIN` | all | no | Single explicit origin (no `*`; no `localhost` in prod with `--strict`) |
| `SUPABASE_URL` | all | no | Project URL (separate project for staging vs production) |
| `SUPABASE_SERVICE_ROLE_KEY` | all | **yes** | Backend-only; bypasses RLS |
| `JWT_MODE` | no | no | `hs256` (default) or `jwks` |
| `SUPABASE_JWT_SECRET` | if `hs256` | **yes** | Legacy HS256 JWT secret |
| `SUPABASE_JWKS_URL` | if `jwks` | no | Asymmetric signing keys endpoint |
| `LLM_API_KEY` | all | **yes** | LLM provider API key |
| `LLM_MODEL` | all | no | Model identifier |
| `LLM_API_URL` | non-demo staging/prod | no | OpenAI-compatible chat completions URL |
| `GROQ_API_KEY` | all | **yes** | Groq Whisper key |
| `EMBEDDING_MODEL` | all | no | Embedding model identifier |
| `EMBEDDING_API_URL` | non-demo staging/prod | no | OpenAI-compatible embeddings URL |
| `EMBEDDING_DIM` | no | no | Default `768` (asserted at startup) |
| `SIMULATOR_API_KEY` | optional | **yes** | Dedicated key for `/ingest/sensor` |
| `DEMO_MODE` | no | no | Must be `false` in `production` |
| `AUTO_DRAFT_PLANS` | no | no | Kill switch (default `true`) |
| `INGEST_ENABLED` | no | no | Kill switch (default `true`) |
| `WS_ENABLED` | no | no | Kill switch (default `true`) |
| `FORWARDED_ALLOW_IPS` | optional | no | Reverse-proxy trusted IPs for Uvicorn |
