-- pgTAP tests for RLS, triggers, constraints, RPC privileges, and vector dimension
begin;
select plan(32);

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

insert into public.audit_log (id, actor, action, entity_type, entity_id)
values (
  '77777777-7777-7777-7777-777777777777',
  '22222222-2222-2222-2222-222222222222',
  'test.seed',
  'plans',
  '44444444-4444-4444-4444-444444444444'
)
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

-- 14. Test create_plan_with_citations atomic RPC (distinct incident to respect one-active-plan index)
insert into public.incidents (id, hazard_type, status, verification, severity, triage_severity)
values ('88888888-8888-8888-8888-888888888888', 'flood', 'open', 'verified', 4, 4)
on conflict (id) do nothing;

select is(
  (
    select status from public.create_plan_with_citations(
      jsonb_build_object(
        'incident_id', '88888888-8888-8888-8888-888888888888',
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

-- 20-22. B1: create_plan_with_citations privileges
select is(
  has_function_privilege('anon', 'public.create_plan_with_citations(jsonb,jsonb)', 'execute'),
  false,
  'anon cannot execute create_plan_with_citations'
);
select is(
  has_function_privilege('authenticated', 'public.create_plan_with_citations(jsonb,jsonb)', 'execute'),
  false,
  'authenticated cannot execute create_plan_with_citations'
);
select is(
  has_function_privilege('service_role', 'public.create_plan_with_citations(jsonb,jsonb)', 'execute'),
  true,
  'service_role can execute create_plan_with_citations'
);

-- 23-28. B2: helper RPC privileges
select is(
  has_function_privilege('anon', 'public.get_doc_chunks_embedding_dim()', 'execute'),
  false,
  'anon cannot execute get_doc_chunks_embedding_dim'
);
select is(
  has_function_privilege('authenticated', 'public.get_doc_chunks_embedding_dim()', 'execute'),
  false,
  'authenticated cannot execute get_doc_chunks_embedding_dim'
);
select is(
  has_function_privilege('service_role', 'public.get_doc_chunks_embedding_dim()', 'execute'),
  true,
  'service_role can execute get_doc_chunks_embedding_dim'
);
select is(
  has_function_privilege('anon', 'public.match_doc_chunks(vector,integer)', 'execute'),
  false,
  'anon cannot execute match_doc_chunks'
);
select is(
  has_function_privilege('authenticated', 'public.match_doc_chunks(vector,integer)', 'execute'),
  false,
  'authenticated cannot execute match_doc_chunks'
);
select is(
  has_function_privilege('service_role', 'public.match_doc_chunks(vector,integer)', 'execute'),
  true,
  'service_role can execute match_doc_chunks'
);

-- 29-30. B3: audit_log immutability
select throws_ok(
  $$update public.audit_log set action = 'tampered'
    where id = '77777777-7777-7777-7777-777777777777'$$,
  'P0001',
  'audit_log is append-only',
  'audit_log blocks updates'
);
select throws_ok(
  $$delete from public.audit_log
    where id = '77777777-7777-7777-7777-777777777777'$$,
  'P0001',
  'audit_log is append-only',
  'audit_log blocks deletes'
);

-- 31. B4: incidents.resolved_at exists
select has_column('public', 'incidents', 'resolved_at', 'incidents.resolved_at column exists');

-- 32. B5: plans approved constraint rejects approved=true without approved_by
select throws_ok(
  $$insert into public.plans (incident_id, status, approved, approved_by)
    values ('33333333-3333-3333-3333-333333333333', 'approved', true, null)$$,
  '23514',
  null,
  'chk_plans_approved_state blocks approved=true with null approved_by'
);

select * from finish();
rollback;
