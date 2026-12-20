-- pgTAP tests for RLS, triggers, constraints, and vector dimension
begin;
select plan(19);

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

-- 4-5. Anon cannot read incidents or audit_log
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

-- Seed test users, profiles, an incident, and distinct plans per scenario as superuser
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

insert into public.plans (id, incident_id, status, approved) values
  ('44444444-4444-4444-4444-444444444444', '33333333-3333-3333-3333-333333333333', 'pending', false),
  ('55555555-5555-5555-5555-555555555555', '33333333-3333-3333-3333-333333333333', 'no_protocol_found', false),
  ('66666666-6666-6666-6666-666666666666', '33333333-3333-3333-3333-333333333333', 'rejected', false)
on conflict (id) do nothing;

-- 6. RLS checks as authenticated viewer (no UPDATE policies -> 0 rows updated, no error)
set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-1111-1111-111111111111';
set local "request.jwt.claims" =
  '{"sub":"11111111-1111-1111-1111-111111111111","role":"authenticated"}';

select is(
  (select count(*)::integer from public.audit_log),
  0,
  'viewer cannot read audit_log'
);

update public.resources set quantity = 999;
update public.profiles set role = 'commander' where id = '11111111-1111-1111-1111-111111111111';
update public.plans set status = 'approved' where id = '44444444-4444-4444-4444-444444444444';

-- 7-8. Trigger check as owner role (RLS bypassed) with viewer JWT claim
reset role;
set local "request.jwt.claim.sub" = '11111111-1111-1111-1111-111111111111';
set local "request.jwt.claims" =
  '{"sub":"11111111-1111-1111-1111-111111111111","role":"authenticated"}';

select is(
  auth.uid(),
  '11111111-1111-1111-1111-111111111111'::uuid,
  'auth.uid() resolves to viewer'
);

select throws_ok(
  $$update public.plans set status = 'approved'
    where id = '44444444-4444-4444-4444-444444444444'$$,
  'P0001',
  'Only commanders may update plans',
  'guard trigger blocks viewer from updating plans'
);

reset "request.jwt.claim.sub";
reset "request.jwt.claims";

-- 9-11. Verify viewer mutations had no effect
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

-- 12-13. RPC functions exist
select has_function('public', 'match_doc_chunks', 'match_doc_chunks RPC exists');
select has_function('public', 'create_plan_with_citations', 'create_plan_with_citations RPC exists');

-- 14. Test create_plan_with_citations atomic RPC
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

-- 15-17. Commander approves pending plan (owner role bypasses RLS; auth.uid() resolves to commander)
set local "request.jwt.claim.sub" = '22222222-2222-2222-2222-222222222222';
set local "request.jwt.claims" =
  '{"sub":"22222222-2222-2222-2222-222222222222","role":"authenticated"}';
update public.plans set status = 'approved' where id = '44444444-4444-4444-4444-444444444444';

select is(
  (select status from public.plans where id = '44444444-4444-4444-4444-444444444444'),
  'approved',
  'commander can approve pending plan'
);

select is(
  (select approved from public.plans where id = '44444444-4444-4444-4444-444444444444'),
  true,
  'commander approve sets approved=true'
);

select is(
  (select approved_by from public.plans where id = '44444444-4444-4444-4444-444444444444'),
  '22222222-2222-2222-2222-222222222222'::uuid,
  'commander approve sets approved_by to commander uuid'
);

-- 18. Commander cannot approve a no_protocol_found plan
select throws_ok(
  $$update public.plans set status = 'approved'
    where id = '55555555-5555-5555-5555-555555555555'$$,
  'P0001',
  'Cannot approve a no_protocol_found plan',
  'guard_plan_update blocks approving no_protocol_found plan'
);

-- 19. Commander cannot approve a rejected plan
select throws_ok(
  $$update public.plans set status = 'approved'
    where id = '66666666-6666-6666-6666-666666666666'$$,
  'P0001',
  'Cannot approve a rejected plan',
  'guard_plan_update blocks approving rejected plan'
);

reset "request.jwt.claim.sub";
reset "request.jwt.claims";

select * from finish();
rollback;
