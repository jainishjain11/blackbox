# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Cannot connect to PostgreSQL at ...` | database not running / wrong port or password | `docker compose up -d postgres`; check `.env`; `python -m blackbox config` |
| `POSTGRES_PASSWORD is not set` | no `.env` | `Copy-Item .env.example .env` and edit |
| Password rejected after editing `.env` | the Docker volume keeps the first password | `docker compose down -v` (**deletes data**), start again |
| Port 5432 busy | a local PostgreSQL is running | set `POSTGRES_PORT=5433` in `.env` before the first start |
| `N expected source file(s) not found` | CSVs not in `data\raw\olist\` | extract them there directly (not in a sub-folder) or set `BLACKBOX_DATA_DIR` |
| `... already contains N rows` on `ingest` | intentional protection | `--mode replace` to reload, `--mode skip` to keep |
| `ingest` aborts: `missing required column(s)` | not the original file format (e.g. header `Order_id`, or a re-exported copy) | use the original Kaggle files; see `docs/data_verification.md` |
| `dbt: Env var required but not provided: 'POSTGRES_PASSWORD'` | `.env` not loaded in this shell | PowerShell: `. .\scripts\load-env.ps1`; bash: `set -a; . ./.env; set +a` |
| dbt cannot find the profile | wrong directory | `dbt build --project-dir dbt --profiles-dir dbt` or `$env:DBT_PROFILES_DIR="dbt"` |
| `dbt build` shows `WARN=2` | the two documented source-data tests (8 delivered orders without a delivery timestamp; 1,382 orders with out-of-order timestamps, on the inspected copy) | expected; not errors |
| `dbt build` errors: relation `simulation.sim_detections` does not exist | simulation models built before the ledger exists | build with `--exclude tag:simulation` first; run `sim evaluate`; then `--select tag:simulation` |
| `relation "marts.mart_monthly_kpis" does not exist` in a dashboard question | models not built | `dbt build --project-dir dbt --exclude tag:simulation` |
| `db grant-reader` says the user may not create roles | normal on a local PostgreSQL | run `sql/ddl/02_metabase_reader.sql` once as a superuser, or `ALTER ROLE <you> CREATEROLE;` |
| Metabase: connection refused to `localhost` | Metabase runs inside Docker | host must be `postgres` (the Compose service), not `localhost` |
| Metabase: `permission denied for schema raw` | a question reads `raw` | none should; `blackbox dashboards validate` rejects that. Re-copy the SQL from the repository |
| Metabase: simulated tab empty | no synthetic ledger / simulation models | `python -m blackbox sim evaluate --seeds 10 --sweep`, then `dbt build --select tag:simulation` |
| Metabase: drill-down tiles empty | required filter not set | click an order in the queue, or type an `order_id` |
| A card shows a variable error | variable type not set | in the question's variable panel set Text/Number/Date as in `metabase/variables.yml` |
| Date filter will not connect | Metabase version offers different widgets | use two **Single date** filters (From / To) |
| `blackbox dashboards validate` reports PROBLEM lines | an asset was edited inconsistently | read the message; it names the question and the rule |
| Integration tests refuse to run | database name must end in `_test` (they drop schemas) | `POSTGRES_DB=blackbox_test`, `BLACKBOX_RUN_INTEGRATION=1`; create the DB first |
| Integration reader-role tests skipped | the DB user lacks `CREATEROLE` | `ALTER ROLE <you> CREATEROLE;` on the test server |
| Slow query / hang | missing statement timeout in your own SQL | the project's runners set `statement_timeout`; avoid correlated `EXISTS` inside aggregate `FILTER` |

If a fix needs `docker compose down -v`, remember it deletes the loaded data: re-run the pipeline afterwards (`scripts/validate-all.ps1` or `.sh`).
