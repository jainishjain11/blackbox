{#- SIMULATION ONLY (synthetic ledger; never Olist observations).
    GRAIN: one row per synthetic order. Payments, settlements and refunds are each aggregated to order grain BEFORE
    joining, so the one-to-many tables cannot multiply amounts. All amounts are exact NUMERIC. -#}
with pay as (
    select order_id, sum(amount) as paid_amount from {{ source('simulation', 'sim_payments') }} group by order_id
), settle as (
    select order_id, count(*) as n_settlement_rows, count(distinct settlement_id) as n_settlement_ids, sum(net_amount) as settled_net_amount
    from {{ source('simulation', 'sim_settlements') }} group by order_id
), refund as (
    select order_id, count(*) as n_refunds, sum(refund_amount) as refunded_amount
    from {{ source('simulation', 'sim_refunds') }} group by order_id
)
select
    o.order_id, o.order_date, o.category, o.channel, o.status,
    o.list_price, o.discount_rate, o.discount_amount, o.net_amount, o.shipping_amount,
    o.net_amount + o.shipping_amount                  as charged_amount,
    o.cost_amount,
    o.net_amount - o.cost_amount                      as margin_amount,
    coalesce(pay.paid_amount, 0)                      as paid_amount,
    coalesce(settle.n_settlement_rows, 0)             as n_settlement_rows,
    coalesce(settle.n_settlement_ids, 0)              as n_distinct_settlement_ids,
    coalesce(settle.settled_net_amount, 0)            as settled_net_amount,
    coalesce(refund.n_refunds, 0)                     as n_refunds,
    coalesce(refund.refunded_amount, 0)               as refunded_amount,
    coalesce(refund.refunded_amount, 0) > o.net_amount + o.shipping_amount as is_over_refunded,
    (o.status = 'paid' and settle.order_id is null)   as has_no_settlement_row,
    coalesce(settle.n_settlement_rows, 0) > coalesce(settle.n_settlement_ids, 0) as has_repeated_settlement_id,
    o.net_amount < o.cost_amount                      as is_negative_margin
from {{ source('simulation', 'sim_orders') }} o
left join pay    using (order_id)
left join settle using (order_id)
left join refund using (order_id)
