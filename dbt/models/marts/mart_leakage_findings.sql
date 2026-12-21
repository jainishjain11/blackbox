{#- GRAIN: one row per (order_id, finding rule). The analyst's work queue for OBSERVED Olist data.
    Every row says WHAT was found, WHY it was flagged (explanation + rule_id), HOW MUCH is at issue, how to TRIAGE it (severity) and
    what to check next. A finding is an exception to investigate, NOT a confirmed loss.
    amount_at_issue_brl is populated only for the four reconciliation rules, whose statuses are mutually exclusive per order, so
    summing it across the table double-counts nothing. Lifecycle and payment-data rules carry no amount (NULL, severity 'info').
    severity = triage band on amount_at_issue_brl (vars severity_medium_from / severity_high_from): a reporting band, not a loss estimate.
    SIMULATED findings never appear here; they live in sim_findings. -#}
{% set med = var('severity_medium_from') %}
{% set high = var('severity_high_from') %}
{% set tol = var('reconciliation_tolerance') %}
with r as (select * from {{ ref('mart_payment_reconciliation') }}),
payment_flags as (
    select order_id,
           count(*) filter (where is_zero_value)             as zero_value_rows,
           count(*) filter (where is_type_not_defined)       as not_defined_rows,
           count(*) filter (where payment_installments = 0)  as zero_installment_rows
    from {{ ref('stg_order_payments') }} group by order_id
),
raw_findings as (
    select order_id, 'payment_overpaid' as finding_type, 'reconciliation' as finding_category, 'RECON-OVERPAID' as rule_id,
           payment_difference as amount_at_issue_brl, 'paid_more_than_expected' as direction,
           'Paid ' || to_char(total_paid, 'FM999999990.00') || ' BRL but item price + freight total ' || to_char(expected_amount, 'FM999999990.00')
             || ' BRL (items ' || to_char(items_value, 'FM999999990.00') || ' + freight ' || to_char(freight_value, 'FM999999990.00')
             || '): ' || to_char(payment_difference, 'FM999999990.00') || ' BRL more than expected, beyond the {{ tol }} BRL rounding tolerance.' as explanation,
           '03_01_reconciliation_status_summary' as source_investigation_id,
           'Compare the order''s payment rows with its item rows. Overpayments are concentrated in many-instalment credit-card orders (association only): check whether instalment charges explain the gap.' as recommended_check
    from r where reconciliation_status = 'overpaid'
    union all
    select order_id, 'payment_underpaid', 'reconciliation', 'RECON-UNDERPAID', -payment_difference, 'paid_less_than_expected',
           'Paid ' || to_char(total_paid, 'FM999999990.00') || ' BRL but item price + freight total ' || to_char(expected_amount, 'FM999999990.00')
             || ' BRL (items ' || to_char(items_value, 'FM999999990.00') || ' + freight ' || to_char(freight_value, 'FM999999990.00')
             || '): ' || to_char(-payment_difference, 'FM999999990.00') || ' BRL less than expected, beyond the {{ tol }} BRL rounding tolerance.',
           '03_01_reconciliation_status_summary',
           'Compare payment rows with item rows; check for vouchers or discounts that are not present as payment rows.'
    from r where reconciliation_status = 'underpaid'
    union all
    select order_id, 'payment_without_item_rows', 'reconciliation', 'RECON-NO-ITEMS', total_paid, 'payment_recorded_without_items',
           'Payments of ' || to_char(total_paid, 'FM999999990.00') || ' BRL are recorded for an order in status ''' || order_status
             || ''' that has no item rows, so they cannot be compared with item value.',
           '02_03_orders_without_items_or_payments',
           'Check whether the items are missing from the extract or the order never had items (most such orders are canceled or unavailable). The data cannot show whether the payment was refunded.'
    from r where reconciliation_status = 'payment_without_items'
    union all
    select order_id, 'items_without_payment_rows', 'reconciliation', 'RECON-NO-PAYMENT', expected_amount, 'items_recorded_without_payment',
           'Item rows total ' || to_char(expected_amount, 'FM999999990.00') || ' BRL (items ' || to_char(items_value, 'FM999999990.00')
             || ' + freight ' || to_char(freight_value, 'FM999999990.00') || ') for an order in status ''' || order_status || ''' with no payment rows.',
           '02_03_orders_without_items_or_payments',
           'Check whether payment was taken elsewhere or the payment row is missing from the extract.'
    from r where reconciliation_status = 'items_without_payment'
    union all
    select o.order_id, 'lifecycle_timestamp_order', 'lifecycle', 'LIFE-ORDER', null::numeric, 'not_applicable',
           'Lifecycle timestamps contradict each other: ' || concat_ws('; ',
              case when o.flag_approved_before_purchase then 'approval precedes purchase' end,
              case when o.flag_carrier_before_approval  then 'carrier handoff precedes approval' end,
              case when o.flag_carrier_before_purchase  then 'carrier handoff precedes purchase' end,
              case when o.flag_delivery_before_carrier  then 'delivery precedes carrier handoff' end,
              case when o.flag_delivery_before_purchase then 'delivery precedes purchase' end) || '.',
           '02_01_lifecycle_violations_by_status',
           'Durations for this order are blanked in the marts. Treat any delay or approval-time figure involving it as unreliable.'
    from {{ ref('stg_orders') }} o
    where o.flag_approved_before_purchase or o.flag_carrier_before_approval or o.flag_carrier_before_purchase
       or o.flag_delivery_before_carrier or o.flag_delivery_before_purchase
    union all
    select o.order_id, 'delivered_without_delivery_timestamp', 'lifecycle', 'LIFE-DELIVERED-NO-TS', null::numeric, 'not_applicable',
           'Order status is ''delivered'' but no customer-delivery timestamp is recorded.',
           '02_01_lifecycle_violations_by_status',
           'The order is excluded from on-time analysis. Check whether the timestamp is missing or the status is wrong.'
    from {{ ref('stg_orders') }} o where o.flag_delivered_status_without_delivery_ts
    union all
    select o.order_id, 'delivery_timestamp_without_delivered_status', 'lifecycle', 'LIFE-DELIVERY-TS-NOT-DELIVERED', null::numeric, 'not_applicable',
           'Order status is ''' || o.order_status || ''' but a customer-delivery timestamp is recorded.',
           '02_01_lifecycle_violations_by_status',
           'Check whether the status is stale or the timestamp is wrong.'
    from {{ ref('stg_orders') }} o where o.flag_delivery_ts_without_delivered_status
    union all
    select f.order_id, 'payment_row_edge_case', 'payment_data', 'PAY-EDGE', null::numeric, 'not_applicable',
           'Payment rows with unusual values: ' || concat_ws('; ',
              case when f.zero_value_rows > 0 then f.zero_value_rows || ' zero-value row(s)' end,
              case when f.not_defined_rows > 0 then f.not_defined_rows || ' ''not_defined'' payment type row(s)' end,
              case when f.zero_installment_rows > 0 then f.zero_installment_rows || ' row(s) with 0 instalments' end) || '.',
           '02_04_payment_edge_cases',
           'Kept as source facts. Zero-value vouchers may be legitimate; check the payment type and whether the order reconciles.'
    from payment_flags f
    where f.zero_value_rows > 0 or f.not_defined_rows > 0 or f.zero_installment_rows > 0
)
select
    f.order_id || ':' || f.rule_id                                      as finding_id,
    f.order_id, f.finding_type, f.finding_category, f.rule_id,
    case when f.amount_at_issue_brl is null then 'info'
         when f.amount_at_issue_brl >= {{ high }} then 'high'
         when f.amount_at_issue_brl >= {{ med }}  then 'medium'
         else 'low' end                                                  as severity,
    f.amount_at_issue_brl, f.direction,
    'observed'                                                           as evidence_class,
    'Olist public dataset (inspected copy)'                              as data_source,
    f.explanation, f.source_investigation_id, f.recommended_check,
    r.order_status, r.purchase_month, r.customer_state, r.primary_payment_type, r.installments_band, r.max_installments,
    r.n_items, r.n_payment_rows, r.items_value, r.freight_value, r.expected_amount, r.total_paid, r.payment_difference
from raw_findings f
join r on r.order_id = f.order_id
