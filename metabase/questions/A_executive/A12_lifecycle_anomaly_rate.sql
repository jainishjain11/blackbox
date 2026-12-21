-- question_id: A12_lifecycle_anomaly_rate
-- title: Lifecycle-anomaly rate (%)
-- description: Orders whose timestamps contradict the lifecycle or their status, over all orders.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_LIFECYCLE_ANOMALY_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: A data-quality indicator. Durations for these orders are blanked in the marts; the cause is unknown.
select round(100.0 * sum(lifecycle_anomaly_orders) / nullif(sum(orders), 0), 3) as lifecycle_anomaly_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
