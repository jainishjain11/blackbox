-- question_id: S05_sim_exposure_truth_vs_detected
-- title: [SIMULATED] Exposure: injected ground truth vs detected
-- description: How much of the injected synthetic exposure the rules captured, and how much 'apparent' exposure sits on false alarms.
-- visualization: table
-- variables: 
-- metrics: S_EXPOSURE
-- sources: simulation.sim_evaluation_metrics
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. Per-record formulas, each record counted once; not a net-loss figure. Capture ratio can slightly exceed 1 because detected and injected amounts use different baselines.
select metric as measure, round(mean_value::numeric, 4) as mean_over_seeds, round(min_value::numeric, 4) as min_over_seeds, round(max_value::numeric, 4) as max_over_seeds
from simulation.sim_evaluation_metrics
where rule_name = '__exposure__'
order by metric
