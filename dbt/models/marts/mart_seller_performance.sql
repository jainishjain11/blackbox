{#- GRAIN: one row per seller. Orders are attributed to every seller on them (see int_seller_orders).
    Rates use explicit denominators: cancellation over all the seller's orders; lateness over on-time-eligible orders. -#}
select
    so.seller_id,
    max(so.seller_state)                                                      as seller_state,
    count(*)                                                                  as n_orders,
    sum(so.n_items)                                                           as n_items,
    sum(so.items_value)                                                       as items_value,
    sum(so.freight_value)                                                     as freight_value,
    case when sum(so.items_value) > 0 then round(sum(so.freight_value) / sum(so.items_value), 4) end as freight_to_item_value_ratio,
    count(*) filter (where so.order_status = 'canceled')                      as n_canceled,
    round(100.0 * count(*) filter (where so.order_status = 'canceled') / count(*), 3) as cancellation_rate_pct,
    count(*) filter (where so.on_time_eligible)                               as n_on_time_eligible,
    count(*) filter (where so.on_time_eligible and so.is_late)                as n_late,
    case when count(*) filter (where so.on_time_eligible) > 0
         then round(100.0 * count(*) filter (where so.on_time_eligible and so.is_late) / count(*) filter (where so.on_time_eligible), 3) end as late_rate_pct,
    count(so.latest_review_score)                                             as n_reviewed_orders,
    round(avg(so.latest_review_score), 3)                                     as avg_review_score,
    count(*) >= {{ var('min_sample_orders') }}                                as is_sufficient_sample
from {{ ref('int_seller_orders') }} so
group by so.seller_id
