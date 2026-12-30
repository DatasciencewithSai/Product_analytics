-- depends_on: {{ ref('int_events_deduped') }}
-- depends_on: {{ ref('int_device_users') }}
{{ config(
    materialized='incremental',
    incremental_strategy='append',
    pre_hook=["{{ find_rebuild_windows('started_at') }}", "{{ delete_rebuild_windows('started_at') }}"]
) }}
-- One row per session: a run of events on one device with no gap over 30 minutes.
-- The first four different steps are plain columns, not a list, because DuckDB can't move lists to disk
-- when memory runs out. With 100 million events that is the difference between slow and failed.
with events as (
    select
        e.session_id,
        e.device_id,
        e.user_id,
        e.platform,
        e.session_started_at,
        e.event_ts,
        e.event_id,
        e.event_name,
        e.item_count,
        e.received_date,
        e.event_name is distinct from lag(e.event_name) over in_order as is_new_step
    from {{ ref('fct_events') }} as e
    {% if is_incremental() %}
    inner join {{ this.identifier }}_windows as w
        on w.device_id = e.device_id and e.session_started_at >= w.from_ts
    {% endif %}
    window in_order as (partition by e.session_id order by e.event_ts, e.event_id)
),

steps as (
    select
        * exclude (event_id, is_new_step),
        case when is_new_step then sum(is_new_step::int) over (
            partition by session_id order by event_ts, event_id rows unbounded preceding
        ) end as step
    from events
)

select
    session_id,
    device_id,
    max(user_id) as user_id,
    platform,
    session_started_at as started_at,
    session_started_at::date as session_date,
    epoch(max(event_ts) - session_started_at) as seconds,
    count(*) as events,
    coalesce(sum(item_count), 0) as items_added,
    {% for n in range(1, 5) %}
    max(case when step = {{ n }} then event_name end) as step_{{ n }},
    {% endfor %}
    max(received_date) as received_date
from steps
group by session_id, device_id, platform, session_started_at
