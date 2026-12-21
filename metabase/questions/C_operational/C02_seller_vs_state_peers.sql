-- question_id: C02_seller_vs_state_peers
-- title: Sellers against same-state peers (descriptive)
-- description: Sellers whose cancellation or lateness differs most from the median of comparable sellers in their state.
-- visualization: table
-- variables: seller_state
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_peer_comparison
-- evidence_class: observed
-- caveats: A gap is DESCRIPTIVE, NOT seller fault and NOT a statistical test (peer medians of cancellation are often exactly 0). Confirm with the leave-one-out test in `blackbox analyze` before any escalation.
select seller_id, seller_state, n_orders, cancellation_rate_pct, peer_median_cancellation_rate_pct, cancellation_gap_pp, late_rate_pct, peer_median_late_rate_pct, late_rate_gap_pp, peer_sellers
from marts.mart_seller_peer_comparison
where comparison_status = 'compared'
  [[and seller_state = {{seller_state}}]]
order by cancellation_gap_pp desc, late_rate_gap_pp desc nulls last
limit 50
