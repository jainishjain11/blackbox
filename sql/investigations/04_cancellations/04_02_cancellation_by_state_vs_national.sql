-- id: 04_02_cancellation_by_state_vs_national
-- title: Cancellation rate by customer state against the national rate
-- business_question: Do some customer states cancel more (or less) than the national rate beyond what sample size would explain?
-- why_it_matters: Peer-relative comparison with uncertainty avoids ranking small states on noise.
-- grain: one row per customer_state
-- metrics: orders, canceled, rate, national rate, gap in percentage points, Wilson 95% interval, verdict vs national
-- denominators: all orders from customers in the state
-- assumptions: each order is an independent Bernoulli trial (an approximation); z = 1.96; minimum sample = 30 orders.
-- caveats: ~27 states are compared at 95%, so one or two 'different' verdicts are expected by chance alone (multiple comparisons); state is the CUSTOMER's state, not the seller's.
-- methodology: Wilson 95% interval of each state's cancellation rate against the national rate; minimum 30 orders.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Canceled orders for the state.
-- next_step: Treat a single distinguishable state as a lead, not a result (multiple comparisons); check the seller and product mix in that state.
-- evidence_class: observed
-- depends_on: marts.mart_cancellation_analysis
with s as (
    select customer_state, sum(n_orders) as n, sum(n_canceled) as k
    from marts.mart_cancellation_analysis group by customer_state
), nat as (select sum(k)::numeric / sum(n) as p from s), w as (
    select s.customer_state, s.n, s.k, s.k::numeric / s.n as p_hat, 1.96::numeric as z, nat.p as p_nat from s cross join nat
)
select customer_state, n as orders, k as canceled,
       round(100 * p_hat, 3) as rate_pct, round(100 * p_nat, 3) as national_rate_pct,
       round(100 * (p_hat - p_nat), 3) as gap_pp,
       round(100 * ((p_hat + z*z/(2*n)) - z * sqrt(p_hat*(1-p_hat)/n + z*z/(4*n*n))) / (1 + z*z/n), 3) as wilson_lower_pct,
       round(100 * ((p_hat + z*z/(2*n)) + z * sqrt(p_hat*(1-p_hat)/n + z*z/(4*n*n))) / (1 + z*z/n), 3) as wilson_upper_pct,
       (n >= 30) as is_sufficient_sample,
       case when n < 30 then 'insufficient_sample'
            when ((p_hat + z*z/(2*n)) - z * sqrt(p_hat*(1-p_hat)/n + z*z/(4*n*n))) / (1 + z*z/n) > p_nat then 'above_national'
            when ((p_hat + z*z/(2*n)) + z * sqrt(p_hat*(1-p_hat)/n + z*z/(4*n*n))) / (1 + z*z/n) < p_nat then 'below_national'
            else 'not_distinguishable' end as vs_national
from w
order by gap_pp desc
