-- question_id: A01_total_orders
-- title: Total orders
-- description: Orders placed in the selected period and states (all statuses).
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_ORDERS
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Includes canceled and unavailable orders; the first and last months of the data are sparse.
select sum(orders) as orders
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
