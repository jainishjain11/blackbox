-- id: 06_03_category_review_and_lateness_ranking
-- title: Product categories ranked by satisfaction and lateness
-- business_question: Which categories combine low review scores with high late-delivery rates?
-- why_it_matters: Points at categories where fulfilment problems and dissatisfaction coincide.
-- grain: one row per category (sufficient samples: >= 30 orders and >= 30 reviewed orders)
-- metrics: orders, mean review score, late rate, gap of the category score to the overall mean, ranks
-- denominators: reviewed orders (score), on-time-eligible orders (lateness); an order counts once per category it contains
-- assumptions: overall mean = review-weighted mean over all categories.
-- caveats: association only; a low score may reflect the product, not delivery.
-- methodology: Rank categories by mean review score and late rate (>= 30 orders and >= 30 reviews).
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Orders in the category.
-- next_step: Check whether low-score categories also show late delivery or high freight burden; do not infer causes.
-- evidence_class: observed
-- depends_on: marts.mart_product_category_performance
with overall as (
    select sum(avg_review_score * n_reviewed_orders) / sum(n_reviewed_orders) as mean_score
    from marts.mart_product_category_performance where n_reviewed_orders > 0
)
select c.category_en, c.n_orders, c.n_reviewed_orders, c.avg_review_score, c.late_rate_pct,
       round(c.avg_review_score - overall.mean_score, 3)                         as score_gap_to_overall,
       rank() over (order by c.avg_review_score asc)                              as rank_lowest_score,
       rank() over (order by c.late_rate_pct desc nulls last)                     as rank_highest_late_rate
from marts.mart_product_category_performance c cross join overall
where c.is_sufficient_sample and c.n_reviewed_orders >= 30
order by rank_lowest_score
limit 30
