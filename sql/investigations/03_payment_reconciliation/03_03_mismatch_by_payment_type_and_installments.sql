-- id: 03_03_mismatch_by_payment_type_and_installments
-- title: Reconciliation exceptions by payment method and instalment band
-- business_question: Are payment differences concentrated in particular payment methods or instalment plans?
-- why_it_matters: Concentration points investigators at where the difference might originate (e.g. financing), without assuming the cause.
-- grain: one row per (primary_payment_type, installments_band)
-- metrics: reconcilable orders, exceptions (|diff| > tolerance), exception rate, overpaid share of exceptions, mean signed difference among exceptions
-- denominators: reconcilable orders in the cell
-- assumptions: primary_payment_type = the type carrying the largest value on the order (ties alphabetical); installments_band from the max instalments on the order.
-- caveats: association only. A higher exception rate with more instalments is CONSISTENT WITH financing charges being added, but the data does not state that; cells under 30 orders are flagged as thin.
-- methodology: Exception rate by primary payment type and instalment band among comparable orders; thin cells (< 30) flagged.
-- exposure_method: Mean signed difference among exceptions per cell; an association, not a cause or a loss.
-- affected_records: Reconciliation findings, filtered by payment type and instalment band.
-- next_step: Obtain the payment-plan terms (not in the data) to test whether instalment financing charges explain the overpayments.
-- evidence_class: observed
-- depends_on: marts.mart_payment_reconciliation
select
    primary_payment_type, installments_band,
    count(*)                                                                  as reconcilable_orders,
    count(*) filter (where reconciliation_status <> 'reconciled')             as exception_orders,
    round(100.0 * count(*) filter (where reconciliation_status <> 'reconciled') / count(*), 3) as exception_rate_pct,
    round(100.0 * count(*) filter (where reconciliation_status = 'overpaid')
          / nullif(count(*) filter (where reconciliation_status <> 'reconciled'), 0), 1)      as overpaid_pct_of_exceptions,
    round(avg(payment_difference) filter (where reconciliation_status <> 'reconciled'), 2)    as mean_signed_difference_brl,
    (count(*) < 30)                                                           as is_thin_cell
from marts.mart_payment_reconciliation
where is_reconcilable
group by primary_payment_type, installments_band
order by reconcilable_orders desc
