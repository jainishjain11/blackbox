-- question_id: B08_order_reconciliation
-- title: Order drill-down: reconciliation detail
-- description: Item value, freight, expected amount, amount paid and the signed difference for the selected order.
-- visualization: table
-- variables: order_id
-- metrics: -
-- sources: marts.mart_payment_reconciliation
-- evidence_class: observed
-- caveats: Expected = item price + freight; difference = paid - expected, shown only when both items and payments exist. Tolerance 0.01 BRL.
select order_id, order_status, reconciliation_status, n_items, n_payment_rows, items_value, freight_value, expected_amount, total_paid, payment_difference, primary_payment_type, max_installments, installments_band
from marts.mart_payment_reconciliation
where order_id = {{order_id}}
