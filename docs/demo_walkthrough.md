# Demo walkthrough (3-5 minutes)

**Before you start:** pipeline run (`scripts/validate-all`), Metabase up, the four dashboards built, filters cleared, browser zoomed so tiles are readable. Close anything showing passwords. Rehearse once: the numbers below are from the **public copy of the data that was analysed** (see `docs/data_verification.md`); if you loaded your own Kaggle download, read the numbers off your screen instead and say so.

| Time | Screen | What to say / do |
|---|---|---|
| 0:00-0:20 | Title or README | "Olist has orders, items and payments but **no refunds or costs**. So I built an investigation platform around what the data *can* support: payment reconciliation, lifecycle consistency and operations, plus a synthetic ledger to test detection logic. I'm careful never to call an exception a loss." |
| 0:20-1:10 | **A. Executive Intelligence** | Point at the KPI row: orders, item value, reconciliation rate (**99.7%**), cancellation, on-time. Then the exposure table: "These four buckets are mutually exclusive, total **166k BRL in dispute**, but **98% of it is payments on orders with no item rows**. The data can't say whether that was refunded or the items are missing from the extract, so the tile says *not a loss*." Show the separate **ESTIMATE** tile: "potential value of canceled orders, understated, never added to the buckets." |
| 1:10-2:30 | **B. Leakage Investigation, Observed tab** | "This is the analyst's queue." Sort by severity. Read one **explanation** aloud (paid X vs expected Y, beyond the 0.01 tolerance). **Click the order**: show the reconciliation arithmetic, the lifecycle timestamps, the item rows and the payment rows. Click a seller in the item rows: peer comparison and affected orders. "A finding belongs to the order, not the seller." |
| 2:30-3:10 | **B. SIMULATED tab** | Read the banner: "synthetic ledger, not Olist, synthetic units." Show the evaluation table: precision/recall/FPR per rule against injected ground truth. "100% recall on discounts only because I injected extreme ones; the severity sweep shows ~76% when subtle. Peer-relative rules flag legitimate clearance sales too." |
| 3:10-3:40 | **C. Operational** | Sellers tab: peer gap table. "Descriptive, not fault." Delivery tab: review score by timing band: "late goes with lower scores: an association, I don't claim cause." |
| 3:40-4:10 | **D. Investigation Reports** | Open one block: question, methodology, exposure calculation, assumptions, limitations, **next step**, and the live result beside it. "29 of these, generated from the SQL headers so docs can't drift." |
| 4:10-4:40 | Terminal or README | "Quality: dbt tests plus mutation checks, an independent Decimal re-implementation that agrees to the centavo, every dashboard query executed in tests, evidence separation enforced in code." |
| 4:40-5:00 | Close | "What I'd do next with real refund/settlement data: the simulated rules are ready to be tried on it." |

## Questions you should expect, with honest answers
- *"How much money did Olist lose?"* - "I can't say, and the data can't either. I report reconciliation exceptions and a labelled estimate; neither is a loss."
- *"Why a synthetic ledger?"* - "To measure detection with ground truth when the real data has no refunds or costs. It tests the method, not Olist."
- *"Is 100% recall impressive?"* - "No: I injected extreme anomalies. That's why I added a severity sweep."
- *"Did you verify against the official dataset?"* - "I verified against public copies and recorded hashes; re-running `verify-data` on the Kaggle files is the first step on any new copy."
- *"Why not Power BI/Tableau?"* - "Free, open-source stack that anyone can run locally."
- *"What went wrong along the way?"* - See `docs/phase2_verification.md`: a slow query, a beta dependency, a statistical artifact (p = 0 sellers) that I corrected and disclosed.
