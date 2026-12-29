-- Subscription history (a type 2 slowly changing dimension): one row per state, with when it held.
select
    user_id || '-' || row_number() over w as subscription_state_id,
    user_id,
    status,
    plan,
    mrr,
    changed_at as valid_from,
    coalesce(lead(changed_at) over w, timestamp '9999-12-31') as valid_to,
    coalesce(lag(mrr) over w, 0) as previous_mrr,
    lead(changed_at) over w is null as is_current
from {{ ref('stg_subscription_changes') }}
inner join {{ ref('dim_users') }} using (user_id)
window w as (partition by user_id order by changed_at)
