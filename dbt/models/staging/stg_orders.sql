{#- Types the order header and derives lifecycle FLAGS. Source values are never repaired: when the data
    contradicts the lifecycle (verified on the inspected copy), the row is kept and flagged. -#}
with typed as (
    select
        order_id,
        customer_id,
        order_status,
        order_purchase_timestamp::timestamp          as purchase_ts,
        order_approved_at::timestamp                 as approved_ts,
        order_delivered_carrier_date::timestamp      as carrier_ts,
        order_delivered_customer_date::timestamp     as delivered_ts,
        order_estimated_delivery_date::timestamp     as estimated_delivery_ts
    from {{ source('raw', 'olist_orders') }}
)
select
    *,
    date_trunc('month', purchase_ts)::date                         as purchase_month,
    order_status = 'canceled'                                      as is_canceled,
    order_status = 'unavailable'                                   as is_unavailable,
    order_status = 'delivered'                                     as is_delivered_status,
    coalesce(approved_ts < purchase_ts, false)                     as flag_approved_before_purchase,
    coalesce(carrier_ts < approved_ts, false)                      as flag_carrier_before_approval,
    coalesce(carrier_ts < purchase_ts, false)                      as flag_carrier_before_purchase,
    coalesce(delivered_ts < carrier_ts, false)                     as flag_delivery_before_carrier,
    coalesce(delivered_ts < purchase_ts, false)                    as flag_delivery_before_purchase,
    (order_status = 'delivered' and delivered_ts is null)          as flag_delivered_status_without_delivery_ts,
    (order_status <> 'delivered' and delivered_ts is not null)     as flag_delivery_ts_without_delivered_status,
    (   coalesce(approved_ts < purchase_ts, false) or coalesce(carrier_ts < approved_ts, false)
     or coalesce(carrier_ts < purchase_ts, false) or coalesce(delivered_ts < carrier_ts, false)
     or coalesce(delivered_ts < purchase_ts, false)
     or (order_status = 'delivered' and delivered_ts is null)
     or (order_status <> 'delivered' and delivered_ts is not null)
    )                                                              as has_lifecycle_anomaly
from typed
