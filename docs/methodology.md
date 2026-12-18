# Methodology and assumptions

Living document. Sections marked **(Phase 2)** are placeholders so assumptions are recorded where they will apply.
Rule: observed findings, estimates and simulated findings are always labelled separately.

## 1. Evidence classes
| Class | Meaning | Example name |
|---|---|---|
| Observed | Computed from real Olist fields | `observed_payment_difference`, `freight_to_item_value_ratio` |
| Estimate | Derived with stated formula, scope, assumptions, confidence | (Phase 2) |
| Simulated | Synthetic test data in schema `simulation` | `simulated_refund_duplicate` |

Safeguards: a cancelled order is not automatically lost revenue; a refund is not automatically fraud; a payment
difference is not automatically a loss; high freight is not automatically avoidable; seller correlation is not seller
fault; a high anomaly score is not proof of wrongdoing. The system is anomaly detection / investigation support.

## 2. Raw layer rules (implemented in Phase 1)
- **Immutability:** source files are opened read-only; no tool writes into the data directory.
- **Lossless:** all columns stored as TEXT. The *only* transformation is **empty field -> NULL**. Strings such as
  `NA` or whitespace are kept as values. (Quoted-empty and unquoted-empty are not distinguished; both become NULL.)
- **Encoding:** UTF-8; a leading BOM is stripped. Invalid UTF-8 aborts with a message naming the file.
- **Structure:** a data record whose field count differs from the header aborts that table's load (record and line number reported).
  Entirely blank lines are skipped and counted in the load summary. Embedded newlines inside quoted fields are one record.
- **Columns:** header names are matched exactly (after trimming). Unknown columns are ignored with a warning; absent
  *optional* columns are stored as NULL with a warning; absent *required* columns abort before any database change.
- **Provenance:** `_source_file`, `_source_row_number` (1-based data record, header excluded), `_loaded_at`; `raw._load_log` stores SHA-256, size, rows and outcome.
- **Idempotence:** loading a non-empty table is refused unless `--mode replace` (full truncate-and-reload inside one transaction) or `skip`.

## 3. Declared structure is not verified structure
Columns, grains, keys and relationships in `olist_schema.py` come from the public dataset description. They have **not**
been checked against the real files. `key_confidence` encodes this: `expected` keys fail loudly when violated;
`candidate` keys (reviews) only warn. Phase 2 task 1 is to verify and record results in the verification log in
`docs/data_dictionary.md`. Several column meanings (e.g. whether `freight_value` is split across items, which
`order_status` values exist, when timestamps are NULL) are explicitly **to be verified**, not assumed.

## 4. Quality check semantics
| Status | Meaning |
|---|---|
| PASS | Check ran; no issue |
| INFO | Informational diagnostic; never fails a run (e.g. orders without payment rows) |
| WARN | Probably needs review (duplicate rows, candidate-key duplicates, partial lookup coverage with WARN severity) |
| FAIL | A modelling assumption is violated (duplicate expected key, NULL key, orphan row, non-castable value) |
| SKIP | Could not run; reason given (table missing/empty, parent not loaded) |

These are data-quality diagnostics, **not business findings**. "Orders without payment rows" is a diagnostic that must be
interpreted with order status in Phase 2; it is not a loss estimate.
Type checks test *shape* against patterns mirrored on PostgreSQL's cast rules (e.g. scientific notation is accepted
as numeric). Timestamps must be ISO-like (`YYYY-MM-DD HH:MM:SS`); ambiguous formats such as `05/01/2017` are flagged
even though PostgreSQL would parse them, because their meaning depends on `DateStyle`. Calendar validity (month 13)
is checked by the profiler (pandas) and by the casts in Phase 2, not by the SQL shape check.

## 5. Money, currency, time
- Source currency is **BRL**; never relabelled as another currency. Synthetic values will use a documented test currency; no mixing without conversion data.
- Money arithmetic uses `NUMERIC`, never floating point. Profiling statistics are descriptive floats only.
- The source states no time zone. Timestamps will be cast to `timestamp without time zone` (naive local time) in staging, with no conversion. **(Phase 2)** Any cross-timestamp interval is computed on those naive values.

## 6. Thresholds
No analytical thresholds exist yet. Any threshold introduced later must be configurable or derived from a documented baseline.

## 7. Phase 2 and 3 placeholders
Reconciliation definition, cancellation denominators, delivery-delay definitions, peer groups and minimum sample sizes,
anomaly injection design, detection rules, exposure formulas: **(Phase 2)**. KPI glossary and dashboard definitions: **(Phase 3)**.
