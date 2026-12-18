{#- English category with an explicit fallback: products without a category, or whose category has no translation
    (two categories, verified), are labelled rather than dropped. -#}
select
    p.product_id,
    p.product_category_name                                              as category_pt,
    case
        when p.product_category_name is null then 'unknown_category'
        when t.product_category_name_english is null then p.product_category_name
        else t.product_category_name_english
    end                                                                  as category_en,
    p.product_category_name is null                                      as is_category_missing,
    (p.product_category_name is not null and t.product_category_name_english is null) as is_category_untranslated,
    p.product_photos_qty::numeric                                        as photos_qty,
    p.product_weight_g::numeric                                          as weight_g,
    p.product_length_cm::numeric                                         as length_cm,
    p.product_height_cm::numeric                                         as height_cm,
    p.product_width_cm::numeric                                          as width_cm
from {{ source('raw', 'olist_products') }} p
left join {{ source('raw', 'olist_product_category_name_translation') }} t using (product_category_name)
