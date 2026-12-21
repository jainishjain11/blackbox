-- id: 05_01_freight_burden_by_category
-- title: Freight burden by product category
-- business_question: Which product categories carry the heaviest freight relative to item value?
-- why_it_matters: High freight-to-value categories are where shipping cost is most likely to deter or erode value.
-- grain: one row per product category (sufficient samples only)
-- metrics: orders, item value, freight, freight-to-item-value ratio (ratio of sums), rank, percent rank, gap to the all-category ratio
-- denominators: item value of the category's items; sample threshold = 30 orders
-- assumptions: ratio of sums (sum freight / sum price), not an average of per-item ratios; freight_value as recorded per item row.
-- caveats: descriptive; the ratio is high where items are cheap, not necessarily where logistics are inefficient.
-- methodology: Ratio of sums (freight / item price) per category with a 30-order minimum; rank and percent rank.
-- exposure_method: Freight-to-item-value ratio: not a cost or loss measure.
-- affected_records: Items in the category (Operational dashboard category filter).
-- next_step: For high-ratio categories check price level and product weight before concluding anything about logistics.
-- evidence_class: observed
-- depends_on: marts.mart_product_category_performance
with overall as (select sum(freight_value) / sum(items_value) as r from marts.mart_product_category_performance)
select
    c.category_en, c.n_orders, c.items_value, c.freight_value, c.freight_to_item_value_ratio,
    rank() over (order by c.freight_to_item_value_ratio desc)                          as rank_highest_burden,
    round((percent_rank() over (order by c.freight_to_item_value_ratio))::numeric, 3)  as percent_rank,
    round(c.freight_to_item_value_ratio - overall.r, 4)                                as gap_to_overall_ratio
from marts.mart_product_category_performance c cross join overall
where c.is_sufficient_sample
order by c.freight_to_item_value_ratio desc
