"""Statistical and peer-relative analysis of the REAL Olist marts (observed data only).

Every output is a DESCRIPTIVE statistical flag ("unusual relative to peers / its own history"), never a verdict:
an outlier is not an error, a flagged seller is not at fault, and nothing here estimates loss.
Thresholds are conventional constants (see stats.py), exposed as parameters, and not tuned on this data.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd
import psycopg

from blackbox.analysis import stats as S


@dataclass
class AnalysisParams:
    min_sample_orders: int = 30        # same as dbt var min_sample_orders
    min_peers: int = 5
    fdr_q: float = 0.05
    iqr_k: float = 1.5
    robust_z_cutoff: float = 3.5
    baseline_window: int = 6           # a std from 3 points is too unstable; 6 months gives a steadier baseline
    baseline_min_periods: int = 4
    baseline_z_cutoff: float = 3.0
    shrink_weight: float = 20.0
    top_n: int = 15


def _df(conn: psycopg.Connection, sql: str) -> pd.DataFrame:
    cur = conn.execute(sql)
    df = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
    for c in df.columns:
        if df[c].map(lambda v: hasattr(v, "as_tuple")).any():  # Decimal -> float (descriptive statistics only)
            df[c] = df[c].astype(float)
    return df


def _records(df: pd.DataFrame, n: int) -> list:
    return [{k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else (str(v) if hasattr(v, "isoformat") else v)))
             for k, v in r.items()} for r in df.head(n).to_dict("records")]


def payment_difference_outliers(conn, p: AnalysisParams) -> dict:
    df = _df(conn, """select order_id, reconciliation_status, payment_difference, abs_payment_difference, primary_payment_type, max_installments
                      from marts.mart_payment_reconciliation where reconciliation_status in ('overpaid', 'underpaid')""")
    out = {"question": "Among orders that do not reconcile, which differences are unusually large relative to the other exceptions?",
           "method": f"Tukey IQR fences (k={p.iqr_k}) on |payment difference| across exception orders only.", "exceptions": int(len(df))}
    if df.empty:
        return {**out, "note": "no exception orders"}
    f = S.iqr_fences(df["abs_payment_difference"], p.iqr_k)
    big = df[df["abs_payment_difference"] > f["upper"]].sort_values("abs_payment_difference", ascending=False)
    out.update(fences=f, outliers_above_upper_fence=int(len(big)),
               share_of_exception_abs_value_pct=round(100 * big["abs_payment_difference"].sum() / df["abs_payment_difference"].sum(), 2),
               top=_records(big, p.top_n),
               caveat="Large differences are leads for review, not errors. The cause is not in the data.")
    return out


def seller_cancellation_peer_test(conn, p: AnalysisParams) -> dict:
    df = _df(conn, "select seller_id, seller_state, n_orders, n_canceled, cancellation_rate_pct from marts.mart_seller_performance")
    res = S.peer_rate_test(df, "seller_state", "n_canceled", "n_orders", p.min_sample_orders, p.min_peers, p.fdr_q, p.shrink_weight)
    tested, flagged = res[res["tested"]], res[res["flagged"]].sort_values("p_value")
    return {"question": "Which sellers cancel more than their same-state peers beyond what chance and order volume explain?",
            "method": (f"Leave-one-out peer test: one-sided binomial p-value of the seller's canceled count against the pooled "
                       f"cancellation rate of the other sellers in its state, regularised as (k+0.5)/(n+1) so it is never exactly 0 (sellers with >= {p.min_sample_orders} orders; states with >= {p.min_peers} such sellers); "
                       f"Benjamini-Hochberg false-discovery control at q={p.fdr_q}."),
            "sellers_total": int(len(res)), "sellers_tested": int(len(tested)), "sellers_flagged": int(len(flagged)),
            "expected_false_flags_at_q": round(p.fdr_q * len(flagged), 2),
            "flagged": _records(flagged[["seller_id", "seller_state", "n_orders", "n_canceled", "peer_rate", "shrunk_rate", "p_value"]], p.top_n),
            "caveat": "A flag means 'unusually many cancellations for its size and peers', not seller fault. Untested sellers (small or in thin states) are NOT cleared."}


def category_freight_outliers(conn, p: AnalysisParams) -> dict:
    df = _df(conn, """select category_en, n_orders, freight_to_item_value_ratio from marts.mart_product_category_performance
                      where is_sufficient_sample and freight_to_item_value_ratio is not null""")
    f = S.iqr_fences(df["freight_to_item_value_ratio"], p.iqr_k)
    df["robust_z"] = S.robust_zscores(df["freight_to_item_value_ratio"].to_numpy(), floor=0.01)
    hi = df[(df["freight_to_item_value_ratio"] > f["upper"]) | (df["robust_z"] > p.robust_z_cutoff)].sort_values("freight_to_item_value_ratio", ascending=False)
    return {"question": "Which product categories carry unusually high freight relative to item value compared with other categories?",
            "method": f"Tukey fences (k={p.iqr_k}) OR robust z > {p.robust_z_cutoff} (MAD floor 0.01) on the freight-to-item-value ratio across categories with >= {p.min_sample_orders} orders.",
            "categories_tested": int(len(df)), "fences": f, "flagged": _records(hi, p.top_n),
            "caveat": "High where items are cheap; not necessarily where logistics are inefficient."}


def monthly_deviations(conn, p: AnalysisParams) -> dict:
    df = _df(conn, """with m as (select purchase_month, count(*) orders, count(*) filter (where is_canceled) canceled from staging.stg_orders group by 1),
                      r as (select purchase_month, count(*) reconcilable, count(*) filter (where reconciliation_status <> 'reconciled') exceptions
                            from marts.mart_payment_reconciliation where is_reconcilable group by 1)
                      select m.purchase_month, m.orders, m.canceled, r.reconcilable, r.exceptions from m left join r using (purchase_month) order by 1""")
    df["cancel_rate"] = df["canceled"] / df["orders"]
    df["exception_rate"] = df["exceptions"] / df["reconcilable"]
    df["is_edge"] = False
    df.loc[[df.index[0], df.index[-1]], "is_edge"] = True
    flags = []
    for metric in ("orders", "cancel_rate", "exception_rate"):
        t = S.trailing_baseline(df[metric].astype(float), p.baseline_window, p.baseline_min_periods)
        t["month"] = df["purchase_month"].astype(str)
        t["is_edge"] = df["is_edge"]
        t["orders"] = df["orders"]
        hit = t[(t["z"].abs() > p.baseline_z_cutoff) & ~t["is_edge"] & (t["orders"] >= p.min_sample_orders)]
        for _, r in hit.iterrows():
            flags.append({"metric": metric, "month": r["month"], "value": round(float(r["value"]), 5), "baseline_mean": round(float(r["baseline_mean"]), 5),
                          "baseline_std": round(float(r["baseline_std"]), 5), "z": round(float(r["z"]), 2), "orders_in_month": int(r["orders"])})
    return {"question": "Which months deviate sharply from the preceding months' level?",
            "method": f"z-score of each month against the mean/std of the preceding {p.baseline_window} months (at least {p.baseline_min_periods}; current month excluded), |z| > {p.baseline_z_cutoff}; "
                      f"first/last (sparse) months and months under {p.min_sample_orders} orders are not flagged.",
            "months_analysed": int(len(df)), "flagged": flags,
            "caveat": "A deviation is descriptive. Trailing-window z-scores react to ANY level shift (growth, seasonality, events); no cause is tested."}


def run_analysis(conn: psycopg.Connection, params: Optional[AnalysisParams] = None) -> dict:
    p = params or AnalysisParams()
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "evidence_class": "observed",
            "params": asdict(p),
            "analyses": {"payment_difference_outliers": payment_difference_outliers(conn, p),
                         "seller_cancellation_peer_test": seller_cancellation_peer_test(conn, p),
                         "category_freight_outliers": category_freight_outliers(conn, p),
                         "monthly_deviations": monthly_deviations(conn, p)}}


def to_markdown(rep: dict) -> str:
    out = ["# Statistical and peer-relative analysis (observed Olist data)", "", f"Generated: {rep['generated_at']}", "",
           "> Descriptive statistical flags only. An outlier is not an error, a flagged seller is not at fault, and nothing here estimates loss.", ""]
    for name, a in rep["analyses"].items():
        out += [f"## {name}", "", f"**Question:** {a['question']}", "", f"**Method:** {a['method']}", ""]
        for k, v in a.items():
            if k in ("question", "method", "caveat"):
                continue
            if isinstance(v, list):
                out.append(f"- **{k}** ({len(v)}):")
                out += [f"  - `{row}`" for row in v]
            else:
                out.append(f"- **{k}:** {v}")
        out += ["", f"_Caveat: {a.get('caveat', '')}_", ""]
    return "\n".join(out)
