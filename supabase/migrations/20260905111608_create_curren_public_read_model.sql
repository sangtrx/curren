create table public.signals (
  id text primary key,
  symbol text not null,
  side text not null check (side in ('long','short')),
  status text not null check (status in ('pending','active','closed','expired')),
  published_at timestamptz not null,
  public_available_at timestamptz,
  entry numeric,
  stop numeric,
  mark numeric,
  current_r numeric,
  peak_r numeric,
  realized_r numeric,
  closed_at timestamptz,
  exit_reason text,
  source text not null,
  source_generated_at timestamptz not null,
  updated_at timestamptz not null default now()
);

create table public.signal_targets (
  signal_id text not null references public.signals(id) on delete cascade,
  target_index integer not null,
  price numeric not null,
  status text not null check (status in ('pending','hit')),
  hit_at timestamptz,
  primary key (signal_id, target_index),
  check ((status='hit' and hit_at is not null) or (status='pending' and hit_at is null))
);

create table public.signal_lifecycle (
  signal_id text not null references public.signals(id) on delete cascade,
  event_type text not null,
  event_at timestamptz not null,
  price numeric,
  r_multiple numeric,
  primary key (signal_id, event_type, event_at)
);

create index signals_status_published_idx on public.signals(status, published_at desc);
create index signals_closed_at_idx on public.signals(closed_at desc) where status='closed';
create index lifecycle_signal_time_idx on public.signal_lifecycle(signal_id, event_at);

alter table public.signals enable row level security;
alter table public.signal_targets enable row level security;
alter table public.signal_lifecycle enable row level security;

revoke all on public.signals, public.signal_targets, public.signal_lifecycle from anon, authenticated;
grant select on public.signals, public.signal_targets, public.signal_lifecycle to anon;

create policy "public can read available signals" on public.signals
for select to anon using (public_available_at is not null and public_available_at <= now());

create policy "public can read targets of available signals" on public.signal_targets
for select to anon using (exists (select 1 from public.signals s where s.id = signal_id and s.public_available_at is not null and s.public_available_at <= now()));

create policy "public can read lifecycle of available signals" on public.signal_lifecycle
for select to anon using (exists (select 1 from public.signals s where s.id = signal_id and s.public_available_at is not null and s.public_available_at <= now()));

create view public.public_live_signals with (security_invoker=true) as
select id,symbol,side,status,published_at,public_available_at,entry,stop,mark,current_r,peak_r
from public.signals
where status='active' and public_available_at is not null and public_available_at <= now();

create view public.public_recent_results with (security_invoker=true) as
select id,symbol,side,closed_at,realized_r,exit_reason
from public.signals
where status='closed' and public_available_at is not null and public_available_at <= now();

grant select on public.public_live_signals, public.public_recent_results to anon;
