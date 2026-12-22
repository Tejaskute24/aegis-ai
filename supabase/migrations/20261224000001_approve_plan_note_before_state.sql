-- Aegis-AI 20261224000001_approve_plan_note_before_state.sql
-- Forward-only migration: approve_plan now saves the commander's note and the audit
-- before_state, and checks each resource type's total across all steps.

-- Drop the two-argument version so calls with two arguments stay unambiguous.
drop function if exists public.approve_plan(uuid, uuid);

create or replace function public.approve_plan(
  p_plan_id uuid,
  p_actor uuid,
  p_note text default null
)
returns public.plans
language plpgsql
security definer
set search_path = public
as $$
declare
  v_before public.plans;
  v_after public.plans;
  v_type text;
  v_req int;
  v_total int;
  v_reserved int;
begin
  select * into v_before from public.plans where id = p_plan_id for update;
  if not found then
    raise exception 'Plan not found' using errcode = 'P0002';
  end if;
  if v_before.status not in ('pending', 'edited') then
    raise exception 'Cannot approve a plan with status %', v_before.status using errcode = 'P0001';
  end if;

  -- Lock resources rows to serialize concurrent approvals
  perform 1 from public.resources for update;

  for v_type, v_req in
    select r->>'type', sum(coalesce((r->>'quantity')::int, 0))::int
    from jsonb_array_elements(coalesce(v_before.plan->'steps', '[]'::jsonb)) s
    cross join jsonb_array_elements(coalesce(s->'resources', '[]'::jsonb)) r
    group by r->>'type'
  loop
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

  update public.plans
  set status = 'approved',
      approved = true,
      approved_by = p_actor,
      approved_at = now(),
      note = coalesce(p_note, note),
      updated_at = now()
  where id = p_plan_id
  returning * into v_after;

  insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
  values (p_actor, 'plan.approve', 'plans', p_plan_id, to_jsonb(v_before), to_jsonb(v_after));

  return v_after;
end;
$$;

revoke execute on function public.approve_plan(uuid, uuid, text) from public, anon, authenticated;
grant execute on function public.approve_plan(uuid, uuid, text) to service_role;
