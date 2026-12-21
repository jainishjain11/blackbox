-- question_id: C08_late_rate_by_state
-- title: Late-delivery rate by customer state (%)
-- description: Share of eligible delivered orders arriving after the estimated date, by state.
-- visualization: bar
-- variables: start_date, end_date, min_orders
-- metrics: M_LATE_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Descriptive geography, not a cause. States with few eligible orders are noisy; use the minimum-orders floor.
select customer_state, sum(on_time_eligible_orders) as eligible_orders,
       round(100.0 * sum(late_orders) / nullif(sum(on_time_eligible_orders), 0), 2) as late_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
group by customer_state
[[having sum(on_time_eligible_orders) >= {{min_orders}}]]
order by late_rate_pct desc
