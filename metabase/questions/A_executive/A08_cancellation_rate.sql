-- question_id: A08_cancellation_rate
-- title: Cancellation rate (%)
-- description: Canceled orders over all orders.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_CANCEL_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: 'unavailable' is reported separately. A canceled order is not lost revenue.
select round(100.0 * sum(canceled_orders) / nullif(sum(orders), 0), 3) as cancellation_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
