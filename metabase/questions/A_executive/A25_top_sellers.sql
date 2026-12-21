-- question_id: A25_top_sellers
-- title: Top 10 sellers by item value
-- description: Sellers with the most item value, with cancellation and late rates alongside.
-- visualization: table
-- variables: 
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_performance
-- evidence_class: observed
-- caveats: NOT filtered by date or state. Seller attribution counts an order for every seller on it. Rates are descriptive.
select seller_id, seller_state, n_orders, round(items_value, 2) as items_value_brl, cancellation_rate_pct, late_rate_pct, avg_review_score
from marts.mart_seller_performance
where is_sufficient_sample
order by items_value desc
limit 10
