{#- A duration must never be negative: when the timestamps are out of order the model must output NULL, not a negative number. -#}
select order_id from {{ ref('int_order_delivery') }}
where approval_hours < 0 or handoff_days < 0 or delivery_days < 0
