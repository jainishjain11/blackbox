# Phase 3: BI, investigation dashboards and portfolio release

## Objective
Turn the Phase 2 warehouse and investigations into an analyst-ready platform: four Metabase dashboards with drill-down, a documented metric layer, and documentation suitable for public presentation, **without overclaiming**.

## What Phase 3 added
| Area | Deliverable |
|---|---|
| dbt | `mart_monthly_kpis` (additive KPI layer), `mart_leakage_findings` (triaged queue with explanations), `mart_seller_peer_comparison`, simulation models `sim_findings`, `sim_findings_evaluated`; 5 tests tying marts together |
| Python | `blackbox.dashboards` (asset parsing, Metabase template rendering, validation, inventory generation, experimental provisioning), `simulation.persist`, `db.grant_reader`; detection rules now return a plain-language `detail` |
| Metabase assets | 59 SQL questions with validated headers, 24 metric definitions (16 with canonical SQL), 17 filter variables, layouts for dashboards A, B, C and a generated dashboard D |
| Investigations | 4 new header fields on all 29 (methodology, exposure method, affected records, next step) |
| Security | read-only database role `metabase_reader` (no `raw`, no writes) |
| Scripts | `scripts/validate-all.sh` (executed), `scripts/validate-all.ps1` and `scripts/load-env.ps1` (not executed on Windows) |
| Documentation | README, architecture (Mermaid), dashboards, generated inventory and metric glossary, investigation methodology, provenance and simulation disclosures, Windows/Docker/Metabase setup, troubleshooting, limitations, demo script, case study, screenshot and validation checklists, handover |

## Dashboards
| | Dashboard | Purpose |
|---|---|---|
| A | Executive Intelligence | state of the business and risk; observed discrepancies clearly separated from losses |
| B | Leakage Investigation | the analyst's queue with severity, explanations and drill-down; separate SIMULATED tab |
| C | Operational Intelligence | sellers, categories, freight, delivery, geography, customers, payments; peer comparisons |
| D | Investigation Reports | one block per investigation: method, exposure, assumptions, limits, next step, live result |
Details: `docs/dashboards.md`; build sheet: `docs/dashboard_inventory.md`.

## Design decisions specific to Phase 3
1. **Dashboards never re-implement logic**: KPIs are ratios of sums over one additive mart; canonical expressions are enforced by test.
2. **Plain SQL variables with `[[ ]]` optional clauses** instead of Metabase field filters (robust, alias-safe, every question works with no filter; trade-off: text inputs/lists rather than data-driven dropdowns).
3. **Assets as code, not a fabricated export**: Community Edition cannot export dashboards and no Metabase could be run, so the repository ships tested definitions plus a build sheet, and an *experimental* provisioning script (dry-run by default).
4. **Evidence separation enforced in code**: per-tab evidence scope, `[SIMULATED]` titles, disjoint `sim_*` filter variables, read-only access to only the `simulation` schema for simulated questions.
5. **Least privilege** for the BI connection.
6. **Findings are leads**: severity is a triage band; every finding states why it was flagged and what to check next.

## What was NOT done (and why)
- Dashboards were not built or viewed in Metabase (none could be run here).
- No screenshots (placeholders and a checklist instead).
- No Windows execution; no Docker execution.
Everything postponed is listed in `docs/final_validation_checklist.md`; limitations in `docs/limitations.md`.
