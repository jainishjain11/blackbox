{{ config(tags=['simulation']) }}
{#- SYNTHETIC LEDGER INVARIANT: a paid order is paid exactly net + shipping; a cancelled order has no payment. -#}
select order_id, status, charged_amount, paid_amount from {{ ref('sim_order_ledger') }}
where (status = 'paid' and paid_amount <> charged_amount) or (status = 'cancelled' and paid_amount <> 0)
