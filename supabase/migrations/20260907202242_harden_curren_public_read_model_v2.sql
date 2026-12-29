drop view if exists public.public_feed_status;
drop view if exists public.public_live_signals;
drop view if exists public.public_recent_results;

create view public.public_live_signals
with (security_invoker = true) as
select
  id,
  symbol,
  side,
  status,
  published_at,
  public_available_at,
  mark,
  current_r,
  peak_r
from public.signals
where status = 'active'
  and public_available_at is not null
  and public_available_at <= now()
  and source_generated_at >= now() - interval '90 seconds';

create view public.public_recent_results
with (security_invoker = true) as
select
  id,
  symbol,
  side,
  closed_at,
  realized_r,
  exit_reason
from public.signals
where status = 'closed';

create view public.public_feed_status
with (security_invoker = true) as
select
  count(id) filter (
    where status = 'active'
      and public_available_at is not null
      and public_available_at <= now()
  )::integer as visible_active_count,
  max(source_generated_at) filter (
    where status = 'active'
      and public_available_at is not null
      and public_available_at <= now()
  ) as latest_active_source_generated_at,
  max(updated_at) filter (
    where status = 'active'
      and public_available_at is not null
      and public_available_at <= now()
  ) as latest_replica_updated_at,
  case
    when count(id) filter (
      where status = 'active'
        and public_available_at is not null
        and public_available_at <= now()
    ) = 0 then 'idle'
    when max(source_generated_at) filter (
      where status = 'active'
        and public_available_at is not null
        and public_available_at <= now()
    ) >= now() - interval '90 seconds' then 'fresh'
    else 'stale'
  end as state
from public.signals;

alter table public.signals enable row level security;

drop policy if exists "public can read available signals" on public.signals;
drop policy if exists "public can read delayed or terminal signals" on public.signals;
create policy "public can read delayed or terminal signals"
on public.signals
for select
to anon
using (
  status in ('closed', 'expired')
  or (
    public_available_at is not null
    and public_available_at <= now()
  )
);

revoke all on table public.signals from public, anon, authenticated;
grant select (
  id,
  symbol,
  side,
  status,
  published_at,
  public_available_at,
  mark,
  current_r,
  peak_r,
  realized_r,
  closed_at,
  exit_reason,
  source_generated_at,
  updated_at
) on table public.signals to anon;

revoke all on table public.signal_targets from public, anon, authenticated;
revoke all on table public.signal_lifecycle from public, anon, authenticated;

revoke all on table public.public_live_signals from public, anon, authenticated;
revoke all on table public.public_recent_results from public, anon, authenticated;
revoke all on table public.public_feed_status from public, anon, authenticated;
grant select on table public.public_live_signals to anon;
grant select on table public.public_recent_results to anon;
grant select on table public.public_feed_status to anon;
