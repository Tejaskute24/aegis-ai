-- Aegis-AI 20261220000001_bugfixes_rpc_and_simulator.sql
-- Forward-only migration for static-review fixes:
--   1. Atomic RPC create_plan_with_citations(p_plan jsonb, p_citations jsonb) (Fix 5)
--   2. Well-known simulator service identity UUID row (Fix 2)
--   3. Harden search_path on new RPC

-- Ensure simulator service identity exists for FK-safe created_by/actor audit writes
insert into auth.users (id, email)
values ('00000000-0000-0000-0000-000000000001', 'simulator@aegis.internal')
on conflict (id) do nothing;

insert into public.profiles (id, email, role)
values ('00000000-0000-0000-0000-000000000001', 'simulator@aegis.internal', 'commander')
on conflict (id) do nothing;

-- Atomic plan + citations insert so partial writes cannot leave a plan without citations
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
  v_cit jsonb;
begin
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
    (p_plan->>'incident_id')::uuid,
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
    insert into public.plan_citations (
      plan_id,
      chunk_id,
      doc_name,
      page,
      snippet
    )
    values (
      v_plan.id,
      (v_cit->>'chunk_id')::uuid,
      v_cit->>'doc_name',
      (v_cit->>'page')::integer,
      v_cit->>'snippet'
    );
  end loop;

  return v_plan;
end;
$$;

revoke execute on function public.create_plan_with_citations(jsonb, jsonb) from anon, authenticated;
grant execute on function public.create_plan_with_citations(jsonb, jsonb) to service_role;
