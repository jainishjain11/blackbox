from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from blackbox.simulation.config import ANOMALY_TYPES, SimConfig
from blackbox.simulation.generator import cents_str, generate_ledger

CFG = SimConfig(seed=7, n_orders=4000)


@pytest.fixture(scope="module")
def ledger():
    return generate_ledger(CFG)


def test_generation_is_deterministic_per_seed():
    a, b = generate_ledger(CFG), generate_ledger(CFG)
    for name in ("orders", "payments", "settlements", "refunds", "labels"):
        pd.testing.assert_frame_equal(getattr(a, name), getattr(b, name))
    c = generate_ledger(CFG.with_(seed=8))
    assert not a.orders["list_price"].equals(c.orders["list_price"])


def test_injected_counts_match_configuration_exactly(ledger):
    got = ledger.labels.groupby("anomaly_type").size().to_dict()
    assert got == {t: CFG.injection_count(t) for t in ANOMALY_TYPES}
    assert all(CFG.injection_count(t) > 0 for t in ANOMALY_TYPES)


def test_money_is_integer_cents_and_internally_consistent(ledger):
    o = ledger.orders
    assert all(pd.api.types.is_integer_dtype(o[c]) for c in ("list_price", "discount_amount", "net_amount", "shipping_amount", "cost_amount"))
    assert (o["net_amount"] == o["list_price"] - o["discount_amount"]).all()
    assert (o["discount_amount"] == np.rint(o["list_price"] * o["discount_rate"]).astype(int)).all()
    paid = o[o.status == "paid"].set_index("order_id")
    pay = ledger.payments.set_index("order_id")
    assert set(pay.index) == set(paid.index)
    assert (pay["amount"] == paid.loc[pay.index, "net_amount"] + paid.loc[pay.index, "shipping_amount"]).all()


def test_cancelled_orders_have_no_money_movements(ledger):
    cancelled = set(ledger.orders.loc[ledger.orders.status == "cancelled", "order_id"])
    assert cancelled
    for df in (ledger.payments, ledger.settlements, ledger.refunds):
        assert not (set(df["order_id"]) & cancelled)
    assert (ledger.orders.loc[ledger.orders.status == "cancelled", "shipping_amount"] == 0).all()


def test_no_event_is_dated_after_the_snapshot(ledger):
    as_of = CFG.as_of_date
    assert (ledger.settlements["settled_date"] <= as_of).all()
    assert (ledger.refunds["refund_date"] <= as_of).all()


def test_labels_reference_real_records_and_are_unique(ledger):
    lab = ledger.labels
    assert lab.duplicated(["entity_table", "record_id"]).sum() == 0
    ids = {"sim_orders": set(ledger.orders.order_id), "sim_refunds": set(ledger.refunds.refund_id),
           "sim_settlements": set(ledger.settlements.settlement_row_id.astype(str))}
    for e, rid in zip(lab.entity_table, lab.record_id):
        assert rid in ids[e], (e, rid)


def _order_of(ledger, row):
    if row.entity_table == "sim_orders":
        return row.record_id
    if row.entity_table == "sim_refunds":
        return ledger.refunds.set_index("refund_id").at[row.record_id, "order_id"]
    return ledger.settlements.set_index(ledger.settlements.settlement_row_id.astype(str)).at[row.record_id, "order_id"]


def test_each_order_carries_at_most_one_injected_anomaly(ledger):
    orders = [_order_of(ledger, r) for r in ledger.labels.itertuples()]
    assert len(orders) == len(set(orders)), "anomaly sets must be disjoint"


def test_ground_truth_exposure_equals_defining_formula(ledger):
    lab = ledger.labels
    ref = ledger.refunds.set_index("refund_id")
    elig = ledger.orders.set_index("order_id").eval("net_amount + shipping_amount")
    pay = ledger.payments.set_index("order_id")["amount"]
    sett = ledger.settlements.set_index(ledger.settlements.settlement_row_id.astype(str))
    for r in lab.itertuples():
        if r.anomaly_type == "duplicate_refund":
            assert r.injected_amount == ref.at[r.record_id, "refund_amount"]
        elif r.anomaly_type == "refund_above_eligible":
            assert r.injected_amount == ref.at[r.record_id, "refund_amount"] - elig[ref.at[r.record_id, "order_id"]] > 0
        elif r.anomaly_type == "missing_settlement":
            assert r.injected_amount == pay[r.record_id]
            assert r.record_id not in set(ledger.settlements.order_id)          # the settlement really is gone
        elif r.anomaly_type == "duplicate_settlement_id":
            assert r.injected_amount == sett.at[r.record_id, "net_amount"]
        else:
            assert r.injected_amount > 0


def test_duplicate_refunds_copy_an_existing_refund_and_stay_within_eligibility(ledger):
    dups = ledger.labels[ledger.labels.anomaly_type == "duplicate_refund"].record_id
    ref = ledger.refunds.set_index("refund_id")
    elig = ledger.orders.set_index("order_id").eval("net_amount + shipping_amount")
    for rid in dups:
        r = ref.loc[rid]
        same = ledger.refunds[(ledger.refunds.order_id == r.order_id) & (ledger.refunds.refund_amount == r.refund_amount)]
        assert len(same) == 2
        assert ledger.refunds[ledger.refunds.order_id == r.order_id].refund_amount.sum() <= elig[r.order_id]


def test_clean_ledger_never_over_refunds_and_never_reuses_settlement_ids():
    clean = generate_ledger(CFG.with_(anomaly_rate_scale=0.0))
    assert clean.labels.empty
    elig = clean.orders.set_index("order_id").eval("net_amount + shipping_amount")
    totals = clean.refunds.groupby("order_id").refund_amount.sum()
    assert (totals <= elig.reindex(totals.index)).all()
    assert clean.settlements.settlement_id.is_unique


def test_missing_settlement_only_targets_orders_clearly_overdue(ledger):
    ids = ledger.labels[ledger.labels.anomaly_type == "missing_settlement"].record_id
    paid = ledger.payments.set_index("order_id").paid_date
    assert all(paid[i] <= CFG.as_of_date - timedelta(days=20) for i in ids)


def test_severity_scales_injected_discount_toward_normal():
    mean = lambda s: generate_ledger(CFG.with_(injection_severity=s)).labels.query("anomaly_type == 'unusual_discount'").injected_amount.mean()
    assert mean(0.0) == 0 and mean(0.5) < mean(1.0)


def test_cents_str():
    assert cents_str(0) == "0.00" and cents_str(5) == "0.05" and cents_str(12345) == "123.45" and cents_str(-250) == "-2.50"
    assert cents_str(np.int64(1999)) == "19.99"
