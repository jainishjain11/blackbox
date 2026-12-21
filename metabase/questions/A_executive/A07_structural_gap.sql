-- question_id: A07_structural_gap
-- title: Payments without item rows (BRL)
-- description: Payments recorded on orders that have no item rows, so they cannot be compared with item value.
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_STRUCTURAL_GAP
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Mostly canceled/unavailable orders. The data cannot say whether this was refunded or the items are missing from the extract. NOT EVIDENCE OF LOSS.
select sum(payment_without_items_amount_brl) as payments_without_items_brl
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
