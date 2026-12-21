-- question_id: C06_category_freight_burden
-- title: Freight burden by category (top 15)
-- description: Categories with the highest freight relative to item value.
-- visualization: row
-- variables: min_orders
-- metrics: M_CATEGORY_FREIGHT_RATIO
-- sources: marts.mart_product_category_performance
-- evidence_class: observed
-- caveats: DESCRIPTIVE. The ratio is high where goods are cheap; it does not show inefficient logistics. Not filtered by date.
select category_en, n_orders, freight_to_item_value_ratio
from marts.mart_product_category_performance
where is_sufficient_sample and freight_to_item_value_ratio is not null
  [[and n_orders >= {{min_orders}}]]
order by freight_to_item_value_ratio desc
limit 15
