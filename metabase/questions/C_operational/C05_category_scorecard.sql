-- question_id: C05_category_scorecard
-- title: Product category scorecard
-- description: Categories with volume, freight burden, cancellation, lateness and review score.
-- visualization: table
-- variables: category, min_orders
-- metrics: M_CATEGORY_FREIGHT_RATIO
-- sources: marts.mart_product_category_performance
-- evidence_class: observed
-- caveats: NOT filtered by date. An order with several categories counts once per category. Categories under the floor (default 30 orders) are excluded.
select category_en, n_orders, round(items_value, 2) as items_value_brl, freight_to_item_value_ratio, cancellation_rate_pct, late_rate_pct, avg_review_score
from marts.mart_product_category_performance
where is_sufficient_sample
  [[and category_en = {{category}}]]
  [[and n_orders >= {{min_orders}}]]
order by n_orders desc
limit 100
