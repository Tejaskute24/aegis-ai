# Database Operations

## Migrations (Forward-Only)
1. `20261219000001_init.sql` — core tables, `pgvector`, RLS, triggers, storage buckets.
2. `20261219000002_jobs_and_hardening.sql` — `jobs` table, constraints, indexes, embedding dim RPC.
3. `20261220000001_bugfixes_rpc_and_simulator.sql` — simulator UUID row, atomic `create_plan_with_citations` RPC.
4. `20261221000001_db_hardening.sql` — RPC `PUBLIC` revokes, `write_audit` `search_path`, append-only `audit_log` trigger, `incidents.resolved_at`, integrity constraints & indexes.
5. `20261222000001_phase_b2_b4_hardening.sql` — `doc_chunks.embedding_model`/`embedding_kind`, partial unique active plan index, atomic `approve_plan` RPC, `jobs.locked_by`/`heartbeat_at`, `incidents_triage` view.

## Backups & Retention
- Enable PITR on the production Supabase project (RPO ≤ 5 min; free tier daily snapshots RPO ≤ 24 h).
- Recommended retention windows: `model_logs` (90 days), `protocol_gaps` (180 days), `sensor_readings` (30 days hot).
