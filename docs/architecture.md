# Architecture

Project BlackBox turns the public Olist e-commerce data into an **evidence-led investigation platform**: raw files are loaded losslessly, modelled with dbt,
investigated with SQL and statistics, and presented in four Metabase dashboards. A separate **synthetic ledger** lets the detection logic be measured against known
ground truth, because Olist contains no refunds, settlements, costs or discounts. Everything below is open source and runs locally.

## 1. End-to-end pipeline

```mermaid
flowchart LR
    CSV["Olist CSV files<br/>(read-only inputs, never modified)"] --> ING["blackbox ingest<br/>atomic COPY, all columns TEXT"]
    ING --> RAW[("PostgreSQL schema raw<br/>lossless copy + load log")]
    RAW --> DBT["dbt Core<br/>staging, intermediate, marts"]
    DBT --> MARTS[("schemas staging, intermediate, marts<br/>one definition per metric")]
    MARTS --> SQL["29 SQL investigations<br/>blackbox sql run"]
    MARTS --> STAT["blackbox analyze<br/>IQR, robust z, peer tests, baselines"]
    SYN["blackbox sim generate<br/>SYNTHETIC ledger + injected anomalies"] --> SIM[("schema simulation<br/>SYNTHETIC ONLY")]
    SIM --> RULES["detection rules<br/>never read the labels"]
    RULES --> EVAL["ground-truth evaluation<br/>precision, recall, F1, FPR"]
    EVAL --> SIM
    MARTS --> MB["Metabase Community Edition<br/>read-only database role"]
    SIM --> MB
    SQL --> MB
    MB --> DASH["4 dashboards:<br/>Executive, Leakage Investigation,<br/>Operational, Investigation Reports"]
```

## 2. Layers (PostgreSQL schemas)

| Schema | Content | Owner |
|---|---|---|
| `raw` | Verbatim copies of the CSVs (all TEXT, empty field = NULL), provenance columns, `_load_log` audit table. **Not visible to BI.** | Python (`blackbox ingest`) |
| `staging` | Typed, renamed views; lifecycle **flags** instead of silent repair; review comments dropped | dbt |
| `intermediate` | Order-grain aggregates (items and payments aggregated *before* any join), reconciliation, delivery, review summary | dbt |
| `marts` | Analytical models and the dashboard layer (`mart_monthly_kpis`, `mart_leakage_findings`, `mart_seller_peer_comparison`, ...) | dbt |
| `simulation` | Synthetic ledger, ground-truth labels, detections, evaluation metrics, simulation models. **SYNTHETIC ONLY** | Python + dbt |

## 3. dbt lineage (simplified)

```mermaid
flowchart LR
    subgraph raw
        R1[olist_orders]
        R2[olist_order_items]
        R3[olist_order_payments]
        R4[olist_order_reviews]
    end
    subgraph staging
        S1[stg_orders]
        S2[stg_order_items]
        S3[stg_order_payments]
        S4[stg_order_reviews]
    end
    subgraph intermediate
        I1[int_order_item_totals]
        I2[int_order_payment_totals]
        I3[int_order_reconciliation]
        I4[int_order_delivery]
        I5[int_order_review_summary]
    end
    subgraph marts
        M1[mart_payment_reconciliation]
        M2[mart_order_performance]
        M3[mart_monthly_kpis]
        M4[mart_leakage_findings]
        M5[mart_olist_exposure_summary]
    end
    R1 --> S1
    R2 --> S2
    R3 --> S3
    R4 --> S4
    S2 --> I1
    S3 --> I2
    I1 --> I3
    I2 --> I3
    S1 --> I3
    S1 --> I4
    S4 --> I5
    I3 --> M1
    I3 --> M5
    I4 --> M2
    I5 --> M2
    M1 --> M3
    M2 --> M3
    M1 --> M4
    S1 --> M4
```

The two singular tests `assert_findings_match_exposure_summary` and `assert_monthly_kpis_totals_match_sources` tie `mart_leakage_findings`, `mart_monthly_kpis`
and `mart_olist_exposure_summary` to the same numbers, so two dashboards can never show different "observed exposure" figures.

## 4. Dashboard data flow and the semantic layer

```mermaid
flowchart TB
    subgraph assets["Assets in the repository (reviewed, versioned, tested)"]
        Q["metabase/questions/*.sql<br/>59 questions with headers"]
        V["metabase/variables.yml<br/>filters"]
        MT["metabase/metrics.yml<br/>one definition per KPI"]
        DD["metabase/dashboards.yml<br/>layout, tabs, drill-through"]
        INV["sql/investigations/*.sql<br/>29 investigation headers"]
    end
    Q --> VAL{{"blackbox dashboards validate<br/>structure, variables, metric expressions,<br/>layout, evidence separation"}}
    V --> VAL
    MT --> VAL
    DD --> VAL
    VAL --> DOCS["docs/dashboard_inventory.md<br/>docs/metric_glossary.md<br/>(generated build sheets)"]
    INV --> GEN["Dashboard D generated<br/>from investigation headers"]
    VAL -. "--run-sql executes every question" .-> PG[("PostgreSQL")]
    DOCS --> HUMAN["You build or provision the dashboards in Metabase"]
    GEN --> HUMAN
    PG --> MB["Metabase (connects as metabase_reader)"]
    HUMAN --> MB
```

**Semantic layer rule:** dashboards never re-implement business logic. KPIs are *ratios of sums* over the additive columns of `mart_monthly_kpis`; the canonical SQL
expression of each KPI lives in `metabase/metrics.yml`, and a test requires every question that uses a KPI to contain that expression verbatim.

## 5. Evidence separation

```mermaid
flowchart LR
    subgraph OBS["OBSERVED (real Olist data, BRL)"]
        O1[mart_leakage_findings]
        O2[mart_monthly_kpis]
        O3[mart_olist_exposure_summary]
    end
    subgraph EST["ESTIMATE (explicit formula, not a loss)"]
        E1["potential value of canceled orders<br/>never added to observed rows"]
    end
    subgraph SIMU["SIMULATED (synthetic units, never BRL)"]
        S1[sim_findings]
        S2[sim_findings_evaluated]
        S3[sim_evaluation_metrics]
    end
    OBS -->|"separate tab, banner,<br/>filters, titles"| D1[Dashboard tabs]
    EST --> D1
    SIMU -->|"own tab marked SIMULATED,<br/>own filter names"| D1
```

Separation is enforced in code: a tab declares an `evidence_scope`; a question outside that scope is rejected; simulated questions must be titled `[SIMULATED]`, read only the
`simulation` schema and use filter variables that observed questions do not share (a filter set on one tab cannot silently filter the other).

## 6. Investigation workflow

```mermaid
flowchart LR
    A["Executive dashboard<br/>spot a signal"] --> B["Leakage Investigation<br/>work queue, severity, explanation"]
    B --> C["Order drill-down<br/>reconciliation, timeline, items, payments"]
    C --> D["Seller or category view<br/>peer comparison, affected orders"]
    D --> E["Investigation Reports<br/>method, exposure formula, assumptions, next step"]
    E --> F["Recommended next investigation"]
```

## 7. Python package (`src/blackbox`)

| Module | Responsibility |
|---|---|
| `olist_schema` | Single source of truth for the source files (verified on the inspected copy) |
| `config`, `db`, `ddl` | Settings from `.env`; connections with actionable errors; generated DDL; read-only role (`grant_reader`) |
| `inventory`, `csv_utils`, `profiling`, `ingestion`, `quality` | Phase 1: read-only profiling, atomic lossless loading, quality diagnostics |
| `verification`, `reconciliation_reference` | Phase 2: 22 assumption checks; independent CSV/`Decimal` reconciliation to cross-check dbt |
| `investigations` | Header-validated, read-only SQL investigations (`blackbox sql run`) |
| `analysis/` | Statistical primitives and the real-data peer/outlier analysis |
| `simulation/` | Synthetic ledger generator and injector, SQL detection rules, evaluation, persistence for BI |
| `dashboards/` | Asset parsing, Metabase template rendering, validation, inventory generation, experimental provisioning |
| `cli` | The `blackbox` command |

## 8. Key design decisions

1. **Raw is lossless text**: loading can never fail on a bad value, so problems are diagnosed rather than coerced.
2. **Grain first**: items and payments are aggregated to order grain before joining (a direct join inflated total payments by 26.9% on the inspected copy).
3. **Flags, not repairs**: contradictory timestamps are flagged and their durations blanked; source values are never altered.
4. **Single semantic layer** (`mart_monthly_kpis`, `mart_leakage_findings`) so dashboards cannot disagree.
5. **Plain SQL variables with optional `[[ ]]` clauses** instead of Metabase field filters: they work without field IDs, forbid nothing about aliases, and every question works with no filter set.
6. **Least privilege**: Metabase connects as a read-only role that cannot see `raw` (free-text reviews) and cannot write.
7. **Assets as code**: questions, metrics and layouts are files that are validated and executed against the database in tests; the dashboards themselves are not exportable from Metabase Community Edition.
8. **Honest labelling**: observed discrepancies are not losses; estimates are never added to observed amounts; simulated data lives in its own schema, tabs, filters and titles.

## 9. Privacy, security and reproducibility
- No credentials in the repository (`.env` is git-ignored; `.env.example` has placeholders). Review comment text never leaves `raw`.
- The dataset is git-ignored and never packaged. All randomness in the simulation is seeded.
- Versions used during development: PostgreSQL 16, dbt-core 1.12.7 with dbt-postgres 1.11.0 (pinned), Python 3.12. Metabase is deliberately **not** pinned in the repository because no Metabase image could be inspected in the build environment (see `docs/metabase_setup.md`).
