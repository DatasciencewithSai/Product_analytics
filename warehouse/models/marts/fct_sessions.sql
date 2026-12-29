-- One row per session: a run of events on one device with no gap over 30 minutes.
select
    session_id,
    any_value(device_id) as device_id,
    max(user_id) as user_id,
    any_value(platform) as platform,
    min(event_ts) as started_at,
    min(event_date) as session_date,
    epoch(max(event_ts) - min(event_ts)) as seconds,
    count(*) as events,
    coalesce(sum(item_count), 0) as items_added
from {{ ref('fct_events') }}
group by session_id
