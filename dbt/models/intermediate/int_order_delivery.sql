{#- GRAIN: one row per order. A duration is computed ONLY when its two timestamps are in lifecycle order; otherwise it is
    NULL (the anomaly itself is flagged in stg_orders). On-time analysis is restricted to delivered orders with a usable
    delivery timestamp. "Late" = delivered on a later CALENDAR DATE than the estimate (the estimate carries no time of day). -#}
select
    order_id,
    case when approved_ts  >= purchase_ts then extract(epoch from approved_ts - purchase_ts) / 3600.0  end as approval_hours,
    case when carrier_ts   >= approved_ts then extract(epoch from carrier_ts - approved_ts) / 86400.0  end as handoff_days,
    case when delivered_ts >= purchase_ts then extract(epoch from delivered_ts - purchase_ts) / 86400.0 end as delivery_days,
    (is_delivered_status and delivered_ts is not null and delivered_ts >= purchase_ts)                     as on_time_eligible,
    case when is_delivered_status and delivered_ts is not null and delivered_ts >= purchase_ts
         then delivered_ts::date - estimated_delivery_ts::date end                                          as delay_days,
    case when is_delivered_status and delivered_ts is not null and delivered_ts >= purchase_ts
         then delivered_ts::date > estimated_delivery_ts::date end                                          as is_late
from {{ ref('stg_orders') }}
