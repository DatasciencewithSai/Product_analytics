-- Joins what a device did before signup to the person who then signed up on it.
select device_id, arg_min(user_id, event_ts) as user_id
from {{ ref('int_events_deduped') }}
where user_id is not null
group by device_id
