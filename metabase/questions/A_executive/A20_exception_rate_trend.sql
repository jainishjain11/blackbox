-- question_id: A20_exception_rate_trend
-- title: Reconciliation exception rate by month (%)
-- description: Share of comparable orders that are overpaid or underpaid, by month.
-- visualization: line
-- variables: start_date, end_date, customer_state
-- metrics: M_EXCEPTION_ORDERS
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Observed discrepancy rate, not a loss rate. The denominator is comparable orders only.
select purchase_month, sum(overpaid_orders + underpaid_orders) as exception_orders, sum(reconcilable_orders) as reconcilable_orders,
       round(100.0 * sum(overpaid_orders + underpaid_orders) / nullif(sum(reconcilable_orders), 0), 3) as exception_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
