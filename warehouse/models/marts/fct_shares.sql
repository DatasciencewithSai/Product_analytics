-- One row per invite. The backend says what was sent and accepted. Client events add the steps between.
with steps as (
    select
        share_id,
        min(event_ts) filter (event_name = 'invite_opened') as opened_at,
        min(event_ts) filter (event_name = 'signup_started') as signup_started_at,
        bool_or(event_name = 'invite_sent') as send_was_tracked,
        min(event_ts) filter (event_name = 'invite_accepted') as accept_tracked_at
    from {{ ref('fct_events') }}
    where share_id is not null
    group by share_id
),

-- Someone who opens the invite signed in already has the app.
opener as (
    select e.share_id, bool_or(raw.user_id is not null) as opener_had_account
    from {{ ref('fct_events') }} as e
    inner join {{ ref('int_events_deduped') }} as raw using (event_id)
    where e.event_name = 'invite_opened'
    group by e.share_id
)

select
    s.*,
    s.sent_at::date as sent_date,
    s.accepted_at is not null as is_accepted,
    -- Give every invite the same 7 days, so recent weeks don't look worse than old ones.
    coalesce(s.accepted_at < s.sent_at + interval 7 days, false) as accepted_in_7_days,
    s.sent_at::date + 7 <= (select max(event_date) from {{ ref('fct_events') }}) as window_complete,
    steps.opened_at,
    steps.signup_started_at,
    steps.accept_tracked_at,
    coalesce(steps.send_was_tracked, false) as send_was_tracked,
    opener.opener_had_account
from {{ ref('stg_shares') }} as s
left join steps using (share_id)
left join opener using (share_id)
