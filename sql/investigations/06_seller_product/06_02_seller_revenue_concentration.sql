-- id: 06_02_seller_revenue_concentration
-- title: Concentration of item value across sellers
-- business_question: How concentrated is item value among the top sellers?
-- why_it_matters: High concentration raises dependence and impact risk if a few sellers underperform.
-- grain: one row per top-seller cutoff (1%, 5%, 10%, 20%, 50% of sellers)
-- metrics: sellers in the group, share of total item value (%)
-- denominators: total item value across all sellers (price only, freight excluded)
-- assumptions: item value attributed to the seller on the item row.
-- caveats: marketplace GMV-like measure, not Olist revenue; sellers with no item value cannot exist here.
-- methodology: Rank sellers by item value and accumulate shares at top-1/5/10/20/50% cutoffs.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Not applicable: aggregate result (no individual records).
-- next_step: Assess dependence on the top sellers' performance using the seller scorecards.
-- evidence_class: observed
-- depends_on: marts.mart_seller_performance
with ranked as (
    select seller_id, items_value,
           row_number() over (order by items_value desc, seller_id) as rn,
           count(*) over ()                                            as n_sellers,
           sum(items_value) over (order by items_value desc, seller_id rows between unbounded preceding and current row) as cum_value,
           sum(items_value) over ()                                    as total_value
    from marts.mart_seller_performance
)
select p.cutoff_pct as top_pct_of_sellers,
       max(rn) filter (where rn <= ceil(n_sellers * p.cutoff_pct / 100.0))                    as sellers_in_group,
       max(n_sellers)                                                                          as total_sellers,
       round(100.0 * max(cum_value) filter (where rn <= ceil(n_sellers * p.cutoff_pct / 100.0)) / max(total_value), 2) as pct_of_item_value
from ranked cross join (values (1), (5), (10), (20), (50)) as p(cutoff_pct)
group by p.cutoff_pct
order by p.cutoff_pct
