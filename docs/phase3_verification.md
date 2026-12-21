# Phase 3 verification log

What was actually executed in the build environment, and what was not. Nothing here is a claim about your machine or about the official Kaggle files.

## Environment
Linux sandbox, Python 3.12 in a virtualenv, pandas 3.x, SciPy, psycopg 3.3, **dbt-core 1.12.7 with dbt-postgres 1.11.0**, PostgreSQL 16 (Ubuntu package). Data: the public copy described in `docs/data_verification.md`, loaded into database `blackbox`; automated tests ran against a separate `blackbox_test` database.
The Phase 1 and Phase 2 working directories had been reset; the project was restored **from the two ZIP archives** (the Phase 2 archive is cumulative: all 57 Phase 1 files present, 14 of them modified in Phase 2).

## Executed and passing
| Check | Result |
|---|---|
| Phase 2 baseline reproduced from the ZIP (ingest, `dbt build`) | same row counts; same two dbt warnings with the same counts (8 and 1,382) |
| Unit tests (`python -m pytest`, no DB) | **214 passed, 45 skipped** (the skips are the opt-in integration tests) |
| Full suite incl. integration (PostgreSQL 16) | **259 passed, 0 failed** |
| `dbt build` (all 31 models, 105 data tests) | **134 PASS, 2 WARN, 0 ERROR** of 136 nodes (115 + 19 for simulation) |
| `scripts/validate-all.sh --reload` (16 steps, end to end) | **all steps passed** |
| `blackbox verify-recon` (independent Decimal re-implementation vs dbt) | exact agreement |
| `blackbox dashboards validate` (static) | 59 questions, 4 dashboards (66 generated cards in D), 24 metrics, 17 variables: no problems |
| `blackbox dashboards validate --run-sql` | every question executed twice (no filters / all filters): **107 OK, 4 EMPTY, 0 ERROR**. The 4 EMPTY are contradictory sample-filter combinations; each filter returns rows when applied alone |
| Same validation **as the read-only role** `metabase_reader` | identical result; all 29 investigations also OK as that role |
| Read-only role privileges (real PostgreSQL) | can read staging/intermediate/marts/simulation; **denied** on `raw`; cannot create, insert, delete or drop; tables created later by dbt stay readable |
| Click-through columns (`order_id`, `seller_id`, `category_en`, `rule_name`) | present in the result sets of the questions that define them |
| Documentation gate (`tests/test_docs_consistency.py`, 36 tests) | local links and image references resolve, no screenshot embedded (none exist), Mermaid blocks well formed, required documents present, quoted counts match the code, honesty statements and no credentials; **mutation-checked**: a planted broken link, an unbalanced diagram and a fake image were each caught |
| Fixture-based integration tests | new marts equal hand-derived totals; findings mart on the fixtures is exactly the one designed exception; every question runs on the fixture database; simulation persistence, dbt simulation models and the six simulated questions work end to end |

## Defects found and fixed while building Phase 3 (kept for transparency)
1. **Nine inconsistencies in my own hand-written assets**, found by the new validator before any run: six questions claimed a metric they did not compute; `category` was required in one question and optional in another (split into `drill_category`); one question used an undeclared source; one used a variable that was not a dashboard filter.
2. A **YAML syntax error** (a plain scalar starting with a quote) in the metrics registry.
3. A dbt test of mine (`assert_findings_match_exposure_summary`) treated "no findings" as NULL, so it failed on the fixtures where three buckets are empty; fixed to compare as zero. It had passed on the real data only because all four buckets were non-empty.
4. `db grant-reader` crashed with a raw traceback for a user without `CREATEROLE`; now it explains and points to `sql/ddl/02_metabase_reader.sql`.
5. Test-harness issues (PostgreSQL 16 does not let a role's creator `DROP OWNED BY` it; over-strict `all == OK` assertions; a metric-count threshold I had guessed).
6. Infrastructure: a background install died with its shell (re-run in the foreground); `sh` does not expand `{a,b}` in `mkdir`.

## NOT verified (be aware)
- **Metabase itself.** No Metabase could be run: the JAR is not downloadable from any host the sandbox can reach and Docker is unavailable. Layouts, filter widgets, click behaviour, visualizations and the look of every dashboard are unverified. GitHub lists v0.65.x as current; the UI instructions follow older Metabase.
- **Mermaid diagrams** were checked structurally by a test (balanced subgraphs, brackets, quotes) but **not rendered**; GitHub will render them on first view.
- **The provisioning script** was tested only with a fake HTTP client (request sequence, payload consistency, id replacement); never against a real Metabase.
- **Docker Compose, pgAdmin, Windows/PowerShell and the two `.ps1` scripts** (the `.sh` equivalent was run on Linux).
- The official Kaggle files (provenance caveats in `docs/data_verification.md`).
- Causes of any observed discrepancy, and real-world performance of the detection rules.
