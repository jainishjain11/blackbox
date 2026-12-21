-- id: 01_03_monthly_order_volume_and_value
-- title: Monthly order volume and item value with a rolling baseline
-- business_question: How did order volume and item value evolve month by month?
-- why_it_matters: Trends are only meaningful when sparse edge months are not mistaken for collapses.
-- grain: one row per purchase month
-- metrics: orders, item_value_brl, 3-month trailing average of orders (including the current month), month-over-month change %
-- denominators: orders = all orders by purchase month; item value = sum of item prices (freight excluded)
-- assumptions: calendar month of the purchase timestamp (naive local time); orders without item rows add 0 value.
-- caveats: the first and last months of the window are partial/sparse (flagged); rolling average uses fewer points at the start.
-- methodology: Monthly order counts and item value; 3-month trailing average and month-over-month change; sparse edge months flagged.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Not applicable: aggregate result (no individual records).
-- next_step: Read trends only on non-edge months; investigate any level shift with 03_04 and 04_01.
-- evidence_class: observed
-- depends_on: staging.stg_orders, intermediate.int_order_item_totals
with monthly as (
    select o.purchase_month, count(*) as orders, coalesce(sum(i.items_value), 0) as item_value_brl
    from staging.stg_orders o
    left join intermediate.int_order_item_totals i using (order_id)
    group by o.purchase_month
)
select
    purchase_month, orders, item_value_brl,
    round(avg(orders) over (order by purchase_month rows between 2 preceding and current row), 1) as orders_3m_trailing_avg,
    round(100.0 * (orders - lag(orders) over (order by purchase_month)) / nullif(lag(orders) over (order by purchase_month), 0), 1) as orders_mom_change_pct,
    (purchase_month = min(purchase_month) over () or purchase_month = max(purchase_month) over ()) as is_edge_month
from monthly
order by purchase_month
