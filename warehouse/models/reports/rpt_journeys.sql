-- What people do inside a session since launch: the first four different steps, as from -> to counts.
{% for n in range(1, 4) %}
select
    {{ n }} as step,
    step_{{ n }} as from_step,
    coalesce(step_{{ n + 1 }}, 'end') as to_step,
    count(*) as sessions
from {{ ref('fct_sessions') }}
where session_date >= date '{{ var("launch_date") }}'
    and user_id is not null
    and step_{{ n }} is not null
group by all
{% if not loop.last %}union all{% endif %}
{% endfor %}
