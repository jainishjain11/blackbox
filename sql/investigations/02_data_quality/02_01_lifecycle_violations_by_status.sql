-- id: 02_01_lifecycle_violations_by_status
-- title: Lifecycle timestamp contradictions by order status
-- business_question: Which orders have timestamps that contradict the expected lifecycle, and in which statuses?
-- why_it_matters: Durations (approval, handoff, delivery) built on contradictory timestamps would be silently wrong.
-- grain: one row per order_status
-- metrics: counts of each contradiction flag and of orders with any anomaly; share of the status
-- denominators: orders in the status
-- assumptions: expected order is purchase <= approval <= carrier handoff <= customer delivery (an assumption the data partly contradicts).
-- caveats: the data cannot say WHY (clock skew, backfilled events, system differences); this query only counts.
-- methodology: Pairwise timestamp comparisons (flags derived in stg_orders), counted per order status.
-- exposure_method: Not applicable: data-quality counts with no amount.
-- affected_records: Orders with lifecycle findings (rules LIFE-*) in the Leakage Investigation queue.
-- next_step: Ask the data owner how lifecycle timestamps are captured; until then treat durations of flagged orders as unreliable.
-- evidence_class: observed
-- depends_on: staging.stg_orders
select
    order_status,
    count(*)                                                       as orders,
    count(*) filter (where flag_approved_before_purchase)          as approved_before_purchase,
    count(*) filter (where flag_carrier_before_approval)           as carrier_before_approval,
    count(*) filter (where flag_carrier_before_purchase)           as carrier_before_purchase,
    count(*) filter (where flag_delivery_before_carrier)           as delivery_before_carrier,
    count(*) filter (where flag_delivery_before_purchase)          as delivery_before_purchase,
    count(*) filter (where flag_delivered_status_without_delivery_ts) as delivered_without_delivery_ts,
    count(*) filter (where flag_delivery_ts_without_delivered_status) as delivery_ts_without_delivered_status,
    count(*) filter (where has_lifecycle_anomaly)                  as orders_with_any_anomaly,
    round(100.0 * count(*) filter (where has_lifecycle_anomaly) / count(*), 3) as pct_with_anomaly
from staging.stg_orders
group by order_status
order by orders desc
