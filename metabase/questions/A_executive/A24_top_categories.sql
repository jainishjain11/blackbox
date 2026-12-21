-- question_id: A24_top_categories
-- title: Top 10 product categories by item value
-- description: Categories with the most item value (categories with >= 30 orders).
-- visualization: row
-- variables: 
-- metrics: -
-- sources: marts.mart_product_category_performance
-- evidence_class: observed
-- caveats: NOT filtered by date or state (category mart has no time grain). An order with several categories counts once per category.
select category_en, n_orders, round(items_value, 2) as items_value_brl
from marts.mart_product_category_performance
where is_sufficient_sample
order by items_value desc
limit 10
