{{ config(materialized='incremental', incremental_strategy='append') }}
-- Joins what a device did before signup to the person who then signed up on it.
-- The first user the server sees on a device wins, so a row never changes once written.
select
    device_id,
    arg_min(user_id, (batch_id, received_ts, event_id)) as user_id,
    min(batch_id) as batch_id
from {{ ref('int_events_deduped') }} as e
where user_id is not null
{% if is_incremental() %}
    and batch_id > (select max(batch_id) from {{ this }})
    and not exists (select 1 from {{ this }} as seen where seen.device_id = e.device_id)
{% endif %}
group by device_id
