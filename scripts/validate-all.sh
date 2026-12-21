#!/usr/bin/env sh
# End-to-end validation sequence (macOS / Linux / WSL). Stops at the first failing step.
#   Prerequisites: PostgreSQL reachable, `.env` filled in, data in data/raw/olist/, dependencies installed (see docs/final_validation_checklist.md).
#   Usage:  sh scripts/validate-all.sh [--reload]     (--reload = replace already-loaded raw tables)
set -eu
MODE=fail; [ "${1:-}" = "--reload" ] && MODE=replace
# export the variables of .env (dbt and the CLI read the same names)
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export DBT_PROFILES_DIR=dbt
PY="${PY:-python}"
step() { printf '\n=== %s ===\n' "$1"; }

step "1. Unit tests (no database needed)";               $PY -m pytest -q -p no:cacheprovider
step "2. Database connectivity";                           $PY -m blackbox db check
step "3. Schemas and raw tables";                          $PY -m blackbox db init
step "4. Source files present";                            $PY -m blackbox inventory
step "5. Load raw data (mode=$MODE)";                      $PY -m blackbox ingest --mode "$MODE"
step "6. Phase 1 quality checks";                          $PY -m blackbox quality --fail-on fail
step "7. Verify schema assumptions against the data";      $PY -m blackbox verify-data
step "8. dbt: staging -> intermediate -> marts (+ tests)"; dbt build --project-dir dbt --exclude tag:simulation
step "9. Independent Decimal reconciliation vs dbt";       $PY -m blackbox verify-recon
step "10. SQL investigations (simulation ones skip)";      $PY -m blackbox sql run
step "11. Statistical / peer-relative analysis";           $PY -m blackbox analyze
step "12. SYNTHETIC ledger: evaluate + persist detections"; $PY -m blackbox sim evaluate --seeds 10 --sweep
step "13. dbt: simulation models and tests";               dbt build --project-dir dbt --select tag:simulation
step "14. Read-only role for Metabase";                    $PY -m blackbox db grant-reader
step "15. Dashboard assets: static + run every question";  $PY -m blackbox dashboards validate --run-sql
step "16. Generated docs are up to date";                  $PY -m blackbox docs generate --check && $PY -m blackbox dashboards inventory --check && $PY -m blackbox db export-ddl --check
printf '\nALL STEPS PASSED. Next: Metabase (docs/metabase_setup.md), then capture screenshots (docs/screenshot_checklist.md).\n'
