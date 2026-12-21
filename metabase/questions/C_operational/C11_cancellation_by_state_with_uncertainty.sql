-- question_id: C11_cancellation_by_state_with_uncertainty
-- title: Cancellation rate by customer state with 95% interval
-- description: Cancellation rate per state and its Wilson 95% interval; compare the interval with the national rate.
-- visualization: table
-- variables: start_date, end_date, min_orders
-- metrics: M_CANCEL_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Many states are compared at once, so one or two 'different' states are expected by chance. A canceled order is not lost revenue. Interval assumes independent orders.
with s as (
  select customer_state, sum(orders) as n, sum(canceled_orders) as k,
         round(100.0 * sum(canceled_orders) / nullif(sum(orders), 0), 3) as cancellation_rate_pct
  from marts.mart_monthly_kpis
  where 1 = 1
    [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
    [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  group by customer_state
  [[having sum(orders) >= {{min_orders}}]]
), n as (select sum(k)::numeric / sum(n) as p_nat from s)
select s.customer_state, s.n as orders, s.k as canceled, s.cancellation_rate_pct, round(100 * n.p_nat, 3) as national_rate_pct,
       round(100 * ((s.k::numeric / s.n + 1.96 * 1.96 / (2 * s.n)) - 1.96 * sqrt((s.k::numeric / s.n) * (1 - s.k::numeric / s.n) / s.n + 1.96 * 1.96 / (4 * s.n * s.n))) / (1 + 1.96 * 1.96 / s.n), 3) as wilson_lower_pct,
       round(100 * ((s.k::numeric / s.n + 1.96 * 1.96 / (2 * s.n)) + 1.96 * sqrt((s.k::numeric / s.n) * (1 - s.k::numeric / s.n) / s.n + 1.96 * 1.96 / (4 * s.n * s.n))) / (1 + 1.96 * 1.96 / s.n), 3) as wilson_upper_pct
from s cross join n
order by s.cancellation_rate_pct desc
