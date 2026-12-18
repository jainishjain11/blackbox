# Phase 2 findings

**Read this first.**

1. Everything in sections A-C describes **one public copy of the Olist files** (provenance and its limits: [data_verification.md](data_verification.md)); it may differ from the official Kaggle download. Reproduce with `blackbox verify-data`, `dbt build`, `blackbox sql run`, `blackbox analyze`.
2. Findings are **observations and associations**. Nothing here establishes loss, fraud, wrongdoing, or causes. A reconciliation difference is an *exception to investigate*; a canceled order is *not* lost revenue; a flagged outlier is *not* an error; a statistical flag on a seller is *not* seller fault.
3. Section D is **simulated**: synthetic data with injected anomalies. It is never evidence about Olist and must not be quoted as such.

Evidence classes used: **observed** (computed from real fields), **estimate** (explicit formula and assumptions; never additive with observed), **simulated** (synthetic ledger).

---

## A. Observed findings (real Olist copy; currency BRL)

### A1. Payments reconcile with item value + freight for almost every comparable order  `03_01`, `03_02`
- 98,665 of 99,441 orders have both item rows and payment rows ("reconcilable"). **98,362 (99.693%) reconcile within 0.01 BRL.** 303 do not: **264 overpaid, 39 underpaid.**
- Net signed difference over the 303 exceptions: **+2,871.06 BRL** (3,070.14 overpaid - 199.08 underpaid); sum of absolute differences 3,269.22 BRL.
- Most exceptions are small: 54 are under 1 BRL, 151 between 1 and 10, 95 between 10 and 100, and **3 exceed 100 BRL** (413.71 BRL in total).
- An independent Python/`Decimal` implementation that reads the CSVs directly agrees with the dbt result **to the centavo** (`blackbox verify-recon`).

*Caveat:* the data does not say why an exception exists. A rounding tolerance of one centavo is an assumption (it is the currency's smallest unit; all source amounts have at most two decimals).

### A2. Exceptions concentrate where credit cards are paid in many instalments  `03_03`, `analyze`
| primary method / instalments | reconcilable orders | exceptions | exception rate | share of exceptions that are overpayments |
|---|---|---|---|---|
| credit card, 1 | 23,836 | 9 | 0.038% | 33% |
| credit card, 2-6 | 38,574 | 160 | 0.415% | 90% |
| credit card, 7-12 | 11,885 | 102 | 0.858% | 96% |
| credit card, 13+ | 184 | 6 | 3.261% | 100% |
| boleto, 1 | 19,614 | 14 | 0.071% | 57% |
- 26 of the 303 exceptions exceed the Tukey upper fence (28.82 BRL) and carry 40.8% of the absolute exception value; the three largest (182.81, 119.01, 111.89 BRL) are all credit-card orders with 10-20 instalments.
- *Association only.* The pattern is **consistent with** instalment financing charges being added to the amount paid, but the data does not state that, and this was not tested.

### A3. A structural gap: payments with no items  `02_03`, `04_04`
- **775 orders have payment rows but no item rows** (603 `unavailable`, 164 `canceled`, 5 `created`, 2 `invoiced`, 1 `shipped`), totalling **162,591.95 BRL** recorded as paid. One delivered order has items (143.46 BRL expected) but no payment rows.
- All 609 `unavailable` and all 625 `canceled` orders have payment rows (126,479.51 and 143,255.60 BRL recorded), but only 6 of the `unavailable` and 461 of the `canceled` orders have item rows.
- *The data cannot say* whether those payments were refunded, whether the items are simply missing from the extract, or something else. **This is not evidence of loss**, and is 98% of the observed reconciliation exposure below.

### A4. Why grain matters: the fan-out error is large  `03_05`
Joining item rows directly to payment rows inflates total payments from **16,008,872.12 to 20,308,134.71 BRL (+26.86%)** and expected amounts by +4.56%. The dbt models aggregate items and payments to order grain *before* joining. Mutation tests confirm the test suite fails if that is broken.

### A5. Lifecycle timestamps contradict each other for 1.4% of orders  `02_01`, `02_02`
- 1,382 orders have at least one contradiction (1,359 carrier handoff before approval; 166 before purchase; 23 delivery before handoff); 8 `delivered` orders have no delivery timestamp and 6 non-delivered orders have one.
- Durations are computed only where timestamps are ordered; the rest are flagged (`stg_orders`) and surfaced as dbt warnings, not hidden.
- *Unknown cause* (clock differences, backfilled events, system behaviour).

### A6. Cancellation  `04_01`-`04_03`
- 625 of 99,441 orders are `canceled` (0.63%); a separate 609 are `unavailable` (0.61%). They are never merged.
- Of canceled orders: 22.6% have no approval timestamp, 65.4% were approved but never handed to a carrier, 11.0% reached a carrier without a delivery timestamp.
- By customer state, **only SP is distinguishable from the national rate** (0.783% on 41,746 orders, Wilson interval 0.703-0.873% vs national 0.629%). With ~27 states compared at 95%, one such result is roughly what chance alone produces: **treat as inconclusive.**

### A7. Late delivery goes with much lower review scores  `05_02`, `05_03`
- Of 96,470 delivered orders with a usable delivery timestamp, **93.2% arrive on or before the estimated date**; 6.8% arrive later (1,870 by 1-3 days, 1,802 by 4-7, 1,478 by 8-14, 1,384 by 15+).
- Mean latest review score: **4.28** (on time/early) vs **2.70** (1-7 days late) vs **1.69** (8+ days late); share of scores 1-2: 9.6%, 49.9%, 79.5%.
- *Association, not causation:* late orders may differ in product, route or customer.

### A8. Freight burden varies widely by category  `05_01`, `analyze`
- Highest freight-to-item-value ratios: furniture_mattress_and_upholstery 0.373 (38 orders), christmas_supplies 0.367 (128), signaling_and_security 0.303 (140); lowest: computers 0.044 (181 orders). The first two are flagged as unusual relative to other categories by the IQR/robust-z rule.
- *Descriptive:* the ratio is high where goods are cheap; it does not show inefficient logistics.

### A9. Seller value is concentrated  `06_02`
Top 1% of sellers (31) account for 26.1% of item value; top 10% for 67.6%; top 20% for 82.7%.

### A10. Almost all customers buy once  `07_01`-`07_03`
Among customers with at least one non-canceled, non-unavailable order, **97.0% placed one order**, 2.8% two, 0.2% three or more. Of 3,217 repeat purchases, 30.0% occur within one day of the previous one (possibly one shopping session split in two); the median gap is 29 days.

### A11. Statistical peer analysis: no seller stands out  `analyze`
- 624 of 3,095 sellers had enough orders (>= 30) in a state with enough comparable peers (>= 5) to be tested against their state's cancellation rate (leave-one-out binomial test, Benjamini-Hochberg control at 5%). **None were flagged.** The other 2,471 are *untested, not cleared*.
- Five months deviated from the preceding six-month level (descriptive; no cause tested): orders in Feb 2017 (1,780 vs baseline 282; early growth) and Nov 2017 (7,544 vs 4,036; coincides with a well-known retail peak, not tested); canceled rate Dec 2017 (0.19%, low) and Feb 2018 (1.09%, high); reconciliation-exception rate Jan 2018 (0.61% vs 0.24%).
- *Disclosure:* a first run flagged 8 sellers, two with p = 0 because peers' pooled rate was exactly 0 (an artifact; 1 cancellation in 40 orders). I corrected the method on statistical grounds (Jeffreys regularisation) and widened the monthly baseline from 3 to 6 months; the 8 became 0 and the 13 monthly flags became 5. A regression test covers the artifact.

---

## B. Estimate (explicit formula; never added to observed exposure)

**Potential sales value of canceled or unavailable orders that have item rows: 108,026.21 BRL across 467 orders** (461 canceled: 105,885.72; 6 unavailable: 2,140.49). Formula: sum of (price + freight) of the order's item rows. *Not a loss:* cancellation may be legitimate and goods may be resold. It *understates* the total because the value of the 767 canceled/unavailable orders without item rows is unknown, and it overlaps the observed rows below.

## C. Observed reconciliation exposure (mutually exclusive, additive; `mart_olist_exposure_summary`)

| bucket | orders | amount (BRL) | meaning |
|---|---|---|---|
| overpaid gap | 264 | 3,070.14 | paid more than items + freight |
| underpaid gap | 39 | 199.08 | paid less than items + freight |
| payment without item evidence | 775 | 162,591.95 | recorded payments with no item rows (see A3) |
| items without payment record | 1 | 143.46 | item value with no payment row |
| **total in dispute for reconciliation** | **1,079** | **166,004.63** | **not a loss figure; 98% is the structural gap in A3** |

Each order has exactly one reconciliation status, so no order is counted twice; the dbt test `assert_exposure_matches_independent_recomputation` re-derives these amounts from staging and compares.

---

## D. SIMULATED results (synthetic ledger; NOT Olist)


Generated: 2026-12-04T09:44:20+00:00

> SYNTHETIC DATA ONLY. These results measure how well the rules recover anomalies injected by this generator. They are not Olist observations and do not predict real-world detection performance.

Seeds: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]  |  orders per run: 20,000  |  detection params: `{'dup_window_days': 7, 'dup_use_item_ref': False, 'refund_tolerance': 0.01, 'lag_quantile': 0.95, 'z_cutoff': 3.5, 'discount_mad_floor': 0.005, 'cost_mad_floor': 0.02}`

### Per rule (mean [min - max] over seeds)

| rule | precision | recall | F1 | FPR | TP | FP | FN | rule runtime (s) |
|---|---|---|---|---|---|---|---|---|
| duplicate_settlement_id | 100.0% [100.0% - 100.0%] | 100.0% [100.0% - 100.0%] | 100.0% [100.0% - 100.0%] | 0.0% [0.0% - 0.0%] | 80.0 | 0.0 | 0.0 | 0.020 |
| duplicate_refund | 93.9% [90.5% - 98.4%] | 74.9% [65.0% - 82.5%] | 83.2% [75.9% - 88.0%] | 0.3% [0.1% - 0.5%] | 59.9 | 3.9 | 20.1 | 0.002 |
| refund_above_eligible | 100.0% [100.0% - 100.0%] | 100.0% [100.0% - 100.0%] | 100.0% [100.0% - 100.0%] | 0.0% [0.0% - 0.0%] | 80.0 | 0.0 | 0.0 | 0.008 |
| missing_settlement | 94.2% [92.3% - 96.0%] | 100.0% [100.0% - 100.0%] | 97.0% [96.0% - 98.0%] | 0.0% [0.0% - 0.1%] | 120.0 | 7.4 | 0.0 | 0.027 |
| unusual_discount | 16.9% [15.8% - 17.5%] | 100.0% [100.0% - 100.0%] | 28.9% [27.3% - 29.9%] | 3.1% [3.0% - 3.3%] | 120.0 | 590.6 | 0.0 | 0.051 |
| implausible_cost | 29.0% [27.6% - 31.0%] | 100.0% [100.0% - 100.0%] | 44.9% [43.3% - 47.3%] | 1.5% [1.4% - 1.6%] | 120.0 | 294.7 | 0.0 | 0.038 |

### Overall (any anomaly, micro-averaged across entities)

- precision 40.2% [39.4% - 41.3%]; recall 96.6% [95.3% - 97.7%]; F1 56.8% [55.9% - 57.9%]; FPR 2.2% [2.1% - 2.3%]

### Financial exposure (synthetic currency units)

- Ground-truth injected exposure per run: 53,807.31 (mean)
- Detected on truly anomalous records: 53,206.52; capture ratio 98.9% [97.6% - 100.2%]
- Apparent exposure on records that were NOT anomalous (false alarms): 24,060.09
- Each record is counted once (first matching rule in precedence order); amounts are per-record formulas, not a net-loss figure.

### Ablation: duplicate_refund rule using the opposite `dup_use_item_ref` setting

- precision 100.0% [100.0% - 100.0%]; recall 74.9% [65.0% - 82.5%]; FPR 0.0% [0.0% - 0.0%]

### Sensitivity (mean over a few seeds)

#### anomaly_rate_scale

| value | overall precision | overall recall | overall FPR | discount recall | cost recall | refund-over recall |
|---|---|---|---|---|---|---|
| 0.5 | 24.8% | 96.6% | 2.2% | 100.0% | 100.0% | 100.0% |
| 1.0 | 40.0% | 96.5% | 2.2% | 100.0% | 100.0% | 100.0% |
| 2.0 | 57.8% | 95.9% | 2.2% | 100.0% | 100.0% | 100.0% |
| 4.0 | 74.6% | 96.3% | 2.1% | 100.0% | 100.0% | 100.0% |

#### confuser_scale

| value | overall precision | overall recall | overall FPR | discount recall | cost recall | refund-over recall |
|---|---|---|---|---|---|---|
| 0.0 | 61.5% | 96.6% | 0.9% | 100.0% | 100.0% | 100.0% |
| 1.0 | 40.0% | 96.5% | 2.2% | 100.0% | 100.0% | 100.0% |
| 2.0 | 29.7% | 96.7% | 3.5% | 100.0% | 100.0% | 100.0% |
| 4.0 | 19.9% | 96.6% | 6.0% | 100.0% | 100.0% | 100.0% |

#### injection_severity

| value | overall precision | overall recall | overall FPR | discount recall | cost recall | refund-over recall |
|---|---|---|---|---|---|---|
| 0.25 | 39.2% | 93.1% | 2.2% | 75.8% | 99.4% | 100.0% |
| 0.5 | 39.9% | 96.1% | 2.2% | 97.5% | 100.0% | 100.0% |
| 0.75 | 40.0% | 96.5% | 2.2% | 100.0% | 100.0% | 100.0% |
| 1.0 | 40.0% | 96.5% | 2.2% | 100.0% | 100.0% | 100.0% |


### How to read section D
- **Recall of 100% for the discount and cost rules reflects how extreme the injected anomalies are** (discounts of 55-85%, costs 1.5-4x price); the severity sweep shows recall falling to ~76% for the discount rule when injections are subtle.
- **Precision depends on prevalence** while the false-positive rate stays flat: the same rules look much better or worse depending on how many anomalies exist.
- Duplicate-refund recall (~75%) is explained: duplicates were delayed 0-10 days and the rule window is 7 days. The item-reference ablation removes false positives but not that limit.
- Peer-relative rules measure "unusual", not "wrong": legitimate clearance sales and loss-leaders in the generator are flagged too. This is a real limitation, not a tuning failure.
- None of this predicts performance on a real ledger. Olist contains no refunds, settlements, costs or discounts to test against.

## E. What these findings do not show
No fraud, loss or seller wrongdoing; no cause for any difference; no behaviour outside the inspected files; no refund, cost, margin, settlement or advertising conclusions about Olist (the data has none).
