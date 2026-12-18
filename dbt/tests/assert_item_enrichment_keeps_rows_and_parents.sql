{#- Many-to-one joins must neither multiply nor drop item rows, and every parent must resolve. -#}
select 'row_count_changed' as problem from (
    select (select count(*) from {{ ref('int_order_item_enriched') }}) a, (select count(*) from {{ ref('stg_order_items') }}) b) t
where a <> b
union all
select 'missing_parent' from {{ ref('int_order_item_enriched') }}
where seller_state is null or customer_state is null or purchase_ts is null or category_en is null
limit 1
