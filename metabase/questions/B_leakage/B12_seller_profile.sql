-- question_id: B12_seller_profile
-- title: Seller drill-down: profile and peer comparison
-- description: The selected seller's volume, rates and the same-state peer median.
-- visualization: table
-- variables: seller_id
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_peer_comparison
-- evidence_class: observed
-- caveats: A gap to the peer median is DESCRIPTIVE and NOT seller fault; peer medians of cancellation are often exactly 0.
select seller_id, seller_state, n_orders, round(items_value, 2) as items_value_brl, cancellation_rate_pct, peer_median_cancellation_rate_pct, cancellation_gap_pp,
       late_rate_pct, peer_median_late_rate_pct, late_rate_gap_pp, avg_review_score, peer_median_review_score, comparison_status, peer_sellers
from marts.mart_seller_peer_comparison
where seller_id = {{seller_id}}
