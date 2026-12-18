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
