-- One row per person per day they did anything. Active means they added an item, the core action.
select
    user_id,
    event_date as activity_date,
    bool_or(event_name = 'items_added') as is_active,
    count(distinct session_id) as sessions,
    coalesce(sum(item_count), 0) as items_added,
    count(*) filter (event_name = 'paywall_viewed') as paywall_views,
    count(*) filter (event_name = 'share_tapped') as share_taps,
    count(*) filter (event_name = 'invite_sent') as invites_sent
from {{ ref('fct_events') }}
where user_id is not null
group by user_id, event_date
