-- id: 07_03_days_between_purchases
-- title: Time between a customer's consecutive purchases
-- business_question: When customers do return, how long do they take?
-- why_it_matters: Sets the horizon for retention campaigns and for reading cohort curves.
-- grain: one row (all repeat purchases)
-- metrics: repeat purchases, share within one day, percentiles (10/25/50/75/90) of days since the previous purchase
-- denominators: repeat purchases = purchases with a previous purchase by the same customer_unique_id
-- assumptions: canceled/unavailable orders are not purchases; ordering by purchase timestamp then order_id.
-- caveats: same-day repeats can be one shopping session split into several orders, not loyalty.
-- methodology: Days between consecutive purchases per customer using LAG; percentiles.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Not applicable: aggregate result (no individual records).
-- next_step: Treat same-day repeats as possible split baskets, not loyalty.
-- evidence_class: observed
-- depends_on: staging.stg_orders, staging.stg_customers
with p as (
    select c.customer_unique_id, o.purchase_ts,
           lag(o.purchase_ts) over (partition by c.customer_unique_id order by o.purchase_ts, o.order_id) as prev_ts
    from staging.stg_orders o join staging.stg_customers c using (customer_id)
    where o.order_status not in ('canceled', 'unavailable')
), g as (select extract(epoch from purchase_ts - prev_ts) / 86400.0 as gap_days from p where prev_ts is not null)
select count(*)                                                     as repeat_purchases,
       round(100.0 * count(*) filter (where gap_days < 1) / nullif(count(*), 0), 2) as pct_within_one_day,
       round((percentile_cont(0.10) within group (order by gap_days))::numeric, 1) as p10_days,
       round((percentile_cont(0.25) within group (order by gap_days))::numeric, 1) as p25_days,
       round((percentile_cont(0.50) within group (order by gap_days))::numeric, 1) as median_days,
       round((percentile_cont(0.75) within group (order by gap_days))::numeric, 1) as p75_days,
       round((percentile_cont(0.90) within group (order by gap_days))::numeric, 1) as p90_days
from g
