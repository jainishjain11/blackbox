-- question_id: C10_review_by_delay_band
-- title: Review score by delivery timing
-- description: Mean latest review score and share of 1-2 scores by timing band.
-- visualization: bar
-- variables: start_date, end_date, customer_state
-- metrics: -
-- sources: marts.mart_order_performance
-- evidence_class: observed
-- caveats: ASSOCIATION, NOT CAUSATION: late orders may differ in product, route or customer. Reviews can precede delivery.
select case when delay_days <= 0 then '1: on time or early' when delay_days <= 7 then '2: 1-7 days late' else '3: 8+ days late' end as timing_band,
       count(*) as eligible_orders, count(latest_review_score) as reviewed_orders,
       round(avg(latest_review_score), 3) as mean_review_score,
       round(100.0 * count(*) filter (where latest_review_score <= 2) / nullif(count(latest_review_score), 0), 2) as pct_low_scores_1_2
from marts.mart_order_performance
where on_time_eligible
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by 1
order by 1
