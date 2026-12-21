-- question_id: A13_observed_exposure_table
-- title: Observed reconciliation exposure: buckets (NOT a loss figure)
-- description: The four mutually exclusive reconciliation buckets and their total, with what each one means.
-- visualization: table
-- variables: start_date, end_date, customer_state
-- metrics: M_OBSERVED_EXPOSURE
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: OBSERVED DISCREPANCIES, NOT FINANCIAL LOSSES. Buckets are mutually exclusive so the total double-counts nothing, but ~98% of it is payments without item rows, which the data cannot interpret.
with f as (select * from marts.mart_monthly_kpis
  where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]])
select bucket, orders, amount_brl, evidence_class, meaning
from (
  select 1 as sort, 'Overpaid gap' as bucket, sum(overpaid_orders) as orders, sum(overpaid_amount_brl) as amount_brl, 'observed' as evidence_class,
         'Paid more than item price + freight (beyond 0.01 BRL)' as meaning from f
  union all
  select 2, 'Underpaid gap', sum(underpaid_orders), sum(underpaid_amount_brl), 'observed', 'Paid less than item price + freight (beyond 0.01 BRL)' from f
  union all
  select 3, 'Payments without item rows', sum(payment_without_items_orders), sum(payment_without_items_amount_brl), 'observed',
         'Payments recorded with no item rows to compare against (extract gap or structural; cause unknown)' from f
  union all
  select 4, 'Items without payment rows', sum(items_without_payment_orders), sum(items_without_payment_amount_brl), 'observed',
         'Item value with no payment row' from f
  union all
  select 5, 'TOTAL in dispute for reconciliation (NOT a loss)', sum(overpaid_orders + underpaid_orders + payment_without_items_orders + items_without_payment_orders),
         sum(overpaid_amount_brl) + sum(underpaid_amount_brl) + sum(payment_without_items_amount_brl) + sum(items_without_payment_amount_brl),
         'observed', 'Sum of the four buckets above' from f
) t
order by sort
