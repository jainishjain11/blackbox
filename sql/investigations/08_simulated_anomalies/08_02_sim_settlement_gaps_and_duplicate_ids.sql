-- id: 08_02_sim_settlement_gaps_and_duplicate_ids
-- title: SIMULATED: settlement gaps and duplicated settlement ids
-- business_question: In the synthetic ledger, which paid orders have no settlement after the usual lag, and which settlement ids appear more than once?
-- why_it_matters: Missing settlements are cash not received; duplicate ids are double-booked cash.
-- grain: one row per candidate pattern
-- metrics: candidate records, amount (unsettled gross receivable; extra settlement rows' net amount)
-- denominators: none
-- assumptions: overdue = paid_date + P95 of observed settlement lag (derived from settled orders) is before the run's as-of date; duplicate = settlement_id repeated beyond its first row.
-- caveats: SYNTHETIC DATA ONLY. Orders inside the lag window are legitimately unsettled and are not flagged. The P95 lag means about 5% of legitimately slow settlements can be flagged.
-- methodology: SYNTHETIC ledger: overdue = payment older than the P95 of observed settlement lag with no settlement row; duplicate = settlement_id repeated.
-- exposure_method: SIMULATED: gross receivable of unsettled orders; net amount of repeated settlement rows (synthetic currency units).
-- affected_records: Rows of simulation.sim_detections for these rules.
-- next_step: Check how many legitimately slow settlements the P95 cutoff flags (false positives) in the evaluation.
-- evidence_class: simulated
-- depends_on: simulation.sim_payments, simulation.sim_settlements, simulation.sim_run_metadata
with meta as (select (select value::date from simulation.sim_run_metadata where key = 'as_of_date') as as_of),
lag_days as (
    select (percentile_cont(0.95) within group (order by s.settled_date - p.paid_date))::numeric as p95
    from simulation.sim_settlements s join simulation.sim_payments p using (order_id)
),
overdue as (
    select p.order_id, p.amount from simulation.sim_payments p, meta, lag_days
    where p.paid_date + ceil(lag_days.p95)::int < meta.as_of
      and not exists (select 1 from simulation.sim_settlements s where s.order_id = p.order_id)
),
dups as (
    select settlement_row_id, net_amount,
           row_number() over (partition by settlement_id order by settlement_row_id) as occurrence
    from simulation.sim_settlements
)
select 'missing_settlement_candidate' as pattern, count(*) as candidate_records, round(coalesce(sum(amount), 0), 2) as amount_brl_equivalent from overdue
union all
select 'duplicate_settlement_id_candidate', count(*), round(coalesce(sum(net_amount), 0), 2) from dups where occurrence > 1
