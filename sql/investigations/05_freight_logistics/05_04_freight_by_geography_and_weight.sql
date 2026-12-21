-- id: 05_04_freight_by_geography_and_weight
-- title: Freight burden by same-state vs cross-state shipping and weight band
-- business_question: How much does freight weigh against item value for local versus interstate shipments, and for heavier items?
-- why_it_matters: Separates distance and weight effects on the freight cost customers face.
-- grain: one row per (is_same_state, weight_band)
-- metrics: items, item value, freight, freight-to-item-value ratio (ratio of sums), rank by ratio
-- denominators: item value of the cell
-- assumptions: seller_state vs customer_state is a coarse proxy for distance; weight bands are descriptive bins on product_weight_g.
-- caveats: association only; mix of products differs between cells (heavier items are not the same goods as light ones).
-- methodology: Ratio of sums of freight to item value by same-state vs cross-state and weight band.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Items in the route and weight cell.
-- next_step: Compare with distance data if obtained (not used in this project).
-- evidence_class: observed
-- depends_on: marts.mart_freight_analysis
select
    is_same_state, weight_band,
    sum(n_items)                                              as items,
    sum(items_value)                                          as items_value_brl,
    sum(freight_value)                                        as freight_value_brl,
    round(sum(freight_value) / sum(items_value), 4)           as freight_to_item_value_ratio,
    rank() over (order by sum(freight_value) / sum(items_value) desc) as rank_highest_burden
from marts.mart_freight_analysis
group by is_same_state, weight_band
order by freight_to_item_value_ratio desc
