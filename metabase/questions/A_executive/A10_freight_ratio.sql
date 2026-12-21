-- question_id: A10_freight_ratio
-- title: Freight-to-item-value ratio
-- description: Total freight divided by total item price.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_FREIGHT_RATIO
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: High where goods are cheap; not a measure of logistics efficiency.
select round(sum(freight_value_brl) / nullif(sum(item_value_brl), 0), 4) as freight_to_item_value_ratio
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
