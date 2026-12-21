-- question_id: A21_reconciliation_status_mix
-- title: Orders by reconciliation status
-- description: How orders split across the six mutually exclusive reconciliation statuses.
-- visualization: bar
-- variables: start_date, end_date, customer_state
-- metrics: -
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Only reconciled/overpaid/underpaid orders are comparable.
with f as (select * from marts.mart_monthly_kpis
  where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]])
select status, orders from (
  select 'reconciled' as status, sum(reconciled_orders) as orders from f
  union all select 'overpaid', sum(overpaid_orders) from f
  union all select 'underpaid', sum(underpaid_orders) from f
  union all select 'payment_without_items', sum(payment_without_items_orders) from f
  union all select 'items_without_payment', sum(items_without_payment_orders) from f
  union all select 'no_items_no_payments', sum(no_items_no_payments_orders) from f
) t order by orders desc
