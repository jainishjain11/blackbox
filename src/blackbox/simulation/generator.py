"""Generate a CLEAN synthetic ledger, then inject controlled anomalies with ground-truth labels.

All money is integer CENTS internally. Every random draw comes from one numpy Generator seeded by the config,
so a (config, seed) pair always yields byte-identical data.

Tables (DataFrames; money columns are integer cents until `to_db_frames`):
  orders      order_id, order_date, category, channel, list_price, discount_rate, discount_amount, net_amount,
              shipping_amount, cost_amount, status                 (status: paid | cancelled)
  payments    payment_id, order_id, amount, paid_date              (amount = net + shipping)
  settlements settlement_row_id, settlement_id, order_id, gross_amount, fee_amount, net_amount, settled_date
  refunds     refund_id, order_id, item_ref, refund_amount, refund_date, reason
  labels      label_id, entity_table, record_id, anomaly_type, injected_amount, details
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

import numpy as np
import pandas as pd

from blackbox.simulation.config import (CATEGORIES, CATEGORY_COST_RATIO, CATEGORY_DISCOUNT, CATEGORY_PRICE,
                                        CATEGORY_WEIGHTS, CHANNELS, PROMO_MONTH, SHIPPING_CENTS, SimConfig)

REASONS = ("damaged", "not_as_described", "changed_mind", "late_delivery")


@dataclass
class Ledger:
    orders: pd.DataFrame
    payments: pd.DataFrame
    settlements: pd.DataFrame
    refunds: pd.DataFrame
    labels: pd.DataFrame
    config: SimConfig

    def eligible_cents(self) -> pd.Series:
        o = self.orders
        return pd.Series(o["net_amount"] + o["shipping_amount"], index=o["order_id"])


def _cents(x: np.ndarray) -> np.ndarray:
    return np.rint(x).astype(np.int64)


def generate_orders(cfg: SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    n = cfg.n_orders
    cat_idx = rng.choice(len(CATEGORIES), n, p=np.asarray(CATEGORY_WEIGHTS) / sum(CATEGORY_WEIGHTS))
    cats = np.asarray(CATEGORIES)[cat_idx]
    day = rng.integers(0, cfg.n_days, n)
    order_date = pd.to_datetime(cfg.start_date) + pd.to_timedelta(day, unit="D")
    month = order_date.month.to_numpy()
    price_med = np.array([CATEGORY_PRICE[c] for c in cats])
    list_cents = np.clip(_cents(100 * price_med * np.exp(rng.normal(0, 0.55, n))), 500, 2_000_000)

    disc_med = np.array([CATEGORY_DISCOUNT[c] for c in cats]) * np.where(month == PROMO_MONTH, 2.0, 1.0)
    rate = np.clip(disc_med * np.exp(rng.normal(0, 0.45, n)), 0.0, 0.30)
    clearance = rng.random(n) < cfg.legit_clearance_rate * cfg.confuser_scale          # LEGIT look-alike: high discount
    rate = np.where(clearance, rng.uniform(0.30, 0.45, n), rate)
    rate = np.round(rate, 4)
    disc_cents = _cents(list_cents * rate)
    net_cents = list_cents - disc_cents

    cost_med = np.array([CATEGORY_COST_RATIO[c] for c in cats])
    ratio = np.clip(rng.normal(cost_med, 0.05), 0.25, 0.95)
    loss_leader = rng.random(n) < cfg.legit_loss_leader_rate * cfg.confuser_scale      # LEGIT look-alike: negative margin
    ratio = np.where(loss_leader, rng.uniform(1.00, 1.25, n), ratio)
    cost_cents = _cents(net_cents * ratio)

    ship = np.asarray(SHIPPING_CENTS)[rng.choice(len(SHIPPING_CENTS), n, p=[0.35, 0.25, 0.25, 0.15])]
    status = np.where(rng.random(n) < cfg.cancel_rate, "cancelled", "paid")
    return pd.DataFrame({
        "order_id": [f"SIM-{i:07d}" for i in range(1, n + 1)],
        "order_date": order_date.date, "category": cats, "channel": np.asarray(CHANNELS)[rng.integers(0, len(CHANNELS), n)],
        "list_price": list_cents, "discount_rate": rate, "discount_amount": disc_cents, "net_amount": net_cents,
        "shipping_amount": np.where(status == "paid", ship, 0), "cost_amount": cost_cents, "status": status,
    })


def _label(rows: list, entity: str, record_id: str, atype: str, amount_cents: int, details: str) -> None:
    rows.append({"entity_table": entity, "record_id": record_id, "anomaly_type": atype,
                 "injected_amount": int(amount_cents), "details": details})


def inject_order_anomalies(orders: pd.DataFrame, cfg: SimConfig, rng: np.random.Generator, labels: list) -> set:
    """unusual_discount and implausible_cost modify order values BEFORE payments/refunds are derived."""
    used: set = set()
    paid_idx = orders.index[orders["status"] == "paid"].to_numpy()
    paid_idx = rng.permutation(paid_idx)
    cursor = 0
    k = cfg.injection_count("unusual_discount")
    for i in paid_idx[cursor:cursor + k]:
        old_disc = int(orders.at[i, "discount_amount"]); lp = int(orders.at[i, "list_price"])
        old_rate = float(orders.at[i, "discount_rate"])
        new_rate = round(cfg.injection_severity * float(rng.uniform(0.55, 0.85)) + (1 - cfg.injection_severity) * old_rate, 4)
        new_disc = int(np.rint(lp * new_rate))
        orders.at[i, "discount_rate"], orders.at[i, "discount_amount"], orders.at[i, "net_amount"] = new_rate, new_disc, lp - new_disc
        orders.at[i, "cost_amount"] = int(np.rint((lp - new_disc) * rng.uniform(0.4, 0.8)))   # keep cost sensible vs the new net
        _label(labels, "sim_orders", orders.at[i, "order_id"], "unusual_discount", new_disc - old_disc,
               f"discount_rate {orders.at[i, 'discount_rate']}")
        used.add(orders.at[i, "order_id"])
    cursor += k
    k = cfg.injection_count("implausible_cost")
    for i in paid_idx[cursor:cursor + k]:
        old_cost, net = int(orders.at[i, "cost_amount"]), int(orders.at[i, "net_amount"])
        old_ratio = old_cost / max(net, 1)
        new_cost = int(np.rint(net * (cfg.injection_severity * rng.uniform(1.5, 4.0) + (1 - cfg.injection_severity) * old_ratio)))
        orders.at[i, "cost_amount"] = new_cost
        _label(labels, "sim_orders", orders.at[i, "order_id"], "implausible_cost", new_cost - old_cost, f"cost/net={new_cost / max(net, 1):.2f}")
        used.add(orders.at[i, "order_id"])
    return used


def derive_ledger(orders: pd.DataFrame, cfg: SimConfig, rng: np.random.Generator) -> tuple:
    paid = orders[orders["status"] == "paid"].reset_index(drop=True)
    n = len(paid)
    od = pd.to_datetime(paid["order_date"])
    paid_date = (od + pd.to_timedelta(rng.integers(0, 2, n), unit="D")).dt.date
    charged = (paid["net_amount"] + paid["shipping_amount"]).to_numpy()
    payments = pd.DataFrame({"payment_id": [f"PAY-{i:07d}" for i in range(1, n + 1)], "order_id": paid["order_id"],
                             "amount": charged, "paid_date": paid_date})
    # settlements: lag = 1 + Poisson(2), plus a slow tail for ~5% (LEGIT late settlements)
    lag = 1 + rng.poisson(2.0, n) + np.where(rng.random(n) < 0.05, rng.integers(4, 11, n), 0)
    settled = (pd.to_datetime(payments["paid_date"]) + pd.to_timedelta(lag, unit="D")).dt.date
    fee = _cents(charged * rng.uniform(0.025, 0.035, n))
    settlements = pd.DataFrame({"settlement_row_id": np.arange(1, n + 1), "settlement_id": [f"SET-{i:07d}" for i in range(1, n + 1)],
                                "order_id": paid["order_id"], "gross_amount": charged, "fee_amount": fee,
                                "net_amount": charged - fee, "settled_date": settled})
    settlements = settlements[settlements["settled_date"] <= cfg.as_of_date].reset_index(drop=True)  # not yet settled at snapshot = legit gap

    refunds = []
    rid = 0
    for i in np.nonzero(rng.random(n) < cfg.refund_rate)[0]:
        oid, net, ship = paid.at[i, "order_id"], int(paid.at[i, "net_amount"]), int(paid.at[i, "shipping_amount"])
        base_date = payments.at[i, "paid_date"]
        def mk(amount, item, offset):
            nonlocal rid
            rid += 1
            d = base_date + timedelta(days=int(offset))
            if d <= cfg.as_of_date:
                refunds.append({"refund_id": f"REF-{rid:07d}", "order_id": oid, "item_ref": f"{oid}-I{item}",
                                "refund_amount": int(amount), "refund_date": d, "reason": REASONS[rng.integers(0, len(REASONS))]})
        u = rng.random()
        if u < 0.30:                                   # full refund (net, optionally with shipping)
            mk(net + (ship if rng.random() < 0.5 else 0), 1, rng.integers(2, 26))
        elif u < 0.94:                                 # one partial refund (<= 45% of net so a later duplicate stays within eligibility)
            mk(np.rint(net * rng.uniform(0.10, 0.45)), 1, rng.integers(2, 26))
        else:                                          # two legitimate partial refunds on different items
            a = int(np.rint(net * rng.uniform(0.10, 0.40)))
            b = a if rng.random() < cfg.legit_same_amount_refund_share * cfg.confuser_scale else int(np.rint(net * rng.uniform(0.10, 0.40)))
            mk(a, 1, rng.integers(2, 12)); mk(b, 2, rng.integers(12, 26))   # LEGIT look-alike when a == b
    refunds = pd.DataFrame(refunds, columns=["refund_id", "order_id", "item_ref", "refund_amount", "refund_date", "reason"])
    return payments, settlements, refunds


def inject_ledger_anomalies(orders, payments, settlements, refunds, cfg, rng, labels: list, used: set) -> tuple:
    eligible = dict(zip(orders["order_id"], orders["net_amount"] + orders["shipping_amount"]))
    paid_ids = [o for o in payments["order_id"] if o not in used]
    paid_ids = list(rng.permutation(paid_ids))
    refund_orders = set(refunds["order_id"])
    new_refunds, new_settle = [], []
    next_ref = len(refunds) + 1_000_000
    next_row = int(settlements["settlement_row_id"].max()) + 1 if len(settlements) else 1

    # --- duplicate_refund: copy a single partial refund (2x amount still within eligibility), delayed 0-10 days
    counts = refunds.groupby("order_id").size()
    cand = refunds[(refunds["order_id"].map(counts) == 1) & (~refunds["order_id"].isin(used))
                   & (refunds["refund_amount"] * 2 <= refunds["order_id"].map(eligible))]
    cand = cand.iloc[rng.permutation(len(cand))]
    for _, r in cand.head(cfg.injection_count("duplicate_refund")).iterrows():
        next_ref += 1
        delay = int(rng.integers(0, 11))
        d = r["refund_date"] + timedelta(days=delay)
        if d > cfg.as_of_date:
            d = cfg.as_of_date
        new_refunds.append({"refund_id": f"REF-D{next_ref}", "order_id": r["order_id"], "item_ref": r["item_ref"],
                            "refund_amount": int(r["refund_amount"]), "refund_date": d, "reason": r["reason"]})
        _label(labels, "sim_refunds", f"REF-D{next_ref}", "duplicate_refund", int(r["refund_amount"]), f"copy of {r['refund_id']} after {delay} days")
        used.add(r["order_id"])

    # --- refund_above_eligible: orders without any refund; refund exceeds eligible by 5-80%
    pool = [o for o in paid_ids if o not in used and o not in refund_orders]
    pdate = dict(zip(payments["order_id"], payments["paid_date"]))
    for oid in pool[:cfg.injection_count("refund_above_eligible")]:
        el = int(eligible[oid]); amt = int(np.rint(el * (1 + cfg.injection_severity * rng.uniform(0.05, 0.80))))
        next_ref += 1
        d = min(pdate[oid] + timedelta(days=int(rng.integers(2, 20))), cfg.as_of_date)
        new_refunds.append({"refund_id": f"REF-X{next_ref}", "order_id": oid, "item_ref": f"{oid}-I1", "refund_amount": amt,
                            "refund_date": d, "reason": REASONS[rng.integers(0, len(REASONS))]})
        _label(labels, "sim_refunds", f"REF-X{next_ref}", "refund_above_eligible", amt - el, f"refund {amt} vs eligible {el}")
        used.add(oid)

    # --- missing_settlement: settlement removed for orders paid long enough ago to be clearly overdue
    due = settlements["order_id"].map(pdate).map(lambda d: d <= cfg.as_of_date - timedelta(days=20))
    cand_orders = [o for o in settlements.loc[due & ~settlements["order_id"].isin(used), "order_id"]]
    cand_orders = list(rng.permutation(cand_orders))
    drop = set(cand_orders[:cfg.injection_count("missing_settlement")])
    gross = dict(zip(payments["order_id"], payments["amount"]))
    for oid in drop:
        _label(labels, "sim_orders", oid, "missing_settlement", int(gross[oid]), "settlement row removed")
        used.add(oid)
    settlements = settlements[~settlements["order_id"].isin(drop)].reset_index(drop=True)

    # --- duplicate_settlement_id: a second row re-using an existing settlement_id (same order and amounts)
    keep = settlements[~settlements["order_id"].isin(used)]
    keep = keep.iloc[rng.permutation(len(keep))]
    for _, s in keep.head(cfg.injection_count("duplicate_settlement_id")).iterrows():
        row = dict(s); row["settlement_row_id"] = next_row; next_row += 1
        row["settled_date"] = min(s["settled_date"] + timedelta(days=int(rng.integers(0, 4))), cfg.as_of_date)
        new_settle.append(row)
        _label(labels, "sim_settlements", str(row["settlement_row_id"]), "duplicate_settlement_id", int(s["net_amount"]),
               f"repeats settlement_id {s['settlement_id']}")
        used.add(s["order_id"])

    if new_refunds:
        refunds = pd.concat([refunds, pd.DataFrame(new_refunds)], ignore_index=True)
    if new_settle:
        settlements = pd.concat([settlements, pd.DataFrame(new_settle)], ignore_index=True)
    return settlements, refunds


def generate_ledger(cfg: Optional[SimConfig] = None) -> Ledger:
    cfg = cfg or SimConfig()
    rng = np.random.default_rng(cfg.seed)
    orders = generate_orders(cfg, rng)
    labels: list = []
    used = inject_order_anomalies(orders, cfg, rng, labels)
    payments, settlements, refunds = derive_ledger(orders, cfg, rng)
    settlements, refunds = inject_ledger_anomalies(orders, payments, settlements, refunds, cfg, rng, labels, used)
    lab = pd.DataFrame(labels, columns=["entity_table", "record_id", "anomaly_type", "injected_amount", "details"])
    lab.insert(0, "label_id", np.arange(1, len(lab) + 1))
    return Ledger(orders, payments, settlements, refunds, lab, cfg)


def cents_str(c) -> str:
    c = int(c)
    sign = "-" if c < 0 else ""
    return f"{sign}{abs(c) // 100}.{abs(c) % 100:02d}"
