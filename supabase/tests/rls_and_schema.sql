-- pgTAP tests for RLS, triggers, constraints, and vector dimension
begin;
select plan(13);

-- 1. All public tables have RLS enabled
select ok(
  not exists (
    select 1 from pg_tables where schemaname = 'public' and rowsecurity = false
  ),
  'all public tables have RLS enabled'
);

-- 2. jobs table exists with RLS
select has_table('public', 'jobs', 'jobs table exists');

-- 3. embedding column dimension is 768
select is(
  (
    select substring(format_type(a.atttypid, a.atttypmod)::text from 'vector\((\d+)\)')::integer
    from pg_attribute a
    join pg_class c on c.oid = a.attrelid
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'doc_chunks' and a.attname = 'embedding'
  ),
  768,
  'doc_chunks.embedding is vector(768)'
);

-- 4. Anon cannot read incidents
set local role anon;
select is(
  (select count(*)::integer from public.incidents),
  0,
  'anon sees zero incidents'
);
select is(
  (select count(*)::integer from public.audit_log),
  0,
  'anon sees zero audit_log rows'
);
reset role;

-- 5. Seed test users, profiles, and an incident/plan as superuser before role switch
insert into auth.users (id, email) values
  ('11111111-1111-1111-1111-111111111111', 'viewer@test.local'),
  ('22222222-2222-2222-2222-222222222222', 'commander@test.local')
on conflict (id) do nothing;

insert into public.profiles (id, email, role) values
  ('11111111-1111-1111-1111-111111111111', 'viewer@test.local', 'viewer'),
  ('22222222-2222-2222-2222-222222222222', 'commander@test.local', 'commander')
on conflict (id) do nothing;

insert into public.incidents (id, hazard_type, status, verification, severity, triage_severity)
values ('33333333-3333-3333-3333-333333333333', 'flood', 'open', 'verified', 4, 4)
on conflict (id) do nothing;

insert into public.plans (id, incident_id, status, approved)
values ('44444444-4444-4444-4444-444444444444', '33333333-3333-3333-3333-333333333333', 'pending', false)
on conflict (id) do nothing;

-- Authenticated viewer cannot read audit_log or mutate resources/profiles/plans via RLS
set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-1111-1111-111111111111';

select is(
  (select count(*)::integer from public.audit_log),
  0,
  'viewer cannot read audit_log'
);

update public.resources set quantity = 999;
update public.profiles set role = 'commander' where id = '11111111-1111-1111-1111-111111111111';
update public.plans set status = 'approved' where id = '44444444-4444-4444-4444-444444444444';

reset role;

select is(
  (select count(*)::integer from public.resources where quantity = 999),
  0,
  'viewer cannot update resources'
);

select is(
  (select role from public.profiles where id = '11111111-1111-1111-1111-111111111111'),
  'viewer',
  'viewer cannot self-escalate role'
);

select is(
  (select status from public.plans where id = '44444444-4444-4444-4444-444444444444'),
  'pending',
  'viewer cannot approve plans'
);

-- 6. match_doc_chunks and create_plan_with_citations functions exist
select has_function('public', 'match_doc_chunks', 'match_doc_chunks RPC exists');
select has_function('public', 'create_plan_with_citations', 'create_plan_with_citations RPC exists');

-- 7. Test create_plan_with_citations atomic RPC
select is(
  (
    select status from public.create_plan_with_citations(
      jsonb_build_object(
        'incident_id', '33333333-3333-3333-3333-333333333333',
        'status', 'pending',
        'plan', '{"summary":"rpc test","steps":[]}'::jsonb
      ),
      '[]'::jsonb
    )
  ),
  'pending',
  'create_plan_with_citations inserts pending plan'
);

-- 8. Test guard_plan_update trigger directly blocks approving rejected plan
update public.plans set status = 'rejected' where id = '44444444-4444-4444-4444-444444444444';
do $$
begin
  update public.plans set status = 'approved' where id = '44444444-4444-4444-4444-444444444444';
exception
  when raise_exception then
    null;
end;
$$;
select is(
  (select status from public.plans where id = '44444444-4444-4444-4444-444444444444'),
  'rejected',
  'guard_plan_update blocks approving rejected plan'
);

select * from finish();
rollback;
