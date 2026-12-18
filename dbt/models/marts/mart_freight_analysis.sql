{#- GRAIN: (seller_state, customer_state, weight_band) over ITEM rows. freight_to_item_value_ratio is a ratio of sums
    (sum freight / sum price), not an average of per-item ratios. Weight bands are descriptive bins, not a standard. -#}
select
    seller_state, customer_state,
    case when weight_g is null then 'unknown' when weight_g <= 500 then 'light_<=500g' when weight_g <= 2000 then 'medium_<=2kg'
         when weight_g <= 10000 then 'heavy_<=10kg' else 'very_heavy_>10kg' end as weight_band,
    count(*)                                                       as n_items,
    sum(price)                                                     as items_value,
    sum(freight_value)                                             as freight_value,
    round(sum(freight_value) / nullif(sum(price), 0), 4)           as freight_to_item_value_ratio,
    round((percentile_cont(0.5) within group (order by freight_value / price))::numeric, 4) as median_item_freight_ratio,
    seller_state = customer_state                                  as is_same_state,
    count(*) >= {{ var('min_sample_orders') }}                     as is_sufficient_sample
from {{ ref('int_order_item_enriched') }}
group by seller_state, customer_state, 3
