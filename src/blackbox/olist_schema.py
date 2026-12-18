"""Declared structure of the Olist source files: the single source of truth for Phase 1.

Verification status
-------------------
Phase 1 declared this structure from the public dataset description. Phase 2 verified it against
the loaded files (``blackbox verify-data``; results in docs/data_verification.md). Verification was
performed on ONE public copy of the files, not on a checksum-verified Kaggle download, so the result
is "verified on the inspected copy". Corrections made by verification are listed in
docs/data_verification.md; ``verified_notes`` below holds the qualitative facts (counts live in the report).

Raw layer design: every column is loaded as TEXT (lossless; a bad value can never abort a load).
``target_type`` is the type staging models should cast to in Phase 2; the quality checks report
values that would not cast cleanly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from blackbox.errors import ConfigError

DATASET_URL = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
SOURCE_CURRENCY = "BRL"
VERIFIED_AGAINST_REAL_DATA = True  # on the inspected copy only; see docs/data_verification.md

TEXT, INTEGER, NUMERIC, TIMESTAMP = "text", "integer", "numeric", "timestamp"

# Shape-only patterns shared by Python (re.fullmatch) and PostgreSQL (~). They do not prove a
# timestamp is a real calendar date; the pandas profiler additionally parses timestamps strictly.
TYPE_PATTERNS = {
    INTEGER: r"^[+-]?[0-9]+$",
    NUMERIC: r"^[+-]?([0-9]+(\.[0-9]+)?|\.[0-9]+)([eE][+-]?[0-9]+)?$",  # what PostgreSQL ::numeric accepts
    TIMESTAMP: r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?$",
}


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    target_type: str
    description: str
    required: bool = True
    note: str = ""


@dataclass(frozen=True)
class ForeignKey:
    """A declared reference. kind='fk' is a hard reference; 'lookup' is a soft/approximate one."""

    column: str
    ref_table: str
    ref_column: str
    kind: str = "fk"
    severity: str = "FAIL"  # status reported when violations are found
    cardinality: str = "one_to_many"  # or many_to_many (for non-unique lookups)
    note: str = ""


@dataclass(frozen=True)
class TableSpec:
    name: str  # logical name used on the CLI
    file_name: str
    raw_table: str  # table name inside schema `raw`
    description: str
    grain: str
    columns: tuple
    key_columns: tuple = ()
    key_confidence: str = "none"  # expected | candidate | none
    foreign_keys: tuple = ()
    notes: tuple = ()
    verified_notes: tuple = ()  # qualitative facts established by `blackbox verify-data` on the inspected copy

    @property
    def column_names(self) -> list:
        return [c.name for c in self.columns]

    @property
    def required_column_names(self) -> list:
        return [c.name for c in self.columns if c.required]

    @property
    def optional_column_names(self) -> list:
        return [c.name for c in self.columns if not c.required]

    def column(self, name: str) -> ColumnSpec:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(name)


@dataclass(frozen=True)
class CoverageLink:
    """Parent rows that have no child rows (informational diagnostic; never a verdict)."""

    parent: str
    child: str
    parent_column: str
    child_column: str


def _c(name: str, target_type: str, description: str, required: bool = True, note: str = "") -> ColumnSpec:
    return ColumnSpec(name, target_type, description, required, note)


TABLES: tuple = (
    TableSpec(
        name="customers",
        file_name="olist_customers_dataset.csv",
        raw_table="olist_customers",
        description="Customer records as keyed by orders.",
        grain="One row per customer_id (an order-scoped customer key).",
        columns=(
            _c("customer_id", TEXT, "Key referenced by orders.customer_id. Per the dataset description it is order-scoped: the same person can appear under different customer_id values on different orders."),
            _c("customer_unique_id", TEXT, "Identifier of the customer across orders, per the dataset description. To be verified before any repeat-purchase analysis."),
            _c("customer_zip_code_prefix", TEXT, "First five digits of the customer zip code. TEXT to preserve leading zeros."),
            _c("customer_city", TEXT, "Customer city (free text as recorded)."),
            _c("customer_state", TEXT, "Customer state code."),
        ),
        key_columns=("customer_id",),
        key_confidence="expected",
        foreign_keys=(
            ForeignKey("customer_zip_code_prefix", "geolocation", "geolocation_zip_code_prefix",
                       kind="lookup", severity="INFO", cardinality="many_to_many",
                       note="Geolocation prefixes are not unique; coverage only."),
        ),
        verified_notes=(
            "customer_id is order-scoped: each customer_id appears on exactly one order. Use customer_unique_id for any person-level or repeat-purchase analysis.",
            "Zip prefixes are 5-character, zero-padded strings; a small number have no matching geolocation prefix.",
            "No whitespace or case inconsistencies in city/state text.",
        ),
    ),
    TableSpec(
        name="geolocation",
        file_name="olist_geolocation_dataset.csv",
        raw_table="olist_geolocation",
        description="Latitude/longitude samples per zip-code prefix.",
        grain="One row per coordinate sample. Zip-code prefixes repeat; there is no declared key.",
        columns=(
            _c("geolocation_zip_code_prefix", TEXT, "Zip-code prefix (first five digits). TEXT to preserve leading zeros."),
            _c("geolocation_lat", NUMERIC, "Latitude (decimal degrees)."),
            _c("geolocation_lng", NUMERIC, "Longitude (decimal degrees)."),
            _c("geolocation_city", TEXT, "City name (free text as recorded)."),
            _c("geolocation_state", TEXT, "State code."),
        ),
        key_columns=(),
        key_confidence="none",
        notes=("Many rows per zip-code prefix are expected; never join on the prefix without aggregating first.",),
        verified_notes=(
            "A large share of rows are exact duplicates and there are many rows per prefix: aggregate per prefix (e.g. median) before any join.",
            "A few coordinates fall outside Brazil's rough bounding box and must not be trusted blindly.",
            "PROVENANCE WARNING: the inspected geolocation file came from a different, re-exported copy than the other eight files; treat conclusions drawn from it as lower confidence.",
        ),
    ),
    TableSpec(
        name="orders",
        file_name="olist_orders_dataset.csv",
        raw_table="olist_orders",
        description="Order header with status and lifecycle timestamps.",
        grain="One row per order_id.",
        columns=(
            _c("order_id", TEXT, "Order key."),
            _c("customer_id", TEXT, "References customers.customer_id."),
            _c("order_status", TEXT, "Order status as recorded. Distinct values are to be profiled, not assumed."),
            _c("order_purchase_timestamp", TIMESTAMP, "Purchase time."),
            _c("order_approved_at", TIMESTAMP, "Payment approval time. NULL for some orders at every lifecycle stage, including some delivered ones: never infer status from NULLs."),
            _c("order_delivered_carrier_date", TIMESTAMP, "Handoff to carrier. NULL for orders that never shipped, and for a few delivered orders."),
            _c("order_delivered_customer_date", TIMESTAMP, "Delivery to customer. NULL for undelivered orders, and for a few orders whose status is delivered."),
            _c("order_estimated_delivery_date", TIMESTAMP, "Estimated delivery date shown to the customer."),
        ),
        key_columns=("order_id",),
        key_confidence="expected",
        foreign_keys=(ForeignKey("customer_id", "customers", "customer_id"),),
        notes=("The source states no time zone; timestamps are treated as naive local times (see docs/methodology.md).",),
        verified_notes=(
            "order_id is unique. order_status takes the eight values delivered, shipped, canceled, unavailable, invoiced, processing, created, approved.",
            "Timestamps are ISO 'YYYY-MM-DD HH:MM:SS'.",
            "Lifecycle order is NOT guaranteed: some orders have carrier handoff before approval or before purchase, or delivery before handoff. Durations must be flagged, not silently trusted.",
            "Status and timestamps can disagree: some delivered orders lack a delivery (or approval/carrier) timestamp, and a few canceled orders carry a delivery timestamp.",
            "The purchase window is bounded; the first and last calendar months are sparse.",
        ),
    ),
    TableSpec(
        name="order_items",
        file_name="olist_order_items_dataset.csv",
        raw_table="olist_order_items",
        description="Items within an order: price and freight per item.",
        grain="One row per (order_id, order_item_id) - one line item of an order.",
        columns=(
            _c("order_id", TEXT, "References orders.order_id."),
            _c("order_item_id", INTEGER, "Sequence number of the item within the order."),
            _c("product_id", TEXT, "References products.product_id."),
            _c("seller_id", TEXT, "References sellers.seller_id."),
            _c("shipping_limit_date", TIMESTAMP, "Seller's shipping deadline."),
            _c("price", NUMERIC, f"Item price ({SOURCE_CURRENCY})."),
            _c("freight_value", NUMERIC, f"Freight charged for the item ({SOURCE_CURRENCY}). For multi-item orders the description says freight is split across items; to be verified."),
        ),
        key_columns=("order_id", "order_item_id"),
        key_confidence="expected",
        foreign_keys=(
            ForeignKey("order_id", "orders", "order_id"),
            ForeignKey("product_id", "products", "product_id"),
            ForeignKey("seller_id", "sellers", "seller_id"),
        ),
        notes=("One-to-many with orders: aggregate to order grain BEFORE joining to payments (fan-out risk).",),
        verified_notes=(
            "(order_id, order_item_id) is unique and order_item_id runs 1..n without gaps within an order.",
            "Prices are strictly positive; freight can be zero; both have at most two decimals.",
            "Summing price + freight_value over an order's item rows reproduces the order's payment total (within 0.01 BRL) for the large majority of orders that have both items and payments.",
        ),
    ),
    TableSpec(
        name="order_payments",
        file_name="olist_order_payments_dataset.csv",
        raw_table="olist_order_payments",
        description="Payment rows per order (an order may be paid with several payment methods).",
        grain="One row per (order_id, payment_sequential).",
        columns=(
            _c("order_id", TEXT, "References orders.order_id."),
            _c("payment_sequential", INTEGER, "Sequence number when an order is paid in several parts."),
            _c("payment_type", TEXT, "Payment method as recorded."),
            _c("payment_installments", INTEGER, "Number of instalments chosen."),
            _c("payment_value", NUMERIC, f"Transaction value ({SOURCE_CURRENCY})."),
        ),
        key_columns=("order_id", "payment_sequential"),
        key_confidence="expected",
        foreign_keys=(ForeignKey("order_id", "orders", "order_id"),),
        notes=("One-to-many with orders: aggregate to order grain BEFORE joining to item totals (fan-out risk).",),
        verified_notes=(
            "(order_id, payment_sequential) is unique. payment_type takes credit_card, boleto, voucher, debit_card and not_defined.",
            "A handful of rows have value 0 (vouchers and every not_defined row) and a couple have 0 instalments: they are source edge cases, not errors to drop silently.",
            "Joining payments directly to items multiplies payment amounts (demonstrated in the verification report): always aggregate to order grain first.",
        ),
    ),
    TableSpec(
        name="order_reviews",
        file_name="olist_order_reviews_dataset.csv",
        raw_table="olist_order_reviews",
        description="Customer satisfaction reviews linked to orders.",
        grain="One row per (review_id, order_id). An order can have several reviews and review_id repeats across orders: review_id alone is NOT a key.",
        columns=(
            _c("review_id", TEXT, "Review identifier. Repeats across orders; unique only together with order_id."),
            _c("order_id", TEXT, "References orders.order_id."),
            _c("review_score", INTEGER, "Satisfaction score (1-5 per the dataset description)."),
            _c("review_comment_title", TEXT, "Optional free-text title. May contain personal information - never place in screenshots."),
            _c("review_comment_message", TEXT, "Optional free-text message. May contain personal information - never place in screenshots."),
            _c("review_creation_date", TIMESTAMP, "When the satisfaction survey was sent."),
            _c("review_answer_timestamp", TIMESTAMP, "When the survey was answered."),
        ),
        key_columns=("review_id", "order_id"),
        key_confidence="expected",
        foreign_keys=(ForeignKey("order_id", "orders", "order_id"),),
        notes=("Order-level analysis needs an explicit rule to collapse several reviews per order (see int_order_review_summary).",),
        verified_notes=(
            "(review_id, order_id) is unique (promoted from 'candidate' to 'expected'); review_id on its own is not.",
            "Some orders have two or three reviews; every order has at least one review. review_score is always an integer 1-5.",
            "A few reviews are created before the order's purchase timestamp; many are created before the delivery timestamp (the survey can precede delivery).",
        ),
    ),
    TableSpec(
        name="products",
        file_name="olist_products_dataset.csv",
        raw_table="olist_products",
        description="Product attributes.",
        grain="One row per product_id.",
        columns=(
            _c("product_id", TEXT, "Product key."),
            _c("product_category_name", TEXT, "Category name (Portuguese). May be NULL."),
            _c("product_name_lenght", NUMERIC, "Length of the product name. The source spells the column 'lenght'; the correct spelling is tolerated as absent-optional.", required=False,
               note="Source spelling preserved. Numeric target chosen defensively (counts may be stored as decimals)."),
            _c("product_description_lenght", NUMERIC, "Length of the product description (source spelling preserved).", required=False,
               note="Source spelling preserved. Numeric target chosen defensively."),
            _c("product_photos_qty", NUMERIC, "Number of product photos."),
            _c("product_weight_g", NUMERIC, "Weight in grams."),
            _c("product_length_cm", NUMERIC, "Length in centimetres."),
            _c("product_height_cm", NUMERIC, "Height in centimetres."),
            _c("product_width_cm", NUMERIC, "Width in centimetres."),
        ),
        key_columns=("product_id",),
        key_confidence="expected",
        foreign_keys=(
            ForeignKey("product_category_name", "product_category_name_translation", "product_category_name",
                       kind="lookup", severity="WARN",
                       note="Two categories present in products have no translation row."),
        ),
        verified_notes=(
            "product_id is unique. A cluster of products has NULL category and NULL name/description length/photo count together (no descriptive attributes at all).",
            "Two categories used by products have no English translation: staging must fall back to the Portuguese name and flag it.",
            "Counts and dimensions are whole numbers; a few products have NULL or zero weight.",
            "The source column names are misspelled (product_name_lenght, product_description_lenght) and are preserved as-is.",
        ),
    ),
    TableSpec(
        name="sellers",
        file_name="olist_sellers_dataset.csv",
        raw_table="olist_sellers",
        description="Seller records.",
        grain="One row per seller_id.",
        columns=(
            _c("seller_id", TEXT, "Seller key."),
            _c("seller_zip_code_prefix", TEXT, "First five digits of the seller zip code. TEXT to preserve leading zeros."),
            _c("seller_city", TEXT, "Seller city (free text as recorded)."),
            _c("seller_state", TEXT, "Seller state code."),
        ),
        key_columns=("seller_id",),
        key_confidence="expected",
        foreign_keys=(
            ForeignKey("seller_zip_code_prefix", "geolocation", "geolocation_zip_code_prefix",
                       kind="lookup", severity="INFO", cardinality="many_to_many",
                       note="Geolocation prefixes are not unique; coverage only."),
        ),
        verified_notes=("seller_id is unique and every seller has at least one item.",),
    ),
    TableSpec(
        name="product_category_name_translation",
        file_name="product_category_name_translation.csv",
        raw_table="olist_product_category_name_translation",
        description="Portuguese-to-English product category names.",
        grain="One row per Portuguese category name.",
        columns=(
            _c("product_category_name", TEXT, "Category name (Portuguese)."),
            _c("product_category_name_english", TEXT, "Category name (English)."),
        ),
        key_columns=("product_category_name",),
        key_confidence="expected",
        notes=("Some CSV exports begin with a UTF-8 byte-order mark; it is stripped when reading.",),
        verified_notes=("The inspected file begins with a UTF-8 BOM (handled). Every translated category is used by at least one product.",),
    ),
)

COVERAGE_LINKS: tuple = (
    CoverageLink("orders", "order_items", "order_id", "order_id"),
    CoverageLink("orders", "order_payments", "order_id", "order_id"),
    CoverageLink("orders", "order_reviews", "order_id", "order_id"),
)

TABLES_BY_NAME = {t.name: t for t in TABLES}


def get_table(name: str) -> TableSpec:
    try:
        return TABLES_BY_NAME[name]
    except KeyError:
        raise ConfigError(f"Unknown table {name!r}. Valid names: {', '.join(TABLES_BY_NAME)}.") from None


def select_tables(names: Optional[Sequence[str]] = None) -> list:
    """Return specs for `names` (registry order preserved), or all tables when None/empty."""
    if not names:
        return list(TABLES)
    wanted = {get_table(n).name for n in names}
    return [t for t in TABLES if t.name in wanted]
