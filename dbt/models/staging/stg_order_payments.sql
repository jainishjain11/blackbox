select
    order_id,
    payment_sequential::int             as payment_sequential,
    payment_type,
    payment_installments::int           as payment_installments,
    payment_value::numeric              as payment_value,
    payment_value::numeric = 0          as is_zero_value,
    payment_type = 'not_defined'        as is_type_not_defined
from {{ source('raw', 'olist_order_payments') }}
