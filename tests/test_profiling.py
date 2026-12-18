import json

import pytest

from blackbox.olist_schema import get_table
from blackbox.profiling import (format_profile_markdown, format_profile_summary, infer_type, profile_all,
                                profile_table)

import pandas as pd

# Row counts of the hand-written synthetic fixtures (tests/fixtures/olist_mini/README.md).
FIXTURE_ROWS = {"customers": 5, "geolocation": 6, "orders": 5, "order_items": 5, "order_payments": 4,
                "order_reviews": 3, "products": 3, "sellers": 2, "product_category_name_translation": 3}


@pytest.fixture
def report(fixture_dir):
    return profile_all(fixture_dir)


def _t(report, name):
    return next(t for t in report.tables if t.table == name)


def _c(table, name):
    return next(c for c in table.columns if c.name == name)


def test_row_counts_match_fixture(report):
    assert {t.table: t.row_count for t in report.tables} == FIXTURE_ROWS
    assert all(t.status == "profiled" and t.missing_required == [] for t in report.tables)


def test_null_counts_and_percentages(report):
    orders = _t(report, "orders")
    delivered = _c(orders, "order_delivered_customer_date")
    assert (delivered.null_count, delivered.null_pct) == (3, 60.0)
    assert _c(orders, "order_approved_at").null_pct == 40.0
    assert _c(orders, "order_id").null_count == 0


def test_exact_duplicate_rows_and_key_duplicates(report):
    assert _t(report, "geolocation").duplicate_row_count == 1
    assert _t(report, "orders").duplicate_row_count == 0
    assert _t(report, "orders").duplicate_key_values == 0


def test_numeric_distribution_and_inferred_type(report):
    price = _c(_t(report, "order_items"), "price")
    assert price.inferred_type == "numeric" and price.non_conforming_count == 0
    assert price.stats["min"] == 30.0 and price.stats["max"] == 100.0 and price.stats["median"] == 50.0
    assert price.stats["mean"] == pytest.approx(61.18)
    assert _c(_t(report, "order_items"), "order_item_id").inferred_type == "integer"


def test_zip_prefix_inferred_integer_but_target_text_conforms(report):
    zc = _c(_t(report, "customers"), "customer_zip_code_prefix")
    assert zc.inferred_type == "integer" and zc.target_type == "text" and zc.non_conforming_count == 0


def test_low_cardinality_value_counts_and_timestamp_range(report):
    orders = _t(report, "orders")
    assert _c(orders, "order_status").top_values == {"delivered": 2, "shipped": 1, "canceled": 1, "unavailable": 1}
    ts = _c(orders, "order_purchase_timestamp")
    assert ts.stats == {"min": "2017-01-05 10:00:00", "max": "2017-04-01 15:00:00"}


def test_missing_file_reports_instructions(tmp_path):
    tp = profile_table(get_table("orders"), tmp_path / "olist_orders_dataset.csv")
    assert tp.status == "missing" and "Download" in tp.message and tp.row_count is None


def test_missing_required_column_reported(fixture_copy):
    p = fixture_copy / "olist_products_dataset.csv"
    p.write_text("product_id,product_photos_qty\np1,1\n", encoding="utf-8")
    tp = profile_table(get_table("products"), p)
    assert "product_category_name" in tp.missing_required
    assert "product_name_lenght" in tp.missing_optional


def test_non_conforming_numeric_and_impossible_calendar_date(fixture_copy):
    items = fixture_copy / "olist_order_items_dataset.csv"
    items.write_text(items.read_text(encoding="utf-8") + "o006,1,p001,s001,2017-13-45 00:00:00,abc,1.0\n", encoding="utf-8")
    tp = profile_table(get_table("order_items"), items)
    assert _c(tp, "price").non_conforming_count == 1
    assert _c(tp, "shipping_limit_date").non_conforming_count == 1  # shape OK, calendar date impossible


def test_duplicate_key_values_detected(fixture_copy):
    p = fixture_copy / "olist_customers_dataset.csv"
    p.write_text(p.read_text(encoding="utf-8") + "c001,u009,99999,x,SP\n", encoding="utf-8")
    tp = profile_table(get_table("customers"), p)
    assert (tp.duplicate_key_values, tp.duplicate_key_extra_rows) == (1, 1)


def test_null_key_rows_counted(fixture_copy):
    p = fixture_copy / "olist_sellers_dataset.csv"
    p.write_text(p.read_text(encoding="utf-8") + ",01046,x,SP\n", encoding="utf-8")
    assert profile_table(get_table("sellers"), p).null_key_rows == 1


def test_malformed_csv_becomes_error_status_not_crash(fixture_copy):
    p = fixture_copy / "olist_sellers_dataset.csv"
    p.write_text("seller_id,seller_zip_code_prefix,seller_city,seller_state\ns1,1,a,b\ns2,2,c,d,EXTRA,MORE\n", encoding="utf-8")
    tp = profile_table(get_table("sellers"), p)
    assert tp.status == "error"
    assert "olist_sellers_dataset.csv" in tp.message


def test_header_only_file(fixture_copy):
    p = fixture_copy / "olist_sellers_dataset.csv"
    p.write_text("seller_id,seller_zip_code_prefix,seller_city,seller_state\n", encoding="utf-8")
    tp = profile_table(get_table("sellers"), p)
    assert tp.status == "profiled" and tp.row_count == 0
    assert _c(tp, "seller_id").null_pct is None


def test_profiling_never_modifies_or_adds_files(fixture_copy):
    def snapshot():
        return {p.name: p.read_bytes() for p in fixture_copy.iterdir()}
    before = snapshot()
    profile_all(fixture_copy)
    assert snapshot() == before


def test_report_serialises_and_renders(report):
    json.dumps(report.to_dict())
    assert "customers" in format_profile_summary(report)
    md = format_profile_markdown(report)
    assert "Not a finding about the business" in md and "## orders" in md


def test_infer_type_edge_cases():
    assert infer_type(pd.Series([], dtype="str")) == "empty"
    assert infer_type(pd.Series(["1", "2"])) == "integer"
    assert infer_type(pd.Series(["1", "2.5"])) == "numeric"
    assert infer_type(pd.Series(["1", "x"])) == "text"
