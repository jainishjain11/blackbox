{#- GRAIN: one row per (category_en, order_id): an order with items from two categories appears once in each. -#}
select
    e.category_en, e.order_id,
    count(*)              as n_items,
    sum(e.price)          as items_value,
    sum(e.freight_value)  as freight_value,
    e.order_status, e.is_delivered_status, e.on_time_eligible, e.is_late,
    r.latest_review_score
from {{ ref('int_order_item_enriched') }} e
left join {{ ref('int_order_review_summary') }} r on r.order_id = e.order_id
group by e.category_en, e.order_id, e.order_status, e.is_delivered_status, e.on_time_eligible, e.is_late, r.latest_review_score
