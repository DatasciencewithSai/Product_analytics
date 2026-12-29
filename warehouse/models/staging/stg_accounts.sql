select user_id, created_at, created_at::date as signup_date, signup_platform, channel, country, is_internal
from {{ source('raw', 'accounts') }}
