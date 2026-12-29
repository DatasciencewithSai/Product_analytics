-- What people do inside a session since launch: the first four different steps, as from -> to counts.
select
    s.step::int as step,
    first_steps[s.step] as from_step,
    coalesce(first_steps[s.step + 1], 'end') as to_step,
    count(*) as sessions
from {{ ref('fct_sessions') }}
cross join generate_series(1, 3) as s(step)
where session_date >= date '{{ var("launch_date") }}'
    and user_id is not null
    and len(first_steps) >= s.step
group by all
