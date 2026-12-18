# Phase 1 verification log

What was actually executed when Phase 1 was built, and what was not. Nothing here is a finding about Olist data:
the real dataset was **not available** and has not been loaded.

## Environment used
Linux sandbox, Python 3.12, pandas 3.1.2, psycopg 3.3.9, PostgreSQL 16.15 (installed from the Ubuntu package, local cluster).
Installed from `requirements-dev.txt` + `pip install -e .` into a **fresh virtualenv**.

## Executed and passing
| Check | Result |
|---|---|
| Unit tests (`python -m pytest`, no DB, no dataset) | 97 passed, 16 skipped (the skips are the opt-in integration tests) |
| Integration tests (`BLACKBOX_RUN_INTEGRATION=1`, real PostgreSQL 16, DB `blackbox_test`) | 16 passed |
| Full suite with integration enabled | 113 passed |
| Destructive-test guard | Integration tests refuse a database whose name does not end in `_test` (verified by pointing at `postgres`) |
| Clean install | `pip install -r requirements-dev.txt` and `pip install -e .` succeed in a new venv; `blackbox` entry point runs from another directory |
| Scale smoke test (synthetic 1,000,000-row geolocation-shaped CSV, 53 MB, generated in /tmp, not committed) | profile 6.5 s / ~373 MB peak RSS; ingest 2.3 s; quality checks on that table 3.6 s. Timings are specific to this sandbox |

Notable defects found and fixed *during* verification (kept for transparency):
1. A test fixture left a read transaction open and deadlocked against `TRUNCATE` (test-harness bug; fixed with autocommit + `lock_timeout`).
2. The scale test showed the numeric shape pattern rejected scientific notation (`-1.0e-05`) that PostgreSQL accepts, which would have
   produced a false "casts would fail" FAIL. The pattern was corrected and a test now checks the patterns against real PostgreSQL casts.

## NOT verified (be aware)
- **Real Olist files**: never loaded. Column lists, keys, grains and relationships are *declared from the dataset description* and may differ.
  Expect that Phase 2 verification may adjust `olist_schema.py` (e.g. integer vs decimal-looking columns, review key). The quality checks are designed to surface this.
- **Docker Compose**: no Docker in the build sandbox. `docker-compose.yml` was only parsed and structurally tested (services, healthcheck,
  profile, no hard-coded secrets); it has **not been started**. Metabase has not been started.
- **pgAdmin**: instructions written, not exercised.
- **Windows / PowerShell**: commands are provided and paths use `pathlib`, but nothing was run on Windows.
- **Mermaid rendering** of `docs/er_diagram.md` was reviewed by eye, not rendered.
- **PostgreSQL versions** other than 16.
- **Performance on the real files**: only the synthetic scale test above.
