-- question_id: B03_findings_queue
-- title: Findings work queue (OBSERVED, Olist) - click an order to drill down
-- description: The investigation queue: what was flagged, why, how much, and what to check next. Ordered by severity then amount.
-- visualization: table
-- variables: start_date, end_date, customer_state, order_status, payment_type, installments_band, finding_type, severity
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: OBSERVED Olist data (inspected public copy). A finding is a lead, not a confirmed loss. Limited to 500 rows; narrow with the filters.
select order_id, finding_type, severity, round(amount_at_issue_brl, 2) as amount_at_issue_brl, explanation, rule_id, recommended_check, source_investigation_id,
       evidence_class, order_status, purchase_month, customer_state, primary_payment_type, installments_band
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
order by case severity when 'high' then 1 when 'medium' then 2 when 'low' then 3 else 4 end, amount_at_issue_brl desc nulls last, order_id
limit 500
