{#- GRAIN: one row per order. Fulfilment timing, lifecycle flags, value, reconciliation status and review in one place.
    Durations are NULL where the timestamps contradict the lifecycle (flags say why). -#}
select
    o.order_id, o.order_status, o.purchase_ts, o.purchase_month,
    c.state as customer_state, c.customer_unique_id,
    d.approval_hours, d.handoff_days, d.delivery_days, d.delay_days, d.on_time_eligible, d.is_late,
    o.has_lifecycle_anomaly, o.flag_approved_before_purchase, o.flag_carrier_before_approval, o.flag_carrier_before_purchase,
    o.flag_delivery_before_carrier, o.flag_delivery_before_purchase,
    o.flag_delivered_status_without_delivery_ts, o.flag_delivery_ts_without_delivered_status,
    r.reconciliation_status, r.has_items, r.has_payments, r.n_items, r.items_value, r.freight_value, r.total_paid,
    case when r.items_value > 0 then r.freight_value / r.items_value end as freight_to_item_value_ratio,
    rv.n_reviews, rv.latest_review_score
from {{ ref('stg_orders') }} o
left join {{ ref('stg_customers') }}            c  on c.customer_id = o.customer_id
left join {{ ref('int_order_delivery') }}       d  on d.order_id = o.order_id
left join {{ ref('int_order_reconciliation') }} r  on r.order_id = o.order_id
left join {{ ref('int_order_review_summary') }} rv on rv.order_id = o.order_id
