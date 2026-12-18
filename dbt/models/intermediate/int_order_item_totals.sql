{#- GRAIN: one row per order that has at least one item row. Items are aggregated here, BEFORE any join to payments. -#}
select
    order_id,
    count(*)                         as n_items,
    count(distinct product_id)       as n_distinct_products,
    count(distinct seller_id)        as n_distinct_sellers,
    sum(price)                       as items_value,
    sum(freight_value)               as freight_value,
    sum(item_total)                  as expected_amount   -- items_value + freight_value
from {{ ref('stg_order_items') }}
group by order_id
