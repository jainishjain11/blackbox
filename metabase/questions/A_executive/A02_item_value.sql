-- question_id: A02_item_value
-- title: Item value (BRL, price only)
-- description: Sum of item prices; excludes freight. A marketplace GMV-like measure, not Olist revenue.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_ITEM_VALUE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Orders without item rows contribute 0.
select sum(item_value_brl) as item_value_brl
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
