import dataclasses

import pytest

from blackbox.ingestion import ingest_all
from blackbox.verification import run_checks

pytestmark = pytest.mark.integration


def verdicts(conn):
    return {o.id: o for o in run_checks(conn)}


def load(pg_settings, d):
    assert ingest_all(dataclasses.replace(pg_settings, data_dir=d)).ok


def test_all_checks_run_on_fixtures_without_error_and_match_designed_properties(conn, pg_settings, fixture_dir):
    load(pg_settings, fixture_dir)
    v = verdicts(conn)
    assert [i for i, o in v.items() if o.verdict == "ERROR"] == []
    assert v["V02_declared_keys_unique"].verdict == "CONFIRMED"
    assert v["V05_foreign_keys"].verdict == "CONFIRMED"
    assert v["V10_lifecycle_ordering"].verdict == "CONFIRMED"
    # fixture designed with o005 (no items) and o004 (no payments)
    m = v["V15_order_coverage"].metrics
    assert (m["orders_without_items"], m["orders_without_payments"], m["payments_without_items"]) == (1, 2, 0)
    assert v["V15_order_coverage"].verdict == "REFUTED"
    assert v["V16_product_nulls_and_translation"].metrics["null_category"] == 1
    rec = v["V11_payment_semantics"].metrics
    assert (rec["comparable"], rec["within_1_centavo"]) == (3, 3)
    assert v["V12_join_fanout_risk"].verdict == "CONFIRMED"  # 295.50 correct vs 460.50 naive
    assert str(v["V12_join_fanout_risk"].metrics["correct_total_payments"]) == "295.50"
    assert str(v["V12_join_fanout_risk"].metrics["naive_joined_total"]) == "460.50"


def test_planted_violations_are_refuted(conn, pg_settings, fixture_copy):
    def edit(name, fn):
        p = fixture_copy / name
        p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

    # approval before purchase; delivered status with no delivery timestamp; duplicate review_id on another order
    edit("olist_orders_dataset.csv", lambda t: t + "o006,c001,delivered,2017-05-01 10:00:00,2017-05-01 09:00:00,,,2017-05-20 00:00:00\n")
    edit("olist_order_reviews_dataset.csv", lambda t: t + "r001,o002,3,,,2017-02-10 00:00:00,2017-02-11 00:00:00\n")
    # a decimal-looking count in products (guards the regex escape in V16)
    edit("olist_products_dataset.csv", lambda t: t.replace("p001,beleza_saude,40,250,2,300,", "p001,beleza_saude,40,250,2,300.0,"))
    load(pg_settings, fixture_copy)
    v = verdicts(conn)
    assert v["V10_lifecycle_ordering"].verdict == "REFUTED" and v["V10_lifecycle_ordering"].metrics["approval_before_purchase"] == 1
    assert v["V09_lifecycle_null_consistency"].verdict == "REFUTED"
    assert v["V09_lifecycle_null_consistency"].metrics["delivered_no_delivery_ts"] == 1
    assert v["V03_review_id_alone_unique"].verdict == "REFUTED" and v["V03_review_id_alone_unique"].metrics["review_ids_repeated"] == 1
    assert v["V04_reviews_per_order"].metrics["orders_2"] == 1
    assert v["V16_product_nulls_and_translation"].metrics["decimal_looking_counts"] == 1


def test_a_bad_value_yields_error_for_that_check_only(conn, pg_settings, fixture_copy):
    p = fixture_copy / "olist_order_items_dataset.csv"
    p.write_text(p.read_text(encoding="utf-8") + "o001,3,p001,s001,2017-01-09 10:15:00,abc,1.00\n", encoding="utf-8")
    load(pg_settings, fixture_copy)  # raw layer is lossless: loads fine
    v = verdicts(conn)
    assert v["V07_money_and_count_domains"].verdict == "ERROR"
    assert v["V02_declared_keys_unique"].verdict == "CONFIRMED", "other checks must still run"
