-- question_id: S03_sim_findings_queue
-- title: [SIMULATED] Findings work queue (synthetic ledger)
-- description: Detections with the reason each record was flagged. No ground truth shown.
-- visualization: table
-- variables: sim_rule_name, sim_severity, sim_category
-- metrics: S_EXPOSURE
-- sources: simulation.sim_findings
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. Limited to 300 rows. A flagged record may be a false alarm; see the evaluation tiles.
select detection_id, rule_name, anomaly_type, severity, round(exposure_amount, 2) as exposure_synthetic_units, explanation, record_id, order_id, category, order_date, evidence_class, data_source
from simulation.sim_findings
where 1 = 1
  [[and rule_name = {{sim_rule_name}}]]
  [[and severity = {{sim_severity}}]]
  [[and category = {{sim_category}}]]
order by case severity when 'high' then 1 when 'medium' then 2 else 3 end, exposure_amount desc, detection_id
limit 300
