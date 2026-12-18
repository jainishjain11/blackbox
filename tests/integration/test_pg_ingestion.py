import dataclasses
import hashlib

import pytest

from blackbox.csv_utils import sha256_file
from blackbox.db import init_database
from blackbox.errors import MissingSourceFilesError, SourceFileError
from blackbox.ingestion import ingest_all
from blackbox.olist_schema import TABLES

pytestmark = pytest.mark.integration

FIXTURE_ROWS = {"customers": 5, "geolocation": 6, "orders": 5, "order_items": 5, "order_payments": 4,
                "order_reviews": 3, "products": 3, "sellers": 2, "product_category_name_translation": 3}


def settings_for(pg_settings, data_dir):
    return dataclasses.replace(pg_settings, data_dir=data_dir)


def count(conn, raw_table):
    return conn.execute(f"SELECT count(*) FROM raw.{raw_table}").fetchone()[0]


def test_init_creates_schemas_tables_and_is_idempotent(conn):
    init_database(conn)
    init_database(conn)
    schemas = {r[0] for r in conn.execute(
        "SELECT schema_name FROM information_schema.schemata WHERE schema_name IN "
        "('raw','staging','intermediate','marts','simulation')")}
    assert schemas == {"raw", "staging", "intermediate", "marts", "simulation"}
    tables = {r[0] for r in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='raw'")}
    assert {t.raw_table for t in TABLES} | {"_load_log"} == tables
    comment = conn.execute("SELECT obj_description('simulation'::regnamespace)").fetchone()[0]
    assert "SYNTHETIC" in comment


def test_ingest_loads_every_fixture_table_verbatim(conn, pg_settings, fixture_dir):
    summary = ingest_all(settings_for(pg_settings, fixture_dir))
    assert summary.ok and all(r.status == "loaded" for r in summary.results)
    for t in TABLES:
        assert count(conn, t.raw_table) == FIXTURE_ROWS[t.name]
    # every source column is TEXT
    non_text = conn.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema='raw' "
        "AND table_name <> '_load_log' AND column_name NOT LIKE '\\_%' AND data_type <> 'text'").fetchall()
    assert non_text == []
    # empty field -> NULL (and nothing else is altered)
    assert conn.execute("SELECT order_approved_at FROM raw.olist_orders WHERE order_id='o004'").fetchone()[0] is None
    assert conn.execute("SELECT customer_zip_code_prefix FROM raw.olist_customers WHERE customer_id='c001'").fetchone()[0] == "01046"
    assert conn.execute("SELECT review_comment_message FROM raw.olist_order_reviews WHERE review_id='r003'").fetchone()[0] == "Multi-line synthetic\ncomment"
    assert conn.execute("SELECT price FROM raw.olist_order_items WHERE order_id='o002'").fetchone()[0] == "80.00"
    # provenance columns
    rows = conn.execute("SELECT _source_file, _source_row_number FROM raw.olist_order_items ORDER BY _source_row_number").fetchall()
    assert rows == [("olist_order_items_dataset.csv", i) for i in range(1, 6)]


def test_load_log_records_hash_and_rows(conn, pg_settings, fixture_dir):
    ingest_all(settings_for(pg_settings, fixture_dir), tables=["orders"])
    row = conn.execute("SELECT file_sha256, rows_loaded, status FROM raw._load_log WHERE table_name='olist_orders'").fetchone()
    assert row == (sha256_file(fixture_dir / "olist_orders_dataset.csv"), 5, "loaded")


def test_source_files_are_unchanged_by_ingestion(pg_settings, fixture_copy):
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in fixture_copy.iterdir()}
    ingest_all(settings_for(pg_settings, fixture_copy))
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in fixture_copy.iterdir()}
    assert before == after


def test_reload_modes_fail_skip_replace(conn, pg_settings, fixture_dir):
    s = settings_for(pg_settings, fixture_dir)
    ingest_all(s, tables=["customers"])
    failed = ingest_all(s, tables=["customers"], mode="fail")
    assert not failed.ok and "already contains 5 rows" in failed.results[0].message
    assert count(conn, "olist_customers") == 5
    skipped = ingest_all(s, tables=["customers"], mode="skip")
    assert skipped.ok and skipped.results[0].status == "skipped" and count(conn, "olist_customers") == 5
    replaced = ingest_all(s, tables=["customers"], mode="replace")
    assert replaced.ok and replaced.results[0].status == "loaded" and count(conn, "olist_customers") == 5  # no doubling


def test_failed_load_rolls_back_the_table_and_stops(conn, pg_settings, fixture_copy):
    p = fixture_copy / "olist_orders_dataset.csv"
    p.write_text(p.read_text(encoding="utf-8") + "o006,c001\n", encoding="utf-8")  # ragged last record
    summary = ingest_all(settings_for(pg_settings, fixture_copy))
    status = {r.table: r.status for r in summary.results}
    assert not summary.ok
    assert status["customers"] == "loaded" and status["orders"] == "failed" and status["order_items"] == "not_attempted"
    assert count(conn, "olist_orders") == 0, "partial rows must not remain"
    failed = conn.execute("SELECT status, error_message FROM raw._load_log WHERE table_name='olist_orders'").fetchall()
    assert failed and failed[0][0] == "failed" and "record 6" in failed[0][1]


def test_failed_replace_keeps_previous_data(conn, pg_settings, fixture_copy):
    s = settings_for(pg_settings, fixture_copy)
    ingest_all(s, tables=["orders"])
    p = fixture_copy / "olist_orders_dataset.csv"
    p.write_text(p.read_text(encoding="utf-8") + "o006,c001\n", encoding="utf-8")
    assert not ingest_all(s, tables=["orders"], mode="replace").ok
    assert count(conn, "olist_orders") == 5, "TRUNCATE must roll back with the failed load"


def test_bad_header_aborts_before_any_database_change(conn, pg_settings, fixture_copy):
    (fixture_copy / "olist_products_dataset.csv").write_text("product_id\np1\n", encoding="utf-8")
    with pytest.raises(SourceFileError, match="nothing was loaded"):
        ingest_all(settings_for(pg_settings, fixture_copy))
    assert conn.execute("SELECT to_regclass('raw.olist_customers')").fetchone()[0] is None


def test_missing_file_policy(conn, pg_settings, fixture_copy):
    (fixture_copy / "olist_sellers_dataset.csv").unlink()
    s = settings_for(pg_settings, fixture_copy)
    with pytest.raises(MissingSourceFilesError):
        ingest_all(s)
    summary = ingest_all(s, allow_missing=True)
    status = {r.table: r.status for r in summary.results}
    assert status["sellers"] == "missing" and status["orders"] == "loaded" and summary.ok
