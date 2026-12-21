-- question_id: S01_sim_run_info
-- title: [SIMULATED] Run information
-- description: Seed, snapshot date and evaluation provenance of the synthetic ledger currently loaded.
-- visualization: table
-- variables: 
-- metrics: -
-- sources: simulation.sim_run_metadata, simulation.sim_evaluation_run
-- evidence_class: simulated
-- caveats: SYNTHETIC DATA ONLY. Never Olist observations; synthetic currency units, never BRL. Detection rules never read the ground-truth labels.
select 'ledger seed' as item, value from simulation.sim_run_metadata where key = 'seed'
union all select 'snapshot (as-of) date', value from simulation.sim_run_metadata where key = 'as_of_date'
union all select 'evaluation seeds', n_seeds::text from simulation.sim_evaluation_run
union all select 'orders per synthetic run', n_orders::text from simulation.sim_evaluation_run
union all select 'statement', statement from simulation.sim_evaluation_run
