{#- GRAIN: one row per order with >= 1 review. Verified: some orders have 2-3 reviews, so reviews are collapsed to order
    grain with an explicit rule: latest_review_score = the most recently created review (ties: latest answer, then review_id). -#}
with ranked as (
    select *, row_number() over (
        partition by order_id order by review_created_ts desc, review_answered_ts desc, review_id desc) as rn
    from {{ ref('stg_order_reviews') }}
)
select
    order_id,
    count(*)                                   as n_reviews,
    round(avg(review_score), 2)                as avg_review_score,
    min(review_score)                          as min_review_score,
    max(review_score) filter (where rn = 1)    as latest_review_score,
    bool_or(has_comment_message)               as has_comment_message
from ranked
group by order_id
