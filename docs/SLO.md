# Service Level Objectives (SLOs)

| Metric | Target | Measurement |
|---|---|---|
| Availability (`/health`, `/ready`) | 99.5% monthly | Scheduled `uptime.yml` check & Render health probe |
| Read endpoint latency (`GET /incidents`, `/resources`) | p95 < 500 ms | `aegis_request_duration_seconds` on `/metrics` |
| Auth error rate (unintended 5xx) | < 0.5% | `aegis_requests_total{status="5xx"}` |
| LLM schema fallback rate | < 5% (non-demo) | `model_logs` where `fallback_used = true` |
| Recovery Point Objective (RPO) | ≤ 24 h (free) / ≤ 5 min (PITR plan) | Supabase backups |
| Recovery Time Objective (RTO) | ≤ 30 min | Redeploy the previous deploy in Render, or `git revert` on `main` + DB restore |
