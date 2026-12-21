-- question_id: C12_cohort_retention
-- title: Customer cohort retention (months 1, 2, 3, 6)
-- description: Of customers first purchasing in a month, the share purchasing again 1, 2, 3 and 6 months later.
-- visualization: table
-- variables: 
-- metrics: -
-- sources: marts.mart_customer_cohorts, staging.stg_orders
-- evidence_class: observed
-- caveats: customer_unique_id identifies a person. NULL = that month is not yet observable (beyond the data window), 0 = observable and nobody returned. Cohorts under 100 customers are omitted.
with last_month as (select max(purchase_month) as lm from staging.stg_orders),
c as (
  select m.cohort_month, max(m.cohort_size) as cohort_size,
         ((extract(year from l.lm) - extract(year from m.cohort_month)) * 12 + extract(month from l.lm) - extract(month from m.cohort_month))::int as months_observable
  from marts.mart_customer_cohorts m cross join last_month l group by m.cohort_month, l.lm
)
select c.cohort_month, c.cohort_size, c.months_observable,
       case when c.months_observable >= 1 then coalesce(max(m.retention_pct) filter (where m.months_since_first = 1), 0) end as retention_m1_pct,
       case when c.months_observable >= 2 then coalesce(max(m.retention_pct) filter (where m.months_since_first = 2), 0) end as retention_m2_pct,
       case when c.months_observable >= 3 then coalesce(max(m.retention_pct) filter (where m.months_since_first = 3), 0) end as retention_m3_pct,
       case when c.months_observable >= 6 then coalesce(max(m.retention_pct) filter (where m.months_since_first = 6), 0) end as retention_m6_pct
from c left join marts.mart_customer_cohorts m using (cohort_month)
where c.cohort_size >= 100
group by c.cohort_month, c.cohort_size, c.months_observable
order by c.cohort_month
