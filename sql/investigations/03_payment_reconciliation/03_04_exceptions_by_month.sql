-- id: 03_04_exceptions_by_month
-- title: Reconciliation exceptions over time
-- business_question: Are reconciliation exceptions evenly spread over the period or clustered in particular months?
-- why_it_matters: Clustering suggests a process or system change rather than random rounding.
-- grain: one row per purchase month
-- metrics: reconcilable orders, exceptions, exception rate, net signed difference, trailing 3-month exception rate
-- denominators: reconcilable orders in the month; trailing rate = exceptions / reconcilable orders over the 3 months ending at the current one
-- assumptions: month of purchase timestamp.
-- caveats: months with few orders (edge months) produce unstable rates; compare with the orders column.
-- methodology: Monthly exception rate among comparable orders with a trailing 3-month rate.
-- exposure_method: Net signed exception difference per month: observed, not a loss.
-- affected_records: Reconciliation findings filtered to the month.
-- next_step: For months with elevated rates look for process or system changes; compare with the monthly deviations from `blackbox analyze`.
-- evidence_class: observed
-- depends_on: marts.mart_payment_reconciliation
with m as (
    select purchase_month,
           count(*) as reconcilable_orders,
           count(*) filter (where reconciliation_status <> 'reconciled') as exception_orders,
           round(sum(payment_difference) filter (where reconciliation_status <> 'reconciled'), 2) as net_exception_difference_brl
    from marts.mart_payment_reconciliation
    where is_reconcilable
    group by purchase_month
)
select purchase_month, reconcilable_orders, exception_orders,
       round(100.0 * exception_orders / reconcilable_orders, 3) as exception_rate_pct,
       net_exception_difference_brl,
       round(100.0 * sum(exception_orders) over w / sum(reconcilable_orders) over w, 3) as exception_rate_trailing_3m_pct
from m
window w as (order by purchase_month rows between 2 preceding and current row)
order by purchase_month
