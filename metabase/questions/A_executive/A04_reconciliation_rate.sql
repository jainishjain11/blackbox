-- question_id: A04_reconciliation_rate
-- title: Reconciliation rate (%)
-- description: Share of comparable orders whose payments equal item price + freight within 0.01 BRL.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_RECON_RATE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Only orders with both item and payment rows are comparable; the rest are shown separately in the exposure table.
select round(100.0 * sum(reconciled_orders) / nullif(sum(reconcilable_orders), 0), 3) as reconciliation_rate_pct
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
