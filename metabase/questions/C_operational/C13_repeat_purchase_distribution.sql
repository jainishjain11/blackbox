-- question_id: C13_repeat_purchase_distribution
-- title: How many orders do customers place?
-- description: Customers by number of non-canceled, non-unavailable orders.
-- visualization: bar
-- variables: 
-- metrics: -
-- sources: staging.stg_orders, staging.stg_customers
-- evidence_class: observed
-- caveats: Bounded observation window: recent first-time buyers have had little time to return. Not filtered by date.
with p as (
  select c.customer_unique_id, count(*) as n_orders
  from staging.stg_orders o join staging.stg_customers c using (customer_id)
  where o.order_status not in ('canceled', 'unavailable')
  group by c.customer_unique_id
)
select case when n_orders = 1 then '1 order' when n_orders = 2 then '2 orders' else '3+ orders' end as order_count_band,
       count(*) as customers, round(100.0 * count(*) / sum(count(*)) over (), 3) as pct_of_customers
from p group by 1 order by 1
