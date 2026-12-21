-- question_id: B14_category_affected_orders
-- title: Product-category drill-down: orders with findings
-- description: Orders containing the selected product category that appear in the findings queue.
-- visualization: table
-- variables: drill_category
-- metrics: -
-- sources: intermediate.int_category_orders, marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: An order with several categories appears under each; findings are order-level, not product-level.
select f.order_id, f.finding_type, f.severity, round(f.amount_at_issue_brl, 2) as amount_at_issue_brl, f.explanation, co.n_items, round(co.items_value, 2) as category_items_value_brl
from intermediate.int_category_orders co
join marts.mart_leakage_findings f on f.order_id = co.order_id
where co.category_en = {{drill_category}}
order by case f.severity when 'high' then 1 when 'medium' then 2 when 'low' then 3 else 4 end, f.amount_at_issue_brl desc nulls last
limit 200
