-- id: 08_01_sim_refund_duplicates_and_over_eligible
-- title: SIMULATED: refund anomaly candidates
-- business_question: In the synthetic ledger, how many refunds look like duplicates, and how many exceed what the order allows?
-- why_it_matters: Demonstrates the refund controls the project would apply to a real ledger (Olist has no refund data).
-- grain: one row per candidate pattern
-- metrics: candidate records, amount at stake (duplicate = amount of the repeated refund; over-eligible = excess over the eligible remainder)
-- denominators: none (counts of candidates)
-- assumptions: duplicate = same order, same item_ref and same amount as an earlier refund within 7 days; eligible = net_amount + shipping_amount minus refunds already issued (by date, then id); tolerance 0.01.
-- caveats: SYNTHETIC DATA ONLY. Candidates are leads, not findings; real refunds can legitimately repeat. No ground-truth labels are read here.
-- methodology: SQL window rules over the SYNTHETIC refund table: same-amount repeat within 7 days; refund above the eligible remainder.
-- exposure_method: SIMULATED: duplicate = amount of the repeated refund; over-eligible = refund minus eligible remainder (synthetic currency units).
-- affected_records: Rows of simulation.sim_detections for these rules (SIMULATED tab of the Leakage Investigation dashboard).
-- next_step: Compare candidates with the evaluation metrics before trusting these rules on any real ledger.
-- evidence_class: simulated
-- depends_on: simulation.sim_refunds, simulation.sim_orders
with r as (
    select f.refund_id, f.order_id, f.refund_amount, f.refund_date,
           o.net_amount + o.shipping_amount as eligible,
           lag(f.refund_date) over (partition by f.order_id, f.item_ref, f.refund_amount order by f.refund_date, f.refund_id) as prev_same_date,
           coalesce(sum(f.refund_amount) over (partition by f.order_id order by f.refund_date, f.refund_id
                    rows between unbounded preceding and 1 preceding), 0) as prior_refunded
    from simulation.sim_refunds f join simulation.sim_orders o using (order_id)
)
select 'duplicate_refund_candidate' as pattern, count(*) as candidate_records, round(coalesce(sum(refund_amount), 0), 2) as amount_brl_equivalent
from r where prev_same_date is not null and refund_date - prev_same_date <= 7
union all
select 'refund_above_eligible_candidate', count(*), round(coalesce(sum(refund_amount + prior_refunded - eligible), 0), 2)
from r where refund_amount > eligible - prior_refunded + 0.01
