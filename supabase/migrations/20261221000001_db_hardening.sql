-- Aegis-AI 20261221000001_db_hardening.sql
-- Forward-only migration implementing B1-B5 hardening (idempotent).

-- B1: Validate incident_id & chunk_id inside create_plan_with_citations and lock down PUBLIC execute
create or replace function public.create_plan_with_citations(
  p_plan jsonb,
  p_citations jsonb default '[]'::jsonb
)
returns public.plans
language plpgsql
security definer
set search_path = public
as $$
declare
  v_plan public.plans;
  v_incident_id uuid;
  v_cit jsonb;
  v_chunk_id uuid;
begin
  v_incident_id := (p_plan->>'incident_id')::uuid;
  if not exists (select 1 from public.incidents where id = v_incident_id) then
    raise exception 'Referenced incident_id % does not exist', v_incident_id;
  end if;

  insert into public.plans (
    id,
    incident_id,
    status,
    approved,
    plan,
    shortages,
    unverified_flag,
    created_by
  )
  values (
    coalesce((p_plan->>'id')::uuid, gen_random_uuid()),
    v_incident_id,
    coalesce(p_plan->>'status', 'pending'),
    false,
    coalesce(p_plan->'plan', '{}'::jsonb),
    coalesce(p_plan->'shortages', '[]'::jsonb),
    coalesce((p_plan->>'unverified_flag')::boolean, false),
    nullif(p_plan->>'created_by', '')::uuid
  )
  returning * into v_plan;

  for v_cit in select * from jsonb_array_elements(coalesce(p_citations, '[]'::jsonb))
  loop
    v_chunk_id := (v_cit->>'chunk_id')::uuid;
    if not exists (select 1 from public.doc_chunks where id = v_chunk_id) then
      raise exception 'Referenced chunk_id % does not exist', v_chunk_id;
    end if;

    insert into public.plan_citations (
      plan_id,
      chunk_id,
      doc_name,
      page,
      snippet
    )
    values (
      v_plan.id,
      v_chunk_id,
      v_cit->>'doc_name',
      (v_cit->>'page')::integer,
      v_cit->>'snippet'
    );
  end loop;

  return v_plan;
end;
$$;

revoke execute on function public.create_plan_with_citations(jsonb, jsonb) from public;
revoke execute on function public.create_plan_with_citations(jsonb, jsonb) from anon, authenticated;
grant execute on function public.create_plan_with_citations(jsonb, jsonb) to service_role;

-- B2: Harden write_audit search_path and lock down SECURITY DEFINER / helper RPCs
create or replace function public.write_audit()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is not null then
    insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
    values (auth.uid(), tg_op, tg_table_name, new.id, to_jsonb(old), to_jsonb(new));
  end if;
  return new;
end;
$$;

revoke execute on function public.write_audit() from public, anon, authenticated;
revoke execute on function public.get_doc_chunks_embedding_dim() from public, anon, authenticated;
grant execute on function public.get_doc_chunks_embedding_dim() to service_role;
revoke execute on function public.match_doc_chunks(vector, integer) from public, anon, authenticated;
grant execute on function public.match_doc_chunks(vector, integer) to service_role;

-- B3: Enforce append-only audit_log
create or replace function public.prevent_audit_mutation()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  raise exception 'audit_log is append-only';
end;
$$;

drop trigger if exists trg_audit_log_immutable on public.audit_log;
create trigger trg_audit_log_immutable
before update or delete on public.audit_log
for each row execute function public.prevent_audit_mutation();

-- B4: Incident resolution timestamp for resource reservation release
alter table public.incidents
  add column if not exists resolved_at timestamptz;

-- B5: Integrity constraints and indexes
alter table public.plans
  drop constraint if exists chk_plans_approved_state;
alter table public.plans
  add constraint chk_plans_approved_state
  check (
    approved = false
    or (status = 'approved' and approved_by is not null)
  ) not valid;
alter table public.plans validate constraint chk_plans_approved_state;

alter table public.plan_citations
  drop constraint if exists uq_plan_citations_plan_chunk;
alter table public.plan_citations
  add constraint uq_plan_citations_plan_chunk unique (plan_id, chunk_id);

create index if not exists idx_plans_incident_created on public.plans (incident_id, created_at desc);
create index if not exists idx_plans_status on public.plans (status);
create index if not exists idx_audit_log_created on public.audit_log (created_at desc);
