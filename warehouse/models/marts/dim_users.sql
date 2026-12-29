-- One row per customer. Accounts come from the backend, so this is complete even where events are not.
with activity as (
    select
        a.user_id,
        count(*) filter (
            d.is_active and d.activity_date < a.signup_date + {{ var('activation_days') }}
        ) as active_days_first_week
    from {{ ref('stg_accounts') }} as a
    inner join {{ ref('fct_user_days') }} as d using (user_id)
    group by a.user_id
),

sharing as (
    select user_id, min(joined_at) as first_shared_list_at
    from (
        select inviter_user_id as user_id, accepted_at as joined_at from {{ ref('stg_shares') }}
        union all
        select invitee_user_id, accepted_at from {{ ref('stg_shares') }}
    )
    where joined_at is not null
    group by user_id
),

horizon as (select max(event_date) as last_date from {{ ref('fct_events') }})

select
    a.* exclude (is_internal),
    -- No events at all means the client is blocked, not that the person did nothing.
    activity.user_id is not null as is_tracked,
    a.signup_date + {{ var('activation_days') - 1 }} <= horizon.last_date as first_week_complete,
    coalesce(activity.active_days_first_week, 0) >= {{ var('activation_active_days') }} as is_activated,
    sharing.first_shared_list_at
from {{ ref('stg_accounts') }} as a
cross join horizon
left join activity using (user_id)
left join sharing using (user_id)
where not a.is_internal
