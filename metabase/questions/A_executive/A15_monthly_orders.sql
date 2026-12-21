-- question_id: A15_monthly_orders
-- title: Monthly orders
-- description: Orders by purchase month.
-- visualization: bar
-- variables: start_date, end_date, customer_state
-- metrics: M_ORDERS
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: First and last months are sparse; do not read them as collapses.
select purchase_month, sum(orders) as orders
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
