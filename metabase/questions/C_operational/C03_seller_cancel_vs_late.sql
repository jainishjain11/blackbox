-- question_id: C03_seller_cancel_vs_late
-- title: Sellers: cancellation rate vs late-delivery rate
-- description: Each dot is a seller with at least 30 orders; size shows order volume.
-- visualization: scatter
-- variables: seller_state
-- metrics: M_SELLER_CANCEL_RATE, M_SELLER_LATE_RATE
-- sources: marts.mart_seller_performance
-- evidence_class: observed
-- caveats: Correlation is not causation: the two rates may share a cause (product, route) or none. Not filtered by date.
select seller_id, late_rate_pct, cancellation_rate_pct, n_orders
from marts.mart_seller_performance
where is_sufficient_sample and late_rate_pct is not null
  [[and seller_state = {{seller_state}}]]
