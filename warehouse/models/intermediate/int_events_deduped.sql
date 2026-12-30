{{ config(materialized='incremental', incremental_strategy='append') }}
-- One row per thing that happened. The first delivery wins.
-- dedupe_key comes from the tracking plan: event_id for most events (catches network retries),
-- share_id where the plan says unique_per (catches a client that fires twice with new ids).
-- Batches load in order, so skipping keys already here gives the same rows as a full refresh.
select new.*
from {{ ref('stg_events') }} as new
{% if is_incremental() %}
where new.batch_id > (select max(batch_id) from {{ this }})
  and not exists (select 1 from {{ this }} as seen where seen.dedupe_key = new.dedupe_key)
{% endif %}
qualify row_number() over (partition by new.dedupe_key order by new.batch_id, new.received_ts, new.event_id) = 1
