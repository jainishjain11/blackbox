-- question_id: B01_findings_summary
-- title: Findings by type and severity (OBSERVED, Olist)
-- description: How many findings of each type and triage severity exist, with the amount at issue where one applies.
-- visualization: table
-- variables: start_date, end_date, customer_state, order_status, payment_type, installments_band, finding_type, severity
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: Findings are exceptions to investigate, NOT confirmed losses. Severity is a triage band on the amount, not a loss estimate. Amounts exist only for reconciliation findings and are additive across them.
select finding_category, finding_type, severity, count(*) as findings, count(distinct order_id) as orders, round(sum(amount_at_issue_brl), 2) as amount_at_issue_brl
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
group by finding_category, finding_type, severity
order by finding_category, finding_type, case severity when 'high' then 1 when 'medium' then 2 when 'low' then 3 else 4 end
