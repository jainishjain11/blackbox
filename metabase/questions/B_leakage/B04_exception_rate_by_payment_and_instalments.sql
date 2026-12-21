-- question_id: B04_exception_rate_by_payment_and_instalments
-- title: Exception rate by payment type and instalments (OBSERVED)
-- description: Among comparable orders, the share that are overpaid or underpaid, by primary payment type and instalment band.
-- visualization: bar
-- variables: start_date, end_date, customer_state, order_status, payment_type, installments_band
-- metrics: -
-- sources: marts.mart_payment_reconciliation
-- evidence_class: observed
-- caveats: ASSOCIATION, NOT CAUSATION. The pattern is consistent with instalment financing charges, which the data does not state. Cells under 30 orders are noisy.
select primary_payment_type, installments_band, count(*) as comparable_orders,
       count(*) filter (where reconciliation_status <> 'reconciled') as exception_orders,
       round(100.0 * count(*) filter (where reconciliation_status <> 'reconciled') / count(*), 3) as exception_rate_pct
from marts.mart_payment_reconciliation
where is_reconcilable
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
  [[and order_status = {{order_status}}]]
  [[and primary_payment_type = {{payment_type}}]]
  [[and installments_band = {{installments_band}}]]
group by primary_payment_type, installments_band
having count(*) >= 30
order by exception_rate_pct desc
