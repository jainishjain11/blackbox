select 'item' as src, order_id from {{ ref('stg_order_items') }} where price <= 0 or freight_value < 0
union all select 'payment', order_id from {{ ref('stg_order_payments') }} where payment_value < 0
