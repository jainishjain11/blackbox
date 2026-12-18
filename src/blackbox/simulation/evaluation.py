"""Ground-truth evaluation of the detection rules on the SYNTHETIC ledger.

Unit of evaluation: one record of the rule's entity (a refund, a settlement row, or a paid order).
Universe: all records of that entity. Positives: records labelled with the rule's anomaly type.
precision = TP/(TP+FP); recall = TP/(TP+FN); F1 = 2PR/(P+R); false-positive rate = FP/(FP+TN).
Undefined ratios (zero denominator) are reported as None, never as 0 or 1.
Results describe how these rules perform on THIS generator's anomalies; they do not predict real-world performance.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional, Sequence

import pandas as pd
import psycopg

from blackbox.simulation.config import ANOMALY_TYPES, SimConfig
from blackbox.simulation.db import load_ledger
from blackbox.simulation.detection import DetectionParams, RuleResult, build_rules, run_rules
from blackbox.simulation.generator import generate_ledger


def ratio(num: float, den: float) -> Optional[float]:
    return None if den == 0 else num / den


def confusion_metrics(tp: int, fp: int, fn: int, tn: int) -> dict:
    p, r = ratio(tp, tp + fp), ratio(tp, tp + fn)
    f1 = None if p is None or r is None or (p + r) == 0 else 2 * p * r / (p + r)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r, "f1": f1, "fpr": ratio(fp, fp + tn)}


def _universe(conn: psycopg.Connection) -> dict:
    q = lambda s: conn.execute(s).fetchone()[0]
    return {"sim_orders": q("select count(*) from simulation.sim_orders where status = 'paid'"),
            "sim_refunds": q("select count(*) from simulation.sim_refunds"),
            "sim_settlements": q("select count(*) from simulation.sim_settlements")}


def evaluate_loaded(conn: psycopg.Connection, results: dict) -> dict:
    """Compare rule output with ground-truth labels for the ledger currently loaded in schema `simulation`."""
    uni = _universe(conn)
    labels = pd.DataFrame(conn.execute("select entity_table, record_id, anomaly_type, (injected_amount * 100)::bigint as cents "
                                       "from simulation.sim_anomaly_labels").fetchall(),
                          columns=["entity_table", "record_id", "anomaly_type", "cents"])
    rules = []
    for name, res in results.items():
        e, t = res.rule.entity_table, res.rule.anomaly_type
        pos = set(labels[(labels.entity_table == e) & (labels.anomaly_type == t)].record_id)
        flagged = set(res.flagged.record_id)
        tp_ids = flagged & pos
        m = confusion_metrics(len(tp_ids), len(flagged - pos), len(pos - flagged), uni[e] - len(flagged | pos))
        exp = res.flagged.set_index("record_id")["exposure_cents"]
        truth = int(labels[(labels.entity_table == e) & (labels.anomaly_type == t)].cents.sum())
        tp_exp = int(exp.reindex(list(tp_ids)).sum()) if tp_ids else 0
        fp_exp = int(exp.drop(list(tp_ids), errors="ignore").sum())
        rules.append({"rule": name, "entity_table": e, "anomaly_type": t, "universe": uni[e], "positives": len(pos),
                      "flagged": len(flagged), **m, "truth_exposure_cents": truth, "detected_exposure_on_true_cents": tp_exp,
                      "detected_exposure_on_false_cents": fp_exp, "capture_ratio": ratio(tp_exp, truth), "seconds": res.seconds})
    # ---- overall: any anomaly, micro-averaged across entities; exposure counted once per record (first rule in precedence order)
    tp = fp = fn = tn = 0
    for e, n in uni.items():
        pos = set(labels[labels.entity_table == e].record_id)
        flagged = set().union(*[set(r.flagged.record_id) for r in results.values() if r.rule.entity_table == e]) if results else set()
        tp += len(flagged & pos); fp += len(flagged - pos); fn += len(pos - flagged); tn += n - len(flagged | pos)
    seen, primary, overlap = set(), [], 0
    for res in results.values():                       # dict order == precedence order
        for rid, cents in zip(res.flagged.record_id, res.flagged.exposure_cents):
            key = (res.rule.entity_table, rid)
            if key in seen:
                overlap += 1
                continue
            seen.add(key)
            primary.append((key, cents))
    true_keys = set(zip(labels.entity_table, labels.record_id))
    det_true = sum(c for k, c in primary if k in true_keys)
    det_false = sum(c for k, c in primary if k not in true_keys)
    truth_total = int(labels.cents.sum())
    return {"rules": rules,
            "overall": {**confusion_metrics(tp, fp, fn, tn), "records_flagged_by_more_than_one_rule": overlap},
            "exposure_cents": {"ground_truth_injected": truth_total, "detected_on_true_records": int(det_true),
                               "detected_on_false_records": int(det_false), "capture_ratio": ratio(det_true, truth_total),
                               "apparent_total_detected": int(det_true + det_false)}}


@dataclass
class SeedRun:
    seed: int
    evaluation: dict
    ablation_dup_refund_with_item_ref: dict


def run_seed(conn: psycopg.Connection, cfg: SimConfig, params: DetectionParams, repeats: int = 1) -> SeedRun:
    ledger = generate_ledger(cfg)
    load_ledger(conn, ledger)
    ev = evaluate_loaded(conn, run_rules(conn, params, repeats))
    variant = DetectionParams(**{**params.__dict__, "dup_use_item_ref": not params.dup_use_item_ref})
    only = {k: v for k, v in run_rules(conn, variant).items() if k == "duplicate_refund"}
    ab = evaluate_loaded(conn, only)["rules"][0]
    return SeedRun(cfg.seed, ev, ab)


def _agg(values: Sequence[Optional[float]]) -> dict:
    v = [x for x in values if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not v:
        return {"mean": None, "min": None, "max": None, "n": 0}
    return {"mean": statistics.fmean(v), "min": min(v), "max": max(v), "n": len(v)}


METRICS = ("precision", "recall", "f1", "fpr", "tp", "fp", "fn", "capture_ratio", "seconds")


def aggregate(runs: Sequence[SeedRun]) -> dict:
    out = {"rules": {}, "overall": {}, "exposure": {}, "ablation_dup_refund_with_item_ref": {}}
    for name in [r["rule"] for r in runs[0].evaluation["rules"]]:
        rows = [next(x for x in r.evaluation["rules"] if x["rule"] == name) for r in runs]
        out["rules"][name] = {m: _agg([row[m] for row in rows]) for m in METRICS}
    for m in ("precision", "recall", "f1", "fpr", "tp", "fp", "fn"):
        out["overall"][m] = _agg([r.evaluation["overall"][m] for r in runs])
    for m in ("ground_truth_injected", "detected_on_true_records", "detected_on_false_records", "capture_ratio"):
        out["exposure"][m] = _agg([r.evaluation["exposure_cents"][m] for r in runs])
    for m in ("precision", "recall", "f1", "fpr"):
        out["ablation_dup_refund_with_item_ref"][m] = _agg([r.ablation_dup_refund_with_item_ref[m] for r in runs])
    return out


def evaluate_seeds(conn: psycopg.Connection, cfg: SimConfig, seeds: Sequence[int], params: Optional[DetectionParams] = None) -> dict:
    params = params or DetectionParams()
    runs = [run_seed(conn, cfg.with_(seed=s), params, repeats=3 if i == 0 else 1) for i, s in enumerate(seeds)]
    return {"seeds": list(seeds), "per_seed": [asdict(r) for r in runs], "aggregate": aggregate(runs)}


def sensitivity(conn: psycopg.Connection, cfg: SimConfig, params: DetectionParams, seeds: Sequence[int]) -> dict:
    """Vary one factor at a time: injected-anomaly volume, and the amount of LEGITIMATE look-alike behaviour."""
    out = {}
    for factor, values in (("anomaly_rate_scale", (0.5, 1.0, 2.0, 4.0)), ("confuser_scale", (0.0, 1.0, 2.0, 4.0)),
                           ("injection_severity", (0.25, 0.5, 0.75, 1.0))):
        out[factor] = {}
        for v in values:
            runs = [run_seed(conn, cfg.with_(seed=s, **{factor: v}), params) for s in seeds]
            agg = aggregate(runs)
            out[factor][str(v)] = {"overall": agg["overall"], "rules": {k: {m: d[m]["mean"] for m in ("precision", "recall", "fpr")} for k, d in agg["rules"].items()}}
    return out


def build_report(cfg: SimConfig, params: DetectionParams, multi: dict, sens: Optional[dict] = None) -> dict:
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "evidence_class": "simulated",
            "statement": ("SYNTHETIC DATA ONLY. These results measure how well the rules recover anomalies injected by this generator. "
                          "They are not Olist observations and do not predict real-world detection performance."),
            "config": cfg.describe(), "detection_params": params.__dict__, "multi_seed": multi, "sensitivity": sens}


def _f(x, pct=True):
    return "n/a" if x is None else (f"{100 * x:.1f}%" if pct else f"{x:.3f}")


def to_markdown(rep: dict) -> str:
    agg = rep["multi_seed"]["aggregate"]
    out = ["# Simulated-ledger detection evaluation", "", f"Generated: {rep['generated_at']}", "", f"> {rep['statement']}", "",
           f"Seeds: {rep['multi_seed']['seeds']}  |  orders per run: {rep['config']['n_orders']:,}  |  detection params: `{rep['detection_params']}`", "",
           "## Per rule (mean [min - max] over seeds)", "", "| rule | precision | recall | F1 | FPR | TP | FP | FN | rule runtime (s) |", "|---|---|---|---|---|---|---|---|---|"]
    rng = lambda d, pct=True: f"{_f(d['mean'], pct)} [{_f(d['min'], pct)} - {_f(d['max'], pct)}]"
    for name, d in agg["rules"].items():
        out.append(f"| {name} | {rng(d['precision'])} | {rng(d['recall'])} | {rng(d['f1'])} | {rng(d['fpr'])} | "
                   f"{d['tp']['mean']:.1f} | {d['fp']['mean']:.1f} | {d['fn']['mean']:.1f} | {d['seconds']['mean']:.3f} |")
    o = agg["overall"]
    out += ["", "## Overall (any anomaly, micro-averaged across entities)", "",
            f"- precision {rng(o['precision'])}; recall {rng(o['recall'])}; F1 {rng(o['f1'])}; FPR {rng(o['fpr'])}", ""]
    e = agg["exposure"]
    out += ["## Financial exposure (synthetic currency units)", "",
            f"- Ground-truth injected exposure per run: {e['ground_truth_injected']['mean'] / 100:,.2f} (mean)",
            f"- Detected on truly anomalous records: {e['detected_on_true_records']['mean'] / 100:,.2f}; capture ratio {rng(e['capture_ratio'])}",
            f"- Apparent exposure on records that were NOT anomalous (false alarms): {e['detected_on_false_records']['mean'] / 100:,.2f}",
            "- Each record is counted once (first matching rule in precedence order); amounts are per-record formulas, not a net-loss figure.", ""]
    a = agg["ablation_dup_refund_with_item_ref"]
    out += ["## Ablation: duplicate_refund rule using the opposite `dup_use_item_ref` setting", "",
            f"- precision {rng(a['precision'])}; recall {rng(a['recall'])}; FPR {rng(a['fpr'])}", ""]
    if rep.get("sensitivity"):
        out += ["## Sensitivity (mean over a few seeds)", ""]
        for factor, grid in rep["sensitivity"].items():
            out += [f"### {factor}", "", "| value | overall precision | overall recall | overall FPR | discount recall | cost recall | refund-over recall |", "|---|---|---|---|---|---|---|"]
            for v, d in grid.items():
                r = d["rules"]
                out.append(f"| {v} | {_f(d['overall']['precision']['mean'])} | {_f(d['overall']['recall']['mean'])} | {_f(d['overall']['fpr']['mean'], True)} | "
                           f"{_f(r['unusual_discount']['recall'])} | {_f(r['implausible_cost']['recall'])} | {_f(r['refund_above_eligible']['recall'])} |")
            out.append("")
    return "\n".join(out) + "\n"
