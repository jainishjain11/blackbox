# Consolidated execution checklist for the final validation

Everything below was deliberately postponed until all three phases are built. Most of the sequence (steps 1-16) was already executed once in the build environment
(PostgreSQL 16 on Linux, public copy of the data); **running it yourself is what proves it on your machine and on your copy of the data.** Steps marked **(first time)** have never been run anywhere.

Expected values are for the **public copy that was analysed**; on the official Kaggle download small differences are possible. Treat any REFUTED/MISMATCH as a finding, not a failure to hide.

## A. Environment
- [ ] Python 3.10+, `python -m venv .venv`, activate, `pip install -r requirements-dev.txt`, `pip install -e .` (docs/setup_windows.md)
- [ ] `Copy-Item .env.example .env` and set `POSTGRES_PASSWORD`, `METABASE_READER_PASSWORD` (your own values)
- [ ] `python -m pytest -q` -> all unit tests pass; integration tests are skipped (expected: ~214 passed, ~45 skipped)
- [ ] **(first time)** Docker Desktop running; `docker compose up -d postgres`; service `healthy`
- [ ] Data: nine CSVs in `data\raw\olist\`; `python -m blackbox inventory` -> "Found 9 of 9"

## B. Pipeline (or run `.\scripts\validate-all.ps1`, **(first time on Windows)**)
- [ ] 1. `python -m blackbox db check`, `db init`
- [ ] 2. `python -m blackbox ingest` (add `--mode replace` to reload) -> 9 tables loaded
- [ ] 3. `python -m blackbox quality` -> FAIL=0 (a couple of WARN on duplicates/untranslated categories are expected)
- [ ] 4. `python -m blackbox verify-data` -> compare hashes and verdicts with `docs/data_verification.md` (public copy: CONFIRMED 9, OBSERVED 4, REFUTED 9)
- [ ] 5. `dbt build --project-dir dbt --exclude tag:simulation` (with `DBT_PROFILES_DIR=dbt` and `.env` loaded) -> `ERROR=0`; `WARN=2` expected (8 delivered orders without a delivery timestamp; 1,382 orders with out-of-order timestamps on the public copy)
- [ ] 6. `python -m blackbox verify-recon` -> "EXACT AGREEMENT"
- [ ] 7. `python -m blackbox sql run` -> 29 investigations OK (the 3 simulated ones OK only after step 9)
- [ ] 8. `python -m blackbox analyze`
- [ ] 9. `python -m blackbox sim evaluate --seeds 10 --sweep`, then `dbt build --project-dir dbt --select tag:simulation` -> `ERROR=0`
- [ ] 10. `python -m blackbox db grant-reader` (see `docs/docker_postgres.md` if your user cannot create roles)
- [ ] 11. `python -m blackbox dashboards validate --run-sql` -> static OK; no ERROR (a few EMPTY results for contradictory sample filter combinations are expected)
- [ ] 12. `python -m blackbox docs generate --check`, `dashboards inventory --check`, `db export-ddl --check` -> up to date
- [ ] 13. Integration tests: create database `blackbox_test`; `$env:POSTGRES_DB="blackbox_test"; $env:BLACKBOX_RUN_INTEGRATION="1"; python -m pytest -q` -> all pass (reader-role tests skip unless your user has CREATEROLE)

## C. Metabase **(first time; nothing below has ever been run)**
- [ ] `docker compose --profile bi up -d`; open `http://localhost:3000`; complete the wizard
- [ ] Connect the warehouse as `metabase_reader` (host `postgres`); sync; confirm **no `raw` schema** is visible
- [ ] Build the questions and the four dashboards from `docs/dashboard_inventory.md` (`docs/metabase_setup.md`); optionally try `python -m blackbox dashboards provision` (dry run first)
- [ ] For each dashboard verify: banner present; no-filter view shows data; each filter changes the tiles it should; drill-through click behaviour works; the SIMULATED tab is isolated; "not a loss" wording intact
- [ ] Compare three headline numbers with `docs/phase2_findings.md` (only if you loaded the same copy): reconciliation rate, exception count, orders with payments but no items
- [ ] Record the Metabase version and any deviation in `docs/metabase_build_log.md`

## D. Presentation
- [ ] Capture screenshots (`docs/screenshot_checklist.md`); un-comment them in `README.md`
- [ ] Replace placeholders in `docs/case_study.md` with your run's numbers
- [ ] Rehearse `docs/demo_walkthrough.md` once against the live dashboards

## E. Before publishing on GitHub
- [ ] `git init`; confirm `git status` shows no `.env`, no CSVs, no `reports/` content, no `dbt/target`
- [ ] Search for secrets: `git grep -n -i "password" -- . ":!docs" ":!*.example"` shows only variable names
- [ ] Choose and add a licence for the **code** (the dataset has its own licence and is not redistributed)
- [ ] Read `docs/limitations.md` once more; make sure the README makes no claim that is not in it
