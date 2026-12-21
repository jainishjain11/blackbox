-- id: 02_02_missing_timestamps_by_status
-- title: Missing lifecycle timestamps by order status
-- business_question: Which timestamps are missing, for which statuses, and is that consistent with the status?
-- why_it_matters: A NULL delivery date means different things for a canceled order and for a delivered one.
-- grain: one row per order_status
-- metrics: NULL counts and shares for approval, carrier handoff and customer delivery timestamps
-- denominators: orders in the status
-- assumptions: none beyond the status labels as recorded.
-- caveats: a missing timestamp is not proof of a missing event.
-- methodology: NULL counts of the approval, carrier and delivery timestamps per order status.
-- exposure_method: Not applicable: data-quality counts with no amount.
-- affected_records: Orders with a missing timestamp; the delivered ones appear as finding LIFE-DELIVERED-NO-TS.
-- next_step: Confirm which missing timestamps are expected for each status; investigate delivered orders that lack them.
-- evidence_class: observed
-- depends_on: staging.stg_orders
select
    order_status,
    count(*) as orders,
    count(*) filter (where approved_ts  is null) as approval_missing,
    round(100.0 * count(*) filter (where approved_ts  is null) / count(*), 2) as approval_missing_pct,
    count(*) filter (where carrier_ts   is null) as carrier_missing,
    round(100.0 * count(*) filter (where carrier_ts   is null) / count(*), 2) as carrier_missing_pct,
    count(*) filter (where delivered_ts is null) as delivery_missing,
    round(100.0 * count(*) filter (where delivered_ts is null) / count(*), 2) as delivery_missing_pct
from staging.stg_orders
group by order_status
order by orders desc
