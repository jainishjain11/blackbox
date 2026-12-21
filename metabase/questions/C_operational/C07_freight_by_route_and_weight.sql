-- question_id: C07_freight_by_route_and_weight
-- title: Freight burden: same-state vs cross-state, by weight band
-- description: How freight weighs against item value by shipping route type and product weight.
-- visualization: bar
-- variables: customer_state, seller_state
-- metrics: M_ROUTE_FREIGHT_RATIO
-- sources: marts.mart_freight_analysis
-- evidence_class: observed
-- caveats: Seller state vs customer state is a coarse proxy for distance; heavier goods are different products. Association only.
select case when is_same_state then 'same state' else 'cross state' end as route_type, weight_band,
       sum(n_items) as items, round(sum(freight_value) / nullif(sum(items_value), 0), 4) as freight_to_item_value_ratio
from marts.mart_freight_analysis
where 1 = 1
  [[and customer_state = {{customer_state}}]]
  [[and seller_state = {{seller_state}}]]
group by is_same_state, weight_band
order by freight_to_item_value_ratio desc
