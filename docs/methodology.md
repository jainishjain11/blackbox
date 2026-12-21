# Methodology and assumptions

Living document. Sections 1-6 date from Phase 1; sections 7-11 record the Phase 2 definitions.
Rule: observed findings, estimates and simulated findings are always labelled separately.

## 1. Evidence classes
| Class | Meaning | Example name |
|---|---|---|
| Observed | Computed from real Olist fields | `observed_payment_difference`, `freight_to_item_value_ratio` |
| Estimate | Derived with stated formula, scope, assumptions, confidence | (Phase 2) |
| Simulated | Synthetic test data in schema `simulation` | `simulated_refund_duplicate` |

Safeguards: a cancelled order is not automatically lost revenue; a refund is not automatically fraud; a payment
difference is not automatically a loss; high freight is not automatically avoidable; seller correlation is not seller
fault; a high anomaly score is not proof of wrongdoing. The system is anomaly detection / investigation support.

## 2. Raw layer rules (implemented in Phase 1)
- **Immutability:** source files are opened read-only; no tool writes into the data directory.
- **Lossless:** all columns stored as TEXT. The *only* transformation is **empty field -> NULL**. Strings such as
  `NA` or whitespace are kept as values. (Quoted-empty and unquoted-empty are not distinguished; both become NULL.)
- **Encoding:** UTF-8; a leading BOM is stripped. Invalid UTF-8 aborts with a message naming the file.
- **Structure:** a data record whose field count differs from the header aborts that table's load (record and line number reported).
  Entirely blank lines are skipped and counted in the load summary. Embedded newlines inside quoted fields are one record.
- **Columns:** header names are matched exactly (after trimming). Unknown columns are ignored with a warning; absent
  *optional* columns are stored as NULL with a warning; absent *required* columns abort before any database change.
- **Provenance:** `_source_file`, `_source_row_number` (1-based data record, header excluded), `_loaded_at`; `raw._load_log` stores SHA-256, size, rows and outcome.
- **Idempotence:** loading a non-empty table is refused unless `--mode replace` (full truncate-and-reload inside one transaction) or `skip`.

## 3. Declared structure is not verified structure
Columns, grains, keys and relationships in `olist_schema.py` come from the public dataset description. They have **not**
been checked against the real files. `key_confidence` encodes this: `expected` keys fail loudly when violated;
`candidate` keys (reviews) only warn. Phase 2 task 1 is to verify and record results in the verification log in
`docs/data_dictionary.md`. Several column meanings (e.g. whether `freight_value` is split across items, which
`order_status` values exist, when timestamps are NULL) are explicitly **to be verified**, not assumed.

## 4. Quality check semantics
| Status | Meaning |
|---|---|
| PASS | Check ran; no issue |
| INFO | Informational diagnostic; never fails a run (e.g. orders without payment rows) |
| WARN | Probably needs review (duplicate rows, candidate-key duplicates, partial lookup coverage with WARN severity) |
| FAIL | A modelling assumption is violated (duplicate expected key, NULL key, orphan row, non-castable value) |
| SKIP | Could not run; reason given (table missing/empty, parent not loaded) |

These are data-quality diagnostics, **not business findings**. "Orders without payment rows" is a diagnostic that must be
interpreted with order status in Phase 2; it is not a loss estimate.
Type checks test *shape* against patterns mirrored on PostgreSQL's cast rules (e.g. scientific notation is accepted
as numeric). Timestamps must be ISO-like (`YYYY-MM-DD HH:MM:SS`); ambiguous formats such as `05/01/2017` are flagged
even though PostgreSQL would parse them, because their meaning depends on `DateStyle`. Calendar validity (month 13)
is checked by the profiler (pandas) and by the casts in Phase 2, not by the SQL shape check.

## 5. Money, currency, time
- Source currency is **BRL**; never relabelled as another currency. Synthetic values will use a documented test currency; no mixing without conversion data.
- Money arithmetic uses `NUMERIC`, never floating point. Profiling statistics are descriptive floats only.
- The source states no time zone. Timestamps will be cast to `timestamp without time zone` (naive local time) in staging, with no conversion. **(Phase 2)** Any cross-timestamp interval is computed on those naive values.

## 6. Thresholds
No analytical thresholds exist yet. Any threshold introduced later must be configurable or derived from a documented baseline.

## 7. Phase 2 definitions (real Olist data)

### 7.1 Layers and grain
| Layer | Models | Grain rule |
|---|---|---|
| staging (views) | `stg_*` | one row per source row; types cast, values never repaired, contradictions flagged |
| intermediate (tables) | `int_order_item_totals`, `int_order_payment_totals`, `int_order_review_summary`, `int_order_delivery`, `int_order_reconciliation`, `int_order_item_enriched`, `int_seller_orders`, `int_category_orders` | each states its grain; **items and payments are aggregated to order grain before any join** |
| marts (tables) | `mart_order_performance`, `mart_payment_reconciliation`, `mart_cancellation_analysis`, `mart_seller_performance`, `mart_product_category_performance`, `mart_freight_analysis`, `mart_customer_cohorts`, `mart_olist_exposure_summary` | grain and denominators in each model header |
| simulation (tables) | `sim_order_ledger`, `sim_anomaly_label_summary` | SYNTHETIC only |

### 7.2 Payment reconciliation (the financial core)
- `expected_amount = SUM(price + freight_value)` over an order's item rows; `total_paid = SUM(payment_value)` over its payment rows; `payment_difference = total_paid - expected_amount` (positive = paid more).
- Tolerance `reconciliation_tolerance = 0.01` BRL (dbt var): the currency's smallest unit; all source amounts have <= 2 decimals, so differences up to one centavo are rounding.
- Six mutually exclusive statuses per order: `reconciled`, `overpaid`, `underpaid`, `payment_without_items`, `items_without_payment`, `no_items_no_payments`. **Only orders with both items and payments are comparable** (`is_reconcilable`); the others carry NULL differences and are never forced into a total.
- All money is `NUMERIC`, never floating point. Independent check: `blackbox verify-recon` re-implements this in Python with `Decimal` from the CSVs; dbt tests re-derive the exposure from staging.
- Why aggregation first: both tables are one-to-many from the order, so joining them directly repeats amounts (+26.86% on total payments in the inspected copy). Generic dbt tests do **not** catch this; singular tests do (shown by mutation testing).

### 7.3 Order lifecycle (verified contradictions, handled not hidden)
- Durations are computed only when their two timestamps are in lifecycle order (otherwise NULL). Flags: approval before purchase, carrier before approval/purchase, delivery before carrier/purchase, delivered status without delivery timestamp, delivery timestamp without delivered status.
- **On-time analysis** is restricted to `delivered` orders with a delivery timestamp not before purchase. **Late** = delivered on a later *calendar date* than the estimate (the estimate has no time of day). `delay_days = delivery date - estimated date`.
- dbt lifecycle tests are `warn`, not `error`: they document known source issues without blocking, and the counts are recorded in `phase2_verification.md`.

### 7.4 Cancellation
- Denominator = **all orders** in the cell. `canceled` and `unavailable` are separate statuses and never merged.
- A canceled order is not lost revenue. The only value estimate (`04_04`) is labelled *estimate*, uses orders with item rows only, and states that it understates the total.
- State-level comparison uses Wilson 95% intervals against the national rate with a 30-order minimum; ~27 simultaneous comparisons mean 1-2 'different' results are expected by chance.

### 7.5 Customers
`customer_unique_id` identifies a person; `customer_id` is order-scoped (verified). A *purchase* is an order whose status is not `canceled`/`unavailable`. Cohort retention is by calendar month; months beyond the data window are NULL (not observable), never 0.

### 7.6 Reviews
Some orders have 2-3 reviews. Order-level analysis uses `latest_review_score` = the most recently created review (ties: latest answer, then review_id). Free-text comments are not carried into analytical layers (possible personal data).

### 7.7 Seller and category attribution
An order with several sellers/categories is attributed to **each** (so order counts summed across sellers exceed the number of orders). Rates state their denominators. Groups below `min_sample_orders = 30` are flagged `is_sufficient_sample = false` and excluded from rankings; they are *not cleared*.

## 8. Statistical methods (`src/blackbox/analysis/stats.py`)
Conventional constants, exposed as parameters, **not tuned on this data**:
| method | default | use |
|---|---|---|
| Tukey fences | k = 1.5 | unusually large payment differences; category freight ratios |
| Robust z (median/MAD) | 0.6745, cutoff 3.5, explicit MAD floor | peer-relative outliers; floor stops tight groups from exploding |
| Wilson interval | z = 1.96 | uncertainty on rates in SQL and analysis |
| Leave-one-out binomial peer test + Benjamini-Hochberg | q = 0.05 | sellers' cancellations vs. same-state peers; peers' pooled rate regularised as (k+0.5)/(n+1) so it is never exactly 0 |
| Trailing-window z | 6 months (>= 4), |z| > 3, current month excluded from its own baseline | month-level deviations; sparse edge months not flagged |
A flag means "unusual relative to peers / history". It is never a verdict.

## 9. Synthetic ledger (`src/blackbox/simulation`, schema `simulation`)
- **Why:** Olist has no refunds, settlements, costs or discounts. Controlled injection gives ground truth to measure detectors. Everything is labelled SYNTHETIC and lives in its own schema; synthetic and real results are never mixed.
- **Generation:** fully deterministic per seed; money in integer cents; paid order = net + shipping; settlement lag 1 + Poisson(2) with a slow tail; refunds on ~6% of orders. **Legitimate look-alikes** are included (clearance discounts, loss-leaders, same-amount refunds on different items, recent orders not yet settled) so detectors can produce false positives.
- **Injected anomalies (disjoint sets):** duplicate refund, refund above eligible, missing settlement, duplicate settlement id, unusual discount, implausible cost. Rates, severity and look-alike volume are configurable.
- **Detection rules** read only ledger tables, never the label table (tested). Thresholds are conventional or data-derived (settlement overdue = P95 of observed lags) and fixed before evaluation.
- **Evaluation unit:** one record of the rule's entity; universe = all records of that entity; precision = TP/(TP+FP), recall = TP/(TP+FN), F1, **FPR = FP/(FP+TN)**; undefined ratios are reported as n/a. Ten seeds are reported as mean [min-max]; sensitivity varies anomaly volume, look-alike volume and injection severity; an ablation changes one rule design choice.
- **Limit:** results show how the rules recover *these* injected patterns under *this* generator; they do not predict real-world performance.

## 10. Financial exposure (explicit assumptions)
Observed, real data (`mart_olist_exposure_summary`): overpaid gap = SUM(total_paid - expected); underpaid gap = SUM(expected - total_paid); payment without item evidence = SUM(total_paid) where there are no item rows; items without payment record = SUM(expected_amount) where there are no payment rows. The four are mutually exclusive (one status per order) so their sum double-counts nothing, and it is a **reconciliation-dispute figure, not a loss**. One *estimate* (potential sales value of canceled/unavailable orders with items) is `non_additive` and overlaps the rows above.

Simulated (per record, in synthetic currency): duplicate refund = amount repeated; refund above eligible = refund - (eligible remainder); missing settlement = gross receivable of the unsettled order; duplicate settlement id = net amount of the repeated row; unusual discount = (rate - peer median) x list price; implausible cost = (cost ratio - peer median) x net. A record flagged by several rules is counted once, under the first rule in precedence order. Detected exposure on true positives is compared with the injected ground truth (capture ratio); exposure on false alarms is reported separately as *apparent* exposure.

## 11. Still open
KPI glossary and dashboard definitions: **(Phase 3)**. Not yet verified: identity with the official Kaggle files; why lifecycle contradictions and payment-without-item orders exist; performance of the detection rules on any real ledger.

## 12. Phase 3 additions: the dashboard layer
### 12.1 Semantic layer
`marts.mart_monthly_kpis` (grain purchase month x customer state) holds only **additive** measures (counts and sums); dashboards compute ratios as **ratio of sums**. The canonical SQL expression of each KPI is in `metabase/metrics.yml`; every question listing a metric must contain it verbatim (validated, and linted against hand-rolled variants of percentage metrics).
Totals are tied to staging by `assert_monthly_kpis_totals_match_sources`; the findings queue is tied to the exposure summary by `assert_findings_match_exposure_summary`.

### 12.2 Findings queue (`marts.mart_leakage_findings`): one row per (order, rule)
| Rule | Finding type | Category | Amount at issue | Detection |
|---|---|---|---|---|
| RECON-OVERPAID | payment_overpaid | reconciliation | paid - expected | status `overpaid` |
| RECON-UNDERPAID | payment_underpaid | reconciliation | expected - paid | status `underpaid` |
| RECON-NO-ITEMS | payment_without_item_rows | reconciliation | total paid | payments but no item rows |
| RECON-NO-PAYMENT | items_without_payment_rows | reconciliation | expected amount | item rows but no payments |
| LIFE-ORDER | lifecycle_timestamp_order | lifecycle | none | timestamps out of lifecycle order |
| LIFE-DELIVERED-NO-TS | delivered_without_delivery_timestamp | lifecycle | none | status delivered, no delivery timestamp |
| LIFE-DELIVERY-TS-NOT-DELIVERED | delivery_timestamp_without_delivered_status | lifecycle | none | delivery timestamp, status not delivered |
| PAY-EDGE | payment_row_edge_case | payment_data | none | zero-value, `not_defined` or zero-instalment payment rows |

The four reconciliation rules are mutually exclusive per order, so `amount_at_issue_brl` is additive across them (and equals the exposure summary exactly). **Severity** = `info` (no amount) or a band on the amount: `low` < 10, `medium` 10 to < 100, `high` >= 100 BRL (dbt vars `severity_medium_from`, `severity_high_from`). It orders the work queue; it is not a loss estimate, and `high` on a payment-without-items finding only means "a large recorded payment with no items", mostly a structural data gap.
Each row carries a generated plain-language `explanation`, the `rule_id`, a `recommended_check`, the `source_investigation_id`, `evidence_class = 'observed'` and the data source.

### 12.3 Peer comparison (`marts.mart_seller_peer_comparison`)
Each seller with >= `min_sample_orders` orders is compared with the median of same-state sellers that also meet the floor, when there are >= `min_peer_sellers` (5) of them. Otherwise the row says `insufficient_sample` or `insufficient_peers`. Descriptive only.

### 12.4 Simulated findings
`blackbox sim detect --persist` / `sim evaluate` write `simulation.sim_detections` (no ground truth; a plain-language `detail` per detection) and `simulation.sim_evaluation_metrics`. dbt models `sim_findings` (what an analyst sees) and `sim_findings_evaluated` (joined to labels; evaluation only) feed the SIMULATED tab. Synthetic amounts are in synthetic units; severity bands are applied to them only to order the queue.

### 12.5 Evidence separation, enforced
A dashboard tab declares an `evidence_scope`; a question whose evidence class is outside it is rejected. Simulated questions must be titled `[SIMULATED]`, say SYNTHETIC in their caveats, and read only the `simulation` schema; observed/estimate questions may not read it; simulated filter variables (`sim_*`) are disjoint from observed ones. Estimates must start with ESTIMATE and state that they are not a loss.
