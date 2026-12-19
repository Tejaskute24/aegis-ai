-- Aegis-AI 0002_jobs_and_hardening.sql
-- Adds async jobs table (C4), indexes, check constraints, and embedding dim helper (C10).

create table if not exists public.jobs (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('video_ingest', 'plan_draft')),
  status text not null default 'queued' check (status in ('queued', 'running', 'done', 'failed')),
  result jsonb,
  error text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.jobs enable row level security;

-- Authenticated users can read only their own jobs; no client writes.
create policy "jobs_select_own" on public.jobs
  for select to authenticated using (created_by = auth.uid());

-- Hardening check constraints
alter table public.resources
  drop constraint if exists chk_resources_type;
alter table public.resources
  add constraint chk_resources_type
  check (type in ('boat', 'ambulance', 'rescue_team', 'medical_kit', 'shelter', 'generator', 'other'));

alter table public.events
  drop constraint if exists chk_events_details_size;
alter table public.events
  add constraint chk_events_details_size
  check (pg_column_size(details) <= 65536);

-- Traceability and cache columns on events
alter table public.events
  add column if not exists created_by uuid references auth.users (id) on delete set null,
  add column if not exists file_hash text;

-- Indexes for triage, fusion, and cache lookups
create index if not exists idx_incidents_verification on public.incidents (verification);
create index if not exists idx_incidents_status_hazard on public.incidents (status, hazard_type);
create index if not exists idx_events_file_hash on public.events (file_hash) where file_hash is not null;
create index if not exists idx_events_incident_id on public.events (incident_id);
create index if not exists idx_sensor_readings_sensor_time on public.sensor_readings (sensor_id, recorded_at desc);
create index if not exists idx_jobs_status on public.jobs (status);

-- Helper RPC used by backend startup check (C10) to assert EMBEDDING_DIM matches DB column.
create or replace function public.get_doc_chunks_embedding_dim()
returns integer
language sql
stable
as $$
  select substring(format_type(a.atttypid, a.atttypmod)::text from 'vector\((\d+)\)')::integer
  from pg_attribute a
  join pg_class c on c.oid = a.attrelid
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public'
    and c.relname = 'doc_chunks'
    and a.attname = 'embedding'
    and not a.attisdropped
  limit 1;
$$;
