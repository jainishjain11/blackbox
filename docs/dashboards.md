# The four dashboards

> **Status:** designed, with every question's SQL validated against a PostgreSQL database in the build environment. The dashboards themselves have **not been built or seen in Metabase yet**
> (no Metabase instance was available). `docs/dashboard_inventory.md` is the exact build sheet; `docs/metabase_setup.md` explains how to create them.
> Screenshots are placeholders until you capture them (`docs/screenshot_checklist.md`).

## How to read any dashboard here
1. **Look at the banner first.** Every dashboard and tab opens with a card that says whether the data is *observed Olist data* (BRL) or *SIMULATED* (synthetic units).
2. **Observed discrepancy is not loss.** A reconciliation difference is an exception to investigate. The cause is not in the data.
3. **Ratios are ratios of sums**, with their denominators stated in the question description and `docs/metric_glossary.md`.
4. **Comparisons carry a sample-size floor** (default 30 orders). Groups under it are excluded, not cleared.
5. **Associations are not causes.** Late deliveries go with lower review scores; the dashboards do not claim lateness causes them.

## A. Executive Intelligence
*Audience: a manager who wants the state of the business and its operational risk in one screen.*

| Area | Tiles |
|---|---|
| Volume and value | Total orders, item value (price only), payments recorded, monthly orders and item value |
| Reconciliation | Reconciliation rate, exception orders, net exception amount, payments without item rows, status mix, exception-rate trend |
| **Exposure** | Observed buckets with a total labelled *"NOT a loss"*, plus a separate **ESTIMATE** tile for canceled/unavailable orders that carries its own warning |
| Operations | Cancellation rate and trend, on-time rate and trend, delay distribution, freight-to-item-value ratio and trend, average review, lifecycle-anomaly rate |
| Mix | Orders by state, top categories, top sellers |

Filters: date range, customer state. Category and seller tiles are not date-filtered (their marts have no time grain); each says so.

## B. Leakage Investigation (the central dashboard)
*Audience: the analyst working the queue.* Two tabs that never share a filter:

**Observed (Olist data)**
- **Queue** (`mart_leakage_findings`): one row per order and rule with *finding type, severity, amount, a plain-language explanation, the rule ID, the recommended check and the source investigation*.
- **Severity** is a triage band on the amount (low < 10, medium 10-100, high >= 100 BRL; `info` = no amount). It orders the work; it does not estimate loss.
- **Drill-down:** click an `order_id` in the queue (sets the *Order ID* filter) to see the order's findings, reconciliation arithmetic, lifecycle timestamps, item rows (click a seller or category to open the seller/category view) and payment rows.
- **Seller and category views** list the affected orders. A finding belongs to the *order*; an order with several sellers appears under each, and a flagged order is not evidence of seller fault.

**SIMULATED (synthetic ledger)** - never Olist: findings queue with the reason for each detection, evaluation metrics against injected ground truth, outcomes, and exposure truth vs detected in synthetic units. The tab banner says so in capitals.

## C. Operational Intelligence
*Audience: operations.* Four tabs: **Sellers** (scorecard, same-state peer comparison, cancellation-vs-lateness scatter), **Categories and freight** (scorecard, freight burden, route/weight),
**Delivery and geography** (late rate and median delivery time by state, review score by timing, cancellation by state with 95% intervals) and **Customers and payments** (cohort retention, repeat purchase, payment mix).

Rules: peer gaps are descriptive (not fault, not a statistical test), small samples are excluded, and nothing is presented as a cause.

## D. Investigation Reports
*Audience: a reviewer who wants the audit trail.* Generated from the investigation headers: **one block per investigation** (29) with ID, title, business question, detection methodology, exposure calculation,
affected records, assumptions, limitations, recommended next step and evidence class, next to the **live result** of its SQL. One tab per area; the simulated investigations have their own tab.
Exposure figures are reconciliation figures or labelled estimates; no investigation reports a confirmed loss.

## Drill-through behaviour
Metabase "click behaviour: update a dashboard filter" on native-SQL tables (see `docs/metabase_setup.md`): `order_id` in the queue and in the seller/category lists, `seller_id` and `category_en` in the item rows,
`rule_name` in the simulated queue. The click-column names are verified to exist in the query results.

## What is generated vs hand-written
Questions, metrics, filters and layouts are hand-written and validated; the inventory, glossary and dashboard D are generated, so they cannot drift from the SQL.
