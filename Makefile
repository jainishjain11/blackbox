# Convenience targets for macOS/Linux/WSL. Windows users: run the equivalent
# commands shown in README.md (PowerShell) - `make` is optional.
PY ?= python

.PHONY: setup test test-integration up down bi init inventory profile ingest quality docs verify dbt-build dbt-test sql analyze sim sim-eval

setup:
	$(PY) -m pip install -r requirements-dev.txt
	$(PY) -m pip install -e .

test:
	$(PY) -m pytest

# Needs a reachable PostgreSQL whose database name ends in "_test" (see README).
test-integration:
	BLACKBOX_RUN_INTEGRATION=1 $(PY) -m pytest tests/integration

up:
	docker compose up -d postgres

bi:
	docker compose --profile bi up -d

down:
	docker compose down

init:
	$(PY) -m blackbox db init

inventory:
	$(PY) -m blackbox inventory

profile:
	$(PY) -m blackbox profile

ingest:
	$(PY) -m blackbox ingest

quality:
	$(PY) -m blackbox quality

docs:
	$(PY) -m blackbox docs generate

# ---- Phase 2 ----
export DBT_PROFILES_DIR := dbt

verify:      ## test schema assumptions against the loaded raw data
	$(PY) -m blackbox verify-data

dbt-build:   ## staging -> intermediate -> marts (+ tests); add `--exclude tag:simulation` before `sim generate`
	dbt build --project-dir dbt --exclude tag:simulation

dbt-test:
	dbt test --project-dir dbt --exclude tag:simulation

sql:         ## run the 26+ SQL investigations (simulation ones skip until `make sim`)
	$(PY) -m blackbox sql run

analyze:     ## statistical / peer-relative analysis of the real Olist marts
	$(PY) -m blackbox analyze

sim:         ## SYNTHETIC ledger with injected anomalies
	$(PY) -m blackbox sim generate

sim-eval:    ## precision/recall/F1/FPR over 10 seeds + sensitivity sweep
	$(PY) -m blackbox sim evaluate --seeds 10 --sweep

# ---- Phase 3 ----
dashboards-validate:   ## static check of the Metabase assets; add RUN_SQL=1 to also execute every question on the database
	$(PY) -m blackbox dashboards validate $(if $(RUN_SQL),--run-sql,)

dashboards-docs:       ## regenerate docs/dashboard_inventory.md and docs/metric_glossary.md
	$(PY) -m blackbox dashboards inventory

grant-reader:          ## read-only database role for Metabase (needs METABASE_READER_PASSWORD)
	$(PY) -m blackbox db grant-reader

metabase-up:           ## Metabase on http://localhost:3000 (needs Docker)
	docker compose --profile bi up -d

validate-all:          ## the whole end-to-end validation sequence (see docs/final_validation_checklist.md)
	sh scripts/validate-all.sh
