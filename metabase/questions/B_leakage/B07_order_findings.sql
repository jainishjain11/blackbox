-- question_id: B07_order_findings
-- title: Order drill-down: every finding for this order
-- description: All findings raised for the selected order, with explanation, evidence classification and next check.
-- visualization: table
-- variables: order_id
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: Choose an order_id (click an order in the queue). OBSERVED Olist data.
select finding_id, rule_id, finding_type, severity, round(amount_at_issue_brl, 2) as amount_at_issue_brl, explanation, recommended_check, source_investigation_id, evidence_class, data_source
from marts.mart_leakage_findings
where order_id = {{order_id}}
order by rule_id
