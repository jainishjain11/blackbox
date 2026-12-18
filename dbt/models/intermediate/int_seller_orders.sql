{#- GRAIN: one row per (seller_id, order_id). An order can involve several sellers; it is attributed to EACH of them
    (so order counts summed across sellers exceed the number of orders). Order-level facts (status, lateness, review) are
    attached to every seller on the order. -#}
select
    e.seller_id, e.order_id,
    count(*)            as n_items,
    sum(e.price)        as items_value,
    sum(e.freight_value) as freight_value,
    e.order_status, e.is_delivered_status, e.on_time_eligible, e.is_late, e.customer_state, e.seller_state, e.purchase_month,
    r.latest_review_score
from {{ ref('int_order_item_enriched') }} e
left join {{ ref('int_order_review_summary') }} r on r.order_id = e.order_id
group by e.seller_id, e.order_id, e.order_status, e.is_delivered_status, e.on_time_eligible, e.is_late,
         e.customer_state, e.seller_state, e.purchase_month, r.latest_review_score
