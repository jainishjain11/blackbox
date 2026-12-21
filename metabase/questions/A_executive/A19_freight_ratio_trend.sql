-- question_id: A19_freight_ratio_trend
-- title: Freight-to-item-value ratio by month
-- description: Freight burden over time (ratio of sums).
-- visualization: line
-- variables: start_date, end_date, customer_state
-- metrics: M_FREIGHT_RATIO
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Mix of products changes over time; a rising ratio is not by itself a logistics problem.
select purchase_month, round(sum(freight_value_brl) / nullif(sum(item_value_brl), 0), 4) as freight_to_item_value_ratio
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by purchase_month
order by purchase_month
