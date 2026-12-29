-- Monthly recurring revenue bridge: end = start + new + expansion - contraction - churn.
with changes as (
    select
        date_trunc('month', valid_from)::date as month,
        case
            when previous_mrr = 0 and mrr > 0 then 'new'
            when mrr = 0 and previous_mrr > 0 then 'churned'
            when mrr > previous_mrr then 'expansion'
            when mrr < previous_mrr then 'contraction'
        end as kind,
        mrr - previous_mrr as change
    from {{ ref('fct_subscriptions') }}
),

months as (
    select
        month,
        coalesce(sum(change) filter (kind = 'new'), 0) as new_mrr,
        coalesce(sum(change) filter (kind = 'expansion'), 0) as expansion_mrr,
        coalesce(sum(change) filter (kind = 'contraction'), 0) as contraction_mrr,
        coalesce(sum(change) filter (kind = 'churned'), 0) as churned_mrr
    from changes
    group by month
)

select
    *,
    sum(new_mrr + expansion_mrr + contraction_mrr + churned_mrr) over (order by month) as end_mrr
from months
