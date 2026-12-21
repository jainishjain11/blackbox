-- question_id: B09_order_timeline
-- title: Order drill-down: lifecycle timestamps and flags
-- description: Recorded lifecycle timestamps and the consistency flags for the selected order.
-- visualization: table
-- variables: order_id
-- metrics: -
-- sources: staging.stg_orders
-- evidence_class: observed
-- caveats: Timestamps are naive local times as recorded; no time zone is stated in the source.
select order_id, order_status, purchase_ts, approved_ts, carrier_ts, delivered_ts, estimated_delivery_ts,
       flag_approved_before_purchase, flag_carrier_before_approval, flag_carrier_before_purchase, flag_delivery_before_carrier,
       flag_delivery_before_purchase, flag_delivered_status_without_delivery_ts, flag_delivery_ts_without_delivered_status
from staging.stg_orders
where order_id = {{order_id}}
