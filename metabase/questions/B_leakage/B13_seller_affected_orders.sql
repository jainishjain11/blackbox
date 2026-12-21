-- question_id: B13_seller_affected_orders
-- title: Seller drill-down: this seller's orders that have findings
-- description: Orders involving the selected seller that appear in the findings queue.
-- visualization: table
-- variables: seller_id
-- metrics: -
-- sources: intermediate.int_seller_orders, marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: An order with several sellers appears for each of them; a finding on the order is not attributable to one seller.
select f.order_id, f.finding_type, f.severity, round(f.amount_at_issue_brl, 2) as amount_at_issue_brl, f.explanation, so.order_status, so.n_items, round(so.items_value, 2) as seller_items_value_brl
from intermediate.int_seller_orders so
join marts.mart_leakage_findings f on f.order_id = so.order_id
where so.seller_id = {{seller_id}}
order by case f.severity when 'high' then 1 when 'medium' then 2 when 'low' then 3 else 4 end, f.amount_at_issue_brl desc nulls last
limit 200
