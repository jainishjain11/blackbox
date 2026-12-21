-- id: 06_01_seller_cancellation_vs_state_peers
-- title: Seller cancellation rate against sellers in the same state
-- business_question: Which sellers cancel noticeably more than comparable sellers in their own state?
-- why_it_matters: Peer-relative comparison avoids blaming sellers for conditions their whole region faces.
-- grain: one row per seller (top 25 by gap to the peer median)
-- metrics: orders, canceled, cancellation rate, peer median rate, gap in percentage points, percent rank within the state
-- denominators: all orders involving the seller (an order with several sellers counts for each)
-- assumptions: peers = sellers in the same state with >= 30 orders; a peer group needs >= 5 such sellers.
-- caveats: A GAP IS NOT SELLER FAULT. It is a descriptive ranking; categories, order mix and chance all contribute. Small sellers are excluded, not cleared.
-- methodology: Seller cancellation rate against the same-state peer median (sellers with >= 30 orders; groups of >= 5).
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: The seller's canceled orders (seller drill-down).
-- next_step: Confirm with the leave-one-out test in `blackbox analyze` before escalating any seller.
-- evidence_class: observed
-- depends_on: marts.mart_seller_performance
with s as (
    select seller_id, seller_state, n_orders, n_canceled, cancellation_rate_pct
    from marts.mart_seller_performance where is_sufficient_sample
), peer as (
    select seller_state, count(*) as peer_sellers,
           (percentile_cont(0.5) within group (order by cancellation_rate_pct))::numeric as peer_median_rate_pct
    from s group by seller_state having count(*) >= 5
)
select s.seller_id, s.seller_state, s.n_orders, s.n_canceled, s.cancellation_rate_pct,
       peer.peer_sellers, round(peer.peer_median_rate_pct, 3) as peer_median_rate_pct,
       round(s.cancellation_rate_pct - peer.peer_median_rate_pct, 3) as gap_pp,
       round((percent_rank() over (partition by s.seller_state order by s.cancellation_rate_pct))::numeric, 3) as percent_rank_in_state
from s join peer using (seller_state)
order by gap_pp desc, s.seller_id
limit 25
