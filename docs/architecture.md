# Architecture (Phases 1-2)

```text
Olist CSVs (read-only)                 [Phase 2] synthetic ledger generator
      |                                        |
      v                                        v
blackbox profile  --> reports/           simulation schema (SYNTHETIC ONLY)
blackbox ingest   --> raw schema (TEXT, lossless, + provenance columns)
      |
      v   [Phase 2: dbt]
staging -> intermediate -> marts  --> [Phase 3] Metabase
```

## Layers (PostgreSQL schemas)
| Schema | Content | Phase |
|---|---|---|
| `raw` | Verbatim copies of the CSVs, all TEXT, plus `_source_file`, `_source_row_number`, `_loaded_at`; `_load_log` audit table | 1 |
| `staging` | Typed/renamed views of raw | 2 |
| `intermediate` | Order-grain aggregations (items and payments aggregated *before* joining) | 2 |
| `marts` | Curated analytical models for SQL and BI | 2-3 |
| `simulation` | Synthetic ledger and injected anomalies with ground-truth labels | 2 |

## Python package (`src/blackbox`)
| Module | Responsibility |
|---|---|
| `olist_schema` | Single source of truth: files, tables, columns, grain, keys, references |
| `config` | Environment/`.env` settings; no hard-coded paths |
| `inventory`, `csv_utils` | Expected-vs-found files; header/encoding/row validation (read-only) |
| `profiling` | pandas profile of CSVs |
| `ddl`, `db` | Generated DDL; connection with actionable errors |
| `ingestion` | Atomic per-table `COPY` load, load log, summary |
| `quality` | SQL diagnostics on `raw` |
| `docs_gen` | Data dictionary + ER diagram + `sql/ddl` generation |
| `cli` | `blackbox` command |
| `verification` | 22 assumption checks against loaded data (CONFIRMED/REFUTED/OBSERVED) |
| `investigations` | header-validated SQL investigations, read-only runner |
| `reconciliation_reference` | independent CSV/`Decimal` reconciliation to cross-check dbt |
| `analysis/` | statistical primitives (IQR, robust z, Wilson, BH-FDR, trailing baseline, peer test) + real-data analysis |
| `simulation/` | SYNTHETIC ledger: generator + injector, SQL detection rules, ground-truth evaluation |

## dbt layer (Phase 2)
`dbt/` (dbt Core 1.12, `dbt-postgres`) builds `staging` (views) -> `intermediate` -> `marts` (tables) from `raw`, plus `simulation` models. A custom
`generate_schema_name` macro puts models in exactly those schemas. No external dbt packages are used (own generic tests: `expression_is_true`,
`unique_combination_of_columns`). Items and payments are aggregated to order grain before any join; singular tests re-derive totals and exposure
independently and guard against fan-out. Lifecycle contradictions in the source are `warn` tests with documented counts.

## Key decisions
- **Raw = TEXT.** Loading can never fail on an unexpected value, so problems are *diagnosed* (quality checks) instead of
  silently coerced or crashing the load. No constraints on raw tables, so duplicates remain visible.
- **psycopg 3 `COPY`** for speed (a 1M-row synthetic file loaded in seconds in development; see docs/phase1_verification.md).
- **No indexes yet.** Indexes will be added only when a Phase 2 query pattern justifies them (and explained then).
- **Metabase is opt-in** (`--profile bi`) so BI setup can never block the database foundation.
