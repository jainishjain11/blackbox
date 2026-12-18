# Project BlackBox - Enterprise Revenue Leakage Intelligence

An evidence-led analytics project built on the public **Olist Brazilian e-commerce dataset**. It investigates
order-to-payment reconciliation, cancellations, freight and logistics, and seller/product behaviour, and tests
anomaly detection on a **separate, clearly labelled synthetic ledger**.

> **Current status: Phase 1 of 3 - foundation only.** The repository can profile source files, create the
> PostgreSQL layers, load the raw data losslessly, and run data-quality diagnostics. There are **no analytical
> findings yet**, no dbt models, no anomaly detection and no dashboards. Those are Phases 2 and 3.

## What the data can and cannot show

Olist has orders, items, payments, customers, sellers, products and reviews. It does **not** contain a refund
ledger, product costs, advertising spend, settlement records or profit statements. So:

- Findings from real data are limited to things the files actually contain (payment vs item+freight totals,
  cancellations, delivery timing, freight ratios, seller/category patterns). Values are in **BRL**.
- Refund, settlement, cost and margin leakage can only be **simulated**, in the `simulation` schema, always labelled synthetic.
- A cancelled order is not automatically lost revenue; a payment difference is not automatically a loss; an
  anomaly score is not proof of wrongdoing. This is anomaly detection / investigation support, not fraud detection.

## Stack

PostgreSQL 16 (warehouse) - Python + pandas + psycopg 3 (ingestion/profiling) - pgAdmin (GUI) - Docker Compose
(optional) - Metabase Community Edition (Phase 3, optional, free). dbt, SciPy and scikit-learn arrive in Phase 2.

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

## Command reference

| Command | Purpose |
|---|---|
| `blackbox config` | Show resolved settings (password masked) |
| `blackbox inventory [--data-dir D] [--tables ...]` | Expected vs discovered files |
| `blackbox profile [--format json\|md\|both] [--output-dir D] [--no-report]` | Row counts, columns, null %, duplicates, inferred vs declared types, distributions. Read-only |
| `blackbox db check \| init \| export-ddl [--check]` | Connectivity / create schemas+tables (never drops) / write `sql/ddl` |
| `blackbox ingest [--mode fail\|skip\|replace] [--allow-missing] [--tables ...]` | CSV -> `raw` schema |
| `blackbox quality [--fail-on fail\|warn\|never]` | Required columns, key NULLs/uniqueness, orphans, duplicates, type conformance, load audit |
| `blackbox docs generate [--check]` | Regenerate data dictionary and ER diagram from the registry |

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
src/blackbox/        config, registry, profiling, ingestion, quality checks, DDL/doc generators, CLI
sql/ddl/             generated schema + raw table DDL (reference; created by `db init`)
docs/                architecture, methodology, data dictionary, ER diagram, pgAdmin guide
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

- **Phase 2:** verify the dictionary on real data, dbt staging/intermediate/marts + tests, 25-30 SQL investigations,
  Python distribution/outlier analysis, synthetic ledger + anomaly detection with measured evaluation.
- **Phase 3:** Metabase dashboards, metric glossary, case study, demo script, release polish.
