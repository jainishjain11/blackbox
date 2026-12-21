-- question_id: A14_estimate_canceled_potential_value
-- title: ESTIMATE: potential sales value of canceled/unavailable orders
-- description: Item price + freight of canceled or unavailable orders that have item rows.
-- visualization: table
-- variables: start_date, end_date, customer_state
-- metrics: M_POTENTIAL_CANCELED_VALUE
-- sources: marts.mart_payment_reconciliation
-- evidence_class: estimate
-- caveats: ESTIMATE, NOT A LOSS. Cancellation may be legitimate and goods may be resold. Understates the total (orders without item rows have unknown value), overlaps the observed buckets, and must never be added to them.
select order_status, count(*) as orders_with_item_rows, round(sum(expected_amount), 2) as potential_sales_value_brl,
       'estimate' as evidence_class
from marts.mart_payment_reconciliation
where order_status in ('canceled', 'unavailable') and n_items is not null
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by order_status
order by order_status
