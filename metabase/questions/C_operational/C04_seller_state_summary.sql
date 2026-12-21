-- question_id: C04_seller_state_summary
-- title: Seller activity by seller state
-- description: Orders and seller-order rates aggregated by the seller's state.
-- visualization: table
-- variables: min_orders
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_performance
-- evidence_class: observed
-- caveats: Rates are ratios of sums over seller-order pairs (an order with several sellers counts for each). Not filtered by date.
select seller_state, count(*) as sellers, sum(n_orders) as seller_orders, round(sum(items_value), 2) as items_value_brl,
       round(100.0 * sum(n_canceled) / nullif(sum(n_orders), 0), 3) as cancellation_rate_pct,
       round(100.0 * sum(n_late) / nullif(sum(n_on_time_eligible), 0), 3) as late_rate_pct
from marts.mart_seller_performance
where 1 = 1
  [[and n_orders >= {{min_orders}}]]
group by seller_state
order by seller_orders desc
