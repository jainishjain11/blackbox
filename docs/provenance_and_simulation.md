# Data provenance and simulation disclosures

Read this before quoting any number from the project.

## 1. The real data
- **Source:** the Olist Brazilian E-Commerce Public Dataset (Kaggle). Nine CSV files. Check the licence on the dataset page; it is published for non-commercial use. **The data is never committed or packaged.**
- **What was actually inspected:** the official Kaggle download was not reachable from the build environment, so Phase 2 inspected **public GitHub copies**: eight files that match the original's signatures (lowercase headers, ISO timestamps with seconds, Portuguese category names, matching row counts for 7 of 8)
  and the geolocation file from a re-exported copy (no Phase 2/3 model reads it). A first copy was rejected because it was a re-exported derivative (header case, `DD-MM-YYYY HH:MM` timestamps, translated categories); the Phase 1 pre-flight refused it.
- **Therefore:** every real-data number in this repository describes *that copy*. The reviews file has 100,000 rows versus 99,224 in one secondary source (unexplained).
  `blackbox verify-data` prints SHA-256 hashes of whatever you load: **run it on your own Kaggle download and compare** with `docs/data_verification.md`.
- **Phase 3 itself ran no real-data analysis in your environment.** The dashboard SQL was executed against a PostgreSQL database built in the build environment from the same public copy.

## 2. What the data does not contain
No refunds, settlements, supplier costs, margins, discounts or advertising spend; no payment-plan terms; no event log (only the latest status plus lifecycle timestamps). So **no statement about refund, cost, margin, settlement or advertising leakage in Olist can be made.**

## 3. What "leakage" means here
"Revenue leakage" is used as the *investigation theme*, not as a finding. The observed material is **reconciliation exceptions** (payments vs item price + freight), **structural gaps** (payments without item rows), **lifecycle contradictions** and **operational patterns**.
None is a confirmed loss: the causes are not in the data. A canceled order is not lost revenue. An anomaly score is not proof of wrongdoing. This is anomaly detection and investigation support, not fraud detection.

## 4. The simulation
| Aspect | Fact |
|---|---|
| Purpose | Olist has no refunds/settlements/costs/discounts, so a **synthetic ledger** with *injected* anomalies provides ground truth to measure detection rules |
| Where | Schema `simulation` only; tabs, titles, filters and metric names are labelled SIMULATED / SYNTHETIC |
| Currency | Synthetic units, **never BRL**; never combined with observed amounts |
| Generation | Deterministic per seed; integer-cent money; legitimate look-alikes (clearance sales, loss-leaders, same-amount refunds on different items, recent unsettled orders) so rules can produce false positives |
| Anomalies | Duplicate refund, refund above eligible, missing settlement, duplicate settlement id, unusual discount, implausible cost (disjoint sets) |
| Detection | SQL rules that **never read the label table** (tested); thresholds conventional or data-derived, fixed before evaluation |
| Evaluation | Precision, recall, F1, false-positive rate per rule over 10 seeds with sensitivity to anomaly volume, look-alike volume and severity; one ablation |
| Limits | Measures recovery of *these injected* patterns under *this* generator. Recall of 100% for the discount/cost rules reflects how extreme the injections are. Results do not predict real-world performance |

## 5. How to talk about it (interviews, README, case study)
- "I built a synthetic ledger because the public data has no refunds or costs, injected six kinds of anomalies, and measured how well rules recover them. It is a test harness for the method, not evidence about Olist."
- "In the real data the finding is a 99.7% reconciliation rate with 303 exceptions and a 775-order structural gap. I don't claim any of it is a loss, and I can show you why."
- Do **not** say: "the system detected X of fraud", "Olist lost Y", "the simulation proves the approach works in production".
