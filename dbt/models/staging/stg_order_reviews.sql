{#- Free-text comment title/message are deliberately NOT carried into analytical layers (may contain personal data);
    only whether a comment exists is kept. -#}
select
    review_id,
    order_id,
    review_score::int                       as review_score,
    review_comment_message is not null      as has_comment_message,
    review_creation_date::timestamp         as review_created_ts,
    review_answer_timestamp::timestamp      as review_answered_ts
from {{ source('raw', 'olist_order_reviews') }}
