# Project BlackBox - Enterprise Revenue Leakage Intelligence

An evidence-led analytics project built on the public **Olist Brazilian e-commerce dataset**. It investigates
order-to-payment reconciliation, cancellations, freight and logistics, and seller/product behaviour, and tests
anomaly detection on a **separate, clearly labelled synthetic ledger**.

> **Current status: Phase 2 of 3 complete (analysis layer); Phase 3 (dashboards) not started.**
> Phase 1 built the foundation (profiling, lossless raw loading, quality checks). Phase 2 added: verification of the schema against
> real files, **dbt** staging/intermediate/marts with financially correct payment reconciliation, **29 SQL investigations**,
> statistical and peer-relative analysis, a **separate synthetic ledger** with controlled anomaly injection and ground-truth
> evaluation, and explicit exposure calculations. There are **no dashboards** yet.
> Findings: [docs/phase2_findings.md](docs/phase2_findings.md) - tests and limits: [docs/phase2_verification.md](docs/phase2_verification.md).
> Real-data findings describe **one public copy** of the files, not a verified Kaggle download ([docs/data_verification.md](docs/data_verification.md)).

## What the data can and cannot show

Olist has orders, items, payments, customers, sellers, products and reviews. It does **not** contain a refund
ledger, product costs, advertising spend, settlement records or profit statements. So:

- Findings from real data are limited to things the files actually contain (payment vs item+freight totals,
  cancellations, delivery timing, freight ratios, seller/category patterns). Values are in **BRL**.
- Refund, settlement, cost and margin leakage can only be **simulated**, in the `simulation` schema, always labelled synthetic.
- A cancelled order is not automatically lost revenue; a payment difference is not automatically a loss; an
  anomaly score is not proof of wrongdoing. This is anomaly detection / investigation support, not fraud detection.

## Stack

PostgreSQL 16 (warehouse) - Python + pandas + SciPy + psycopg 3 - **dbt Core 1.12 + dbt-postgres** - pgAdmin (GUI) - Docker Compose
(optional) - Metabase Community Edition (Phase 3, optional, free).

## Quick start

Prerequisites: Python 3.10+, and either Docker Desktop **or** a local PostgreSQL 14+ you can log into.

### 1. Python environment

macOS / Linux:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
```
Windows PowerShell:
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements-dev.txt
pip install -e .
```

### 2. Configuration
```bash
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```
Edit `.env` and set your own `POSTGRES_PASSWORD`. Never commit `.env` or share the password.
`python -m blackbox config` shows what the tools will use (password masked).

### 3. Run the tests (no database, no dataset needed)
```bash
python -m pytest
```

### 4. Start PostgreSQL

**Option A - Docker (provided):**
```bash
docker compose up -d postgres
docker compose ps               # wait for "healthy"
```
**Option B - your own PostgreSQL:** create a database and user matching `.env`
(`CREATE ROLE blackbox LOGIN PASSWORD '...'; CREATE DATABASE blackbox OWNER blackbox;`).

> **Port clash:** if a local PostgreSQL already uses 5432, set `POSTGRES_PORT=5433` in `.env` *before*
> `docker compose up`, and connect to 5433. Do not run two servers on one port.

```bash
python -m blackbox db check     # confirms connectivity
python -m blackbox db init      # creates schemas raw/staging/intermediate/marts/simulation + raw tables
```
pgAdmin connection steps: [docs/pgadmin.md](docs/pgadmin.md).

### 5. Get the dataset (manual, once)
Download from <https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce>, extract the 9 CSV files into
`data/raw/olist/` (details in [data/README.md](data/README.md)). The dataset is git-ignored and must not be committed.

```bash
python -m blackbox inventory    # which expected files are present?
python -m blackbox profile      # read-only profile -> reports/profiling/source_profile.{json,md}
python -m blackbox ingest       # load into raw.* (refuses to overwrite existing data)
python -m blackbox quality      # database quality diagnostics -> reports/quality/
```
Missing files produce instructions, not stack traces. Try the commands on the synthetic fixtures first:
`python -m blackbox profile --data-dir tests/fixtures/olist_mini`.


### 6. Phase 2: verify, model, investigate, analyse, simulate
```bash
python -m blackbox verify-data          # tests every schema assumption against the loaded data (reports/verification/)
export DBT_PROFILES_DIR=dbt             # PowerShell: $env:DBT_PROFILES_DIR="dbt"
dbt build --project-dir dbt --exclude tag:simulation     # staging -> intermediate -> marts, with tests
python -m blackbox verify-recon         # independent Python/Decimal re-computation of the reconciliation vs dbt
python -m blackbox sql run              # the 29 SQL investigations -> reports/investigations/*.csv
python -m blackbox analyze              # statistical + peer-relative analysis of the real marts
python -m blackbox sim generate         # SYNTHETIC ledger with injected anomalies (schema `simulation`)
dbt build --project-dir dbt --select tag:simulation       # simulation-only models and tests
python -m blackbox sim evaluate --seeds 10 --sweep        # precision / recall / F1 / FPR vs ground truth
```
dbt reads the same `POSTGRES_*` variables as the CLI (export them or load your `.env`); expect `WARN=2` from the two documented
source-data tests. Install everything with `pip install -r requirements-dev.txt` (dbt is pinned to a stable release).

## Command reference

| Command | Purpose |
|---|---|
| `blackbox config` | Show resolved settings (password masked) |
| `blackbox inventory [--data-dir D] [--tables ...]` | Expected vs discovered files |
| `blackbox profile [--format json\|md\|both] [--output-dir D] [--no-report]` | Row counts, columns, null %, duplicates, inferred vs declared types, distributions. Read-only |
| `blackbox db check \| init \| export-ddl [--check]` | Connectivity / create schemas+tables (never drops) / write `sql/ddl` |
| `blackbox ingest [--mode fail\|skip\|replace] [--allow-missing] [--tables ...]` | CSV -> `raw` schema |
| `blackbox quality [--fail-on fail\|warn\|never]` | Required columns, key NULLs/uniqueness, orphans, duplicates, type conformance, load audit |
| `blackbox docs generate [--check]` | Regenerate data dictionary, ER diagram and investigation catalog |
| `blackbox verify-data` | 22 assumption checks against the loaded raw data: CONFIRMED / REFUTED / OBSERVED, with file hashes |
| `blackbox verify-recon` | Independent CSV/`Decimal` reconciliation compared with dbt, to the centavo |
| `blackbox sql list \| run [--only ID] [--area 03]` | Validate and run the SQL investigations; one CSV each |
| `blackbox analyze` | IQR / robust-z / leave-one-out binomial + FDR / trailing-baseline analysis of the real marts |
| `blackbox sim generate \| detect \| evaluate` | SYNTHETIC ledger: generate, run detection rules, score against ground truth (`--seeds`, `--sweep`, `--severity`) |

Exit codes: `0` ok - `1` checks/load failed - `2` setup problem (config, missing files, unreachable DB, bad CSV).
`make` targets exist for macOS/Linux; on Windows use the commands above.

## Design rules (Phase 1)

- **Raw is lossless.** Every column is `TEXT`; the only change is empty field -> `NULL`. Types are applied in Phase 2 staging.
- **Atomic loads.** Each table loads in one transaction; a bad file leaves the table untouched. All headers are
  validated before the database is touched. `--mode replace` is the only way to overwrite.
- **Source files are never modified** (tests assert byte-identical files after profiling and ingestion).
- **One source of truth:** `src/blackbox/olist_schema.py` drives ingestion, profiling, quality checks, DDL, data
  dictionary and ER diagram. Generated files are drift-tested.
- **Declared, not verified.** Column lists, keys and relationships come from the dataset description and are
  **not yet verified against the real files**; see [docs/data_dictionary.md](docs/data_dictionary.md).

## Repository layout

```
src/blackbox/        config, registry, profiling, ingestion, quality, verification, investigations, CLI
src/blackbox/analysis/    statistical primitives and the real-data anomaly analysis
src/blackbox/simulation/  synthetic ledger: generator, injector, detection rules, evaluation
dbt/                 dbt project: staging, intermediate, marts, simulation models + tests
sql/investigations/  29 SQL business investigations with structured headers
sql/ddl/             generated schema + raw table DDL (reference; created by `db init`)
docs/                methodology, findings, verification logs, data dictionary, ER diagram, investigation catalog, pgAdmin guide
tests/               unit tests + synthetic fixtures (tests/fixtures/olist_mini) + opt-in integration tests
data/raw/olist/      place the Olist CSVs here (git-ignored)
reports/             generated profiling/quality/load reports (git-ignored)
docker-compose.yml   PostgreSQL (default) and Metabase (opt-in profile `bi`)
```

## Integration tests (optional)

They run against a real PostgreSQL and **drop the project schemas**, so they only run when explicitly enabled and
refuse any database whose name does not end in `_test`:
```bash
# create a throwaway DB first, e.g.  CREATE DATABASE blackbox_test OWNER blackbox;
POSTGRES_DB=blackbox_test BLACKBOX_RUN_INTEGRATION=1 python -m pytest tests/integration
```
PowerShell: `$env:POSTGRES_DB="blackbox_test"; $env:BLACKBOX_RUN_INTEGRATION="1"; python -m pytest tests/integration`

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot connect to PostgreSQL ...` | Start the DB (`docker compose up -d postgres`), check `.env`, check port clash |
| `POSTGRES_PASSWORD is not set` | Copy `.env.example` to `.env` and set a password |
| `N expected source file(s) not found` | Extract the CSVs directly into `data/raw/olist/` (or set `BLACKBOX_DATA_DIR`) |
| Password rejected after changing `.env` | The Docker volume keeps the first password. `docker compose down -v` resets it **and deletes loaded data** |
| `... already contains N rows` on ingest | Intentional. Use `--mode replace` to reload or `--mode skip` to keep |

## Roadmap

- **Phase 1 (done):** foundation. **Phase 2 (done):** verification, dbt models, reconciliation, investigations, statistical analysis, synthetic ledger and evaluation, exposure.
- **Phase 3 (not started):** Metabase dashboards, metric glossary, case study, demo script, release polish.
