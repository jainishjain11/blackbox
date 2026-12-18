{{ config(severity='warn') }}
{#- KNOWN DATA ISSUE (verified): some orders have carrier handoff before approval/purchase or delivery before handoff.
    WARN, not hidden: durations are NULLed in int_order_delivery and these orders are flagged in stg_orders. -#}
select order_id from {{ ref('stg_orders') }}
where flag_approved_before_purchase or flag_carrier_before_approval or flag_carrier_before_purchase
   or flag_delivery_before_carrier or flag_delivery_before_purchase
