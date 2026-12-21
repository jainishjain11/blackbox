-- id: 02_03_orders_without_items_or_payments
-- title: Orders missing item rows or payment rows
-- business_question: Which orders cannot be reconciled because items or payments are absent, and in which statuses?
-- why_it_matters: These orders are excluded from payment-difference statistics; their size bounds how much of the business the reconciliation covers.
-- grain: one row per (order_status, reconciliation_status) for the non-comparable statuses
-- metrics: orders, total paid on orders without items, expected amount on orders without payments
-- denominators: orders in the status
-- assumptions: absence of rows in the extract is taken at face value.
-- caveats: orders with payments but no items are NOT evidence of loss; items may be missing from the extract.
-- methodology: Classify orders by presence of item rows and payment rows (int_order_reconciliation) and sum the recorded amount on the unmatched side.
-- exposure_method: Sum of total_paid for payments without items and of expected_amount for items without payments: recorded amounts, not losses; both are rows of the observed exposure table.
-- affected_records: Orders with findings RECON-NO-ITEMS and RECON-NO-PAYMENT.
-- next_step: Determine whether item rows are missing from the extract; establish how canceled and unavailable orders are represented upstream.
-- evidence_class: observed
-- depends_on: intermediate.int_order_reconciliation
select
    order_status, reconciliation_status,
    count(*)                                   as orders,
    round(sum(total_paid), 2)                  as total_paid_brl,
    round(sum(expected_amount), 2)             as expected_amount_brl
from intermediate.int_order_reconciliation
where reconciliation_status in ('payment_without_items', 'items_without_payment', 'no_items_no_payments')
group by order_status, reconciliation_status
order by orders desc
