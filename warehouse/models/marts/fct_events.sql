-- One row per event, with the person known where possible. Employees are removed.
with identified as (
    select
        e.* exclude (user_id, dedupe_key),
        coalesce(e.user_id, d.user_id) as user_id,
        e.user_id is null and d.user_id is not null as stitched
    from {{ ref('int_events_deduped') }} as e
    left join {{ ref('int_device_users') }} as d using (device_id)
),

gaps as (
    select
        i.*,
        i.event_ts::date as event_date,
        coalesce(
            i.event_ts - lag(i.event_ts) over (partition by i.device_id order by i.event_ts, i.event_id)
            > interval '{{ var("session_gap_minutes") }} minutes',
            true
        ) as starts_session
    from identified as i
    left join {{ ref('stg_accounts') }} as a using (user_id)
    where not coalesce(a.is_internal, false)
)

select
    * exclude (starts_session),
    device_id || '-' || sum(starts_session::int) over (
        partition by device_id order by event_ts, event_id rows unbounded preceding
    ) as session_id
from gaps
