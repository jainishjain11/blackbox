{#- The findings queue and the exposure summary are two views of the same reconciliation: they must agree exactly on order counts
    and amounts, otherwise a dashboard could show two different "observed exposure" numbers. Returns rows on disagreement. -#}
with f as (
    select case rule_id when 'RECON-OVERPAID' then 'overpaid_gap' when 'RECON-UNDERPAID' then 'underpaid_gap'
                        when 'RECON-NO-ITEMS' then 'payment_without_item_evidence' when 'RECON-NO-PAYMENT' then 'items_without_payment_record' end as exposure_type,
           count(*) as n, coalesce(sum(amount_at_issue_brl), 0) as amt
    from {{ ref('mart_leakage_findings') }} where finding_category = 'reconciliation' group by 1
)
select e.exposure_type, e.n_orders, f.n, e.amount_brl, f.amt
from {{ ref('mart_olist_exposure_summary') }} e
left join f using (exposure_type)
where e.additive_group = 'observed_reconciliation'
  -- a bucket with no findings is ABSENT from f (NULL), which must compare equal to a bucket of 0 orders / 0 BRL
  and (coalesce(f.n, 0) <> e.n_orders or coalesce(f.amt, 0) <> e.amount_brl)
