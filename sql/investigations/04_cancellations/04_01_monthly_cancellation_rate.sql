-- id: 04_01_monthly_cancellation_rate
-- title: Monthly cancellation rate with a rolling baseline
-- business_question: Is the share of canceled orders stable over time or does it shift in particular months?
-- why_it_matters: A sudden rise would point at an operational or supply issue; a flat rate argues against one.
-- grain: one row per purchase month
-- metrics: orders, canceled, canceled rate %, unavailable rate %, trailing 3-month canceled rate
-- denominators: all orders purchased in the month (any status); trailing rate = canceled / orders over the 3 months ending at the current one
-- assumptions: 'canceled' and 'unavailable' are separate statuses and are NOT merged.
-- caveats: edge months are sparse; a canceled order is not automatically lost revenue (see 04_04).
-- methodology: Canceled and unavailable counts over all orders by purchase month; trailing 3-month rate.
-- exposure_method: Not applicable here: no amount (see 04_04 for the explicit estimate).
-- affected_records: Orders in status canceled or unavailable for the month (filter order_status).
-- next_step: Investigate months departing from the trailing level before attributing any cause.
-- evidence_class: observed
-- depends_on: marts.mart_cancellation_analysis
with m as (
    select purchase_month, sum(n_orders) as orders, sum(n_canceled) as canceled, sum(n_unavailable) as unavailable
    from marts.mart_cancellation_analysis group by purchase_month
)
select purchase_month, orders, canceled,
       round(100.0 * canceled / orders, 3)    as canceled_rate_pct,
       round(100.0 * unavailable / orders, 3) as unavailable_rate_pct,
       round(100.0 * sum(canceled) over w / sum(orders) over w, 3) as canceled_rate_trailing_3m_pct,
       (purchase_month = min(purchase_month) over () or purchase_month = max(purchase_month) over ()) as is_edge_month
from m
window w as (order by purchase_month rows between 2 preceding and current row)
order by purchase_month
