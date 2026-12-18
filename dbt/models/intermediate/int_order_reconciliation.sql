{#- GRAIN: one row per order (ALL orders). The reconciliation compares two order-grain aggregates:
        expected_amount = SUM(price + freight_value) over the order's item rows
        total_paid      = SUM(payment_value)        over the order's payment rows
    payment_difference = total_paid - expected_amount (signed; positive = paid more than items+freight).
    Verified on the inspected copy: this identity holds within 0.01 BRL for the vast majority of comparable orders.
    Orders that lack items or payments CANNOT be compared and get their own status; they are never forced into a total.
    Tolerance: var reconciliation_tolerance (BRL, default 0.01 = one centavo = rounding). -#}
{% set tol = var('reconciliation_tolerance') %}
with joined as (
    select
        o.order_id, o.order_status, o.purchase_ts, o.purchase_month,
        i.order_id is not null                       as has_items,
        p.order_id is not null                       as has_payments,
        i.n_items, i.items_value, i.freight_value, i.expected_amount,
        p.n_payment_rows, p.total_paid, p.primary_payment_type, p.max_installments, p.n_zero_value_rows
    from {{ ref('stg_orders') }} o
    left join {{ ref('int_order_item_totals') }}    i using (order_id)
    left join {{ ref('int_order_payment_totals') }} p using (order_id)
)
select
    *,
    (has_items and has_payments)                                                    as is_reconcilable,
    case when has_items and has_payments then total_paid - expected_amount end      as payment_difference,
    case when has_items and has_payments then abs(total_paid - expected_amount) end as abs_payment_difference,
    case
        when not has_items and not has_payments then 'no_items_no_payments'
        when not has_items                      then 'payment_without_items'
        when not has_payments                   then 'items_without_payment'
        when abs(total_paid - expected_amount) <= {{ tol }} then 'reconciled'
        when total_paid > expected_amount       then 'overpaid'
        else 'underpaid'
    end                                                                             as reconciliation_status
from joined
