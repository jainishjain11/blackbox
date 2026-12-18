-- id: 03_05_join_fanout_demonstration
-- title: Why grain matters: the cost of joining items to payments directly
-- business_question: How wrong would payment totals be if order items were joined straight to payment rows?
-- why_it_matters: Items and payments are both one-to-many from the order, so a direct join repeats amounts; this is the most common financial-analytics error.
-- grain: one row (whole dataset)
-- metrics: correct total paid, naive joined total, inflation %, correct vs naive expected amount
-- denominators: none
-- assumptions: correct = payments aggregated per order; naive = SUM over item x payment row pairs.
-- caveats: purely a method demonstration; the naive figures must never be used as results.
-- evidence_class: observed
-- depends_on: staging.stg_order_items, staging.stg_order_payments
with correct as (
    select (select sum(payment_value) from staging.stg_order_payments) as paid,
           (select sum(item_total) from staging.stg_order_items)       as expected
), naive as (
    select sum(p.payment_value) as paid, sum(i.item_total) as expected
    from staging.stg_order_items i join staging.stg_order_payments p using (order_id)
)
select round(correct.paid, 2) as correct_total_paid_brl, round(naive.paid, 2) as naive_total_paid_brl,
       round(100.0 * (naive.paid / correct.paid - 1), 2) as paid_inflation_pct,
       round(correct.expected, 2) as correct_expected_brl, round(naive.expected, 2) as naive_expected_brl,
       round(100.0 * (naive.expected / correct.expected - 1), 2) as expected_inflation_pct
from correct, naive
