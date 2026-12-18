# Phase 2 verification log

What was actually executed when Phase 2 was built, with results. Nothing here is a claim about the official Olist dataset: see
[data_verification.md](data_verification.md) for exactly which files were inspected and why they are not a checksum-verified Kaggle download.

## Environment
Linux sandbox, Python 3.12 in a dedicated virtualenv; pandas 3.1.2, numpy 2.5.5, scipy 1.18.1, psycopg 3.3.9, **dbt-core 1.12.7 (stable) with dbt-postgres 1.11.0**, PostgreSQL 16.15 (Ubuntu package, local cluster). Real data loaded into database `blackbox`; all automated tests run against a separate database `blackbox_test` (the integration tests drop schemas and refuse any database whose name does not end in `_test`).

## Test results
| Run | Result |
|---|---|
| Unit tests (`python -m pytest`, no DB, no dataset) | **147 passed, 36 skipped** (the skips are the opt-in integration tests) |
| Full suite incl. integration (`BLACKBOX_RUN_INTEGRATION=1`, PostgreSQL 16) | **183 passed, 0 failed** |
| `dbt build` on the **real data** (26 models, 78 tests) | **PASS=102, WARN=2, ERROR=0** of 104 nodes |
| `dbt build` on the synthetic **fixtures** (inside pytest) | succeeds with `ERROR=0`; marts match hand-derived expectations |
| SQL investigations on the real data | 26 of 26 runnable execute (3 simulation ones need the synthetic ledger); on the fixtures all 29 execute or skip as designed |
| `blackbox verify-recon` (independent Python/`Decimal` vs dbt, real data) | **exact agreement** (orders, status counts, totals and exposure amounts) |
| `blackbox verify-data` (22 assumption checks, real data) | 9 CONFIRMED, 4 OBSERVED, 9 REFUTED (the refuted ones are the corrections listed in `data_verification.md`) |

The two dbt warnings are deliberate and explained, not hidden: `assert_delivered_orders_have_delivery_timestamp` (8 orders) and `assert_lifecycle_timestamps_in_order` (1,382 orders). Both are known source-data issues, configured `severity: warn`.

## Do the tests actually bite? (mutation checks)
- Tolerance drift: re-running the status and exposure tests with a different tolerance fails them (131 and 2 offending rows).
- **Fan-out join** (items joined directly to payments, in a throwaway copy of the database): `assert_reconciliation_totals_match_sources` fails and the status test reports 12,500 violations, **while the generic `unique`/`not_null`/`accepted_values` tests still pass**. Only the singular reconciliation tests protect against the most dangerous financial bug.
- Hand-built ledger with boundary cases (a duplicate exactly 7 vs 8 days apart; a refund exactly at vs 2 cents beyond the tolerance; a settlement exactly at vs one day past the overdue cutoff): every rule flags exactly the expected records, and the evaluation metrics equal confusion matrices computed by hand.
- Detection rules return identical output with the label table emptied (they never read ground truth).
- Default-severity simulation results were bit-identical before and after adding the severity parameter.

## Defects found during Phase 2 (kept for transparency)
1. **Data provenance:** the first public copy found was a re-exported derivative (header case, `DD-MM-YYYY HH:MM` timestamps, English category names); Phase 1's pre-flight refused it and it was discarded.
2. A slow verification query (correlated `NOT EXISTS` inside an aggregate `FILTER`) ran for 10+ minutes; fixed, plus a `statement_timeout` guard and a static lint test against the pattern.
3. pip resolved to a **pre-release** `dbt-core 1.13.0b1`; replaced by a pinned stable release.
4. **A mistaken diagnosis of my own:** I briefly believed a regex escape in one verification check was wrong; tool output display had doubled the backslashes. A test proves the regex matches `40.0` and not `40`; the check also now covers all seven numeric product columns.
5. **Statistical artifact:** the first seller peer test flagged two sellers with p = 0 (peers' pooled rate exactly 0). Corrected with a principled regularisation and a regression test; the monthly baseline window was widened from 3 to 6. Before/after counts are disclosed in `phase2_findings.md`.
6. The fixtures exposed a divide-by-zero in investigation 07_03 when there are no repeat purchases (the real data never triggered it); fixed and regression-tested.
7. Test-harness bugs (a lock-holding fixture connection; a wrong expectation about a p-value) were fixed in the tests, not in the code under test.

## Performance (this sandbox only)
Synthetic 1M-row file: ingest 2.3 s. Real data: `dbt build` of all models plus tests ~16 s; all 26 runnable investigations well under a few seconds each; 10-seed simulation evaluation with a 3-seed x 12-setting sensitivity sweep ~1.5 minutes.

## NOT verified
- **Identity with the official Kaggle files** (no checksum comparison was possible); the reviews file has 100,000 records versus 99,224 in one secondary source.
- **Docker Compose, Metabase, pgAdmin, Windows/PowerShell**: unchanged from Phase 1 and still never executed here. dbt was run only against a locally installed PostgreSQL.
- **Causes** of lifecycle contradictions, payments without items, or reconciliation exceptions: the data cannot show them.
- **Real-world performance of the detection rules**: only the synthetic ledger was available; the evaluation measures recovery of injected patterns, not real fraud detection.
- Calendar validity of every timestamp is enforced by the dbt casts (they would fail loudly on an impossible date); they did not fail.
- PostgreSQL versions other than 16; dbt versions other than the pinned ones.
