{#- GRAIN: (purchase_month, customer_state). Denominator = ALL orders in the cell (any status).
    A canceled order is not automatically lost revenue; many canceled orders have no item rows, so value is only known for part of them. -#}
select
    o.purchase_month, c.state as customer_state,
    count(*)                                                    as n_orders,
    count(*) filter (where o.is_canceled)                       as n_canceled,
    count(*) filter (where o.is_unavailable)                    as n_unavailable,
    count(*) filter (where o.is_delivered_status)               as n_delivered,
    count(*) filter (where o.is_canceled and r.has_items)       as n_canceled_with_items,
    round(100.0 * count(*) filter (where o.is_canceled) / count(*), 3)    as cancellation_rate_pct,
    round(100.0 * count(*) filter (where o.is_unavailable) / count(*), 3) as unavailable_rate_pct,
    count(*) >= {{ var('min_sample_orders') }}                  as is_sufficient_sample
from {{ ref('stg_orders') }} o
left join {{ ref('stg_customers') }} c on c.customer_id = o.customer_id
left join {{ ref('int_order_reconciliation') }} r on r.order_id = o.order_id
group by o.purchase_month, c.state
