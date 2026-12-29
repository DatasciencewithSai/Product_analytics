select user_id, changed_at, status, plan, mrr::decimal(10, 2) as mrr
from {{ source('raw', 'subscription_changes') }}
