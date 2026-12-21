-- question_id: A09_on_time_rate
-- title: On-time delivery rate (%)
-- description: Delivered orders arriving on or before the estimated date.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_ON_TIME_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Only delivered orders with a usable delivery timestamp are counted; compared with the estimate shown to the customer.
select round(100.0 * (sum(on_time_eligible_orders) - sum(late_orders)) / nullif(sum(on_time_eligible_orders), 0), 2) as on_time_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
