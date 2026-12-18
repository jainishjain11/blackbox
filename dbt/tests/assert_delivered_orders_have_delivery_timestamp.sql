{{ config(severity='warn') }}
{#- KNOWN DATA ISSUE (verified on the inspected copy): a few orders are 'delivered' without a delivery timestamp.
    Configured as WARN so the issue stays visible without blocking the build; the count is recorded in docs/phase2_verification.md. -#}
select order_id, order_status from {{ ref('stg_orders') }} where flag_delivered_status_without_delivery_ts
