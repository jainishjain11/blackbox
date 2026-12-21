-- question_id: S02_sim_findings_by_rule
-- title: [SIMULATED] Findings and exposure by detection rule
-- description: Detections per rule and the synthetic exposure they carry.
-- visualization: bar
-- variables: sim_rule_name, sim_severity
-- metrics: S_EXPOSURE
-- sources: simulation.sim_findings
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. Exposure is per-record and counted once; it is not a net-loss figure. Includes false alarms (see the evaluation).
select rule_name, count(*) as detections, round(sum(exposure_amount), 2) as exposure_synthetic_units
from simulation.sim_findings
where 1 = 1
  [[and rule_name = {{sim_rule_name}}]]
  [[and severity = {{sim_severity}}]]
group by rule_name
order by detections desc
