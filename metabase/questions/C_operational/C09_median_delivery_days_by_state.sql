-- question_id: C09_median_delivery_days_by_state
-- title: Median delivery time by customer state (days)
-- description: Median days from purchase to delivery, by customer state.
-- visualization: bar
-- variables: start_date, end_date, min_orders
-- metrics: -
-- sources: marts.mart_order_performance
-- evidence_class: observed
-- caveats: Only delivered orders with a usable delivery timestamp. Median, so a few extreme orders do not dominate; states with few orders are noisy.
select customer_state, count(*) as eligible_orders, round((percentile_cont(0.5) within group (order by delivery_days))::numeric, 1) as median_delivery_days
from marts.mart_order_performance
where on_time_eligible and delivery_days is not null
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
group by customer_state
[[having count(*) >= {{min_orders}}]]
order by median_delivery_days desc
