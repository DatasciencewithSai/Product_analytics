-- The bridge must end at what current subscriptions are worth.
select b.end_mrr, s.mrr
from (select end_mrr from {{ ref('rpt_mrr') }} order by month desc limit 1) as b
cross join (select sum(mrr) as mrr from {{ ref('fct_subscriptions') }} where is_current) as s
where b.end_mrr <> s.mrr
