import dataclasses

import pytest

from blackbox.cli import main
from blackbox.db import init_database
from blackbox.ingestion import ingest_all
from blackbox.quality import run_quality_checks

pytestmark = pytest.mark.integration


def load(pg_settings, data_dir):
    return ingest_all(dataclasses.replace(pg_settings, data_dir=data_dir))


def by(report, check_id, target_contains):
    return [r for r in report.results if r.check_id == check_id and target_contains in r.target]


def test_clean_fixtures_have_no_failures_and_one_known_warning(conn, pg_settings, fixture_dir):
    assert load(pg_settings, fixture_dir).ok
    report = run_quality_checks(conn)
    assert report.count("FAIL") == 0
    warns = {(r.check_id, r.target) for r in report.results if r.status == "WARN"}
    assert warns == {("duplicate_rows", "raw.olist_geolocation")}  # designed exact-duplicate row


def test_informational_diagnostics_match_fixture_design(conn, pg_settings, fixture_dir):
    load(pg_settings, fixture_dir)
    report = run_quality_checks(conn)
    cov = {r.target: (r.affected_rows, r.total_rows) for r in report.results if r.check_id == "coverage"}
    assert cov == {"raw.olist_orders without raw.olist_order_items": (1, 5),
                   "raw.olist_orders without raw.olist_order_payments": (2, 5),
                   "raw.olist_orders without raw.olist_order_reviews": (2, 5)}
    seller_geo = by(report, "fk_orphans", "olist_sellers.seller_zip_code_prefix")[0]
    assert (seller_geo.status, seller_geo.affected_rows, seller_geo.samples) == ("INFO", 1, ["99999"])


def test_planted_defects_are_detected_with_correct_severity(conn, pg_settings, fixture_copy):
    def append(name, text):
        p = fixture_copy / name
        p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")

    append("olist_orders_dataset.csv", "o001,c002,delivered,2017-01-05 10:00:00,,,,2017-01-20 00:00:00\n")  # duplicate key
    append("olist_customers_dataset.csv", ",u009,01046,x,SP\n")  # NULL key
    append("olist_order_items_dataset.csv", "o999,1,p999,s001,2017-01-09 10:15:00,abc,1.00\n")  # orphan order+product, bad price
    append("olist_order_reviews_dataset.csv", "r001,o001,5,,\"Synthetic comment, with a comma\",2017-01-11 00:00:00,2017-01-12 09:30:00\n")
    assert load(pg_settings, fixture_copy).ok, "defective VALUES must still load: the raw layer is lossless"

    report = run_quality_checks(conn)
    status = lambda cid, tgt: [r.status for r in by(report, cid, tgt)]
    assert status("key_uniqueness", "raw.olist_orders") == ["FAIL"]
    assert by(report, "key_uniqueness", "raw.olist_orders")[0].samples[0].startswith("o001")
    assert status("key_nulls", "olist_customers.customer_id") == ["FAIL"]
    assert status("fk_orphans", "olist_order_items.order_id") == ["FAIL"]
    assert by(report, "fk_orphans", "olist_order_items.order_id")[0].samples == ["o999"]
    assert status("fk_orphans", "olist_order_items.product_id") == ["FAIL"]
    price = [r for r in by(report, "type_conformance", "olist_order_items.price")][0]
    assert price.status == "FAIL" and price.samples == ["'abc'"] and (price.affected_rows, price.total_rows) == (1, 6)
    assert status("key_uniqueness", "raw.olist_order_reviews") == ["FAIL"]  # verified key (review_id, order_id)
    assert status("duplicate_rows", "raw.olist_order_reviews") == ["WARN"]
    assert report.worst() == "FAIL"


def test_tampering_after_load_is_flagged_by_audit(conn, pg_settings, fixture_dir):
    load(pg_settings, fixture_dir)
    conn.execute("DELETE FROM raw.olist_sellers WHERE seller_id='s002'")
    conn.commit()
    audit = by(run_quality_checks(conn, ["sellers"]), "load_audit", "olist_sellers")[0]
    assert audit.status == "WARN" and "1 rows" in audit.message


def test_checks_skip_gracefully_when_tables_missing_or_empty(conn):
    report = run_quality_checks(conn)  # schemas dropped: nothing exists
    assert report.count("SKIP") == 9 and report.count("FAIL") == 0
    init_database(conn)
    report = run_quality_checks(conn)  # tables exist but empty
    assert report.count("SKIP") == 9 and report.count("FAIL") == 0


def test_cli_end_to_end_exit_codes(conn, pg_settings, fixture_dir, tmp_path, capsys):
    base = ["--env-file", str(tmp_path / "e.env")]
    (tmp_path / "e.env").write_text("", encoding="utf-8")
    reports = tmp_path / "reports"
    import os
    os.environ["BLACKBOX_REPORTS_DIR"] = str(reports)
    try:
        assert main(base + ["db", "init"]) == 0
        assert main(base + ["ingest", "--data-dir", str(fixture_dir)]) == 0
        assert main(base + ["ingest", "--data-dir", str(fixture_dir)]) == 1  # refuses silent overwrite
        assert main(base + ["quality"]) == 0
        assert main(base + ["quality", "--fail-on", "warn", "--no-report"]) == 1  # geolocation duplicate WARN
        assert (reports / "quality" / "quality_report.json").is_file()
    finally:
        os.environ.pop("BLACKBOX_REPORTS_DIR", None)
    capsys.readouterr()


def test_shape_patterns_agree_with_real_postgres_casts(conn):
    """Every value our patterns accept must really cast; values they reject (apart from NaN/Infinity/padding,
    which we deliberately flag) must really fail. Guards against the checks drifting from PostgreSQL."""
    import psycopg
    from blackbox.olist_schema import TYPE_PATTERNS

    cases = {
        "numeric": (["12", "12.50", "-1.0041245e-05", "6.79E-06", ".5", "+3"], ["1,5", "abc", "1.2.3", "1e", ""]),
        "integer": (["0", "-12", "+7"], ["1.5", "1e5", "abc", ""]),
        "timestamp": (["2017-01-05 10:00:00", "2017-01-05T10:00:00", "2017-01-05 10:00:00.123"], ["abc", ""]),
    }
    # PostgreSQL accepts these, but they are ambiguous / DateStyle-dependent (05/01/2017 is read as 1 May),
    # so the stricter ISO-only pattern deliberately flags them for review.
    stricter_than_postgres = {"timestamp": ["05/01/2017"]}
    for pg_type, (good, bad) in cases.items():
        pattern = TYPE_PATTERNS[pg_type]
        for v in good:
            assert conn.execute("SELECT %s ~ %s", (v, pattern)).fetchone()[0], (pg_type, v)
            conn.execute(f"SELECT %s::{pg_type}", (v,))  # must not raise
        for v in bad:
            assert not conn.execute("SELECT %s ~ %s", (v, pattern)).fetchone()[0], (pg_type, v)
            with pytest.raises(psycopg.errors.DataError):
                conn.execute(f"SELECT %s::{pg_type}", (v,))
        for v in stricter_than_postgres.get(pg_type, []):
            assert not conn.execute("SELECT %s ~ %s", (v, pattern)).fetchone()[0], (pg_type, v)
