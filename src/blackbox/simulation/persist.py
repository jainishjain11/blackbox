"""Persist SYNTHETIC detection output and evaluation metrics into schema `simulation` so BI tools can read them.

Everything written here is synthetic. Detections never include ground-truth information; the evaluation metrics table does
(it is the result of comparing detections with labels) and is shown only in the dashboard's evaluation section.
"""
from __future__ import annotations

from datetime import datetime, timezone

import psycopg

DETECTIONS_DDL = """
DROP TABLE IF EXISTS simulation.sim_detections;
CREATE TABLE simulation.sim_detections (
    detection_id bigint PRIMARY KEY, rule_name text NOT NULL, anomaly_type text NOT NULL, entity_table text NOT NULL,
    record_id text NOT NULL, order_id text, exposure_amount numeric(14,2) NOT NULL, detail text NOT NULL, seed integer NOT NULL);
COMMENT ON TABLE simulation.sim_detections IS 'SYNTHETIC DATA ONLY. Output of the detection rules (no ground-truth information).';
"""
EVALUATION_DDL = """
DROP TABLE IF EXISTS simulation.sim_evaluation_metrics, simulation.sim_evaluation_run;
CREATE TABLE simulation.sim_evaluation_metrics (
    rule_name text NOT NULL, metric text NOT NULL, mean_value double precision, min_value double precision,
    max_value double precision, n_seeds integer NOT NULL, PRIMARY KEY (rule_name, metric));
CREATE TABLE simulation.sim_evaluation_run (
    generated_at timestamptz NOT NULL, n_seeds integer NOT NULL, first_seed integer NOT NULL, n_orders integer NOT NULL,
    statement text NOT NULL);
COMMENT ON TABLE simulation.sim_evaluation_metrics IS 'SYNTHETIC DATA ONLY. Detection quality vs injected ground truth, aggregated over seeds. Pseudo-rules: __overall__ (any anomaly), __exposure__ (synthetic currency units).';
COMMENT ON TABLE simulation.sim_evaluation_run IS 'SYNTHETIC DATA ONLY. Provenance of the evaluation run.';
"""


def persist_detections(conn: psycopg.Connection, results: dict, seed: int) -> int:
    """Replace simulation.sim_detections with the output of `results` (dict rule_name -> RuleResult). Returns rows written."""
    refund_order = dict(conn.execute("select refund_id, order_id from simulation.sim_refunds").fetchall())
    settle_order = {str(k): v for k, v in conn.execute("select settlement_row_id, order_id from simulation.sim_settlements").fetchall()}
    rows, did = [], 0
    for name, res in results.items():
        e = res.rule.entity_table
        for rid, cents, detail in zip(res.flagged.record_id, res.flagged.exposure_cents, res.flagged.detail):
            did += 1
            order_id = rid if e == "sim_orders" else (refund_order.get(rid) if e == "sim_refunds" else settle_order.get(rid))
            rows.append((did, name, res.rule.anomaly_type, e, rid, order_id, f"{int(cents) // 100}.{abs(int(cents)) % 100:02d}", detail, int(seed)))
    with conn.transaction():
        conn.execute(DETECTIONS_DDL)
        with conn.cursor() as cur, cur.copy("COPY simulation.sim_detections (detection_id, rule_name, anomaly_type, entity_table, record_id, "
                                            "order_id, exposure_amount, detail, seed) FROM STDIN") as cp:
            for r in rows:
                cp.write_row(r)
    return len(rows)


def persist_evaluation(conn: psycopg.Connection, report: dict) -> int:
    agg = report["multi_seed"]["aggregate"]
    n_seeds = len(report["multi_seed"]["seeds"])
    rows = []
    for rule, d in agg["rules"].items():
        for m, v in d.items():
            rows.append((rule, m, v["mean"], v["min"], v["max"], v["n"]))
    for m, v in agg["overall"].items():
        rows.append(("__overall__", m, v["mean"], v["min"], v["max"], v["n"]))
    for m, v in agg["exposure"].items():
        scale = 1.0 if m == "capture_ratio" else 0.01   # cents -> synthetic currency units
        f = lambda x: None if x is None else x * scale
        rows.append(("__exposure__", m, f(v["mean"]), f(v["min"]), f(v["max"]), v["n"]))
    with conn.transaction():
        conn.execute(EVALUATION_DDL)
        conn.cursor().executemany("INSERT INTO simulation.sim_evaluation_metrics VALUES (%s,%s,%s,%s,%s,%s)", rows)
        conn.execute("INSERT INTO simulation.sim_evaluation_run VALUES (%s,%s,%s,%s,%s)",
                     (datetime.now(timezone.utc), n_seeds, report["multi_seed"]["seeds"][0], report["config"]["n_orders"], report["statement"]))
    return len(rows)
