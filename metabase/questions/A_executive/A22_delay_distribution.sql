-- question_id: A22_delay_distribution
-- title: Delivery timing against the estimated date
-- description: Delivered orders by days late/early versus the estimated delivery date.
-- visualization: bar
-- variables: start_date, end_date, customer_state
-- metrics: -
-- sources: marts.mart_order_performance
-- evidence_class: observed
-- caveats: Only delivered orders with a usable delivery timestamp. 'Late' = a later calendar date than the estimate.
select case when delay_days <= -8 then '1: 8+ days early' when delay_days < 0 then '2: 1-7 days early' when delay_days = 0 then '3: on estimated date'
            when delay_days <= 3 then '4: 1-3 days late' when delay_days <= 7 then '5: 4-7 days late' when delay_days <= 14 then '6: 8-14 days late'
            else '7: 15+ days late' end as delay_bucket,
       count(*) as orders
from marts.mart_order_performance
where on_time_eligible
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
group by 1
order by 1
