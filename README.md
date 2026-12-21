# Project BlackBox: Enterprise Revenue Leakage Intelligence

An evidence-led analytics and investigation platform built on the public **Olist Brazilian e-commerce dataset**. It reconciles payments with item value, tests the consistency of order lifecycles, surfaces operational patterns,
and presents everything in four Metabase dashboards, while being strict about what the data can and cannot prove. A separate **synthetic ledger** with injected anomalies measures the detection logic, because Olist contains no refunds, settlements or costs.

> **Status: all three phases are built; final end-to-end validation in your environment is pending.**
> The pipeline (load, dbt, investigations, analysis, simulation) was executed end to end in a build environment: **259 automated tests pass** and a 16-step validation script passes.
> The Metabase dashboards are **designed and every question's SQL is validated against PostgreSQL, but the dashboards have not yet been built or viewed in Metabase**, and there are **no screenshots yet** (see [docs/limitations.md](docs/limitations.md)).
> Real-data figures describe **one public copy of the files**, not a checksum-verified Kaggle download ([docs/data_verification.md](docs/data_verification.md)).

## The problem
When what customers paid does not match what was sold, it is tempting to call the gap "revenue leakage". This project asks how far public order-level data can support that claim, and builds the tooling an analyst needs to investigate exceptions **without overclaiming**:
a reconciliation difference is an *exception to investigate*, not a loss; a canceled order is not lost revenue; an anomaly score is not proof of wrongdoing.

## What it does
- **Verifies before modelling**: 22 reproducible checks test every assumption about the files (Phase 2 refuted 9 of them and corrected the registry).
- **Models with dbt**: lossless raw layer, staging with lifecycle *flags* instead of repairs, order-grain aggregation **before** joining (a direct items-to-payments join inflated total payments by 26.9%).
- **Proves the money**: an independent Python/`Decimal` re-implementation agrees with dbt to the centavo; mutation tests show the tests catch fan-out joins.
- **Investigates**: 29 SQL investigations, each with question, grain, denominators, methodology, exposure formula, assumptions, limitations and next step; statistical and peer-relative analysis with false-discovery control.
- **Tests detection honestly**: a synthetic ledger with six injected anomaly types and legitimate look-alikes; rules never read the labels; precision, recall, F1 and false-positive rate over 10 seeds with sensitivity sweeps.
- **Presents**: four dashboards with a single metric layer, an investigation work-queue with explanations and drill-down, and strict separation of *observed*, *estimated* and *simulated* evidence.

## Architecture
```mermaid
flowchart LR
    CSV["Olist CSVs"] --> RAW[("raw<br/>lossless")]
    RAW --> DBT["dbt Core"]
    DBT --> MARTS[("staging, intermediate, marts")]
    SYN["synthetic ledger<br/>SIMULATED"] --> SIM[("simulation")]
    MARTS --> SQL["29 SQL investigations<br/>+ statistical analysis"]
    MARTS --> MB["Metabase CE<br/>read-only role"]
    SIM --> MB
    MB --> D["4 dashboards"]
```
Full diagrams (pipeline, dbt lineage, semantic layer, evidence separation, investigation workflow): [docs/architecture.md](docs/architecture.md).

## The four dashboards
| | Dashboard | What it is for |
|---|---|---|
| A | **Executive Intelligence** | KPIs, reconciliation, cancellation, delivery, freight; observed buckets with a total labelled *"NOT a loss"* and a separate ESTIMATE tile |
| B | **Leakage Investigation** | triaged work queue (severity, rule, plain-language explanation), drill-down to orders, payments, sellers, categories; separate **SIMULATED** tab |
| C | **Operational Intelligence** | sellers (peer comparison), categories, freight, delivery and geography, customers, payments |
| D | **Investigation Reports** | one block per investigation (method, exposure calculation, assumptions, limits, next step) beside its live result |

Guide: [docs/dashboards.md](docs/dashboards.md) | build sheet: [docs/dashboard_inventory.md](docs/dashboard_inventory.md) | metric definitions: [docs/metric_glossary.md](docs/metric_glossary.md)

### Screenshots (placeholders: not captured yet)
Screenshots require the dashboards running in Metabase. They are **not included and not mocked up**. Capture them with [docs/screenshot_checklist.md](docs/screenshot_checklist.md), then enable the lines below.

| | Placeholder | Expected file |
|---|---|---|
| 1 | `[PLACEHOLDER]` Executive overview | `docs/images/01_executive_overview.png` |
| 2 | `[PLACEHOLDER]` Leakage queue with explanations | `docs/images/03_leakage_queue.png` |
| 3 | `[PLACEHOLDER]` Order drill-down | `docs/images/04_leakage_order_drilldown.png` |
| 4 | `[PLACEHOLDER]` SIMULATED tab | `docs/images/06_leakage_simulated_tab.png` |

<!-- Enable after capturing:
![Executive overview](docs/images/01_executive_overview.png)
![Leakage queue](docs/images/03_leakage_queue.png)
![Order drill-down](docs/images/04_leakage_order_drilldown.png)
![Simulated tab](docs/images/06_leakage_simulated_tab.png)
-->

## What the analysis found (observed, on the public copy analysed; BRL)
Full list with caveats: [docs/phase2_findings.md](docs/phase2_findings.md). None of these is a confirmed loss.
- **99.69%** of 98,665 comparable orders reconcile within one centavo; **303 do not** (264 overpaid, 39 underpaid; net +2,871.06). Exceptions concentrate in credit-card orders with many instalments (association only).
- **775 orders have payments (162,591.95) but no item rows**: 98% of the 166,004.63 total in dispute. The data cannot say whether it was refunded or the items are missing from the extract.
- **1.4%** of orders have contradictory lifecycle timestamps (cause unknown); their durations are blanked, not repaired.
- Orders delivered 8+ days late average a review score of 1.69 versus 4.28 on time (association, not cause).
- A leave-one-out peer test flagged **no seller**.
- **Simulated** (synthetic ledger, never Olist): detection results measure recovery of *injected* anomalies only; recall of 100% for two rules reflects how extreme the injections were.

## Quick start
Prerequisites: Python 3.10+, and Docker Desktop **or** a local PostgreSQL 14+. Windows/PowerShell guide: [docs/setup_windows.md](docs/setup_windows.md).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1              # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements-dev.txt
pip install -e .
Copy-Item .env.example .env             # then edit: choose YOUR OWN passwords; never commit .env
. .\scripts\load-env.ps1                # load .env into this session (needed by dbt)
python -m pytest -q                     # no database or dataset needed
docker compose up -d postgres           # see docs/docker_postgres.md
# place the 9 Olist CSVs in data\raw\olist\  (https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
.\scripts\validate-all.ps1              # the whole pipeline, step by step, stopping at the first failure
```
macOS/Linux: `python -m venv .venv && source .venv/bin/activate`, `cp .env.example .env`, then `sh scripts/validate-all.sh` (this script was executed in the build environment).
The consolidated final validation, including Metabase, is [docs/final_validation_checklist.md](docs/final_validation_checklist.md). Metabase: [docs/metabase_setup.md](docs/metabase_setup.md). Problems: [docs/troubleshooting.md](docs/troubleshooting.md).

## Command reference
| Command | Purpose |
|---|---|
| `blackbox config` / `db check` / `db init` | settings (passwords masked), connectivity, schemas and raw tables |
| `blackbox inventory` / `profile` / `ingest` / `quality` | Phase 1: files, read-only profile, atomic lossless load, quality diagnostics |
| `blackbox verify-data` | 22 assumption checks on the loaded data, with file hashes |
| `dbt build --project-dir dbt ...` | staging, intermediate, marts, tests (`--exclude tag:simulation` before the ledger exists) |
| `blackbox verify-recon` | independent Decimal reconciliation vs dbt |
| `blackbox sql list \| run` | the 29 SQL investigations |
| `blackbox analyze` | IQR, robust z, leave-one-out peer test + FDR, trailing baselines |
| `blackbox sim generate \| detect [--persist] \| evaluate` | SYNTHETIC ledger, detection, ground-truth evaluation (`--seeds`, `--sweep`, `--severity`) |
| `blackbox db grant-reader` | read-only role for Metabase (no access to `raw`) |
| `blackbox dashboards validate [--run-sql]` / `inventory` / `provision` | validate and execute the Metabase assets; generate the build sheet; *experimental* API provisioning |
| `blackbox docs generate [--check]` | data dictionary, ER diagram, investigation catalog |

Exit codes: `0` ok, `1` checks/load failed, `2` setup problem.

## Repository layout
```
src/blackbox/            CLI, registry, ingestion, verification, investigations
src/blackbox/analysis/   statistical primitives and the real-data analysis
src/blackbox/simulation/ synthetic ledger: generator, detection, evaluation, persistence
src/blackbox/dashboards/ Metabase assets: parsing, validation, inventory, experimental provisioning
dbt/                     staging, intermediate, marts, simulation models + tests
sql/investigations/      29 investigations with structured headers; sql/ddl/ generated DDL + reader-role template
metabase/                questions (SQL), metrics.yml, variables.yml, dashboards.yml
docs/                    architecture, dashboards, methodology, findings, verification logs, guides, case study
scripts/                 validate-all (.sh executed, .ps1 not), load-env.ps1
tests/                   unit tests, synthetic fixtures, opt-in PostgreSQL integration tests
```

## Quality
- **259 automated tests** (214 without a database): schema registry, ingestion atomicity, profiling, reconciliation logic with boundary cases, statistics against hand-computed values, simulation determinism and label integrity, detection rules on a hand-built ledger, dashboard asset validation (including that the validator *catches* planted mistakes), read-only role privileges, and dbt built on fixtures.
- **dbt**: 31 models, 105 data tests; `WARN=2` are known source-data issues, shown rather than hidden.
- **Mutation checks**: breaking the tolerance or reintroducing a fan-out join makes the tests fail (generic dbt tests alone would not).
- Every dashboard question is executed against PostgreSQL in tests, as the read-only role, with and without filters.

## Documentation
[Phase 3 summary](docs/phase3.md) | [Architecture](docs/architecture.md) | [Dashboards](docs/dashboards.md) | [Investigation methodology](docs/investigation_methodology.md) | [Methodology and assumptions](docs/methodology.md) |
[Data provenance and simulation disclosures](docs/provenance_and_simulation.md) | [Data verification](docs/data_verification.md) | [Findings](docs/phase2_findings.md) | [Data dictionary](docs/data_dictionary.md) | [Investigation catalog](docs/investigations.md) |
[Demo script](docs/demo_walkthrough.md) | [Case study](docs/case_study.md) | [Limitations](docs/limitations.md) | [Handover](PHASE3_HANDOVER.md)

## Three development phases
1. **Phase 1 — Foundation & Data Engineering**: single source registry (`src/blackbox/olist_schema.py`), CSV inventory & read-only profiling, lossless `TEXT`-only PostgreSQL `raw` ingestion with load auditing, quality diagnostics, DDL/docs generation, Docker Compose, and unit/integration tests.
2. **Phase 2 — Analytical Warehouse & Investigation Engine**: 22 schema assumption checks (`verify-data`), `dbt` staging/intermediate/marts layers with order-grain aggregation before joining, independent Python/`Decimal` reconciliation verification, 29 documented SQL investigations, statistical & peer-relative analysis, and a separate `simulation` schema with controlled anomaly injection and precision/recall/F1 evaluation.
3. **Phase 3 — Business Intelligence & Portfolio Release**: additive KPI layer (`mart_monthly_kpis`), triaged findings queue (`mart_leakage_findings`), peer comparison (`mart_seller_peer_comparison`), read-only `metabase_reader` role, 59 Metabase SQL questions, 24 metrics, 17 filter variables, four dashboard designs, and validation/handover documentation.

## Limitations (summary)
Provenance of the data copy; no refunds/costs/settlements in Olist; no finding is a confirmed loss; severity is a triage band; peer gaps are descriptive; the simulation measures the method, not Olist; **dashboards not yet deployed or screenshotted**; Docker, Windows and Metabase unverified. Full list: [docs/limitations.md](docs/limitations.md).

## Future improvements
- Execute local end-to-end validation against Docker PostgreSQL and capture actual Metabase dashboard screenshots for `docs/images/`.
- Verify the checksum of a fresh Kaggle Olist download against `docs/data_verification.md`.
- Add CI workflow (GitHub Actions) to run `pytest` and documentation consistency checks on every push.

## Stack
PostgreSQL 16, dbt Core 1.12 (`dbt-postgres` 1.11), Python 3.10+ (pandas, SciPy, psycopg 3, PyYAML), Metabase Community Edition, Docker Compose, Mermaid. No paid BI, LLMs or extra services.

## Data and licence
The Olist dataset is **not** included or redistributed; download it from Kaggle and check its licence (published for non-commercial use). The code licence is yours to choose before publishing.
