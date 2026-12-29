-- This week = last week + new + returned - lost, for every platform and week.
with w as (
    select *, lag(active_users, 1, 0) over (partition by signup_platform order by week) as previous
    from {{ ref('rpt_weekly_growth') }}
)
select * from w
where active_users <> previous + new_users + returned_users - lost_users
    or active_users <> new_users + kept_users + returned_users
