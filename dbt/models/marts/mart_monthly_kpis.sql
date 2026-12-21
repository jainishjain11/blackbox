{#- THE SINGLE SOURCE OF TRUTH FOR DASHBOARD KPIs (Phase 3).
    GRAIN: (purchase_month, customer_state). Every column is ADDITIVE (counts and sums), so any dashboard filter on month or state
    can re-aggregate it safely; ratios are always computed as RATIO OF SUMS in the dashboard query (see metabase/metrics.yml).
    Built from two order-grain marts joined 1:1 on order_id (no fan-out; asserted by a dbt test).
    Currency: BRL. Observed Olist data only; nothing simulated lives here. -#}
select
    r.purchase_month,
    r.customer_state,
    count(*)                                                                           as orders,
    count(*) filter (where r.n_items is not null)                                      as orders_with_items,
    count(*) filter (where r.n_payment_rows is not null)                               as orders_with_payments,
    coalesce(sum(r.items_value), 0)                                                    as item_value_brl,
    coalesce(sum(r.freight_value), 0)                                                  as freight_value_brl,
    coalesce(sum(r.total_paid), 0)                                                     as payments_recorded_brl,
    count(*) filter (where r.is_reconcilable)                                          as reconcilable_orders,
    count(*) filter (where r.reconciliation_status = 'reconciled')                     as reconciled_orders,
    count(*) filter (where r.reconciliation_status = 'overpaid')                       as overpaid_orders,
    count(*) filter (where r.reconciliation_status = 'underpaid')                      as underpaid_orders,
    count(*) filter (where r.reconciliation_status = 'payment_without_items')          as payment_without_items_orders,
    count(*) filter (where r.reconciliation_status = 'items_without_payment')          as items_without_payment_orders,
    count(*) filter (where r.reconciliation_status = 'no_items_no_payments')           as no_items_no_payments_orders,
    coalesce(sum(r.payment_difference)  filter (where r.reconciliation_status = 'overpaid'), 0)              as overpaid_amount_brl,
    coalesce(sum(-r.payment_difference) filter (where r.reconciliation_status = 'underpaid'), 0)             as underpaid_amount_brl,
    coalesce(sum(r.total_paid)          filter (where r.reconciliation_status = 'payment_without_items'), 0) as payment_without_items_amount_brl,
    coalesce(sum(r.expected_amount)     filter (where r.reconciliation_status = 'items_without_payment'), 0) as items_without_payment_amount_brl,
    count(*) filter (where o.order_status = 'canceled')                                as canceled_orders,
    count(*) filter (where o.order_status = 'unavailable')                             as unavailable_orders,
    count(*) filter (where o.order_status = 'delivered')                               as delivered_status_orders,
    count(*) filter (where o.on_time_eligible)                                         as on_time_eligible_orders,
    count(*) filter (where o.on_time_eligible and o.is_late)                           as late_orders,
    coalesce(sum(o.delivery_days) filter (where o.on_time_eligible), 0)                as delivery_days_sum,
    count(o.latest_review_score)                                                       as reviewed_orders,
    coalesce(sum(o.latest_review_score), 0)                                            as review_score_sum,
    count(*) filter (where o.has_lifecycle_anomaly)                                    as lifecycle_anomaly_orders
from {{ ref('mart_payment_reconciliation') }} r
join {{ ref('mart_order_performance') }} o on o.order_id = r.order_id
group by r.purchase_month, r.customer_state
