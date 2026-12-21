-- question_id: A17_cancellation_trend
-- title: Cancellation and unavailable rates by month (%)
-- description: Canceled and unavailable shares of orders, by purchase month.
-- visualization: line
-- variables: start_date, end_date, customer_state
-- metrics: M_CANCEL_RATE, M_UNAVAILABLE_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Small monthly denominators make early months noisy. Not a revenue-loss measure.
select purchase_month,
       round(100.0 * sum(canceled_orders) / nullif(sum(orders), 0), 3) as cancellation_rate_pct,
       round(100.0 * sum(unavailable_orders) / nullif(sum(orders), 0), 3) as unavailable_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
