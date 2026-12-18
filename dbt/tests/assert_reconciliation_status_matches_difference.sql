{#- Status must agree with the signed difference and the tolerance; non-reconcilable orders carry no difference. -#}
{% set tol = var('reconciliation_tolerance') %}
select order_id, reconciliation_status, payment_difference
from {{ ref('int_order_reconciliation') }}
where (reconciliation_status = 'reconciled' and abs(payment_difference) > {{ tol }})
   or (reconciliation_status = 'overpaid'   and payment_difference <=  {{ tol }})
   or (reconciliation_status = 'underpaid'  and payment_difference >= -{{ tol }})
   or (not is_reconcilable and payment_difference is not null)
   or (is_reconcilable and payment_difference is null)
