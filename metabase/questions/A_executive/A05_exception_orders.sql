-- question_id: A05_exception_orders
-- title: Reconciliation exceptions (orders)
-- description: Comparable orders paid more or less than item price + freight beyond 0.01 BRL.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_EXCEPTION_ORDERS
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: An exception is a lead to investigate, not a confirmed loss.
select sum(overpaid_orders + underpaid_orders) as exception_orders
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
