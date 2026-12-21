{#- SIMULATION ONLY. EVALUATION VIEW: sim_findings joined to the injected ground-truth labels. Detection rules never see the labels;
    this model exists only to show how the detections fared. outcome: true_positive (labelled with the same anomaly type),
    labelled_other_type (labelled, but a different type), false_positive (not labelled). -#}
select
    f.*,
    l.anomaly_type                         as ground_truth_anomaly_type,
    l.injected_amount                      as ground_truth_amount,
    case when l.label_id is null then 'false_positive'
         when l.anomaly_type = f.anomaly_type then 'true_positive'
         else 'labelled_other_type' end    as outcome
from {{ ref('sim_findings') }} f
left join {{ source('simulation', 'sim_anomaly_labels') }} l on l.entity_table = f.entity_table and l.record_id = f.record_id
