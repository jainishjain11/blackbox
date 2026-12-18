{#- OBSERVED financial exposure on real Olist data. Currency: BRL. Evidence class and assumptions are explicit.
    additive_group = 'observed_reconciliation': the four rows are MUTUALLY EXCLUSIVE (every order has exactly one
      reconciliation_status), so they can be summed without double counting; the sum is a count of money in dispute for
      reconciliation, NOT a loss figure.
    additive_group = 'estimate_non_additive': an ESTIMATE that overlaps the rows above (a canceled order can also be
      overpaid, ...). It must NOT be added to them. -#}
with obs as (
    select 'overpaid_gap' as exposure_type, count(*) as n_orders, sum(payment_difference) as amount_brl,
           'SUM(total_paid - expected_amount) over orders with reconciliation_status = overpaid' as formula,
           'Orders with items and payments; tolerance = reconciliation_tolerance. Cause unknown (the data does not say).' as assumptions
    from {{ ref('int_order_reconciliation') }} where reconciliation_status = 'overpaid'
    union all
    select 'underpaid_gap', count(*), sum(expected_amount - total_paid),
           'SUM(expected_amount - total_paid) over orders with reconciliation_status = underpaid',
           'Orders with items and payments; amount shown as a positive shortfall.'
    from {{ ref('int_order_reconciliation') }} where reconciliation_status = 'underpaid'
    union all
    select 'payment_without_item_evidence', count(*), sum(total_paid),
           'SUM(total_paid) over orders with payment rows but no item rows',
           'Money recorded as paid with no item rows to compare against; not necessarily an error (items may be missing from the extract).'
    from {{ ref('int_order_reconciliation') }} where reconciliation_status = 'payment_without_items'
    union all
    select 'items_without_payment_record', count(*), sum(expected_amount),
           'SUM(expected_amount) over orders with item rows but no payment rows',
           'Item value with no payment record; the data cannot say whether payment was made elsewhere.'
    from {{ ref('int_order_reconciliation') }} where reconciliation_status = 'items_without_payment'
)
select exposure_type, 'observed' as evidence_class, 'observed_reconciliation' as additive_group,
       n_orders, coalesce(amount_brl, 0) as amount_brl, formula, assumptions
from obs
union all
select 'estimate_potential_sales_value_of_canceled_or_unavailable_orders_with_items', 'estimate', 'estimate_non_additive',
       count(*), coalesce(sum(expected_amount), 0),
       'SUM(expected_amount) over orders with status canceled/unavailable that have item rows',
       'Potential sales value, NOT loss: cancellation may be legitimate, and orders without item rows (many canceled ones) have unknown value, so this understates the order-level total. Overlaps the observed rows.'
from {{ ref('int_order_reconciliation') }}
where order_status in ('canceled', 'unavailable') and has_items
