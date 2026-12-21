{#- GRAIN: one row per seller. Compares each sufficiently large seller (>= min_sample_orders) with the MEDIAN of its same-state peers
    (>= min_peer_sellers comparable sellers). This is a DESCRIPTIVE peer comparison, not a statistical test and not a judgement of
    the seller: peer medians of cancellation are often exactly 0, so any gap can look large. See `blackbox analyze` for the
    leave-one-out binomial test with false-discovery control. Sellers that cannot be compared say why in comparison_status. -#}
with base as (select * from {{ ref('mart_seller_performance') }}),
peer as (
    select seller_state,
           count(*)                                                                                  as peer_sellers,
           (percentile_cont(0.5) within group (order by cancellation_rate_pct))::numeric             as peer_median_cancellation_rate_pct,
           (percentile_cont(0.5) within group (order by late_rate_pct))::numeric                     as peer_median_late_rate_pct,
           (percentile_cont(0.5) within group (order by avg_review_score))::numeric                  as peer_median_review_score
    from base where is_sufficient_sample
    group by seller_state
)
select
    b.seller_id, b.seller_state, b.n_orders, b.items_value, b.cancellation_rate_pct, b.late_rate_pct, b.avg_review_score,
    b.freight_to_item_value_ratio, b.is_sufficient_sample,
    case when not b.is_sufficient_sample then 'insufficient_sample'
         when p.peer_sellers is null or p.peer_sellers < {{ var('min_peer_sellers') }} then 'insufficient_peers'
         else 'compared' end                                                                          as comparison_status,
    p.peer_sellers,
    round(p.peer_median_cancellation_rate_pct, 3)                                                    as peer_median_cancellation_rate_pct,
    round(p.peer_median_late_rate_pct, 3)                                                            as peer_median_late_rate_pct,
    round(p.peer_median_review_score, 3)                                                             as peer_median_review_score,
    case when b.is_sufficient_sample and p.peer_sellers >= {{ var('min_peer_sellers') }}
         then round(b.cancellation_rate_pct - p.peer_median_cancellation_rate_pct, 3) end            as cancellation_gap_pp,
    case when b.is_sufficient_sample and p.peer_sellers >= {{ var('min_peer_sellers') }}
         then round(b.late_rate_pct - p.peer_median_late_rate_pct, 3) end                             as late_rate_gap_pp,
    case when b.is_sufficient_sample and p.peer_sellers >= {{ var('min_peer_sellers') }}
         then round(b.avg_review_score - p.peer_median_review_score, 3) end                           as review_score_gap
from base b
left join peer p on p.seller_state = b.seller_state
