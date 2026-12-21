-- question_id: B11_order_payments
-- title: Order drill-down: payment rows
-- description: Payment rows of the selected order.
-- visualization: table
-- variables: order_id
-- metrics: -
-- sources: staging.stg_order_payments
-- evidence_class: observed
-- caveats: An order can be paid with several rows (vouchers plus a card, for example). Zero-value rows are kept as source facts.
select payment_sequential, payment_type, payment_installments, payment_value, is_zero_value, is_type_not_defined
from staging.stg_order_payments
where order_id = {{order_id}}
order by payment_sequential
