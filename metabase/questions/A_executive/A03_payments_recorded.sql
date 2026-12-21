-- question_id: A03_payments_recorded
-- title: Payments recorded (BRL)
-- description: Sum of payment rows over the selected orders.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_PAYMENTS_RECORDED
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Not revenue: canceled and unavailable orders also have payment rows.
select sum(payments_recorded_brl) as payments_recorded_brl
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
