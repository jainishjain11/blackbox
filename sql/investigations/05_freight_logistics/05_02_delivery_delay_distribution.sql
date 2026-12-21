-- id: 05_02_delivery_delay_distribution
-- title: Delivery timing against the estimated date
-- business_question: How often, and by how much, do orders arrive after the estimated delivery date?
-- why_it_matters: Lateness drives customer experience and (see 05_03) satisfaction.
-- grain: one row per delay bucket
-- metrics: orders, share of eligible orders
-- denominators: on-time-eligible orders = status delivered, delivery timestamp present and not before purchase
-- assumptions: 'late' = delivered on a later CALENDAR DATE than the estimate (the estimate has no time of day); delay_days = delivery date - estimated date.
-- caveats: orders with contradictory timestamps are excluded from eligibility, which slightly shrinks the base; the estimate is Olist's promise to the customer, not a carrier SLA.
-- methodology: Delivery date minus estimated date among delivered orders with a usable delivery timestamp, bucketed.
-- exposure_method: Not applicable: descriptive result with no monetary amount.
-- affected_records: Late orders in the delay bucket.
-- next_step: Examine the group delivered 8+ days late by seller and route.
-- evidence_class: observed
-- depends_on: marts.mart_order_performance
select
    case when delay_days <= -8 then '1: 8+ days early' when delay_days < 0 then '2: 1-7 days early'
         when delay_days = 0 then '3: on estimated date' when delay_days <= 3 then '4: 1-3 days late'
         when delay_days <= 7 then '5: 4-7 days late' when delay_days <= 14 then '6: 8-14 days late'
         else '7: 15+ days late' end                           as delay_bucket,
    count(*)                                                   as orders,
    round(100.0 * count(*) / sum(count(*)) over (), 3)         as pct_of_eligible,
    round(100.0 * sum(count(*)) over (order by min(delay_days)) / sum(count(*)) over (), 3) as cumulative_pct
from marts.mart_order_performance
where on_time_eligible
group by 1
order by 1
