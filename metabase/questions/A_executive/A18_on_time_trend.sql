-- question_id: A18_on_time_trend
-- title: On-time delivery rate by month (%)
-- description: On-time share of eligible delivered orders, by purchase month.
-- visualization: line
-- variables: start_date, end_date, customer_state
-- metrics: M_ON_TIME_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Late deliveries cluster in particular months; the data does not explain why.
select purchase_month,
       round(100.0 * (sum(on_time_eligible_orders) - sum(late_orders)) / nullif(sum(on_time_eligible_orders), 0), 2) as on_time_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
