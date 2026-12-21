"""Build the whole dbt project on the synthetic fixtures (answers known by construction) and check the results."""
import dataclasses
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from blackbox.db import connect, init_database
from blackbox.ddl import SCHEMAS
from blackbox.ingestion import ingest_all
from blackbox.investigations import discover, run_all
from blackbox.reconciliation_reference import compare, db_reconciliation, reference_reconciliation

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "olist_mini"
DBT = shutil.which("dbt") or str(Path(sys.executable).parent / "dbt")


@pytest.fixture(scope="module")
def built(pg_settings, tmp_path_factory):
    if not Path(DBT).exists():
        pytest.skip("dbt is not installed in this environment")
    conn = connect(pg_settings.db)
    conn.autocommit = True
    for schema in SCHEMAS:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    assert ingest_all(dataclasses.replace(pg_settings, data_dir=FIXTURES)).ok
    d = pg_settings.db
    env = {**os.environ, "POSTGRES_HOST": d.host, "POSTGRES_PORT": str(d.port), "POSTGRES_USER": d.user,
           "POSTGRES_PASSWORD": d.password, "POSTGRES_DB": d.dbname}
    tmp = tmp_path_factory.mktemp("dbt")
    proc = subprocess.run([DBT, "build", "--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt"),
                           "--target-path", str(tmp / "target"), "--log-path", str(tmp / "logs"),
                           "--exclude", "tag:simulation", "--no-use-colors"], env=env, capture_output=True, text=True, timeout=280)
    yield conn, proc
    conn.close()


def q(conn, sql):
    return conn.execute(sql).fetchall()


def test_dbt_build_succeeds_with_no_errors(built):
    _, proc = built
    summary = [l for l in proc.stdout.splitlines() if "Done." in l]
    assert proc.returncode == 0, proc.stdout[-3000:]
    assert summary and "ERROR=0" in summary[0], summary


def test_reconciliation_statuses_match_the_designed_fixture(built):
    conn, _ = built
    rows = {r[0]: r[1:] for r in q(conn, "select order_id, reconciliation_status, expected_amount, total_paid, payment_difference "
                                          "from intermediate.int_order_reconciliation")}
    assert rows["o001"][0] == "reconciled" and str(rows["o001"][1]) == "165.00" and str(rows["o001"][2]) == "165.00"   # 2 items x 2 payments: NOT 330
    assert rows["o002"][0] == "reconciled" and rows["o003"][0] == "reconciled"
    assert rows["o004"][0] == "items_without_payment" and str(rows["o004"][1]) == "53.00" and rows["o004"][2] is None
    assert rows["o005"][0] == "no_items_no_payments"
    assert all(v[3] is None for k, v in rows.items() if k in ("o004", "o005")), "non-comparable orders carry no difference"


def test_no_fanout_in_totals(built):
    conn, _ = built
    paid, expected = q(conn, "select sum(total_paid), sum(expected_amount) from intermediate.int_order_reconciliation")[0]
    assert str(paid) == "295.50" and str(expected) == "348.50"
    assert str(q(conn, "select sum(payment_value) from staging.stg_order_payments")[0][0]) == "295.50"


def test_exposure_mart_separates_observed_from_estimate(built):
    conn, _ = built
    m = {r[0]: r[1:] for r in q(conn, "select exposure_type, additive_group, n_orders, amount_brl from marts.mart_olist_exposure_summary")}
    assert m["items_without_payment_record"][1] == 1 and str(m["items_without_payment_record"][2]) == "53.00"
    assert m["overpaid_gap"][1] == 0 and m["underpaid_gap"][1] == 0 and m["payment_without_item_evidence"][1] == 0
    est = [k for k, v in m.items() if v[0] == "estimate_non_additive"]
    assert len(est) == 1 and m[est[0]][1] == 1 and str(m[est[0]][2]) == "53.00"   # o004 is canceled and has items
    assert sum(1 for v in m.values() if v[0] == "observed_reconciliation") == 4


def test_independent_decimal_implementation_agrees_with_dbt(built):
    conn, _ = built
    assert compare(reference_reconciliation(FIXTURES), db_reconciliation(conn)) == []


def test_reviews_and_delivery_logic(built):
    conn, _ = built
    n_rev = dict(q(conn, "select order_id, n_reviews from intermediate.int_order_review_summary"))
    assert n_rev == {"o001": 1, "o002": 1, "o003": 1}
    d = {r[0]: r[1:] for r in q(conn, "select order_id, on_time_eligible, is_late, delay_days from intermediate.int_order_delivery")}
    assert d["o001"] == (True, False, -10) and d["o002"] == (True, False, -7)      # delivered 2017-01-10 vs est. 01-20; 02-08 vs 02-15
    assert d["o003"][0] is False and d["o003"][1] is None                           # shipped, never delivered: not eligible


def test_product_category_fallbacks(built):
    conn, _ = built
    cats = dict(q(conn, "select product_id, category_en from staging.stg_products"))
    assert cats == {"p001": "health_beauty", "p002": "computers_accessories", "p003": "unknown_category"}


def test_investigations_run_cleanly_and_simulation_ones_skip(built):
    conn, _ = built
    results = run_all(conn, discover(ROOT / "sql" / "investigations"))
    by = {r.id: r for r in results}
    assert len(results) == 29
    errors = {i: r.message for i, r in by.items() if r.status == "ERROR"}
    assert errors == {}, errors
    sim = [i for i in by if i.startswith("08_")]
    assert len(sim) == 3 and all(by[i].status == "SKIPPED" for i in sim)
    assert by["03_01_reconciliation_status_summary"].row_count == 3   # fixture has 3 distinct statuses: reconciled, items_without_payment, no_items_no_payments
    assert by["07_03_days_between_purchases"].row_count == 1          # regression: no repeat purchases must not divide by zero


# =====================================================================================================================
# Phase 3: new marts, dashboard SQL against the fixture database, simulation persistence
# =====================================================================================================================
from blackbox.dashboards import model as DM
from blackbox.simulation.config import SimConfig
from blackbox.simulation.db import load_ledger
from blackbox.simulation.detection import DetectionParams, run_rules
from blackbox.simulation.evaluation import evaluate_seeds
from blackbox.simulation.generator import generate_ledger
from blackbox.simulation.persist import persist_detections, persist_evaluation


def _dbt(pg_settings, tmp_path, *args):
    d = pg_settings.db
    env = {**os.environ, "POSTGRES_HOST": d.host, "POSTGRES_PORT": str(d.port), "POSTGRES_USER": d.user,
           "POSTGRES_PASSWORD": d.password, "POSTGRES_DB": d.dbname}
    return subprocess.run([DBT, *args, "--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt"),
                           "--target-path", str(tmp_path / "t"), "--log-path", str(tmp_path / "l"), "--no-use-colors"],
                          env=env, capture_output=True, text=True, timeout=280)


def test_monthly_kpis_equal_hand_derived_fixture_totals(built):
    conn, _ = built
    r = q(conn, """select sum(orders), sum(item_value_brl), sum(freight_value_brl), sum(payments_recorded_brl), sum(reconcilable_orders),
                          sum(reconciled_orders), sum(items_without_payment_orders), sum(items_without_payment_amount_brl),
                          sum(no_items_no_payments_orders), sum(canceled_orders), sum(unavailable_orders), sum(on_time_eligible_orders), sum(late_orders)
                   from marts.mart_monthly_kpis""")[0]
    assert [str(x) for x in r] == ["5", "305.90", "42.60", "295.50", "3", "3", "1", "53.00", "1", "1", "1", "2", "0"]
    assert q(conn, "select count(*) from (select purchase_month, customer_state from marts.mart_monthly_kpis group by 1, 2 having count(*) > 1) t")[0][0] == 0


def test_findings_mart_on_fixture_is_exactly_the_designed_exception(built):
    conn, _ = built
    rows = q(conn, "select order_id, rule_id, finding_type, severity, amount_at_issue_brl, evidence_class, explanation, recommended_check, source_investigation_id "
                   "from marts.mart_leakage_findings")
    assert len(rows) == 1                                     # o004: items (45.90 + 7.10 = 53.00) but no payment rows; nothing else is wrong
    oid, rule, ftype, sev, amt, ev, expl, rec, src = rows[0]
    assert (oid, rule, ftype, sev, str(amt), ev) == ("o004", "RECON-NO-PAYMENT", "items_without_payment_rows", "medium", "53.00", "observed")
    assert "53.00 BRL" in expl and "'canceled'" in expl and rec and src == "02_03_orders_without_items_or_payments"


def test_seller_peer_comparison_never_compares_tiny_samples(built):
    conn, _ = built
    st = dict(q(conn, "select seller_id, comparison_status from marts.mart_seller_peer_comparison"))
    assert st == {"s001": "insufficient_sample", "s002": "insufficient_sample"}
    assert q(conn, "select count(*) from marts.mart_seller_peer_comparison where cancellation_gap_pp is not null")[0][0] == 0


def test_every_dashboard_question_runs_on_the_fixture_database(built):
    conn, _ = built
    reg = DM.load_registry(ROOT / "metabase")
    results = DM.run_sql_validation(conn, reg)
    errors = [r for r in results if r["status"] == "ERROR"]
    assert errors == [], errors
    skipped = {r["question"] for r in results if r["status"] == "SKIPPED"}
    assert {q_ for q_ in reg.questions if q_.startswith("S0")} <= skipped          # no synthetic ledger yet
    ran = {r["question"] for r in results if r["status"] in ("OK", "EMPTY")}
    assert {"A01_total_orders", "A13_observed_exposure_table", "C08_late_rate_by_state", "B01_findings_summary"} <= ran
    a13 = next(r for r in results if r["question"] == "A13_observed_exposure_table" and r["case"] == "no_filters")
    assert a13["rows"] == 5 and a13["columns"] == ["bucket", "orders", "amount_brl", "evidence_class", "meaning"]


def test_dashboard_questions_agree_with_the_marts_they_read(built):
    """Consistency across dashboards: the KPI tiles, the exposure table and the findings mart give the SAME numbers."""
    conn, _ = built
    reg = DM.load_registry(ROOT / "metabase")
    run = lambda qid: q(conn, DM.render(reg.questions[qid].sql, {}, reg.variables))
    assert str(run("A01_total_orders")[0][0]) == "5"
    table = {r[0]: r for r in run("A13_observed_exposure_table")}
    assert str(table["Items without payment rows"][2]) == "53.00"
    assert str(table["TOTAL in dispute for reconciliation (NOT a loss)"][2]) == "53.00"
    assert str(q(conn, "select sum(amount_at_issue_brl) from marts.mart_leakage_findings")[0][0]) == "53.00"
    est = run("A14_estimate_canceled_potential_value")
    assert [(r[0], r[1], str(r[2]), r[3]) for r in est] == [("canceled", 1, "53.00", "estimate")]


def test_simulation_end_to_end_persistence_dbt_models_and_simulated_questions(built, pg_settings, tmp_path):
    conn, _ = built
    cfg = SimConfig(seed=5, n_orders=2500)
    ledger = generate_ledger(cfg)
    load_ledger(conn, ledger)
    results = run_rules(conn, DetectionParams())
    n = persist_detections(conn, results, seed=5)
    assert n == sum(len(r.flagged) for r in results.values()) > 0
    multi = evaluate_seeds(conn, cfg, [5, 6])
    load_ledger(conn, ledger)                                     # evaluate_seeds leaves its last seed loaded; restore the primary one
    persist_detections(conn, run_rules(conn, DetectionParams()), seed=5)
    from blackbox.simulation.evaluation import build_report
    assert persist_evaluation(conn, build_report(cfg, DetectionParams(), multi)) > 20

    # persisted detections carry NO ground-truth information and every record resolves to an order
    cols = {r[0] for r in q(conn, "select column_name from information_schema.columns where table_schema='simulation' and table_name='sim_detections'")}
    assert not any(w in c for c in cols for w in ("label", "truth", "positive", "outcome"))
    assert q(conn, "select count(*) from simulation.sim_detections where order_id is null or detail = ''")[0][0] == 0

    proc = _dbt(pg_settings, tmp_path, "build", "--select", "tag:simulation")
    assert proc.returncode == 0 and "ERROR=0" in proc.stdout, proc.stdout[-2500:]
    assert q(conn, "select count(*) from simulation.sim_findings")[0][0] == n
    assert q(conn, "select count(*) from simulation.sim_findings where evidence_class <> 'simulated'")[0][0] == 0
    outcomes = {r[0] for r in q(conn, "select distinct outcome from simulation.sim_findings_evaluated")}
    assert "true_positive" in outcomes and outcomes <= {"true_positive", "labelled_other_type", "false_positive"}

    reg = DM.load_registry(ROOT / "metabase")
    res = DM.run_sql_validation(conn, reg, only=[k for k in reg.questions if k.startswith("S0")])
    assert [r for r in res if r["status"] == "ERROR"] == []
    # with no filter set every simulated question returns rows; a COMBINATION of sample filters may legitimately be empty
    assert all(r["status"] == "OK" for r in res if r["case"] == "no_filters"), [r for r in res if r["case"] == "no_filters" and r["status"] != "OK"]
    s04 = next(r for r in res if r["question"] == "S04_sim_evaluation_metrics")
    assert s04["rows"] == 7 and s04["columns"][:2] == ["rule", "precision"]          # six rules + the overall row
