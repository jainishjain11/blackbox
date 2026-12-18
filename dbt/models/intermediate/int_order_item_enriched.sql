{#- GRAIN: one row per order item (order_id, order_item_id). Joins are all many-to-one (item -> order/product/seller/customer),
    so the row count must equal stg_order_items (asserted by a dbt test). LEFT joins so a missing parent shows up as NULL instead
    of silently dropping money. -#}
select
    i.order_id, i.order_item_id, i.product_id, i.seller_id, i.price, i.freight_value, i.item_total,
    o.order_status, o.purchase_ts, o.purchase_month, o.is_canceled, o.is_unavailable, o.is_delivered_status,
    d.on_time_eligible, d.is_late, d.delay_days,
    p.category_en, p.is_category_missing, p.weight_g,
    s.state as seller_state,
    c.state as customer_state, c.customer_unique_id
from {{ ref('stg_order_items') }} i
left join {{ ref('stg_orders') }}        o on o.order_id = i.order_id
left join {{ ref('int_order_delivery') }} d on d.order_id = i.order_id
left join {{ ref('stg_products') }}      p on p.product_id = i.product_id
left join {{ ref('stg_sellers') }}       s on s.seller_id = i.seller_id
left join {{ ref('stg_customers') }}     c on c.customer_id = o.customer_id
