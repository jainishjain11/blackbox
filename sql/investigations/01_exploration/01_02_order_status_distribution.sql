-- id: 01_02_order_status_distribution
-- title: Order status distribution
-- business_question: How are orders distributed across lifecycle statuses?
-- why_it_matters: Defines the denominators for cancellation and delivery analysis; shows how dominant 'delivered' is.
-- grain: one row per order_status
-- metrics: orders, share of all orders (%), cumulative share
-- denominators: all orders (any status)
-- assumptions: order_status values are as recorded in the source (verified: eight values).
-- caveats: a status is the latest recorded state, not a history; non-delivered statuses may simply be unfinished at extract time.
-- evidence_class: observed
-- depends_on: staging.stg_orders
select
    order_status,
    count(*)                                                        as orders,
    round(100.0 * count(*) / sum(count(*)) over (), 3)              as pct_of_orders,
    round(100.0 * sum(count(*)) over (order by count(*) desc) / sum(count(*)) over (), 3) as cumulative_pct
from staging.stg_orders
group by order_status
order by orders desc
