# Project limitations

1. **Data provenance.** Real-data results come from public copies of the Olist files, not a checksum-verified Kaggle download (`docs/data_verification.md`). The reviews file has 100,000 rows vs 99,224 in one secondary source. Re-verify on your own download.
2. **No refunds, settlements, costs, margins, discounts or advertising spend in Olist.** Nothing about those can be concluded for Olist; they exist only in the synthetic ledger.
3. **No finding is a confirmed loss.** Reconciliation differences, payments without item rows and lifecycle contradictions are exceptions whose causes are not in the data. About 98% of the observed reconciliation exposure is payments recorded on orders with no item rows.
4. **Severity is a triage band**, not an estimate; its thresholds (10 and 100 BRL) are reporting conventions.
5. **Peer comparisons are descriptive.** Peer medians of cancellation are often exactly 0; the dashboards are not statistical tests. `blackbox analyze` adds a leave-one-out test with false-discovery control, which flagged no seller on the inspected copy; untested sellers are not cleared.
6. **Seller and category attribution** counts an order for every seller/category on it; seller tables are not date-filtered.
7. **Associations only.** Late delivery goes with lower review scores; payment exceptions concentrate in many-instalment credit-card orders. Causes are not tested.
8. **Lifecycle timestamps contradict each other for ~1.4% of orders**, cause unknown. Durations for those orders are blanked, not repaired. Timestamps have no time zone.
9. **Simulation.** Results measure recovery of injected anomalies under one generator. Recall of 100% for two rules reflects extreme injections. Peer-relative rules flag legitimate clearance sales and loss-leaders. Nothing predicts real-world performance.
10. **Dashboards are not deployed.** Every question was executed against PostgreSQL, but layouts, filters, click behaviour and visuals have not been seen in Metabase. The provisioning script is experimental and untested against a live Metabase.
11. **Metabase version.** Written with knowledge of Metabase up to about v0.5x; v0.65.x is current at the time of writing. Community Edition cannot export dashboards.
12. **Not run here:** Docker Compose, pgAdmin, Windows/PowerShell, the `.ps1` scripts, PostgreSQL versions other than 16, dbt versions other than the pinned ones.
13. **Single-machine scale.** The design targets ~100k orders; nothing was optimised or tested beyond that (a synthetic 1M-row file loaded in ~2 s).
14. **No automation of scheduling, alerting or access control** beyond a read-only database role; this is an analysis project, not a monitoring product.
