-- question_id: A06_net_exception_amount
-- title: Net exception amount (BRL)
-- description: Overpaid minus underpaid amounts across exception orders.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_NET_EXCEPTION_AMOUNT
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Net of two opposite-signed groups. OBSERVED DISCREPANCY, NOT A FINANCIAL LOSS.
select sum(overpaid_amount_brl) - sum(underpaid_amount_brl) as net_exception_amount_brl
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
