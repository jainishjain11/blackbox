-- question_id: S06_sim_outcomes_by_rule
-- title: [SIMULATED] Detection outcomes for the loaded ledger
-- description: True and false positives per rule for the synthetic ledger currently loaded (uses ground truth).
-- visualization: bar
-- variables: sim_rule_name
-- metrics: S_PRECISION
-- sources: simulation.sim_findings_evaluated
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. EVALUATION VIEW: joins detections to injected labels, which the detectors never saw.
select rule_name, outcome, count(*) as detections
from simulation.sim_findings_evaluated
where 1 = 1
  [[and rule_name = {{sim_rule_name}}]]
group by rule_name, outcome
order by rule_name, outcome
