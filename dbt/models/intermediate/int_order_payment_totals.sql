{#- GRAIN: one row per order that has at least one payment row. Payments are aggregated here, BEFORE any join to items. -#}
with agg as (
    select
        order_id,
        count(*)                                                                   as n_payment_rows,
        sum(payment_value)                                                         as total_paid,
        count(distinct payment_type)                                               as n_payment_types,
        max(payment_installments)                                                  as max_installments,
        coalesce(sum(payment_value) filter (where payment_type = 'credit_card'), 0) as paid_credit_card,
        coalesce(sum(payment_value) filter (where payment_type = 'boleto'), 0)      as paid_boleto,
        coalesce(sum(payment_value) filter (where payment_type = 'voucher'), 0)     as paid_voucher,
        coalesce(sum(payment_value) filter (where payment_type = 'debit_card'), 0)  as paid_debit_card,
        coalesce(sum(payment_value) filter (where payment_type = 'not_defined'), 0) as paid_not_defined,
        count(*) filter (where is_zero_value)                                       as n_zero_value_rows
    from {{ ref('stg_order_payments') }}
    group by order_id
),
primary_type as (
    -- the payment type carrying the largest value; ties broken alphabetically so the result is deterministic
    select distinct on (order_id) order_id, payment_type as primary_payment_type
    from {{ ref('stg_order_payments') }}
    order by order_id, payment_value desc, payment_type
)
select agg.*, primary_type.primary_payment_type
from agg
join primary_type using (order_id)
