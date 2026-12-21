-- id: 01_01_dataset_overview
-- title: Dataset overview
-- business_question: What is in the loaded data and what period does it cover?
-- why_it_matters: Every later ratio needs to be read against the size and time window of the data.
-- grain: one row (whole dataset)
-- metrics: row counts per entity, distinct customers (customer_unique_id), purchase window
-- denominators: none (counts)
-- assumptions: customer_unique_id identifies a person; customer_id is order-scoped (verified).
-- caveats: counts describe the inspected copy of the files, not necessarily the official dataset.
-- methodology: Row counts and min/max over the staging models.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Not applicable: aggregate result (no individual records).
-- next_step: Compare these counts with the official source description before relying on any ratio.
-- evidence_class: observed
-- depends_on: staging.stg_orders, staging.stg_order_items, staging.stg_order_payments, staging.stg_order_reviews, staging.stg_customers, staging.stg_sellers, staging.stg_products
select
    (select count(*) from staging.stg_orders)                       as orders,
    (select count(distinct customer_unique_id) from staging.stg_customers) as unique_customers,
    (select count(*) from staging.stg_sellers)                      as sellers,
    (select count(*) from staging.stg_products)                     as products,
    (select count(*) from staging.stg_order_items)                  as item_rows,
    (select count(*) from staging.stg_order_payments)               as payment_rows,
    (select count(*) from staging.stg_order_reviews)                as review_rows,
    (select min(purchase_ts) from staging.stg_orders)               as first_purchase,
    (select max(purchase_ts) from staging.stg_orders)               as last_purchase,
    (select count(distinct purchase_month) from staging.stg_orders) as calendar_months
