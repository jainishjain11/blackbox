-- id: 03_01_reconciliation_status_summary
-- title: Payment reconciliation status summary
-- business_question: For how many orders does the amount paid equal item value plus freight, and how are the exceptions split?
-- why_it_matters: The headline reconciliation result; every exception category has a different meaning and must not be merged.
-- grain: one row per reconciliation_status
-- metrics: orders, share of all orders, share of reconcilable orders, signed net difference (paid - expected), sum of absolute differences
-- denominators: all orders; reconcilable orders = orders with >= 1 item row AND >= 1 payment row
-- assumptions: expected_amount = SUM(price + freight_value) over items; tolerance 0.01 BRL (one centavo); items and payments aggregated to order grain BEFORE joining.
-- caveats: a difference is a reconciliation exception, not a proven loss; the cause is not in the data.
-- methodology: Aggregate items and payments to order grain FIRST, then compare SUM(price + freight) with SUM(payment_value) within 0.01 BRL; one mutually exclusive status per order.
-- exposure_method: Overpaid gap = SUM(paid - expected); underpaid gap = SUM(expected - paid); payment without item evidence = SUM(paid); items without payment = SUM(expected). Mutually exclusive and additive; a reconciliation figure, not a loss.
-- affected_records: Orders with findings RECON-OVERPAID, RECON-UNDERPAID, RECON-NO-ITEMS and RECON-NO-PAYMENT.
-- next_step: Work the exceptions in severity order, starting with the largest amounts (03_02) and the instalment concentration (03_03).
-- evidence_class: observed
-- depends_on: marts.mart_payment_reconciliation
select
    reconciliation_status,
    count(*)                                                                as orders,
    round(100.0 * count(*) / sum(count(*)) over (), 3)                       as pct_of_all_orders,
    case when is_reconcilable
         then round(100.0 * count(*) / sum(count(*)) filter (where is_reconcilable) over (), 3) end as pct_of_reconcilable_orders,
    round(sum(payment_difference), 2)                                        as net_difference_brl,
    round(sum(abs_payment_difference), 2)                                    as sum_abs_difference_brl
from marts.mart_payment_reconciliation
group by reconciliation_status, is_reconcilable
order by orders desc
