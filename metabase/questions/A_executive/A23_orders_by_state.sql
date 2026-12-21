-- question_id: A23_orders_by_state
-- title: Orders by customer state (top 10)
-- description: Where orders come from.
-- visualization: row
-- variables: start_date, end_date
-- metrics: M_ORDERS
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Customer state, not seller state. Concentration in a few states is a feature of the data.
select customer_state, sum(orders) as orders
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
group by customer_state
order by orders desc
limit 10
