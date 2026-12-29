{#
  Incremental sessions, in two steps that run just before the model.

  A new event can change more than itself: a late one can join two sessions into one, and a signup
  gives a name to everything the device did before. So for each device with news, find the time from
  which its rows can change, delete them from there, and let the model write them again.

  - Normally that is the start of the session the earliest new event could belong to.
  - For a device that just got a user, it is the beginning.

  Each table keeps its own mark (its latest received_date), so a run that fails halfway is caught up
  by the next one.
#}
{% macro find_rebuild_windows(session_start) %}
{% if is_incremental() %}
create or replace temp table {{ this.identifier }}_windows as
with mark as (select max(received_date) as last_date from {{ this }}),

news as (
    select device_id, min(event_ts) as first_new_ts
    from {{ ref('int_events_deduped') }}
    where received_date > (select last_date from mark)
    group by device_id
),

new_users as (
    select device_id
    from {{ ref('int_device_users') }}
    where received_date > (select last_date from mark)
),

session_starts as (
    select t.device_id, max(t.{{ session_start }}) as started_at
    from {{ this }} as t
    inner join news using (device_id)
    where t.{{ session_start }} <= news.first_new_ts
    group by t.device_id
)

select
    news.device_id,
    case
        when new_users.device_id is null then coalesce(s.started_at, timestamp '1900-01-01')
        else timestamp '1900-01-01'
    end as from_ts
from news
left join session_starts as s using (device_id)
left join new_users using (device_id)
{% else %}
select 1
{% endif %}
{% endmacro %}

{% macro delete_rebuild_windows(ts) %}
{% if is_incremental() %}
delete from {{ this }} as t
using {{ this.identifier }}_windows as w
where t.device_id = w.device_id and t.{{ ts }} >= w.from_ts
{% else %}
select 1
{% endif %}
{% endmacro %}
