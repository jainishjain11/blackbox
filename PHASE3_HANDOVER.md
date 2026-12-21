# Phase 3 handover

Project BlackBox, Phase 3 (BI, investigation dashboards and portfolio release). Read this first, then `docs/final_validation_checklist.md`.

## 1. Summary
Phase 3 turns the Phase 2 warehouse into four dashboard designs with a metric layer, a triaged findings queue, a read-only BI role, validation tooling and complete portfolio documentation.
**It was built in a chat environment with no access to your computer, Docker or Metabase.** A PostgreSQL 16 database, dbt, and the public copy of the data were rebuilt in that environment, so the SQL, dbt models, tests and scripts were genuinely executed there.
**Metabase was not**: the dashboards have not been built or seen, and there are no screenshots.

## 2. Source archives
| Archive | Status |
|---|---|
| `project-blackbox-phase1.zip` | accessible, integrity OK; kept untouched |
| `project-blackbox-phase2.zip` | accessible, integrity OK; **cumulative** (contains all 57 Phase 1 files, 14 of them modified in Phase 2); used as the base |
The extracted Phase 2 tree was copied, Phase 3 was merged into the copy, and a file-by-file hash comparison gives: **156 files before, 256 now, 100 added, 49 modified, none removed.** No Phase 1 or Phase 2 file was discarded; the 49 modifications are listed below.
No raw dataset files, `.env`, virtual environments, caches, reports or `dbt/target` are in any ZIP.

## 3. What was implemented
- **dbt**: `mart_monthly_kpis` (additive KPI layer, single source of truth), `mart_leakage_findings` (8 rules, severity bands, plain-language explanations, recommended checks), `mart_seller_peer_comparison`, simulation models `sim_findings` and `sim_findings_evaluated`; three new singular tests that tie the marts together.
- **Metabase assets**: 59 SQL questions with validated headers, 24 metric definitions (16 with canonical SQL enforced by test), 17 filter variables, layouts for dashboards A, B, C (tabs, filters, drill-through) and a generated dashboard D (29 investigation blocks).
- **Tooling**: `blackbox dashboards validate [--run-sql] | inventory | provision`, `blackbox db grant-reader`, persistence of simulated detections and evaluation metrics, `scripts/validate-all.sh|.ps1`.
- **Investigations**: four new required header fields on all 29 (methodology, exposure method, affected records, next step).
- **Documentation**: README, Phase 3 summary, architecture (Mermaid), dashboards, generated dashboard inventory and metric glossary, investigation methodology, provenance and simulation disclosures, Windows / Docker / Metabase guides, troubleshooting, limitations, demo script, case study, screenshot checklist, final validation checklist, this handover.

## 4. Existing files modified (49)
| File | Change |
|---|---|
| `.env.example` | added `METABASE_READER_USER` / `METABASE_READER_PASSWORD` (read-only role used by Metabase) |
| `Makefile` | new Phase 3 targets (dashboards-validate, dashboards-docs, grant-reader, metabase-up, validate-all) |
| `README.md` | rewritten for public presentation (Phase 2 README preserved in the Phase 2 archive) |
| `dbt/dbt_project.yml` | new vars: `min_peer_sellers`, `severity_medium_from`, `severity_high_from` |
| `dbt/models/marts/_marts.yml` | documentation and tests for `mart_monthly_kpis`, `mart_seller_peer_comparison`, `mart_leakage_findings` |
| `dbt/models/simulation/_simulation.yml` | documentation and tests for `sim_findings`, `sim_findings_evaluated` |
| `dbt/models/sources.yml` | declared `sim_detections`, `sim_evaluation_metrics`, `sim_evaluation_run` |
| `docs/architecture.md` | rewritten with Mermaid diagrams, semantic layer, evidence separation |
| `docs/investigations.md` | regenerated: shows methodology, exposure calculation, affected records, next step |
| `docs/methodology.md` | added section 12 (dashboard layer, findings rules, severity, evidence separation) |
| `pyproject.toml` | version 0.3.0; `pyyaml` is now a runtime dependency |
| `requirements.txt` | added `pyyaml` |
| `src/blackbox/__init__.py` | version 0.3.0 |
| `src/blackbox/cli.py` | new commands: `dashboards validate|inventory|provision`, `db grant-reader`, `sim detect --persist`; `sim evaluate` persists for BI |
| `src/blackbox/db.py` | added `grant_reader` (read-only role, no access to `raw`) |
| `src/blackbox/docs_gen.py` | investigation catalog includes the four new header fields |
| `src/blackbox/investigations.py` | four new REQUIRED header keys (methodology, exposure_method, affected_records, next_step) |
| `src/blackbox/simulation/db.py` | loading a new ledger also drops the stale `sim_detections` table |
| `src/blackbox/simulation/detection.py` | every rule now returns a plain-language `detail` (flagging behaviour unchanged: identical counts and exposures for seed 42) |
| `tests/integration/test_dbt_fixture.py` | Phase 3 integration tests appended (new marts, dashboard SQL, simulation persistence) |
| `sql/investigations/*/*.sql` (29 files) | added four header lines to each investigation: `methodology`, `exposure_method`, `affected_records`, `next_step` (queries themselves unchanged except one divide-by-zero guard in `07_03_days_between_purchases.sql`, which was found by the fixtures; real-data output unchanged) |

## 5. New files created (100)
### (repository root) (1 file): handover

- `PHASE3_HANDOVER.md`

### dbt/ (8 files): dbt: new marts, simulation models and singular tests

- `dbt/models/marts/mart_leakage_findings.sql`
- `dbt/models/marts/mart_monthly_kpis.sql`
- `dbt/models/marts/mart_seller_peer_comparison.sql`
- `dbt/models/simulation/sim_findings.sql`
- `dbt/models/simulation/sim_findings_evaluated.sql`
- `dbt/tests/assert_findings_lifecycle_counts_match_staging.sql`
- `dbt/tests/assert_findings_match_exposure_summary.sql`
- `dbt/tests/assert_monthly_kpis_totals_match_sources.sql`

### docs/ (17 files): documentation

- `docs/case_study.md`
- `docs/dashboard_inventory.md`
- `docs/dashboards.md`
- `docs/demo_walkthrough.md`
- `docs/docker_postgres.md`
- `docs/final_validation_checklist.md`
- `docs/images/README.md`
- `docs/investigation_methodology.md`
- `docs/limitations.md`
- `docs/metabase_setup.md`
- `docs/metric_glossary.md`
- `docs/phase3.md`
- `docs/phase3_verification.md`
- `docs/provenance_and_simulation.md`
- `docs/screenshot_checklist.md`
- `docs/setup_windows.md`
- `docs/troubleshooting.md`

### metabase/ (62 files): Metabase assets: questions (SQL), metrics, variables, dashboards

- `metabase/dashboards.yml`
- `metabase/metrics.yml`
- `metabase/variables.yml`
- `metabase/questions/` : 59 files, one SQL question each: A_executive, B_leakage, C_operational (A_executive: 25, B_leakage: 20, C_operational: 14)

### scripts/ (3 files): validation and environment scripts

- `scripts/load-env.ps1`
- `scripts/validate-all.ps1`
- `scripts/validate-all.sh`

### sql/ (1 files): SQL

- `sql/ddl/02_metabase_reader.sql`

### src/ (5 files): Python source

- `src/blackbox/dashboards/__init__.py`
- `src/blackbox/dashboards/inventory.py`
- `src/blackbox/dashboards/model.py`
- `src/blackbox/dashboards/provision.py`
- `src/blackbox/simulation/persist.py`

### tests/ (3 files): tests

- `tests/integration/test_pg_reader_role.py`
- `tests/test_docs_consistency.py`
- `tests/test_dashboards.py`


## 6. Features
**Completed and executed in the build environment (PostgreSQL 16, public data copy):** all pipeline stages, dbt build (136 nodes: 134 pass, 2 documented warnings, 0 errors), 259 tests passing, the 16-step validation script, execution of all 59 dashboard questions and 29 investigations (also as the read-only role), the read-only role's privileges, dashboard asset validation.

**Requires local execution (never run anywhere):** Docker Compose and Metabase startup; connecting Metabase to the warehouse; building and viewing the dashboards (filters, tabs, click-through behaviour, visuals); the optional provisioning script against a real Metabase; PowerShell scripts and Windows paths; screenshots.
**Re-verification recommended on your machine:** everything using the data, because the build used a public copy rather than your Kaggle download.

## 7. Known limitations
See `docs/limitations.md`. The most important: dashboards not deployed; data provenance; no finding is a confirmed loss; the provisioning script is experimental; Metabase UI instructions follow older versions (v0.65.x is current).

## 8. Exact commands to run later
Windows PowerShell (details in `docs/setup_windows.md`):
```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt; pip install -e .
Copy-Item .env.example .env        # edit: your own POSTGRES_PASSWORD and METABASE_READER_PASSWORD
. .\scripts\load-env.ps1
docker compose up -d postgres
# put the 9 Olist CSVs in data\raw\olist\
.\scripts\validate-all.ps1         # 16 steps; add -Reload to reload raw tables
docker compose --profile bi up -d  # then docs\metabase_setup.md
```
macOS/Linux: `sh scripts/validate-all.sh [--reload]`.

## 9. Recommended verification sequence
1. `python -m pytest -q` (no database).  2. Database up, `db check`.  3. `validate-all` (steps 1-16).  4. Integration tests against a `*_test` database.
5. Metabase: connect as `metabase_reader`, build the dashboards from `docs/dashboard_inventory.md`, check banners, filters, drill-through and the SIMULATED isolation.  6. Compare headline numbers with `docs/phase2_findings.md` (same data copy only).
7. Screenshots; fill placeholders; publish checklist.
The same list as checkboxes: `docs/final_validation_checklist.md`.

## 10. If something fails during the final validation
Keep the terminal output of the failing step (hide passwords) and the Metabase version, and send them with the step number. Likely causes are in `docs/troubleshooting.md`. A REFUTED verdict or a MISMATCH is a finding about your copy of the data, not necessarily a bug.
