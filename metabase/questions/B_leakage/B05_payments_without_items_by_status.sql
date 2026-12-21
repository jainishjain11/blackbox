-- question_id: B05_payments_without_items_by_status
-- title: Payments without item rows, by order status (OBSERVED)
-- description: Which order statuses hold the payments that have no item rows.
-- visualization: bar
-- variables: start_date, end_date, customer_state, order_status
-- metrics: -
-- sources: marts.mart_leakage_findings
-- evidence_class: observed
-- caveats: NOT EVIDENCE OF LOSS. The data cannot say whether these payments were refunded or the items are missing from the extract.
select order_status, count(*) as orders, round(sum(amount_at_issue_brl), 2) as payments_recorded_brl
from marts.mart_leakage_findings
where rule_id = 'RECON-NO-ITEMS'
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
  [[and order_status = {{order_status}}]]
group by order_status
order by orders desc
