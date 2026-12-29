-- Growth accounting: why weekly active users moved. active = previous + new + returned - lost.
with weeks as (
    select distinct
        d.user_id,
        u.signup_platform,
        date_trunc('week', d.activity_date)::date as week
    from {{ ref('fct_user_days') }} as d
    inner join {{ ref('dim_users') }} as u using (user_id)
    where d.is_active
),

spans as (
    select
        *,
        lag(week) over w as previous_active_week,
        lead(week) over w as next_active_week
    from weeks
    window w as (partition by user_id order by week)
),

changes as (
    select
        week,
        signup_platform,
        1 as active,
        (previous_active_week is null)::int as new,
        (previous_active_week = week - 7)::int as kept,
        (previous_active_week < week - 7)::int as returned,
        0 as lost
    from spans
    union all
    select week + 7, signup_platform, 0, 0, 0, 0, 1
    from spans
    where next_active_week is distinct from week + 7
        and week + 7 <= (select max(week) from weeks)
)

select
    week,
    signup_platform,
    sum(active)::int as active_users,
    sum(new)::int as new_users,
    sum(coalesce(kept, 0))::int as kept_users,
    sum(coalesce(returned, 0))::int as returned_users,
    sum(lost)::int as lost_users
from changes
group by week, signup_platform
