-- question_id: C01_seller_scorecard
-- title: Seller scorecard (sample-size floor applied)
-- description: Sellers ranked by orders, with volume, cancellation, lateness, reviews and freight burden.
-- visualization: table
-- variables: seller_state, min_orders
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_performance
-- evidence_class: observed
-- caveats: NOT filtered by date. Descriptive rates, not a verdict on any seller. Sellers under the floor (default 30 orders) are excluded, not cleared. An order with several sellers counts for each.
select seller_id, seller_state, n_orders, round(items_value, 2) as items_value_brl, cancellation_rate_pct, late_rate_pct, avg_review_score, freight_to_item_value_ratio
from marts.mart_seller_performance
where is_sufficient_sample
  [[and seller_state = {{seller_state}}]]
  [[and n_orders >= {{min_orders}}]]
order by n_orders desc
limit 100
