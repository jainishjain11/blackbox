-- id: 04_03_cancellation_lifecycle_stage
-- title: How far canceled orders got before cancellation
-- business_question: At which lifecycle stage do canceled orders stop (before approval, before carrier handoff, after handoff)?
-- why_it_matters: Cancellation before approval is a payment/validation story; after handoff is a logistics story.
-- grain: one row per furthest recorded stage (canceled orders only)
-- metrics: orders, share of canceled orders, median hours from purchase to approval where recorded
-- denominators: canceled orders
-- assumptions: stage inferred from which timestamps are present (the data has no event log).
-- caveats: lifecycle timestamps can contradict each other (see 02_01) and a missing timestamp is not proof the event did not happen.
-- methodology: Classify canceled orders by the furthest lifecycle timestamp recorded.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Canceled orders in the stage.
-- next_step: Ask why canceled orders carry approval or handoff timestamps; interpret stages cautiously until lifecycle capture is understood.
-- evidence_class: observed
-- depends_on: staging.stg_orders
select
    case when approved_ts is null  then '1_no_approval_timestamp'
         when carrier_ts  is null  then '2_approved_not_handed_to_carrier'
         when delivered_ts is null then '3_handed_to_carrier_no_delivery'
         else '4_has_delivery_timestamp' end                                        as furthest_recorded_stage,
    count(*)                                                                       as canceled_orders,
    round(100.0 * count(*) / sum(count(*)) over (), 2)                             as pct_of_canceled,
    round((percentile_cont(0.5) within group (order by extract(epoch from approved_ts - purchase_ts) / 3600.0)
           filter (where approved_ts >= purchase_ts))::numeric, 2)                 as median_hours_purchase_to_approval
from staging.stg_orders
where is_canceled
group by 1
order by 1
