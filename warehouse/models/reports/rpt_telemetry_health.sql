-- Invites by week and platform, counted three ways. The backend count is the truth.
with fired as (
    select
        date_trunc('week', event_ts)::date as week,
        platform,
        count(*) as raw_events
    from {{ ref('stg_events') }}
    where event_name = 'invite_sent'
    group by all
),

clean as (
    select date_trunc('week', event_ts)::date as week, platform, count(*) as clean_events
    from {{ ref('int_events_deduped') }}
    where event_name = 'invite_sent'
    group by all
),

backend as (
    select date_trunc('week', sent_at)::date as week, platform, count(*) as backend_invites
    from {{ ref('stg_shares') }}
    group by all
)

select
    week,
    platform,
    coalesce(raw_events, 0) as raw_events,
    coalesce(clean_events, 0) as clean_events,
    backend_invites
from backend
left join fired using (week, platform)
left join clean using (week, platform)
