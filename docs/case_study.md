# Case study: Project BlackBox, finding what the numbers can and cannot say

*Portfolio text. Every figure is from `docs/phase2_findings.md` and describes the public copy of the Olist data that was analysed; replace with your own run's numbers after the final validation. The dashboards described in section 5 are designed and their SQL validated; screenshots are to be captured (`docs/screenshot_checklist.md`).*

## 1. The problem
Marketplace finance teams reconcile what customers paid with what was sold. When the two disagree, the temptation is to call the gap "revenue leakage". I wanted to see how far a public e-commerce dataset (Olist: orders, items, payments, reviews, sellers) can support that claim, and to build the tooling an analyst would need to investigate exceptions *without overclaiming*.

## 2. What the data can and cannot show
It has item prices, freight and payment rows. It has **no refunds, settlements, costs, margins or discounts**. So a faithful project cannot claim any loss; it can reconcile payments, test data consistency and describe operations. Anything beyond that is simulated and labelled as such.

## 3. Approach
1. **Verify before modelling.** 22 reproducible checks tested the assumptions I had made about the files; 9 were refuted (e.g. `review_id` is not a key; 1,382 orders have out-of-order lifecycle timestamps; 775 orders have payments but no item rows). The schema registry was corrected and documented.
2. **Model with dbt**: lossless raw layer, staging with flags instead of repairs, order-grain aggregation *before* joining. A direct items-to-payments join would have inflated total payments by 26.9%; singular tests guard against it, and mutation testing showed the generic tests alone would not.
3. **Prove the money is right**: an independent Python/`Decimal` implementation reads the CSVs and agrees with dbt to the centavo.
4. **Investigate**: 29 SQL investigations, each with question, grain, denominators, methodology, exposure formula, assumptions, limitations and next step.
5. **Test the detection logic honestly**: a synthetic ledger with six injected anomaly types and legitimate look-alikes; rules never read the labels; precision/recall/F1/false-positive rate over 10 seeds with sensitivity sweeps.

## 4. What I found (observed, on the analysed copy)
- 99.69% of 98,665 comparable orders reconcile within one centavo; **303 do not** (264 overpaid, 39 underpaid; net +2,871.06 BRL). The exceptions concentrate in credit-card orders with many instalments: an association consistent with financing charges, which the data does not state.
- **775 orders have payments (162,591.95 BRL) but no item rows**: 98% of the total reconciliation exposure. I report it and say plainly that it is *not* evidence of loss.
- 1.4% of orders have contradictory lifecycle timestamps; durations for them are blanked rather than repaired.
- Orders delivered 8+ days late average a review score of 1.69 versus 4.28 on time (association only).
- A leave-one-out peer test with false-discovery control flagged **no seller**; and I disclose that an earlier version flagged two through a statistical artifact I then corrected.

## 5. The platform
Four dashboards: **Executive** (KPIs and exposure with explicit "not a loss" labelling), **Leakage Investigation** (a triaged work queue with plain-language explanations and drill-down to orders, payments, sellers and categories, with a separate SIMULATED tab), **Operational** (sellers, categories, freight, delivery, geography, customers; peer comparisons with sample-size floors) and **Investigation Reports** (the audit trail). A metric registry enforces one definition per KPI.

## 6. What I would stress in an interview
- Restraint: I refuse to call exceptions losses, and the dashboards enforce that in titles, banners and tests.
- Verification culture: refuted assumptions, mutation tests, an independent re-implementation, and disclosed corrections.
- Honest limits: provenance of the data copy, a synthetic benchmark that measures the method not Olist, dashboards validated at the SQL level but not yet screenshot-verified.

## 7. Stack
PostgreSQL, dbt Core, Python (pandas, SciPy, psycopg), Metabase Community Edition, Docker Compose, Mermaid.
