{#- Lifecycle findings must cover exactly the orders flagged in staging (nothing dropped, nothing invented). -#}
select 'LIFE-ORDER' as rule_id, (select count(*) from {{ ref('mart_leakage_findings') }} where rule_id = 'LIFE-ORDER') as in_findings,
       (select count(*) from {{ ref('stg_orders') }} where flag_approved_before_purchase or flag_carrier_before_approval or flag_carrier_before_purchase
            or flag_delivery_before_carrier or flag_delivery_before_purchase) as in_staging
where (select count(*) from {{ ref('mart_leakage_findings') }} where rule_id = 'LIFE-ORDER')
   <> (select count(*) from {{ ref('stg_orders') }} where flag_approved_before_purchase or flag_carrier_before_approval or flag_carrier_before_purchase
            or flag_delivery_before_carrier or flag_delivery_before_purchase)
union all
select 'LIFE-DELIVERED-NO-TS', (select count(*) from {{ ref('mart_leakage_findings') }} where rule_id = 'LIFE-DELIVERED-NO-TS'),
       (select count(*) from {{ ref('stg_orders') }} where flag_delivered_status_without_delivery_ts)
where (select count(*) from {{ ref('mart_leakage_findings') }} where rule_id = 'LIFE-DELIVERED-NO-TS')
   <> (select count(*) from {{ ref('stg_orders') }} where flag_delivered_status_without_delivery_ts)
