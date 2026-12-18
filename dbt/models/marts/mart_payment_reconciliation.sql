{#- GRAIN: one row per order. Observed (not estimated) comparison of payments to item value + freight.
    Eligible for a difference: orders with >= 1 item row AND >= 1 payment row (is_reconcilable). -#}
select
    r.order_id, r.order_status, r.purchase_month, c.state as customer_state,
    r.reconciliation_status, r.is_reconcilable, r.n_items, r.n_payment_rows,
    r.items_value, r.freight_value, r.expected_amount, r.total_paid,
    r.payment_difference, r.abs_payment_difference,
    r.primary_payment_type, r.max_installments,
    case when r.max_installments is null then 'none' when r.max_installments = 1 then '1'
         when r.max_installments <= 6 then '2-6' when r.max_installments <= 12 then '7-12' else '13+' end as installments_band,
    r.n_zero_value_rows
from {{ ref('int_order_reconciliation') }} r
join {{ ref('stg_orders') }} o on o.order_id = r.order_id
left join {{ ref('stg_customers') }} c on c.customer_id = o.customer_id
