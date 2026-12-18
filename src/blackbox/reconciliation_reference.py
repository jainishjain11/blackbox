"""Independent reference implementation of the payment reconciliation (CSV -> Python Decimal).

Shares NO code with the dbt models: it reads the source CSVs directly, uses exact Decimal arithmetic (never floats) and
re-derives, per order, expected_amount = SUM(price + freight_value), total_paid = SUM(payment_value) and the status.
`compare_with_db` checks the dbt result against it to the centavo.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Optional

import psycopg

ZERO = Decimal("0")


def _read(path: Path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        yield from csv.DictReader(fh)


def reference_reconciliation(data_dir: Path, tolerance: Decimal = Decimal("0.01")) -> dict:
    expected, has_items = defaultdict(lambda: ZERO), set()
    for r in _read(data_dir / "olist_order_items_dataset.csv"):
        expected[r["order_id"]] += Decimal(r["price"]) + Decimal(r["freight_value"])
        has_items.add(r["order_id"])
    paid, has_pay = defaultdict(lambda: ZERO), set()
    for r in _read(data_dir / "olist_order_payments_dataset.csv"):
        paid[r["order_id"]] += Decimal(r["payment_value"])
        has_pay.add(r["order_id"])
    counts = defaultdict(int)
    amounts = {"overpaid": ZERO, "underpaid": ZERO, "payment_without_items": ZERO, "items_without_payment": ZERO}
    net_diff = ZERO
    n = 0
    for r in _read(data_dir / "olist_orders_dataset.csv"):
        n += 1
        oid = r["order_id"]
        i, p = oid in has_items, oid in has_pay
        if not i and not p:
            st = "no_items_no_payments"
        elif not i:
            st = "payment_without_items"; amounts[st] += paid[oid]
        elif not p:
            st = "items_without_payment"; amounts[st] += expected[oid]
        else:
            diff = paid[oid] - expected[oid]
            if abs(diff) <= tolerance:
                st = "reconciled"
            elif diff > 0:
                st = "overpaid"; amounts[st] += diff
            else:
                st = "underpaid"; amounts[st] += -diff
            net_diff += diff if st != "reconciled" else ZERO
        counts[st] += 1
    return {"orders": n, "status_counts": dict(counts), "amounts": {k: str(v) for k, v in amounts.items()},
            "total_paid": str(sum(paid.values(), ZERO)), "total_expected": str(sum(expected.values(), ZERO)),
            "net_difference_beyond_tolerance": str(net_diff)}


def db_reconciliation(conn: psycopg.Connection) -> dict:
    counts = dict(conn.execute("select reconciliation_status, count(*) from intermediate.int_order_reconciliation group by 1").fetchall())
    q = lambda sql: str(conn.execute(sql).fetchone()[0] or ZERO)
    t = "intermediate.int_order_reconciliation"
    return {"orders": sum(counts.values()), "status_counts": counts,
            "amounts": {"overpaid": q(f"select sum(payment_difference) from {t} where reconciliation_status='overpaid'"),
                        "underpaid": q(f"select sum(-payment_difference) from {t} where reconciliation_status='underpaid'"),
                        "payment_without_items": q(f"select sum(total_paid) from {t} where reconciliation_status='payment_without_items'"),
                        "items_without_payment": q(f"select sum(expected_amount) from {t} where reconciliation_status='items_without_payment'")},
            "total_paid": q("select sum(payment_value) from staging.stg_order_payments"),
            "total_expected": q("select sum(item_total) from staging.stg_order_items"),
            "net_difference_beyond_tolerance": q(f"select sum(payment_difference) from {t} where reconciliation_status in ('overpaid','underpaid')")}


def compare(reference: dict, db: dict) -> list:
    """Return human-readable mismatches (empty list = exact agreement, compared as Decimals)."""
    out = []
    if reference["orders"] != db["orders"]:
        out.append(f"orders: reference {reference['orders']} vs dbt {db['orders']}")
    for st in sorted(set(reference["status_counts"]) | set(db["status_counts"])):
        a, b = reference["status_counts"].get(st, 0), db["status_counts"].get(st, 0)
        if a != b:
            out.append(f"status {st}: reference {a} vs dbt {b}")
    for k in ("total_paid", "total_expected", "net_difference_beyond_tolerance"):
        if Decimal(reference[k]) != Decimal(db[k]):
            out.append(f"{k}: reference {reference[k]} vs dbt {db[k]}")
    for k in reference["amounts"]:
        if Decimal(reference["amounts"][k]) != Decimal(db["amounts"][k]):
            out.append(f"amount {k}: reference {reference['amounts'][k]} vs dbt {db['amounts'][k]}")
    return out
