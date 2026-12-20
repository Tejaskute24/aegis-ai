-- Aegis-AI 20261222000001_phase_b2_b4_hardening.sql
-- Forward-only migration for Phase B2/B3/B4 hardening (idempotent):
--   1. doc_chunks.embedding_model & embedding_kind (B2.4)
--   2. Partial unique index preventing duplicate active plans per incident (B2.2)
--   3. Atomic approve_plan(p_plan_id uuid, p_actor uuid) RPC with FOR UPDATE locking (B2.3)
--   4. jobs.locked_by & heartbeat_at for multi-worker durable runner (B3.4)
--   5. incidents_triage SQL view matching sort_incidents_for_triage (B2.6)

alter table public.doc_chunks
  add column if not exists embedding_model text not null default 'hash-local',
  add column if not exists embedding_kind text not null default 'hash';

alter table public.doc_chunks
  drop constraint if exists chk_doc_chunks_embedding_kind;
alter table public.doc_chunks
  add constraint chk_doc_chunks_embedding_kind
  check (embedding_kind in ('hash', 'live'));

-- Prevent duplicate non-terminal auto-drafted plans for the same incident
create unique index if not exists uq_plans_one_active_per_incident
  on public.plans (incident_id)
  where status in ('pending', 'edited');

-- Durable job worker ownership columns
alter table public.jobs
  add column if not exists locked_by text,
  add column if not exists heartbeat_at timestamptz;

-- Triage view matching app/agents/triage.py sort key (-triage_severity, -people_at_risk, vrank)
create or replace view public.incidents_triage
with (security_invoker = true) as
select
  i.*,
  case when i.verification = 'verified' then i.severity else least(i.severity, 3) end as effective_severity,
  case i.verification
    when 'verified' then 0
    when 'conflicting' then 1
    else 2
  end as verification_rank
from public.incidents i
order by
  (case when i.verification = 'verified' then i.severity else least(i.severity, 3) end) desc,
  i.people_at_risk desc,
  (case i.verification when 'verified' then 0 when 'conflicting' then 1 else 2 end) asc;

-- Atomic approval RPC locking resources rows and checking reservations on open incidents
create or replace function public.approve_plan(
  p_plan_id uuid,
  p_actor uuid
)
returns public.plans
language plpgsql
security definer
set search_path = public
as $$
declare
  v_plan public.plans;
  v_step jsonb;
  v_res jsonb;
  v_type text;
  v_req int;
  v_total int;
  v_reserved int;
begin
  select * into v_plan from public.plans where id = p_plan_id for update;
  if not found then
    raise exception 'Plan not found' using errcode = 'P0002';
  end if;
  if v_plan.status not in ('pending', 'edited') then
    raise exception 'Cannot approve a plan with status %', v_plan.status using errcode = 'P0001';
  end if;

  -- Lock resources rows to serialize concurrent approvals
  perform 1 from public.resources for update;

  for v_step in select * from jsonb_array_elements(coalesce(v_plan.plan->'steps', '[]'::jsonb))
  loop
    for v_res in select * from jsonb_array_elements(coalesce(v_step->'resources', '[]'::jsonb))
    loop
      v_type := v_res->>'type';
      v_req := coalesce((v_res->>'quantity')::int, 0);
      select coalesce(sum(quantity), 0) into v_total from public.resources where type = v_type;
      select coalesce(sum((r->>'quantity')::int), 0) into v_reserved
      from public.plans p
      join public.incidents i on i.id = p.incident_id
      cross join jsonb_array_elements(coalesce(p.plan->'steps', '[]'::jsonb)) s
      cross join jsonb_array_elements(coalesce(s->'resources', '[]'::jsonb)) r
      where p.status = 'approved'
        and i.status = 'open'
        and p.id <> p_plan_id
        and r->>'type' = v_type;
      if v_req > greatest(0, v_total - v_reserved) then
        raise exception 'Insufficient inventory for %: requested %, available %',
          v_type, v_req, greatest(0, v_total - v_reserved)
          using errcode = '23514';
      end if;
    end loop;
  end loop;

  update public.plans
  set status = 'approved',
      approved = true,
      approved_by = p_actor,
      approved_at = now(),
      updated_at = now()
  where id = p_plan_id
  returning * into v_plan;

  insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
  values (p_actor, 'plan.approve', 'plans', p_plan_id, null, to_jsonb(v_plan));

  return v_plan;
end;
$$;

revoke execute on function public.approve_plan(uuid, uuid) from public, anon, authenticated;
grant execute on function public.approve_plan(uuid, uuid) to service_role;
