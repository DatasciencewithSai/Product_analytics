-- What people do inside a session since launch: the first four different steps, as from -> to counts.
with ordered as (
    select
        session_id,
        event_ts,
        event_id,
        event_name,
        lag(event_name) over (partition by session_id order by event_ts, event_id) as previous
    from {{ ref('fct_events') }}
    where event_date >= date '{{ var("launch_date") }}' and user_id is not null
),

steps as (
    select
        session_id,
        event_name,
        row_number() over (partition by session_id order by event_ts, event_id) as step
    from ordered
    where event_name is distinct from previous
)

select
    a.step,
    a.event_name as from_step,
    coalesce(b.event_name, 'end') as to_step,
    count(*) as sessions
from steps as a
left join steps as b on a.session_id = b.session_id and b.step = a.step + 1
where a.step <= 3
group by all
