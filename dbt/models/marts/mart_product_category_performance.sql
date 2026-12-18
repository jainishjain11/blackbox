{#- GRAIN: one row per English product category ('unknown_category' for products without one). Order-level rates are
    computed on distinct (category, order) pairs, so an order is counted once per category. -#}
select
    co.category_en,
    count(*)                                                                  as n_orders,
    sum(co.n_items)                                                           as n_items,
    sum(co.items_value)                                                       as items_value,
    sum(co.freight_value)                                                     as freight_value,
    case when sum(co.items_value) > 0 then round(sum(co.freight_value) / sum(co.items_value), 4) end as freight_to_item_value_ratio,
    round(100.0 * count(*) filter (where co.order_status = 'canceled') / count(*), 3) as cancellation_rate_pct,
    count(*) filter (where co.on_time_eligible)                               as n_on_time_eligible,
    case when count(*) filter (where co.on_time_eligible) > 0
         then round(100.0 * count(*) filter (where co.on_time_eligible and co.is_late) / count(*) filter (where co.on_time_eligible), 3) end as late_rate_pct,
    count(co.latest_review_score)                                             as n_reviewed_orders,
    round(avg(co.latest_review_score), 3)                                     as avg_review_score,
    count(*) >= {{ var('min_sample_orders') }}                                as is_sufficient_sample
from {{ ref('int_category_orders') }} co
group by co.category_en
