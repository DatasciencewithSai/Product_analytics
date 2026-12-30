-- depends_on: {{ ref('int_device_users') }}
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key=['user_id', 'activity_date']
) }}
-- One row per person per day they did anything. Active means they added an item, the core action.
-- A day is counted again when a new event lands on it, however late, or when a signup names its owner.
{% if is_incremental() %}
with mark as (select max(received_date) as last_date from {{ this }}),

changed as (
    select user_id, event_date
    from {{ ref('fct_events') }}
    where received_date > (select last_date from mark) and user_id is not null
    union
    select e.user_id, e.event_date
    from {{ ref('fct_events') }} as e
    inner join {{ ref('int_device_users') }} as d on d.device_id = e.device_id
    where d.received_date > (select last_date from mark) and e.user_id is not null
)

{% endif %}
select
    e.user_id,
    e.event_date as activity_date,
    bool_or(e.event_name = 'items_added') as is_active,
    count(distinct e.session_id) as sessions,
    coalesce(sum(e.item_count), 0) as items_added,
    count(*) filter (e.event_name = 'paywall_viewed') as paywall_views,
    count(*) filter (e.event_name = 'share_tapped') as share_taps,
    count(*) filter (e.event_name = 'invite_sent') as invites_sent,
    max(e.received_date) as received_date
from {{ ref('fct_events') }} as e
{% if is_incremental() %}
inner join changed as c on c.user_id = e.user_id and c.event_date = e.event_date
{% endif %}
where e.user_id is not null
group by e.user_id, e.event_date
