-- One row per delivery. Corrects wrong device clocks: the gap between client_ts and sent_ts is
-- right even when the clock isn't, so count back from the time the server received it.
select
    event_id,
    dedupe_key,
    event_name,
    received_ts - (sent_ts - client_ts) as event_ts,
    received_ts,
    received_date,
    batch_id,
    corrected_by,
    abs(epoch(received_ts) - epoch(sent_ts)) > 3600 as clock_was_wrong,
    device_id,
    user_id,
    platform,
    app_version,
    json_extract_string(properties, '$.share_id') as share_id,
    try_cast(json_extract_string(properties, '$.item_count') as integer) as item_count
from {{ source('raw', 'events') }}
