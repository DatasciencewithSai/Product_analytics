-- depends_on: {{ ref('int_events_deduped') }}
-- depends_on: {{ ref('int_device_users') }}
{{ config(
    materialized='incremental',
    incremental_strategy='append',
    pre_hook=["{{ find_rebuild_windows('started_at') }}", "{{ delete_rebuild_windows('started_at') }}"]
) }}
-- One row per session: a run of events on one device with no gap over 30 minutes.
with events as (
    select
        e.*,
        e.event_name is distinct from lag(e.event_name) over (
            partition by e.session_id order by e.event_ts, e.event_id
        ) as is_new_step
    from {{ ref('fct_events') }} as e
    {% if is_incremental() %}
    inner join {{ this.identifier }}_windows as w
        on w.device_id = e.device_id and e.session_started_at >= w.from_ts
    {% endif %}
)

select
    session_id,
    any_value(device_id) as device_id,
    max(user_id) as user_id,
    any_value(platform) as platform,
    min(event_ts) as started_at,
    min(event_date) as session_date,
    epoch(max(event_ts) - min(event_ts)) as seconds,
    count(*) as events,
    coalesce(sum(item_count), 0) as items_added,
    (list(event_name order by event_ts, event_id) filter (is_new_step))[1:4] as first_steps,
    max(received_date) as received_date
from events
group by session_id
