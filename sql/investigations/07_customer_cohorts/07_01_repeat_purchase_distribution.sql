-- id: 07_01_repeat_purchase_distribution
-- title: How many orders do customers place?
-- why_it_matters: Shows whether the marketplace is retention-driven or acquisition-driven.
-- business_question: What share of customers buys more than once?
-- grain: one row per order-count band
-- metrics: customers, share of customers, orders in the band
-- denominators: customers (customer_unique_id) with at least one non-canceled, non-unavailable order
-- assumptions: customer_unique_id identifies a person (customer_id is order-scoped); canceled/unavailable orders are not purchases.
-- caveats: the observation window is bounded, so recent first-time buyers have had little time to return.
-- methodology: Count non-canceled, non-unavailable orders per customer_unique_id and band them.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Not applicable: customer-level aggregate.
-- next_step: Compare with cohort retention (07_02).
-- evidence_class: observed
-- depends_on: staging.stg_orders, staging.stg_customers
with p as (
    select c.customer_unique_id, count(*) as n_orders
    from staging.stg_orders o join staging.stg_customers c using (customer_id)
    where o.order_status not in ('canceled', 'unavailable')
    group by c.customer_unique_id
)
select case when n_orders = 1 then '1 order' when n_orders = 2 then '2 orders' else '3+ orders' end as order_count_band,
       count(*)                                           as customers,
       round(100.0 * count(*) / sum(count(*)) over (), 3) as pct_of_customers,
       sum(n_orders)                                      as orders
from p group by 1 order by 1
