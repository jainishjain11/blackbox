import re

import pytest

from blackbox.errors import ConfigError
from blackbox.olist_schema import (COVERAGE_LINKS, TABLES, TABLES_BY_NAME, TYPE_PATTERNS, get_table, select_tables)

# The nine files named in the project specification (section 3).
SPEC_FILES = {
    "olist_orders_dataset.csv", "olist_order_items_dataset.csv", "olist_order_payments_dataset.csv",
    "olist_customers_dataset.csv", "olist_products_dataset.csv", "olist_sellers_dataset.csv",
    "olist_order_reviews_dataset.csv", "olist_geolocation_dataset.csv", "product_category_name_translation.csv",
}


def test_registry_covers_exactly_the_specified_files():
    assert {t.file_name for t in TABLES} == SPEC_FILES


def test_names_files_and_raw_tables_are_unique():
    for attr in ("name", "file_name", "raw_table"):
        values = [getattr(t, attr) for t in TABLES]
        assert len(values) == len(set(values)), attr


@pytest.mark.parametrize("spec", TABLES, ids=lambda t: t.name)
def test_table_internal_consistency(spec):
    names = spec.column_names
    assert len(names) == len(set(names))
    assert set(spec.key_columns) <= set(names)
    assert set(spec.key_columns) <= set(spec.required_column_names)
    assert spec.key_confidence in ("expected", "candidate", "none")
    assert (spec.key_confidence == "none") == (not spec.key_columns)
    for c in spec.columns:
        assert c.target_type in ("text", "integer", "numeric", "timestamp")
        assert c.description


@pytest.mark.parametrize("spec", TABLES, ids=lambda t: t.name)
def test_foreign_keys_point_at_real_columns(spec):
    for fk in spec.foreign_keys:
        assert fk.column in spec.column_names
        parent = TABLES_BY_NAME[fk.ref_table]
        assert fk.ref_column in parent.column_names
        assert fk.kind in ("fk", "lookup")
        assert fk.severity in ("FAIL", "WARN", "INFO")
        if fk.kind == "fk":
            assert fk.ref_column in parent.key_columns


def test_coverage_links_reference_real_columns():
    for link in COVERAGE_LINKS:
        assert link.parent_column in get_table(link.parent).column_names
        assert link.child_column in get_table(link.child).column_names


def test_zip_prefixes_are_text_to_preserve_leading_zeros():
    for table, col in [("customers", "customer_zip_code_prefix"), ("sellers", "seller_zip_code_prefix"),
                       ("geolocation", "geolocation_zip_code_prefix")]:
        assert get_table(table).column(col).target_type == "text"


def test_money_columns_are_numeric_not_float():
    assert get_table("order_items").column("price").target_type == "numeric"
    assert get_table("order_items").column("freight_value").target_type == "numeric"
    assert get_table("order_payments").column("payment_value").target_type == "numeric"


def test_misspelled_source_columns_are_preserved_and_optional():
    products = get_table("products")
    assert "product_name_lenght" in products.optional_column_names
    assert "product_description_lenght" in products.optional_column_names


def test_select_tables():
    assert [t.name for t in select_tables(None)] == [t.name for t in TABLES]
    assert [t.name for t in select_tables(["orders", "customers"])] == ["customers", "orders"]  # registry order
    with pytest.raises(ConfigError, match="Unknown table 'nope'"):
        select_tables(["nope"])


def test_type_patterns():
    assert re.fullmatch(TYPE_PATTERNS["integer"], "-12") and not re.fullmatch(TYPE_PATTERNS["integer"], "1.5")
    assert re.fullmatch(TYPE_PATTERNS["numeric"], "12.50") and not re.fullmatch(TYPE_PATTERNS["numeric"], "1,5")
    # scientific notation and bare fractions are valid PostgreSQL numerics (found by a scale test)
    for ok in ("-1.0041245e-05", "6.79E-06", ".5", "+3"):
        assert re.fullmatch(TYPE_PATTERNS["numeric"], ok), ok
    for bad in ("1e", "e5", "1.2.3", "abc", "", "1 000"):
        assert not re.fullmatch(TYPE_PATTERNS["numeric"], bad), bad
    assert not re.fullmatch(TYPE_PATTERNS["integer"], "1e5")
    assert re.fullmatch(TYPE_PATTERNS["timestamp"], "2017-01-05 10:00:00")
    assert not re.fullmatch(TYPE_PATTERNS["timestamp"], "05/01/2017")
