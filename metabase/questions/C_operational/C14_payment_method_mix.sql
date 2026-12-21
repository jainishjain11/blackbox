-- question_id: C14_payment_method_mix
-- title: Payment method mix (primary method)
-- description: Orders by the payment type carrying the largest value on the order.
-- visualization: bar
-- variables: start_date, end_date, customer_state
-- metrics: -
-- sources: marts.mart_payment_reconciliation
-- evidence_class: observed
-- caveats: Only orders with payment rows. Several payment rows per order are collapsed to the primary type (ties alphabetical).
select primary_payment_type, count(*) as orders, round(100.0 * count(*) / sum(count(*)) over (), 2) as pct_of_orders
from marts.mart_payment_reconciliation
where primary_payment_type is not null
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by primary_payment_type
order by orders desc
