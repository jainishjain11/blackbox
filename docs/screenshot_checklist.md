# Screenshot checklist

**No screenshots are included**: they require the dashboards running in Metabase, which was not possible in the build environment. Do not publish mock-ups. Capture these after `docs/final_validation_checklist.md` is complete, save them in `docs/images/` with the filenames below, then un-comment the matching lines in `README.md`.

**Before capturing:** use a fixed window size (e.g. 1600x900), clear filters unless stated, hide browser bookmarks, **never show passwords, API keys, the `.env` file or review comment text**, and remember the numbers describe the data you loaded: if it is not the Kaggle download, say so in the caption.

| # | Filename | Where | State / filters | Must be visible | Caption (adjust numbers to your run) |
|---|---|---|---|---|---|
| 1 | `01_executive_overview.png` | A. Executive | no filters | KPI row, observed-banner, exposure table with "NOT a loss" total, separate ESTIMATE tile | "Executive view: observed discrepancies are not losses." |
| 2 | `02_executive_trends.png` | A. Executive (scrolled) | no filters | monthly orders, cancellation, on-time and exception-rate trends | "Trends; first and last months are sparse." |
| 3 | `03_leakage_queue.png` | B. Observed tab | severity = high | queue with explanation, rule ID, severity, evidence class | "Triaged work queue with plain-language reasons." |
| 4 | `04_leakage_order_drilldown.png` | B. Observed tab | order selected | findings, reconciliation arithmetic, timeline, items, payments | "Drill-down from a finding to its evidence." |
| 5 | `05_leakage_seller_view.png` | B. Observed tab | seller selected | seller profile, peer medians, affected orders | "A finding belongs to the order, not the seller." |
| 6 | `06_leakage_simulated_tab.png` | B. SIMULATED tab | none | red-flag banner in capitals, evaluation metrics, exposure truth vs detected | "Synthetic ledger; never Olist." |
| 7 | `07_operational_sellers.png` | C. Sellers | seller_state = SP | scorecard and peer comparison with the descriptive caveat | "Peer gaps are descriptive, not fault." |
| 8 | `08_operational_delivery.png` | C. Delivery and geography | none | late rate by state, review score by timing band | "Association between lateness and review scores." |
| 9 | `09_operational_categories_freight.png` | C. Categories and freight | none | freight burden by category and by route/weight | "Freight burden is high where goods are cheap." |
| 10 | `10_operational_customers.png` | C. Customers and payments | none | cohort retention, repeat purchase, payment mix | "Most customers buy once." |
| 11 | `11_investigation_report_block.png` | D. one tab | none | one investigation block: question, methodology, exposure calculation, assumptions, limitations, next step + live result | "Audit trail for every investigation." |
| 12 | `12_architecture.png` | docs/architecture.md rendered on GitHub | - | the end-to-end Mermaid diagram | "Architecture." |
| 13 | `13_dbt_build.png` | terminal | after `dbt build` | `Done. PASS=... WARN=2 ERROR=0` | "dbt build: tests pass; two documented source-data warnings." |
| 14 | `14_validate_all.png` | terminal | after `validate-all` | "ALL STEPS PASSED" | "End-to-end validation." |

## Privacy and honesty review before publishing
- [ ] No password, token, `.env` content or connection string with a password.
- [ ] No review comment text (it is not loaded into any dashboard, but check drill-down tiles).
- [ ] The SIMULATED tab screenshot clearly shows the SIMULATED banner.
- [ ] No caption calls an exception a loss.
- [ ] Captions state the data source if it is not the official Kaggle download.
