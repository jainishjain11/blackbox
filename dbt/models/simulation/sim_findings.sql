{#- SIMULATION ONLY. What the detection rules flagged in the SYNTHETIC ledger: no ground-truth information.
    GRAIN: one row per detection. exposure_amount is in SYNTHETIC currency units (never BRL). Severity uses the same triage bands as the
    observed findings, applied to synthetic units; it orders the queue and nothing more. -#}
select
    d.detection_id, d.rule_name, d.anomaly_type, d.entity_table, d.record_id, d.order_id,
    d.exposure_amount, d.detail as explanation,
    case when d.exposure_amount >= {{ var('severity_high_from') }} then 'high'
         when d.exposure_amount >= {{ var('severity_medium_from') }} then 'medium' else 'low' end as severity,
    'simulated'                                         as evidence_class,
    'SYNTHETIC ledger (blackbox sim generate), not Olist' as data_source,
    o.category, o.order_date, o.channel, d.seed
from {{ source('simulation', 'sim_detections') }} d
left join {{ source('simulation', 'sim_orders') }} o on o.order_id = d.order_id
