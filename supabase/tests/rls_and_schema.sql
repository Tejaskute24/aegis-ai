-- pgTAP tests for RLS, triggers, constraints, and vector dimension
begin;
select plan(10);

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

-- 5. Authenticated viewer cannot read audit_log or mutate plans/resources/profiles
insert into auth.users (id, email) values
  ('11111111-1111-1111-1111-111111111111', 'viewer@test.local'),
  ('22222222-2222-2222-2222-222222222222', 'commander@test.local')
on conflict (id) do nothing;

insert into public.profiles (id, email, role) values
  ('11111111-1111-1111-1111-111111111111', 'viewer@test.local', 'viewer'),
  ('22222222-2222-2222-2222-222222222222', 'commander@test.local', 'commander')
on conflict (id) do nothing;

set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-1111-1111-111111111111';

select is(
  (select count(*)::integer from public.audit_log),
  0,
  'viewer cannot read audit_log'
);

select throws_ok(
  $$update public.resources set quantity = 999$$,
  null,
  'viewer cannot update resources'
);

select throws_ok(
  $$update public.profiles set role = 'commander' where id = '11111111-1111-1111-1111-111111111111'$$,
  null,
  'viewer cannot self-escalate role'
);

select throws_ok(
  $$update public.plans set status = 'approved'$$,
  null,
  'viewer cannot approve plans'
);

reset role;

-- 6. match_doc_chunks function exists
select has_function('public', 'match_doc_chunks', 'match_doc_chunks RPC exists');

select * from finish();
rollback;
