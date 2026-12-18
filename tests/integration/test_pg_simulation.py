"""Detection rules and evaluation metrics checked against a HAND-BUILT ledger whose correct answers are known exactly."""
from datetime import date, timedelta

import pandas as pd
import pytest

from blackbox.simulation.config import SimConfig
from blackbox.simulation.db import load_ledger
from blackbox.simulation.detection import DetectionParams, run_rules
from blackbox.simulation.evaluation import evaluate_loaded
from blackbox.simulation.generator import Ledger, generate_ledger

pytestmark = pytest.mark.integration
CFG = SimConfig(seed=0, n_orders=1, start_date=date(2024, 1, 1), n_days=100, settlement_grace_days=3)
AS_OF = CFG.as_of_date  # 2024-04-12


def build_ledger() -> Ledger:
    orders, payments, settlements = [], [], []
    state = {"row": 0}

    def add(oid, cat, odate, list_c, rate, ratio, ship, paid, lag=2):
        disc = int(round(list_c * rate)); net = list_c - disc
        orders.append(dict(order_id=oid, order_date=odate, category=cat, channel="web", list_price=list_c, discount_rate=rate,
                           discount_amount=disc, net_amount=net, shipping_amount=ship, cost_amount=int(round(net * ratio)), status="paid"))
        amt = net + ship
        payments.append(dict(payment_id=f"PAY-{oid}", order_id=oid, amount=amt, paid_date=paid))
        if lag is not None:
            state["row"] += 1
            fee = amt // 50
            settlements.append(dict(settlement_row_id=state["row"], settlement_id=f"SET-{state['row']}", order_id=oid, gross_amount=amt,
                                    fee_amount=fee, net_amount=amt - fee, settled_date=paid + timedelta(days=lag)))

    jan5 = date(2024, 1, 5)
    add("O1", "A", jan5, 10000, 0.0, 0.6, 1000, jan5)    # eligible 11000
    add("O2", "A", jan5, 5000, 0.0, 0.6, 0, jan5)        # eligible 5000
    add("O3", "A", jan5, 8000, 0.0, 0.6, 500, jan5)      # eligible 8500
    add("O4", "A", jan5, 2000, 0.0, 0.6, 0, jan5)        # eligible 2000
    for i in range(20):
        add(f"F{i:02d}", "A", date(2024, 1, 10), 1000, 0.0, 0.6, 0, date(2024, 1, 10))
    add("L5", "A", date(2024, 2, 10), 1000, 0.0, 0.6, 0, date(2024, 2, 10), lag=None)   # long overdue, unsettled
    add("L6", "A", AS_OF - timedelta(days=1), 1000, 0.0, 0.6, 0, AS_OF - timedelta(days=1), lag=None)   # inside lag window
    add("L7", "A", AS_OF - timedelta(days=2), 1000, 0.0, 0.6, 0, AS_OF - timedelta(days=2), lag=None)   # exactly at cutoff
    add("L8", "A", AS_OF - timedelta(days=3), 1000, 0.0, 0.6, 0, AS_OF - timedelta(days=3), lag=None)   # one day past cutoff
    feb = date(2024, 2, 15)
    for i in range(30):                                   # category B peer cohort, one month
        add(f"B{i:02d}", "B", feb, 10000, (0.04, 0.05, 0.06)[i % 3], (0.50, 0.55, 0.60)[i % 3], 0, feb)
    add("B_HI", "B", feb, 10000, 0.60, 0.55, 0, feb)      # extreme discount
    add("B_COST", "B", feb, 10000, 0.05, 2.00, 0, feb)    # cost 2x net
    add("B_LOSS", "B", feb, 10000, 0.05, 1.10, 0, feb)    # LEGITIMATE-looking loss leader (cost 1.1x): peer rule WILL flag it
    s = pd.DataFrame(settlements)
    dup = s[s.order_id == "O1"].iloc[0].to_dict(); dup["settlement_row_id"] = 9001   # re-uses O1's settlement_id
    s = pd.concat([s, pd.DataFrame([dup])], ignore_index=True)
    d = lambda m, day: date(2024, m, day)
    refunds = pd.DataFrame([
        ("R1a", "O1", "O1-I1", 3000, d(2, 1), "x"), ("R1b", "O1", "O1-I1", 3000, d(2, 8), "x"), ("R1c", "O1", "O1-I1", 3000, d(2, 16), "x"),
        ("R2a", "O2", "O2-I1", 2000, d(2, 2), "x"), ("R2b", "O2", "O2-I2", 3001, d(2, 3), "x"),
        ("R3a", "O3", "O3-I1", 8502, d(2, 4), "x"),
        ("R4a", "O4", "O4-I1", 500, d(2, 3), "x"), ("R4b", "O4", "O4-I2", 500, d(2, 5), "x")],
        columns=["refund_id", "order_id", "item_ref", "refund_amount", "refund_date", "reason"])
    labels = pd.DataFrame([
        (1, "sim_refunds", "R1b", "duplicate_refund", 3000, ""), (2, "sim_refunds", "R1c", "duplicate_refund", 3000, ""),
        (3, "sim_refunds", "R3a", "refund_above_eligible", 2, ""), (4, "sim_orders", "L5", "missing_settlement", 1000, ""),
        (5, "sim_settlements", "9001", "duplicate_settlement_id", int(dup["net_amount"]), ""),
        (6, "sim_orders", "B_HI", "unusual_discount", 5500, ""), (7, "sim_orders", "B_COST", "implausible_cost", 14500, "")],
        columns=["label_id", "entity_table", "record_id", "anomaly_type", "injected_amount", "details"])
    return Ledger(pd.DataFrame(orders), pd.DataFrame(payments), s, refunds, labels, CFG)


@pytest.fixture
def loaded(conn):
    from blackbox.db import init_database
    init_database(conn)
    load_ledger(conn, build_ledger())
    return conn


def ids(results, rule):
    return set(results[rule].flagged.record_id)


def test_rules_flag_exactly_the_expected_records_including_boundaries(loaded):
    r = run_rules(loaded)
    assert ids(r, "duplicate_refund") == {"R1b", "R4b"}        # R1b is exactly 7 days after R1a; R1c is 8 days after R1b (not flagged); R4b is a legit look-alike
    assert ids(r, "refund_above_eligible") == {"R3a"}          # R2b is exactly AT the tolerance (not flagged); R3a is 2 cents over
    assert ids(r, "missing_settlement") == {"L5", "L8"}        # L7 exactly at the cutoff and L6 inside the window are NOT flagged
    assert ids(r, "duplicate_settlement_id") == {"9001"}       # the later row only, never the original
    assert ids(r, "unusual_discount") == {"B_HI"}
    assert ids(r, "implausible_cost") == {"B_COST", "B_LOSS"}  # known limitation: a legit loss-leader is statistically unusual too


def test_exposure_amounts_follow_the_documented_formulas(loaded):
    r = run_rules(loaded)
    exp = lambda rule: dict(zip(r[rule].flagged.record_id, r[rule].flagged.exposure_cents))
    assert exp("duplicate_refund")["R1b"] == 3000                 # amount of the repeated refund
    assert exp("refund_above_eligible")["R3a"] == 2               # 8502 - 8500
    assert exp("missing_settlement") == {"L5": 1000, "L8": 1000}  # gross receivable of the unsettled order
    o1 = build_ledger().settlements.query("settlement_row_id == 9001").iloc[0]
    assert exp("duplicate_settlement_id")["9001"] == int(o1.net_amount)
    # discount: (0.60 - peer median 0.05) * list 100.00 = 55.00 ; cost: (2.00 - median 0.55) * net 95.00 = 137.75
    assert exp("unusual_discount")["B_HI"] == 5500
    assert exp("implausible_cost")["B_COST"] == 13775


def test_item_ref_ablation_removes_the_legitimate_lookalike(loaded):
    r = run_rules(loaded, DetectionParams(dup_use_item_ref=True))
    assert ids(r, "duplicate_refund") == {"R1b"}


def test_window_parameter_is_respected(loaded):
    assert ids(run_rules(loaded, DetectionParams(dup_window_days=6)), "duplicate_refund") == {"R4b"}
    assert ids(run_rules(loaded, DetectionParams(dup_window_days=8)), "duplicate_refund") == {"R1b", "R1c", "R4b"}


def test_rules_never_read_the_label_table(loaded):
    loaded.execute("TRUNCATE simulation.sim_anomaly_labels")
    assert ids(run_rules(loaded), "refund_above_eligible") == {"R3a"}   # identical output with no labels at all


def test_evaluation_metrics_equal_hand_computed_confusion_matrices(loaded):
    ev = evaluate_loaded(loaded, run_rules(loaded))
    by = {x["rule"]: x for x in ev["rules"]}
    d = by["duplicate_refund"]       # flagged {R1b,R4b}, positives {R1b,R1c}; universe 8 refunds
    assert (d["tp"], d["fp"], d["fn"], d["tn"]) == (1, 1, 1, 8 - 3)
    assert d["precision"] == pytest.approx(0.5) and d["recall"] == pytest.approx(0.5) and d["f1"] == pytest.approx(0.5)
    assert d["fpr"] == pytest.approx(1 / 6)
    o = by["refund_above_eligible"]
    assert (o["tp"], o["fp"], o["fn"]) == (1, 0, 0) and o["precision"] == 1 and o["recall"] == 1 and o["fpr"] == 0
    m = by["missing_settlement"]     # flagged {L5,L8}, positive {L5}
    n_paid = loaded.execute("select count(*) from simulation.sim_orders where status = 'paid'").fetchone()[0]
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 0, n_paid - 2)
    c = by["implausible_cost"]       # flagged {B_COST,B_LOSS}, positive {B_COST}
    assert (c["tp"], c["fp"]) == (1, 1) and c["precision"] == pytest.approx(0.5)
    assert by["duplicate_settlement_id"]["f1"] == 1.0
    ov = ev["overall"]               # refunds: tp2 fp1 fn1 ; settlements: tp1 ; orders: tp3 fp2 fn0
    assert (ov["tp"], ov["fp"], ov["fn"]) == (6, 3, 1)
    assert ov["precision"] == pytest.approx(6 / 9) and ov["recall"] == pytest.approx(6 / 7)
    assert ov["records_flagged_by_more_than_one_rule"] == 0


def test_exposure_is_counted_once_per_record_and_split_true_vs_false(loaded):
    ev = evaluate_loaded(loaded, run_rules(loaded))
    e = ev["exposure_cents"]
    # false-alarm exposure = R4b (500) + L8 (1000) + B_LOSS ((1.10-0.55)*95.00 = 52.25 -> 5225)
    assert e["detected_on_false_records"] == 500 + 1000 + 5225
    assert e["apparent_total_detected"] == e["detected_on_true_records"] + e["detected_on_false_records"]


def test_overlapping_flags_are_not_double_counted(loaded):
    """A refund flagged by BOTH the duplicate rule and the over-eligible rule must add its exposure only once."""
    loaded.execute("INSERT INTO simulation.sim_refunds VALUES ('R9a','O4','O4-I9',1500,'2024-02-10','x'),('R9b','O4','O4-I9',1500,'2024-02-11','x')")
    r = run_rules(loaded)
    assert "R9b" in ids(r, "duplicate_refund") and "R9b" in ids(r, "refund_above_eligible")   # eligible 2000: 500+500+1500+1500 > 2000
    ev = evaluate_loaded(loaded, r)
    assert ev["overall"]["records_flagged_by_more_than_one_rule"] >= 1
    both_ids = ids(r, "duplicate_refund") & ids(r, "refund_above_eligible")
    naive = sum(int(x.flagged.exposure_cents.sum()) for x in r.values())          # adds a doubly-flagged record twice
    second_rule_share = sum(int(r["refund_above_eligible"].flagged.set_index("record_id").exposure_cents[i]) for i in both_ids)
    assert second_rule_share > 0
    assert ev["exposure_cents"]["apparent_total_detected"] == naive - second_rule_share   # counted once, under the first rule


def test_generated_ledger_loads_and_round_trips_exactly(loaded):
    ledger = generate_ledger(SimConfig(seed=3, n_orders=1500))
    load_ledger(loaded, ledger)
    assert loaded.execute("select count(*) from simulation.sim_orders").fetchone()[0] == 1500
    db_total = loaded.execute("select (sum(net_amount + shipping_amount) * 100)::bigint from simulation.sim_orders where status = 'paid'").fetchone()[0]
    py_total = int(ledger.orders.query("status == 'paid'").eval("net_amount + shipping_amount").sum())
    assert db_total == py_total                                    # exact: integer cents survive the NUMERIC(12,2) round trip
    assert loaded.execute("select value from simulation.sim_run_metadata where key = 'seed'").fetchone()[0] == "3"
    assert "SYNTHETIC" in loaded.execute("select obj_description('simulation.sim_orders'::regclass)").fetchone()[0]
