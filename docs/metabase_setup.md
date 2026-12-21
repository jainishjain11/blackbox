# Metabase setup and dashboard build guide

> **Honest status.** No Metabase instance could be run in the build environment (the JAR was not downloadable and Docker was unavailable), so **the dashboards have not been built or viewed**.
> What *has* been verified: every question's SQL runs on PostgreSQL, as the read-only role, with and without filters; the layouts, filters and metric expressions pass automated validation.
> The UI wording below follows Metabase as documented up to about v0.5x. GitHub lists **v0.65.x** as the current release at the time of writing, so **menu names may differ**; the concepts (SQL questions, SQL variables, dashboard filters, tabs, click behaviour) are stable.
> Metabase Community Edition cannot export/import dashboards, so the repository keeps the dashboards as **reviewable, tested assets** instead of a fabricated export.

## 0. Before you start
```powershell
docker compose up -d postgres
python -m blackbox db check
# data loaded and models built (see docs/final_validation_checklist.md): ingest, dbt build, sim evaluate, dbt build --select tag:simulation
python -m blackbox db grant-reader       # needs METABASE_READER_PASSWORD in .env
python -m blackbox dashboards validate --run-sql      # confirms every question runs
```
Pinning: set `METABASE_IMAGE_TAG` in `.env` to a specific version tag once a first start works (default is `latest`). The repository deliberately does not pin a version it could not inspect.

## 1. Start Metabase
```powershell
docker compose --profile bi up -d       # http://localhost:3000   (METABASE_PORT)
docker compose logs metabase --tail 30  # first start takes a minute or two
```
Metabase stores its own metadata in the `metabase` database that the init script creates in the same PostgreSQL container.

## 2. First-run wizard
Create the admin account, choose language, and **skip "add your data"** (you will add it in step 3). Do not enable anything that sends data you do not want to send.

## 3. Connect the warehouse (read-only)
Admin → Databases → Add database → **PostgreSQL**:

| Field | Value |
|---|---|
| Display name | `BlackBox warehouse` |
| Host | `postgres` (the Compose service name: Metabase reaches it over the Docker network; use `host.docker.internal` only if PostgreSQL runs on your host) |
| Port | `5432` (the container's port, regardless of `POSTGRES_PORT`) |
| Database name | your `POSTGRES_DB` (default `blackbox`) |
| Username / password | `metabase_reader` / your `METABASE_READER_PASSWORD` |
| SSL | off for local use |

Save, then **Sync database schema now**. You should see the `marts`, `staging`, `intermediate` and `simulation` schemas, and **no `raw`**.

## 4. Create a collection
New → Collection → `Project BlackBox`. Create the dashboards and questions inside it.

## 5. Create the questions (59, plus 29 for dashboard D)
`docs/dashboard_inventory.md` lists every question with its dashboard, grid position, visualization, sources, metrics and variables. For each:
1. New → **SQL query** → choose `BlackBox warehouse`.
2. Paste the SQL from `metabase/questions/<folder>/<question_id>.sql` (the header comments can stay).
3. Metabase detects the `{{variables}}`. In the variable panel, for each one set **Variable type** (Text / Number / Date as in `metabase/variables.yml`), the **Filter widget label** (the `label`) and, **only for `order_id`, `seller_id` and `drill_category`, "Always require a value"**. All other variables are optional by design (they sit in `[[ ... ]]` clauses).
4. Run it, choose the **visualization** named in the header (`scalar`, `bar`, `line`, `row`, `table`, `pie`, `scatter`), and apply the axis/series choices that make sense.
5. Save with the `title` from the header and paste the `description` and `caveats` into the question description.
For dashboard D, create one question per file in `sql/investigations/*/*.sql` (paste the whole file; they have no variables), titled `<id>: <title>`.

## 6. Build each dashboard
Follow the dashboard's table in `docs/dashboard_inventory.md` (Metabase uses a 24-column grid).
1. New → Dashboard (name from the inventory) → add the questions and text cards. **Text cards:** copy the banner text from `metabase/dashboards.yml` (or the generated block for D). The banners are required content, not decoration: they state observed vs simulated and "not a loss".
2. **Tabs** (B, C and D): "Add a tab" for each tab named in the inventory. Dashboard B has **Observed** and **SIMULATED** tabs; keep their filters separate (the simulated ones are named `sim_*`).
3. **Filters:** Add a filter → pick the type (**Time → Single date** for `start_date`/`end_date`; **Text or Category** for text variables; **Number** for `min_orders`) → connect it, on each card, to the SQL variable of the **same name**. For text filters, set the values source to a **custom list** with the values from `variables.yml`. If your version does not offer a date filter for SQL date variables, keep the two single-date filters (From / To); the questions are designed for exactly that.
4. **Drill-through:** Edit → card gear icon → *Click behavior* → choose the column → **Update a dashboard filter** → pick the filter named in the inventory's drill-through list (e.g. `order_id` in `B03_findings_queue` updates the *Order ID* filter).
5. Optional: auto-refresh off (the data is static between dbt runs).

## 7. Check before screenshots
- Every dashboard and tab shows its banner; the SIMULATED tab says SIMULATED in capitals.
- Setting **no filter** shows data on every non-drill-down tile. Drill-down tiles stay empty until you set `order_id` / `seller_id` / `drill_category`.
- The exposure total tile reads "NOT a loss"; the estimate tile is separate and labelled ESTIMATE.
- Compare three numbers with `docs/phase2_findings.md` **only if you loaded the same public copy**: reconciliation rate 99.693%, 303 exceptions, 775 orders with payments but no items. On your own Kaggle download, expect small differences and re-read `docs/data_verification.md`.

## 8. Experimental: create everything through the API
`python -m blackbox dashboards provision` writes the JSON payloads that *would* be sent (dry run, default). `--apply` calls the Metabase REST API using `METABASE_USER`, `METABASE_PASSWORD` and `METABASE_READER_PASSWORD` from the environment.
**It has never been run against a real Metabase** and Metabase's API changes between versions; it never deletes or overwrites, prints the server's response for any failing request, and the manual route above is the supported one. If it works for you, please note the Metabase version in `PHASE3_HANDOVER.md`.

## 9. Preserving your work
Community Edition has no dashboard export. Keep the Docker volume (it holds the `metabase` database), take screenshots, and record any deliberate deviation from the inventory in a short `docs/metabase_build_log.md`.
