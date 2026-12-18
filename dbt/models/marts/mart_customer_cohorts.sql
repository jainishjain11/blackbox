{#- GRAIN: (cohort_month, months_since_first). A customer is a customer_unique_id (customer_id is order-scoped). Only
    orders that were not canceled/unavailable count as purchases. Retention = customers active that month / cohort size.
    Orders without item rows (e.g. some 'created' orders) still count if their status is not canceled/unavailable. -#}
with purchases as (
    select c.customer_unique_id, date_trunc('month', o.purchase_ts)::date as order_month
    from {{ ref('stg_orders') }} o
    join {{ ref('stg_customers') }} c on c.customer_id = o.customer_id
    where o.order_status not in ('canceled', 'unavailable')
),
first_orders as (select customer_unique_id, min(order_month) as cohort_month from purchases group by 1),
activity as (
    select distinct p.customer_unique_id, f.cohort_month,
        ((extract(year from p.order_month) - extract(year from f.cohort_month)) * 12
         + extract(month from p.order_month) - extract(month from f.cohort_month))::int as months_since_first
    from purchases p join first_orders f using (customer_unique_id)
),
sizes as (select cohort_month, count(*) as cohort_size from first_orders group by 1)
select a.cohort_month, a.months_since_first, count(*) as active_customers, s.cohort_size,
       round(100.0 * count(*) / s.cohort_size, 3) as retention_pct
from activity a join sizes s using (cohort_month)
group by a.cohort_month, a.months_since_first, s.cohort_size
