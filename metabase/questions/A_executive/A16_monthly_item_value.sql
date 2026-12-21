-- question_id: A16_monthly_item_value
-- title: Monthly item value (BRL)
-- description: Item value by purchase month.
-- visualization: line
-- variables: start_date, end_date, customer_state
-- metrics: M_ITEM_VALUE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Price only; freight excluded. Edge months are sparse.
select purchase_month, sum(item_value_brl) as item_value_brl
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
