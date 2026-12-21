-- question_id: B06_lifecycle_findings_by_rule
-- title: Lifecycle and payment-data findings by rule (OBSERVED)
-- description: Counts of data-consistency findings (no amounts).
-- visualization: bar
-- variables: start_date, end_date, customer_state, order_status
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: Data-quality findings. Their cause is unknown. Affected orders have durations blanked in the marts.
select rule_id, finding_type, count(*) as findings
from marts.mart_leakage_findings
where finding_category in ('lifecycle', 'payment_data')
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
  [[and order_status = {{order_status}}]]
group by rule_id, finding_type
order by findings desc
