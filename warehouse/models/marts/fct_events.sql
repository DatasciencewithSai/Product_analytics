{{ config(
    materialized='incremental',
    incremental_strategy='append',
    pre_hook=["{{ find_rebuild_windows('session_started_at') }}", "{{ delete_rebuild_windows('event_ts') }}"]
) }}
-- One row per event, with the person known where possible. Employees are removed.
-- Rewrites only the sessions that new events can change: see macros/rebuild_windows.sql.
with identified as (
    select
        e.* exclude (user_id, dedupe_key),
        coalesce(e.user_id, d.user_id) as user_id,
        e.user_id is null and d.user_id is not null as stitched
    from {{ ref('int_events_deduped') }} as e
    {% if is_incremental() %}
    inner join {{ this.identifier }}_windows as w on w.device_id = e.device_id and e.event_ts >= w.from_ts
    {% endif %}
    left join {{ ref('int_device_users') }} as d on d.device_id = e.device_id
),

gaps as (
    select
        i.*,
        i.event_ts::date as event_date,
        coalesce(
            i.event_ts - lag(i.event_ts) over (partition by i.device_id order by i.event_ts, i.event_id)
            > interval '{{ var("session_gap_minutes") }} minutes',
            true
        ) as starts_session
    from identified as i
    left join {{ ref('stg_accounts') }} as a using (user_id)
    where not coalesce(a.is_internal, false)
),

sessions as (
    select
        * exclude (starts_session),
        max(case when starts_session then event_ts end) over (
            partition by device_id order by event_ts, event_id rows unbounded preceding
        ) as session_started_at
    from gaps
)

-- Named by when it started, not by counting, so a session keeps its name when an older one changes.
select *, device_id || '-' || epoch_ms(session_started_at) as session_id
from sessions
