-- Access requests & admin approval workflow
-- New users created via Supabase Auth (signUp) are placed in access_requests as 'pending'.
-- No public.profiles row is created until a commander approves the request.

create table if not exists public.access_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users (id) on delete cascade,
  email text not null,
  full_name text not null default '',
  requested_role text not null default 'viewer'
    check (requested_role in ('viewer', 'commander')),
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'rejected')),
  reviewed_by uuid references auth.users (id),
  reviewed_at timestamptz,
  created_at timestamptz not null default now()
);

create index if not exists idx_access_requests_status_created
  on public.access_requests (status, created_at desc);

alter table public.access_requests enable row level security;

drop policy if exists access_requests_select_own on public.access_requests;
create policy access_requests_select_own
  on public.access_requests
  for select
  to authenticated
  using (auth.uid() = user_id);

drop policy if exists access_requests_select_commander on public.access_requests;
create policy access_requests_select_commander
  on public.access_requests
  for select
  to authenticated
  using (
    exists (
      select 1
      from public.profiles p
      where p.id = auth.uid() and p.role = 'commander'
    )
  );

-- Automatically create a pending access request when a new Auth user signs up
create or replace function public.handle_new_auth_user_request()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_role text;
  v_name text;
begin
  v_role := coalesce(new.raw_user_meta_data ->> 'requested_role', 'viewer');
  if v_role not in ('viewer', 'commander') then
    v_role := 'viewer';
  end if;
  v_name := coalesce(nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''), split_part(new.email, '@', 1));

  insert into public.access_requests (user_id, email, full_name, requested_role, status)
  values (new.id, coalesce(new.email, ''), v_name, v_role, 'pending')
  on conflict (user_id) do nothing;

  return new;
end;
$$;

drop trigger if exists trg_auth_user_access_request on auth.users;
create trigger trg_auth_user_access_request
  after insert on auth.users
  for each row
  execute function public.handle_new_auth_user_request();

-- Commander-only RPC to approve a pending request and provision public.profiles
create or replace function public.approve_access_request(
  p_request_id uuid,
  p_grant_role text default 'viewer'
)
returns public.access_requests
language plpgsql
security definer
set search_path = public
as $$
declare
  v_req public.access_requests;
begin
  if not exists (
    select 1 from public.profiles
    where id = auth.uid() and role = 'commander'
  ) then
    raise exception 'Only commanders may approve access requests';
  end if;

  if p_grant_role not in ('viewer', 'commander') then
    raise exception 'Invalid role: must be viewer or commander';
  end if;

  select * into v_req
  from public.access_requests
  where id = p_request_id
  for update;

  if not found then
    raise exception 'Access request not found';
  end if;

  if v_req.status <> 'pending' then
    raise exception 'Access request is already %', v_req.status;
  end if;

  insert into public.profiles (id, email, role)
  values (v_req.user_id, v_req.email, p_grant_role)
  on conflict (id) do update
    set role = excluded.role,
        email = excluded.email;

  update public.access_requests
  set status = 'approved',
      reviewed_by = auth.uid(),
      reviewed_at = now()
  where id = p_request_id
  returning * into v_req;

  insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
  values (
    auth.uid(),
    'access_request.approve',
    'access_request',
    v_req.id::text,
    jsonb_build_object('status', 'pending'),
    jsonb_build_object('status', 'approved', 'granted_role', p_grant_role, 'email', v_req.email)
  );

  return v_req;
end;
$$;

-- Commander-only RPC to reject a pending request
create or replace function public.reject_access_request(p_request_id uuid)
returns public.access_requests
language plpgsql
security definer
set search_path = public
as $$
declare
  v_req public.access_requests;
begin
  if not exists (
    select 1 from public.profiles
    where id = auth.uid() and role = 'commander'
  ) then
    raise exception 'Only commanders may reject access requests';
  end if;

  select * into v_req
  from public.access_requests
  where id = p_request_id
  for update;

  if not found then
    raise exception 'Access request not found';
  end if;

  if v_req.status <> 'pending' then
    raise exception 'Access request is already %', v_req.status;
  end if;

  update public.access_requests
  set status = 'rejected',
      reviewed_by = auth.uid(),
      reviewed_at = now()
  where id = p_request_id
  returning * into v_req;

  insert into public.audit_log (actor, action, entity_type, entity_id, before_state, after_state)
  values (
    auth.uid(),
    'access_request.reject',
    'access_request',
    v_req.id::text,
    jsonb_build_object('status', 'pending'),
    jsonb_build_object('status', 'rejected', 'email', v_req.email)
  );

  return v_req;
end;
$$;

revoke execute on function public.approve_access_request(uuid, text) from public, anon;
grant execute on function public.approve_access_request(uuid, text) to authenticated, service_role;

revoke execute on function public.reject_access_request(uuid) from public, anon;
grant execute on function public.reject_access_request(uuid) to authenticated, service_role;
