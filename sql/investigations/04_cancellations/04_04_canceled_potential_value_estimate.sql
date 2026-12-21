-- id: 04_04_canceled_potential_value_estimate
-- title: ESTIMATE: potential sales value of canceled and unavailable orders
-- business_question: How much item value is attached to orders that did not complete?
-- why_it_matters: Sizes the commercial impact of non-completion, but only for orders whose value is knowable.
-- grain: one row per order_status (canceled, unavailable)
-- metrics: orders, orders with item rows, share with value known, potential sales value (BRL), average per order with value, orders with payment rows and amounts recorded
-- denominators: orders in the status
-- assumptions: potential value = SUM(price + freight) of the order's item rows.
-- caveats: ESTIMATE, NOT LOSS. Cancellation can be legitimate, goods may be resold, and orders without item rows (many canceled ones) have unknown value, so this UNDERSTATES the total. Overlaps the reconciliation exceptions; never add to them.
-- methodology: Sum item price + freight over canceled or unavailable orders that have item rows; report how much of the population has a known value.
-- exposure_method: ESTIMATE: potential sales value = SUM(price + freight) of item rows of canceled/unavailable orders. Not a loss; understates the total because orders without item rows have unknown value; overlaps the observed rows, so never add them.
-- affected_records: Canceled and unavailable orders that have item rows.
-- next_step: Establish what happens to the payments recorded on canceled and unavailable orders (see 02_03) before treating any value as at risk.
-- evidence_class: estimate
-- depends_on: intermediate.int_order_reconciliation
select
    order_status,
    count(*)                                                   as orders,
    count(*) filter (where has_items)                          as orders_with_items,
    round(100.0 * count(*) filter (where has_items) / count(*), 1) as pct_with_value_known,
    round(sum(expected_amount), 2)                             as potential_sales_value_brl,
    round(avg(expected_amount), 2)                             as avg_value_per_order_with_items_brl,
    count(*) filter (where has_payments)                       as orders_with_payment_rows,
    round(sum(total_paid), 2)                                  as recorded_payments_brl
from intermediate.int_order_reconciliation
where order_status in ('canceled', 'unavailable')
group by order_status
order by order_status
