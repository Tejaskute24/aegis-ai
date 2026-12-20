-- Aegis-AI 20261223000001_atomic_plan_update_with_audit.sql
-- Forward-only migration: atomic conditional plan update + audit_log insert (Phase 2).

create or replace function public.update_plan_with_audit(
  p_plan_id uuid,
  p_expected_statuses text[],
  p_patch jsonb,
  p_actor uuid,
  p_action text
)
returns public.plans
language plpgsql
security definer
set search_path = public
as $$
declare
  v_before public.plans;
  v_after public.plans;
begin
  select * into v_before from public.plans where id = p_plan_id for update;
  if not found then
    raise exception 'Plan not found' using errcode = 'P0002';
  end if;

  if not (v_before.status = any(p_expected_statuses)) then
    raise exception 'Plan status conflict: current status is %', v_before.status
      using errcode = '40001';
  end if;

  update public.plans
  set status = coalesce(p_patch->>'status', status),
      approved = coalesce((p_patch->>'approved')::boolean, approved),
      approved_by = case
        when p_patch ? 'approved_by' then nullif(p_patch->>'approved_by', '')::uuid
        else approved_by
      end,
      approved_at = case
        when p_patch ? 'approved_at' then nullif(p_patch->>'approved_at', '')::timestamptz
        else approved_at
      end,
      plan = case when p_patch ? 'plan' then p_patch->'plan' else plan end,
      shortages = case when p_patch ? 'shortages' then p_patch->'shortages' else shortages end,
      note = case when p_patch ? 'note' then p_patch->>'note' else note end,
      updated_at = now()
  where id = p_plan_id
    and status = any(p_expected_statuses)
  returning * into v_after;

  if not found then
    raise exception 'Plan status conflict during update' using errcode = '40001';
  end if;

  insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
  values (p_actor, p_action, 'plans', p_plan_id, to_jsonb(v_before), to_jsonb(v_after));

  return v_after;
end;
$$;

revoke execute on function public.update_plan_with_audit(uuid, text[], jsonb, uuid, text)
  from public, anon, authenticated;
grant execute on function public.update_plan_with_audit(uuid, text[], jsonb, uuid, text)
  to service_role;
