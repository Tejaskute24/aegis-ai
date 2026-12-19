-- Aegis-AI 0001_init.sql
-- Initial schema, pgvector extension, RLS policies, triggers, and RPCs.

create extension if not exists pgcrypto;
create extension if not exists vector;

-- Profiles (mirrors auth.users; role changes only via SQL/service role)
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text,
  role text not null default 'viewer' check (role in ('viewer', 'commander')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Incidents (fused from events)
create table if not exists public.incidents (
  id uuid primary key default gen_random_uuid(),
  hazard_type text not null check (hazard_type in ('flood', 'fire', 'structural_collapse', 'chemical_leak', 'other')),
  status text not null default 'open' check (status in ('open', 'monitoring', 'resolved')),
  verification text not null default 'unverified' check (verification in ('unverified', 'verified', 'conflicting')),
  verification_reason text not null default '',
  severity integer not null check (severity between 1 and 5),
  severity_breakdown jsonb not null default '{}'::jsonb,
  triage_severity integer not null check (triage_severity between 1 and 3 or triage_severity = severity),
  people_at_risk integer not null default 0 check (people_at_risk >= 0),
  lat double precision check (lat is null or (lat between -90 and 90)),
  lng double precision check (lng is null or (lng between -180 and 180)),
  location_name text,
  latest_event_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Raw multi-modal events
create table if not exists public.events (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid references public.incidents (id) on delete set null,
  source text not null check (source in ('audio', 'video', 'sensor')),
  hazard_type text not null check (hazard_type in ('flood', 'fire', 'structural_collapse', 'chemical_leak', 'other')),
  confidence double precision not null default 0.5 check (confidence between 0 and 1),
  lat double precision check (lat is null or (lat between -90 and 90)),
  lng double precision check (lng is null or (lng between -180 and 180)),
  location_name text,
  people_at_risk integer not null default 0 check (people_at_risk >= 0),
  summary text not null default '',
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

-- IoT sensor readings
create table if not exists public.sensor_readings (
  id uuid primary key default gen_random_uuid(),
  sensor_id text not null,
  sensor_type text not null check (sensor_type in ('water_level', 'gas', 'vibration')),
  value double precision not null,
  unit text not null default '',
  lat double precision check (lat is null or (lat between -90 and 90)),
  lng double precision check (lng is null or (lng between -180 and 180)),
  z_score double precision,
  is_alert boolean not null default false,
  recorded_at timestamptz not null default now()
);

-- Response resources (inventory)
create table if not exists public.resources (
  id uuid primary key default gen_random_uuid(),
  name text not null unique,
  type text not null,
  quantity integer not null default 0 check (quantity >= 0),
  unit text not null default 'units',
  location_name text,
  lat double precision check (lat is null or (lat between -90 and 90)),
  lng double precision check (lng is null or (lng between -180 and 180)),
  updated_at timestamptz not null default now()
);

-- Protocol document chunks (RAG)
create table if not exists public.doc_chunks (
  id uuid primary key default gen_random_uuid(),
  doc_name text not null,
  page integer not null check (page >= 1),
  text text not null,
  embedding vector(768) not null,
  created_at timestamptz not null default now()
);

-- Queries where no protocol met similarity threshold
create table if not exists public.protocol_gaps (
  id uuid primary key default gen_random_uuid(),
  query text not null,
  best_similarity double precision not null check (best_similarity between 0 and 1),
  incident_id uuid references public.incidents (id) on delete set null,
  created_at timestamptz not null default now()
);

-- Response plans (always saved pending, never auto-approved, no execution path)
create table if not exists public.plans (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents (id) on delete cascade,
  status text not null default 'pending' check (status in ('pending', 'edited', 'approved', 'rejected', 'no_protocol_found')),
  approved boolean not null default false,
  approved_by uuid references auth.users (id) on delete set null,
  approved_at timestamptz,
  note text,
  plan jsonb not null default '{}'::jsonb,
  shortages jsonb not null default '[]'::jsonb,
  unverified_flag boolean not null default false,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Plan citations (copied from DB doc_chunks, never raw LLM text)
create table if not exists public.plan_citations (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid not null references public.plans (id) on delete cascade,
  chunk_id uuid not null references public.doc_chunks (id) on delete restrict,
  doc_name text not null,
  page integer not null check (page >= 1),
  snippet text not null,
  created_at timestamptz not null default now()
);

-- Model invocation logs (hash only, never raw user/transcript PII)
create table if not exists public.model_logs (
  id uuid primary key default gen_random_uuid(),
  model text not null,
  input_hash text not null,
  latency_ms double precision not null check (latency_ms >= 0),
  output_json jsonb,
  fallback_used boolean not null default false,
  error text,
  created_at timestamptz not null default now()
);

-- Audit log (immutable append-only)
create table if not exists public.audit_log (
  id uuid primary key default gen_random_uuid(),
  actor uuid references auth.users (id) on delete set null,
  action text not null,
  entity_type text not null,
  entity_id uuid,
  before_state jsonb,
  after_state jsonb,
  created_at timestamptz not null default now()
);

-- Vector similarity RPC (returns similarity in [0, 1])
create or replace function public.match_doc_chunks(
  query_embedding vector(768),
  match_count integer default 6
)
returns table (
  id uuid,
  doc_name text,
  page integer,
  text text,
  similarity double precision
)
language sql
stable
as $$
  select
    c.id,
    c.doc_name,
    c.page,
    c.text,
    greatest(0.0, least(1.0, 1.0 - (c.embedding <=> query_embedding))) as similarity
  from public.doc_chunks c
  order by c.embedding <=> query_embedding asc
  limit greatest(1, least(match_count, 20));
$$;

-- Guard plan updates (defence in depth; backend require_commander is primary gate per C3)
create or replace function public.guard_plan_update()
returns trigger
language plpgsql
as $$
declare
  v_role text;
begin
  if auth.uid() is not null then
    select role into v_role from public.profiles where id = auth.uid();
    if v_role is distinct from 'commander' then
      raise exception 'Only commanders may update plans';
    end if;
    if new.status = 'approved' then
      new.approved := true;
      new.approved_by := auth.uid();
      new.approved_at := now();
    end if;
  end if;

  if old.status = 'no_protocol_found' and new.status = 'approved' then
    raise exception 'Cannot approve a no_protocol_found plan';
  end if;

  if old.status = 'rejected' and new.status = 'approved' then
    raise exception 'Cannot approve a rejected plan';
  end if;

  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists trg_guard_plan_update on public.plans;
create trigger trg_guard_plan_update
before update on public.plans
for each row execute function public.guard_plan_update();

-- Audit trigger helper for client-initiated updates (service role writes explicit actor per C3)
create or replace function public.write_audit()
returns trigger
language plpgsql
security definer
as $$
begin
  if auth.uid() is not null then
    insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
    values (auth.uid(), tg_op, tg_table_name, new.id, to_jsonb(old), to_jsonb(new));
  end if;
  return new;
end;
$$;

drop trigger if exists trg_audit_plans on public.plans;
create trigger trg_audit_plans
after update on public.plans
for each row execute function public.write_audit();

drop trigger if exists trg_audit_resources on public.resources;
create trigger trg_audit_resources
after update on public.resources
for each row execute function public.write_audit();

-- Enable RLS on EVERY public table (fail-closed by default)
alter table public.profiles enable row level security;
alter table public.incidents enable row level security;
alter table public.events enable row level security;
alter table public.sensor_readings enable row level security;
alter table public.resources enable row level security;
alter table public.doc_chunks enable row level security;
alter table public.protocol_gaps enable row level security;
alter table public.plans enable row level security;
alter table public.plan_citations enable row level security;
alter table public.model_logs enable row level security;
alter table public.audit_log enable row level security;

-- Read policies for authenticated users (no client writes anywhere)
create policy "profiles_select_own" on public.profiles
  for select to authenticated using (id = auth.uid());

create policy "incidents_select_auth" on public.incidents
  for select to authenticated using (true);

create policy "events_select_auth" on public.events
  for select to authenticated using (true);

create policy "sensor_readings_select_auth" on public.sensor_readings
  for select to authenticated using (true);

create policy "resources_select_auth" on public.resources
  for select to authenticated using (true);

create policy "doc_chunks_select_auth" on public.doc_chunks
  for select to authenticated using (true);

create policy "protocol_gaps_select_commander" on public.protocol_gaps
  for select to authenticated
  using (exists (select 1 from public.profiles where id = auth.uid() and role = 'commander'));

create policy "plans_select_auth" on public.plans
  for select to authenticated using (true);

create policy "plan_citations_select_auth" on public.plan_citations
  for select to authenticated using (true);

create policy "audit_log_select_commander" on public.audit_log
  for select to authenticated
  using (exists (select 1 from public.profiles where id = auth.uid() and role = 'commander'));

-- Private storage buckets for uploaded media (accessed only via backend/signed URLs <= 5 min)
insert into storage.buckets (id, name, public)
values
  ('audio-uploads', 'audio-uploads', false),
  ('video-uploads', 'video-uploads', false)
on conflict (id) do nothing;
