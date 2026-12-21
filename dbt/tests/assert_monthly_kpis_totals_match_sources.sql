{#- mart_monthly_kpis must neither lose nor multiply anything: its totals equal the staging totals. Returns a row on any mismatch. -#}
with k as (select sum(orders) orders, sum(item_value_brl) items, sum(freight_value_brl) freight, sum(payments_recorded_brl) paid,
                  sum(canceled_orders) canceled, sum(unavailable_orders) unavailable, sum(reviewed_orders) reviewed,
                  sum(lifecycle_anomaly_orders) lifecycle from {{ ref('mart_monthly_kpis') }}),
     s as (select (select count(*) from {{ ref('stg_orders') }}) orders,
                  (select sum(price) from {{ ref('stg_order_items') }}) items,
                  (select sum(freight_value) from {{ ref('stg_order_items') }}) freight,
                  (select sum(payment_value) from {{ ref('stg_order_payments') }}) paid,
                  (select count(*) from {{ ref('stg_orders') }} where is_canceled) canceled,
                  (select count(*) from {{ ref('stg_orders') }} where is_unavailable) unavailable,
                  (select count(distinct order_id) from {{ ref('stg_order_reviews') }}) reviewed,
                  (select count(*) from {{ ref('stg_orders') }} where has_lifecycle_anomaly) lifecycle)
select k.*, s.* from k cross join s
where k.orders <> s.orders or k.items <> s.items or k.freight <> s.freight or k.paid <> s.paid or k.canceled <> s.canceled
   or k.unavailable <> s.unavailable or k.reviewed <> s.reviewed or k.lifecycle <> s.lifecycle
