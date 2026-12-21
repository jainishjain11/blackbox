-- id: 02_04_payment_edge_cases
-- title: Payment row edge cases
-- business_question: How common are zero-value, 'not_defined' and zero-instalment payment rows, and how many payments come after a first payment row?
-- why_it_matters: These rows must be kept (they are source facts) but they affect instalment and payment-mix analysis.
-- grain: one row per payment_type
-- metrics: rows, total value, zero-value rows, zero-instalment rows, rows beyond the first payment of an order
-- denominators: payment rows of the type
-- assumptions: none.
-- caveats: a 'voucher' row of 0 may be a legitimate zero-value voucher; not interpreted here.
-- methodology: Aggregate payment rows by type; count zero-value, zero-instalment and non-first payment rows.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Orders with finding PAY-EDGE.
-- next_step: Confirm with the payment owner whether zero-value voucher rows and 'not_defined' rows are expected.
-- evidence_class: observed
-- depends_on: staging.stg_order_payments
select
    payment_type,
    count(*)                                         as payment_rows,
    round(sum(payment_value), 2)                     as total_value_brl,
    count(*) filter (where is_zero_value)            as zero_value_rows,
    count(*) filter (where payment_installments = 0) as zero_instalment_rows,
    count(*) filter (where payment_sequential > 1)   as rows_after_first_payment,
    round(100.0 * count(*) filter (where payment_sequential > 1) / count(*), 2) as pct_rows_after_first
from staging.stg_order_payments
group by payment_type
order by payment_rows desc
