-- question_id: B10_order_items
-- title: Order drill-down: item rows (products and sellers)
-- description: Item rows of the selected order with product category and seller: click a seller to open the seller view.
-- visualization: table
-- variables: order_id
-- metrics: -
-- sources: intermediate.int_order_item_enriched
-- evidence_class: observed
-- caveats: Prices and freight in BRL as recorded; one row per item.
select order_item_id, product_id, category_en, seller_id, seller_state, price, freight_value, item_total
from intermediate.int_order_item_enriched
where order_id = {{order_id}}
order by order_item_id
