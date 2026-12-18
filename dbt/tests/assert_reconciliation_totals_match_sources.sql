{#- No fan-out / no loss: order-grain totals must equal the staging totals to the centavo. Returns a row on failure. -#}
with r as (select count(*) n_orders, sum(total_paid) paid, sum(expected_amount) expected from {{ ref('int_order_reconciliation') }}),
     s as (select (select count(*) from {{ ref('stg_orders') }}) n_orders,
                  (select sum(payment_value) from {{ ref('stg_order_payments') }}) paid,
                  (select sum(item_total) from {{ ref('stg_order_items') }}) expected)
select r.*, s.n_orders as src_orders, s.paid as src_paid, s.expected as src_expected
from r cross join s
where r.n_orders <> s.n_orders or r.paid <> s.paid or r.expected <> s.expected
