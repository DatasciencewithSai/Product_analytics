select user_id, activity_date from {{ ref('fct_user_days') }} group by all having count(*) > 1
