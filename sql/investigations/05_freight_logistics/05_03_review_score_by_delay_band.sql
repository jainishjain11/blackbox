-- id: 05_03_review_score_by_delay_band
-- title: Review score by delivery timing
-- business_question: Do late deliveries receive lower review scores?
-- why_it_matters: Quantifies the satisfaction cost of lateness and supports prioritising logistics fixes.
-- grain: one row per timing band
-- metrics: eligible orders, reviewed orders, mean latest review score, share of reviewed orders scoring 1-2
-- denominators: reviewed orders in the band (each order has one 'latest' review score; orders with several reviews use the most recently created)
-- assumptions: latest review per order is representative.
-- caveats: ASSOCIATION, not causation: late orders may differ in product, route and customer; reviews can be created before delivery.
-- methodology: Mean latest review score and share of scores 1-2 by delivery-timing band.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Late-delivered orders with low review scores.
-- next_step: Control for category and route before attributing lower scores to lateness.
-- evidence_class: observed
-- depends_on: marts.mart_order_performance
select
    case when delay_days <= 0 then '1: on time or early' when delay_days <= 7 then '2: 1-7 days late' else '3: 8+ days late' end as timing_band,
    count(*)                                                   as eligible_orders,
    count(latest_review_score)                                 as reviewed_orders,
    round(avg(latest_review_score), 3)                         as mean_review_score,
    round(100.0 * count(*) filter (where latest_review_score <= 2) / nullif(count(latest_review_score), 0), 2) as pct_low_scores_1_2
from marts.mart_order_performance
where on_time_eligible
group by 1
order by 1
