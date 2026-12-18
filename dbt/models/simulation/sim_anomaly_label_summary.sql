{#- SIMULATION ONLY. Ground truth of the injected anomalies, summarised per type. Detection rules must never read these labels. -#}
select
    anomaly_type, entity_table,
    count(*)                    as n_injected,
    sum(injected_amount)        as ground_truth_exposure,
    'SYNTHETIC: injected by blackbox sim generate' as provenance
from {{ source('simulation', 'sim_anomaly_labels') }}
group by anomaly_type, entity_table
