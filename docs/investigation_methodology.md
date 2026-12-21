# Investigation methodology

How a finding goes from a signal to an explained, bounded conclusion, and what each step may and may not claim. The SQL investigations (`sql/investigations`), the findings queue
(`marts.mart_leakage_findings`) and the dashboards all follow it.

## The eleven steps
| # | Step | What is done | What it protects against |
|---|---|---|---|
| 1 | **State the question** | One business question per investigation, with its grain | Fishing for patterns |
| 2 | **Verify the data first** | `blackbox verify-data` tests every assumption (keys, types, lifecycle, payments) | Building on a wrong schema; Phase 2 refuted 9 of 22 assumptions |
| 3 | **Fix the grain** | State what one row is; aggregate one-to-many tables to order grain *before* joining | Fan-out: a direct items-to-payments join inflated payments by 26.9% |
| 4 | **Reconcile at order grain** | expected = SUM(price + freight), paid = SUM(payment_value), difference within 0.01 BRL | Mistaking rounding for discrepancy |
| 5 | **Classify** | Six mutually exclusive reconciliation statuses; separate lifecycle and payment-data rules | Merging different phenomena |
| 6 | **Triage** | Severity band on the amount (low < 10, medium 10-100, high >= 100 BRL; `info` = no amount) | Working the queue in arbitrary order. It is **not** a loss estimate |
| 7 | **Gather evidence** | Drill into the order's findings, reconciliation arithmetic, timestamps, item and payment rows | Conclusions that cannot be traced to rows |
| 8 | **Quantify exposure** | Explicit formula per bucket; mutually exclusive buckets; observed, estimate and simulated never mixed | Double counting; presenting a dispute as a loss |
| 9 | **Classify the evidence** | See the table below | Overclaiming |
| 10 | **State assumptions and limits** | Written in every investigation header and dashboard tile | Hidden assumptions |
| 11 | **Recommend the next step** | The next question, owner or data needed, never a verdict | Treating a lead as a conclusion |

## Evidence classes and strength
| Class | Meaning | Strength of a claim it can support |
|---|---|---|
| **observed** | Computed from real Olist fields (inspected public copy), BRL | *Direct arithmetic* (a reconciliation difference is reproducible from the rows) or *descriptive* (counts, rates). Causes are never in the data |
| **estimate** | Derived with a stated formula and assumptions | An order-of-magnitude figure with an explicit bias (e.g. understates). Never added to observed amounts, never a loss |
| **simulated** | Synthetic ledger, synthetic units | Evidence about the *detection method* on injected anomalies, never about Olist |

| Finding kind | Typical strength | Example wording that is allowed | Wording that is **not** allowed |
|---|---|---|---|
| Reconciliation difference | direct arithmetic | "Paid 20.50 BRL more than items + freight" | "Olist lost / overcharged 20.50" |
| Payments without item rows | descriptive | "775 orders have payments but no item rows" | "162,591.95 BRL was lost" |
| Lifecycle contradiction | descriptive | "Carrier handoff is recorded before approval" | "The seller falsified a timestamp" |
| Peer gap | descriptive / association | "Cancels 2.1 points more than the state median" | "The seller is at fault" |
| Delay vs review score | association | "Late orders average a lower score" | "Lateness causes bad reviews" |
| Simulated detection quality | recovery of injected patterns | "The rule recovered 75% of injected duplicate refunds" | "The rule would find 75% of real fraud" |

## Exposure calculation rules
- **Observed buckets** (mutually exclusive, one status per order): overpaid gap, underpaid gap, payments without item evidence, items without payment record. Their total is a *reconciliation-dispute* figure.
- **Estimate**: potential sales value of canceled/unavailable orders that have item rows. It overlaps the observed buckets and understates (orders without items have unknown value).
- **Simulated**: per-record formulas in synthetic units; each record is counted once under the first matching rule; capture ratio and false-alarm exposure are reported separately.
- Formulas live in `docs/methodology.md` section 10 and in each investigation's `exposure_method` header field.

## Confidence in practice
Each investigation header carries *methodology*, *exposure method*, *affected records*, *assumptions*, *caveats* and *next step*. A reviewer should be able to answer, for any number on any dashboard:
what rows produced it, what was assumed, what it does not show, and what to check next. If a tile cannot answer those, it does not belong on a dashboard.

## What a good investigation note looks like (template)
```
ID / title            : <investigation id> <finding title>
Question              : <business question>
Evidence class        : observed | estimate | simulated
Method                : <detection methodology, grain, denominators>
Evidence              : <the live query / affected records>
Exposure              : <formula, amount, bucket, why it is not a loss>
Assumptions / limits  : <explicit list>
Confidence            : <direct arithmetic | descriptive | association | simulated recovery>
Next step             : <owner, data needed, or follow-up investigation>
```
