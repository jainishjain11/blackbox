-- question_id: S04_sim_evaluation_metrics
-- title: [SIMULATED] Detection quality vs injected ground truth
-- description: Precision, recall, F1 and false-positive rate per rule (mean over seeds), plus tp/fp/fn.
-- visualization: table
-- variables: 
-- metrics: S_PRECISION, S_RECALL, S_FPR
-- sources: simulation.sim_evaluation_metrics
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. Uses ground-truth labels that detectors never saw. Measures recovery of INJECTED patterns under this generator, not real-world performance; recall depends on how extreme the injections are.
select case when rule_name = '__overall__' then 'ALL RULES (any anomaly)' else rule_name end as rule,
       round(max(mean_value) filter (where metric = 'precision')::numeric, 4) as precision,
       round(max(mean_value) filter (where metric = 'recall')::numeric, 4) as recall,
       round(max(mean_value) filter (where metric = 'f1')::numeric, 4) as f1,
       round(max(mean_value) filter (where metric = 'fpr')::numeric, 4) as false_positive_rate,
       round(max(mean_value) filter (where metric = 'tp')::numeric, 1) as true_positives,
       round(max(mean_value) filter (where metric = 'fp')::numeric, 1) as false_positives,
       round(max(mean_value) filter (where metric = 'fn')::numeric, 1) as false_negatives,
       max(n_seeds) as seeds
from simulation.sim_evaluation_metrics
where rule_name <> '__exposure__' and metric in ('precision', 'recall', 'f1', 'fpr', 'tp', 'fp', 'fn')
group by rule_name
order by (rule_name = '__overall__'), rule_name
