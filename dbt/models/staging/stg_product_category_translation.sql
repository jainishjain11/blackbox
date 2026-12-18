select product_category_name, product_category_name_english
from {{ source('raw', 'olist_product_category_name_translation') }}
