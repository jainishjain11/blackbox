-- id: 03_02_difference_distribution
-- title: Size distribution of payment differences
-- business_question: Among orders that do not reconcile, are the differences tiny or large?
-- why_it_matters: Separates rounding-scale noise from material gaps and shows where the money actually sits.
-- grain: one row per absolute-difference bucket (reconcilable orders only)
-- metrics: orders, share of reconcilable orders, net signed difference, sum of absolute differences, overpaid/underpaid counts
-- denominators: reconcilable orders (items AND payments present)
-- assumptions: buckets are descriptive bins on |paid - expected| in BRL.
-- caveats: bins are arbitrary reporting choices, not thresholds for action.
-- methodology: Bucket |paid - expected| among comparable orders into descriptive bands.
-- exposure_method: Signed and absolute difference sums per band: observed exception amounts, not losses.
-- affected_records: Orders with reconciliation findings in the matching severity band.
-- next_step: Review the few largest differences individually before generalising from the many small ones.
-- evidence_class: observed
-- depends_on: marts.mart_payment_reconciliation
select
    case when abs_payment_difference <= 0.01 then '0: within 0.01 (reconciled)'
         when abs_payment_difference <= 1     then '1: 0.01 - 1.00'
         when abs_payment_difference <= 10    then '2: 1.00 - 10.00'
         when abs_payment_difference <= 100   then '3: 10.00 - 100.00'
         else '4: above 100.00' end                                          as abs_difference_bucket,
    count(*)                                                                 as orders,
    round(100.0 * count(*) / sum(count(*)) over (), 3)                       as pct_of_reconcilable,
    count(*) filter (where payment_difference >  0.01)                       as overpaid_orders,
    count(*) filter (where payment_difference < -0.01)                       as underpaid_orders,
    round(sum(payment_difference), 2)                                        as net_difference_brl,
    round(sum(abs_payment_difference), 2)                                    as sum_abs_difference_brl
from marts.mart_payment_reconciliation
where is_reconcilable
group by 1
order by 1
