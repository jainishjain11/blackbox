# Convenience targets for macOS/Linux/WSL. Windows users: run the equivalent
# commands shown in README.md (PowerShell) - `make` is optional.
PY ?= python

.PHONY: setup test test-integration up down bi init inventory profile ingest quality docs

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
