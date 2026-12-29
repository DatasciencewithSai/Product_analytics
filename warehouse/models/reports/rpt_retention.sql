-- Retention by signup week and channel. Week 1 is days 7 to 13 after signup. Only full weeks count.
with last as (select max(activity_date) as d from {{ ref('fct_user_days') }}),

users as (
    select user_id, signup_date, channel, date_trunc('week', signup_date)::date as cohort_week
    from {{ ref('dim_users') }}
    where is_tracked
),

expected as (
    select u.cohort_week, u.channel, w.week_number::int as week_number, count(*) as users
    from users as u
    cross join last
    cross join generate_series(0, 25) as w(week_number)
    where u.signup_date + (w.week_number::int * 7) + 6 <= last.d
    group by all
),

seen as (
    select
        u.cohort_week,
        u.channel,
        floor(date_diff('day', u.signup_date, d.activity_date) / 7)::int as week_number,
        count(distinct user_id) as active_users
    from users as u
    inner join {{ ref('fct_user_days') }} as d using (user_id)
    cross join last
    where d.is_active
        and u.signup_date + (floor(date_diff('day', u.signup_date, d.activity_date) / 7)::int * 7) + 6
            <= last.d
    group by all
)

select e.*, coalesce(s.active_users, 0) as active_users
from expected as e
left join seen as s using (cohort_week, channel, week_number)
