-- id: 08_03_sim_discount_and_cost_outliers
-- title: SIMULATED: peer-relative discount and cost outliers
-- business_question: Which synthetic orders have a discount rate or a cost-to-price ratio far outside their category peers?
-- why_it_matters: Shows the peer-relative (robust z-score) approach on a ledger that has costs and discounts, which Olist lacks.
-- grain: one row per metric (discount_rate, cost_to_net_ratio)
-- metrics: orders scored, outliers (robust z > 3.5), share outliers
-- denominators: paid orders with positive net amount
-- assumptions: robust z = 0.6745 * (x - median) / max(MAD, floor) within category (Iglewicz-Hoaglin); cutoff 3.5; MAD floors 0.005 (discount) and 0.02 (cost ratio) so tight peer groups do not explode.
-- caveats: SYNTHETIC DATA ONLY. The cutoff is a conventional constant, not tuned to labels; legitimate promotions and loss-leaders will also be flagged (false positives are expected and measured by `blackbox sim evaluate`).
-- methodology: SYNTHETIC ledger: robust z-scores (median/MAD) within category (and month for discounts), cutoff 3.5.
-- exposure_method: SIMULATED: (rate - peer median) x list price; (cost ratio - peer median) x net amount (synthetic currency units).
-- affected_records: Rows of simulation.sim_detections for these rules.
-- next_step: Expect false positives from legitimate clearance sales and loss-leaders; see the sensitivity results before drawing conclusions.
-- evidence_class: simulated
-- depends_on: simulation.sim_orders
with base as (
    select order_id, category, 'discount_rate' as metric, discount_rate::double precision as x, 0.005::double precision as floor_scale
    from simulation.sim_orders where status = 'paid' and net_amount > 0
    union all
    select order_id, category, 'cost_to_net_ratio', (cost_amount / net_amount)::double precision, 0.02::double precision
    from simulation.sim_orders where status = 'paid' and net_amount > 0
), med as (
    select metric, category, percentile_cont(0.5) within group (order by x) as m from base group by metric, category
), dev as (
    select b.metric, b.category, abs(b.x - med.m) as d from base b join med using (metric, category)
), mad as (
    select metric, category, percentile_cont(0.5) within group (order by d) as mad from dev group by metric, category
), scored as (
    select b.metric, b.order_id, 0.6745 * (b.x - med.m) / greatest(mad.mad, b.floor_scale) as robust_z
    from base b join med using (metric, category) join mad using (metric, category)
)
select metric, count(*) as orders_scored, count(*) filter (where robust_z > 3.5) as outliers_z_gt_3_5,
       round(100.0 * count(*) filter (where robust_z > 3.5) / count(*), 3) as pct_outliers
from scored group by metric order by metric
