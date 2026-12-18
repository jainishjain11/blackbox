{#- Re-derive the four observed exposure amounts straight from STAGING (not from the intermediate models) and compare
    with the mart: guards the reconciliation logic AND the "no double counting" property. Returns rows that disagree. -#}
{% set tol = var('reconciliation_tolerance') %}
with it as (select order_id, sum(price + freight_value) e from {{ ref('stg_order_items') }} group by 1),
     pay as (select order_id, sum(payment_value) p from {{ ref('stg_order_payments') }} group by 1),
     j as (select o.order_id, it.e, pay.p from {{ ref('stg_orders') }} o left join it using (order_id) left join pay using (order_id)),
     ind as (
        select 'overpaid_gap' t, count(*) n, sum(p - e) amt from j where e is not null and p is not null and p - e >  {{ tol }}
        union all select 'underpaid_gap', count(*), sum(e - p) from j where e is not null and p is not null and e - p >  {{ tol }}
        union all select 'payment_without_item_evidence', count(*), sum(p) from j where e is null and p is not null
        union all select 'items_without_payment_record', count(*), sum(e) from j where e is not null and p is null)
select m.exposure_type, m.n_orders, ind.n, m.amount_brl, ind.amt
from {{ ref('mart_olist_exposure_summary') }} m
join ind on ind.t = m.exposure_type
where m.additive_group = 'observed_reconciliation' and (m.n_orders <> ind.n or m.amount_brl <> coalesce(ind.amt, 0))
union all
select 'observed_rows_missing', 0, 0, 0, 0
where (select count(*) from {{ ref('mart_olist_exposure_summary') }} where additive_group = 'observed_reconciliation') <> 4
