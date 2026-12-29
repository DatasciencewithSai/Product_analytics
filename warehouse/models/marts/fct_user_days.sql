-- depends_on: {{ ref('int_device_users') }}
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key=['user_id', 'activity_date']
) }}
-- One row per person per day they did anything. Active means they added an item, the core action.
-- A day is counted again when a new event lands on it, however late, or when a signup names its owner.
select
    user_id,
    event_date as activity_date,
    bool_or(event_name = 'items_added') as is_active,
    count(distinct session_id) as sessions,
    coalesce(sum(item_count), 0) as items_added,
    count(*) filter (event_name = 'paywall_viewed') as paywall_views,
    count(*) filter (event_name = 'share_tapped') as share_taps,
    count(*) filter (event_name = 'invite_sent') as invites_sent,
    max(received_date) as received_date
from {{ ref('fct_events') }}
where user_id is not null
{% if is_incremental() %}
    and (user_id, event_date) in (
        select e.user_id, e.event_date
        from {{ ref('fct_events') }} as e
        left join {{ ref('int_device_users') }} as d on d.device_id = e.device_id
        where greatest(e.received_date, d.received_date) > (select max(received_date) from {{ this }})
    )
{% endif %}
group by user_id, event_date
