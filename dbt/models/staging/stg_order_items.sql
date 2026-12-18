select
    order_id,
    order_item_id::int                  as order_item_id,
    product_id,
    seller_id,
    shipping_limit_date::timestamp      as shipping_limit_ts,
    price::numeric                      as price,
    freight_value::numeric              as freight_value,
    price::numeric + freight_value::numeric as item_total
from {{ source('raw', 'olist_order_items') }}
