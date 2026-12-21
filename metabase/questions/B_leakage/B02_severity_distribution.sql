-- question_id: B02_severity_distribution
-- title: Findings by severity (OBSERVED)
-- description: Distribution of triage severity across findings.
-- visualization: bar
-- variables: start_date, end_date, customer_state, order_status, payment_type, installments_band, finding_type, severity
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: 'info' = findings without an amount (data-quality flags). Bands: low < 10, medium 10-100, high >= 100 BRL (reporting bands, not thresholds for action).
select severity, count(*) as findings
from marts.mart_leakage_findings
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
  [[and order_status = {{order_status}}]]
  [[and primary_payment_type = {{payment_type}}]]
  [[and installments_band = {{installments_band}}]]
  [[and finding_type = {{finding_type}}]]
  [[and severity = {{severity}}]]
group by severity
order by case severity when 'high' then 1 when 'medium' then 2 when 'low' then 3 else 4 end
