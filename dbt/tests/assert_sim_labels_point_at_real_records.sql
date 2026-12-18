{{ config(tags=['simulation']) }}
{#- Every ground-truth label must reference an existing record of its entity table. -#}
select l.label_id, l.entity_table, l.record_id
from {{ source('simulation', 'sim_anomaly_labels') }} l
where (l.entity_table = 'sim_orders'      and not exists (select 1 from {{ source('simulation', 'sim_orders') }}      x where x.order_id = l.record_id))
   or (l.entity_table = 'sim_refunds'     and not exists (select 1 from {{ source('simulation', 'sim_refunds') }}     x where x.refund_id = l.record_id))
   or (l.entity_table = 'sim_settlements' and not exists (select 1 from {{ source('simulation', 'sim_settlements') }} x where x.settlement_row_id::text = l.record_id))
