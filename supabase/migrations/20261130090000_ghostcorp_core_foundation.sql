-- GhostCorp core cloud schema foundation.
-- Private server-side access only. Never expose the service_role key in a browser.
create extension if not exists pgcrypto;

create table if not exists public.gc_divisions (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$'),
  display_name text not null check (char_length(display_name) between 1 and 100),
  status text not null default 'active' check (status in ('active','paused','archived')),
  created_at timestamptz not null default now()
);

create table if not exists public.gc_agents (
  id uuid primary key default gen_random_uuid(),
  machine_id text not null unique check (char_length(machine_id) between 3 and 80),
  division_id uuid not null references public.gc_divisions(id),
  role text not null check (char_length(role) between 2 and 60),
  token_hash text not null,
  status text not null default 'provisioned' check (status in ('provisioned','active','paused','revoked')),
  lifecycle_state text not null default 'INITIALIZING'
    check (lifecycle_state in ('INITIALIZING','WORKING','SLEEPING','DREAMING','WAKING','PAUSED')),
  last_heartbeat_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.gc_tasks (
  id uuid primary key default gen_random_uuid(),
  division_id uuid not null references public.gc_divisions(id),
  task_key text not null unique check (char_length(task_key) between 3 and 120),
  kind text not null check (char_length(kind) between 2 and 80),
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'pending'
    check (status in ('pending','leased','done','failed','dead_letter','cancelled')),
  priority integer not null default 0 check (priority between -1000 and 1000),
  attempt_count integer not null default 0 check (attempt_count >= 0),
  max_attempts integer not null default 3 check (max_attempts between 1 and 10),
  assigned_agent_id uuid references public.gc_agents(id),
  lease_token_hash text,
  lease_expires_at timestamptz,
  result jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);
create index if not exists gc_tasks_claim_idx
  on public.gc_tasks (division_id, status, priority desc, created_at);

create table if not exists public.gc_audit_events (
  id bigint generated always as identity primary key,
  occurred_at timestamptz not null default now(),
  actor_type text not null check (actor_type in ('owner','agent','system','provider')),
  actor_id text not null check (char_length(actor_id) between 1 and 120),
  action text not null check (char_length(action) between 1 and 100),
  resource_type text not null check (char_length(resource_type) between 1 and 80),
  resource_id text not null default '' check (char_length(resource_id) <= 120),
  details jsonb not null default '{}'::jsonb
);
create index if not exists gc_audit_events_time_idx
  on public.gc_audit_events (occurred_at desc);

alter table public.gc_divisions enable row level security;
alter table public.gc_agents enable row level security;
alter table public.gc_tasks enable row level security;
alter table public.gc_audit_events enable row level security;

-- No policies are granted to anon/authenticated: browser access is denied by default.
revoke all on table public.gc_divisions, public.gc_agents, public.gc_tasks, public.gc_audit_events from anon, authenticated;
grant all on table public.gc_divisions, public.gc_agents, public.gc_tasks, public.gc_audit_events to service_role;
grant usage, select on all sequences in schema public to service_role;
