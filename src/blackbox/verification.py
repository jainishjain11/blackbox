"""Verification of Phase 1 schema assumptions against the LOADED raw data.

Each check states an assumption, measures it with one SQL query, and gives a verdict:
  CONFIRMED  the measured data is consistent with the assumption
  REFUTED    the measured data contradicts it (the registry/models must not rely on it)
  OBSERVED   a measurement with no pass/fail criterion (describes the data)
  ERROR      the check could not run (message given)
Verdicts describe THE COPY OF THE FILES THAT WAS LOADED. Re-run on your own download to compare.
Raw columns are TEXT, so SQL casts them; a malformed value surfaces as ERROR for that check only.
"""
from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

import psycopg

log = logging.getLogger(__name__)
TS_RE = "^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}$"
KNOWN_STATUSES = ("delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created", "approved")
KNOWN_PAYMENT_TYPES = ("credit_card", "boleto", "voucher", "debit_card", "not_defined")
# Rough bounding box of Brazil incl. islands (deg). Used only to flag implausible coordinates for review.
BR_LAT, BR_LNG = (-34.0, 6.0), (-74.0, -28.0)


@dataclass
class Check:
    id: str
    area: str
    assumption: str
    sql: str
    judge: Callable[[dict], tuple]  # metrics -> (verdict, one-line summary)


@dataclass
class CheckOutcome:
    id: str
    area: str
    assumption: str
    verdict: str
    summary: str
    metrics: dict = field(default_factory=dict)
    seconds: float = 0.0


def _n(x) -> str:
    return f"{x:,}" if isinstance(x, int) else str(x)


def _zero(*keys: str, ok: str, bad: str) -> Callable[[dict], tuple]:
    def j(m: dict) -> tuple:
        offenders = {k: m[k] for k in keys if m[k]}
        return ("CONFIRMED", ok) if not offenders else ("REFUTED", bad + " " + ", ".join(f"{k}={_n(v)}" for k, v in offenders.items()))
    return j


def _observe(fmt: str) -> Callable[[dict], tuple]:
    return lambda m: ("OBSERVED", fmt.format(**{k: (_n(v) if isinstance(v, int) else v) for k, v in m.items()}))


def _dup(table: str, cols: str) -> str:
    return (f"(select coalesce(sum(n-1),0)::bigint from (select count(*) n from raw.{table} "
            f"where {' and '.join(c + ' is not null' for c in cols.split(', '))} group by {cols} having count(*)>1) d)")


CHECKS: list = [
    Check("V01_row_counts", "volume", "Each source file loaded into one raw table.",
          """select (select count(*) from raw.olist_orders) orders, (select count(*) from raw.olist_order_items) order_items,
             (select count(*) from raw.olist_order_payments) order_payments, (select count(*) from raw.olist_order_reviews) order_reviews,
             (select count(*) from raw.olist_customers) customers, (select count(*) from raw.olist_products) products,
             (select count(*) from raw.olist_sellers) sellers, (select count(*) from raw.olist_geolocation) geolocation,
             (select count(*) from raw.olist_product_category_name_translation) translation""",
          _observe("orders={orders}, items={order_items}, payments={order_payments}, reviews={order_reviews}, customers={customers}, "
                   "products={products}, sellers={sellers}, geolocation={geolocation}, translation={translation}")),
    Check("V02_declared_keys_unique", "keys", "Declared keys are unique (orders.order_id, customers.customer_id, products.product_id, sellers.seller_id, "
          "items(order_id,order_item_id), payments(order_id,payment_sequential), reviews(review_id,order_id), translation.product_category_name).",
          f"""select {_dup('olist_orders', 'order_id')} orders, {_dup('olist_customers', 'customer_id')} customers,
              {_dup('olist_products', 'product_id')} products, {_dup('olist_sellers', 'seller_id')} sellers,
              {_dup('olist_order_items', 'order_id, order_item_id')} items,
              {_dup('olist_order_payments', 'order_id, payment_sequential')} payments,
              {_dup('olist_order_reviews', 'review_id, order_id')} reviews_pair,
              {_dup('olist_product_category_name_translation', 'product_category_name')} translation""",
          _zero("orders", "customers", "products", "sellers", "items", "payments", "reviews_pair", "translation",
                ok="all declared keys are unique", bad="duplicate extra rows:")),
    Check("V03_review_id_alone_unique", "keys", "review_id on its own uniquely identifies a review row.",
          """select count(*) rows, count(distinct review_id) distinct_review_id,
             (select count(*) from (select review_id from raw.olist_order_reviews group by 1 having count(*)>1) t) review_ids_repeated
             from raw.olist_order_reviews""",
          lambda m: ("CONFIRMED", "review_id is unique") if m["review_ids_repeated"] == 0 else
          ("REFUTED", f"{_n(m['review_ids_repeated'])} review_id values repeat ({_n(m['rows'])} rows, {_n(m['distinct_review_id'])} distinct): use (review_id, order_id)")),
    Check("V04_reviews_per_order", "grain", "An order has at most one review.",
          """select count(*) filter (where n=1) orders_1, count(*) filter (where n=2) orders_2, count(*) filter (where n>=3) orders_3plus,
             max(n) max_reviews, (select count(*) from raw.olist_orders o where not exists (select 1 from raw.olist_order_reviews r where r.order_id=o.order_id)) orders_without_review
             from (select order_id, count(*) n from raw.olist_order_reviews group by 1) t""",
          lambda m: ("CONFIRMED", "at most one review per order") if m["orders_2"] == 0 and m["orders_3plus"] == 0 else
          ("REFUTED", f"orders with 2 reviews={_n(m['orders_2'])}, 3+={_n(m['orders_3plus'])} (max {m['max_reviews']}); order grain needs a deduplication rule. Orders without a review={_n(m['orders_without_review'])}")),
    Check("V05_foreign_keys", "relationships", "Every hard reference resolves (orders->customers; items->orders/products/sellers; payments->orders; reviews->orders).",
          """select (select count(*) from raw.olist_orders o where not exists (select 1 from raw.olist_customers c where c.customer_id=o.customer_id)) orders_customer,
             (select count(*) from raw.olist_order_items i where not exists (select 1 from raw.olist_orders o where o.order_id=i.order_id)) items_order,
             (select count(*) from raw.olist_order_items i where not exists (select 1 from raw.olist_products p where p.product_id=i.product_id)) items_product,
             (select count(*) from raw.olist_order_items i where not exists (select 1 from raw.olist_sellers s where s.seller_id=i.seller_id)) items_seller,
             (select count(*) from raw.olist_order_payments p where not exists (select 1 from raw.olist_orders o where o.order_id=p.order_id)) payments_order,
             (select count(*) from raw.olist_order_reviews r where not exists (select 1 from raw.olist_orders o where o.order_id=r.order_id)) reviews_order""",
          _zero("orders_customer", "items_order", "items_product", "items_seller", "payments_order", "reviews_order",
                ok="no orphan rows on any hard reference", bad="orphan rows:")),
    Check("V06_timestamp_format", "types", "All timestamp columns use ISO 'YYYY-MM-DD HH:MM:SS'.",
          f"""select
             (select count(*) from raw.olist_orders where (order_purchase_timestamp !~ '{TS_RE}') or (order_approved_at is not null and order_approved_at !~ '{TS_RE}')
                 or (order_delivered_carrier_date is not null and order_delivered_carrier_date !~ '{TS_RE}')
                 or (order_delivered_customer_date is not null and order_delivered_customer_date !~ '{TS_RE}') or (order_estimated_delivery_date !~ '{TS_RE}')) orders_bad,
             (select count(*) from raw.olist_order_items where shipping_limit_date !~ '{TS_RE}') items_bad,
             (select count(*) from raw.olist_order_reviews where review_creation_date !~ '{TS_RE}' or review_answer_timestamp !~ '{TS_RE}') reviews_bad""",
          _zero("orders_bad", "items_bad", "reviews_bad", ok="every timestamp value matches the ISO shape", bad="rows with non-ISO timestamps:")),
    Check("V07_money_and_count_domains", "types", "Item price > 0, freight >= 0, payment_value >= 0, instalments >= 1, sequence >= 1; money has <= 2 decimals.",
          """select count(*) filter (where price::numeric<=0) nonpositive_price, count(*) filter (where freight_value::numeric<0) negative_freight,
             count(*) filter (where freight_value::numeric=0) zero_freight_rows,
             count(*) filter (where price !~ '^[0-9]+(\\.[0-9]{1,2})?$' or freight_value !~ '^[0-9]+(\\.[0-9]{1,2})?$') items_more_than_2dp,
             (select count(*) from raw.olist_order_payments where payment_value::numeric<0) negative_payment,
             (select count(*) from raw.olist_order_payments where payment_value::numeric=0) zero_payment_rows,
             (select count(*) from raw.olist_order_payments where payment_installments::int<1) installments_below_1,
             (select count(*) from raw.olist_order_payments where payment_sequential::int<1) sequential_below_1,
             (select count(*) from raw.olist_order_payments where payment_value !~ '^[0-9]+(\\.[0-9]{1,2})?$') payments_more_than_2dp
             from raw.olist_order_items""",
          lambda m: ("CONFIRMED" if not any(m[k] for k in ("nonpositive_price", "negative_freight", "negative_payment", "items_more_than_2dp", "payments_more_than_2dp")) and not m["sequential_below_1"] else "REFUTED",
                     f"nonpositive price={_n(m['nonpositive_price'])}, negative freight={_n(m['negative_freight'])}, negative payment={_n(m['negative_payment'])}, >2dp values={_n(m['items_more_than_2dp'] + m['payments_more_than_2dp'])}; "
                     f"edge cases: zero-freight item rows={_n(m['zero_freight_rows'])}, zero-value payment rows={_n(m['zero_payment_rows'])}, instalments below 1={_n(m['installments_below_1'])}")),
    Check("V08_order_status_domain", "lifecycle", f"order_status is one of {', '.join(KNOWN_STATUSES)}.",
          f"""select count(*) filter (where order_status not in {KNOWN_STATUSES}) unknown_status_rows,
             (select jsonb_object_agg(order_status, n) from (select order_status, count(*) n from raw.olist_orders group by 1) t) distribution from raw.olist_orders""",
          lambda m: ("CONFIRMED" if not m["unknown_status_rows"] else "REFUTED", f"unknown status rows={_n(m['unknown_status_rows'])}; distribution={m['distribution']}")),
    Check("V09_lifecycle_null_consistency", "lifecycle", "A 'delivered' order has approval, carrier and delivery timestamps; only 'delivered' orders have a delivery timestamp.",
          """select count(*) filter (where order_status='delivered') delivered,
             count(*) filter (where order_status='delivered' and order_approved_at is null) delivered_no_approval,
             count(*) filter (where order_status='delivered' and order_delivered_carrier_date is null) delivered_no_carrier,
             count(*) filter (where order_status='delivered' and order_delivered_customer_date is null) delivered_no_delivery_ts,
             count(*) filter (where order_status<>'delivered' and order_delivered_customer_date is not null) delivery_ts_but_not_delivered,
             count(*) filter (where order_status='canceled' and order_delivered_customer_date is not null) canceled_with_delivery_ts
             from raw.olist_orders""",
          lambda m: ("CONFIRMED", "lifecycle timestamps consistent with status") if not any(m[k] for k in m if k != "delivered") else
          ("REFUTED", f"of {_n(m['delivered'])} delivered orders: {_n(m['delivered_no_approval'])} lack approval, {_n(m['delivered_no_carrier'])} lack carrier, {_n(m['delivered_no_delivery_ts'])} lack delivery timestamp; "
           f"{_n(m['delivery_ts_but_not_delivered'])} non-delivered orders have a delivery timestamp ({_n(m['canceled_with_delivery_ts'])} of them canceled)")),
    Check("V10_lifecycle_ordering", "lifecycle", "Timestamps are in lifecycle order: purchase <= approval <= carrier handoff <= customer delivery.",
          """with o as (select order_purchase_timestamp::timestamp p, order_approved_at::timestamp a, order_delivered_carrier_date::timestamp c,
             order_delivered_customer_date::timestamp d, order_estimated_delivery_date::timestamp e from raw.olist_orders)
             select count(*) filter (where a<p) approval_before_purchase, count(*) filter (where c<a) carrier_before_approval,
             count(*) filter (where c<p) carrier_before_purchase, count(*) filter (where d<c) delivery_before_carrier,
             count(*) filter (where d<p) delivery_before_purchase, count(*) filter (where e<p) estimate_before_purchase from o""",
          lambda m: ("CONFIRMED", "all comparable timestamp pairs are in order") if not any(m.values()) else
          ("REFUTED", "orders violating lifecycle order: " + ", ".join(f"{k}={_n(v)}" for k, v in m.items() if v) + " -> durations must be flagged, never silently trusted")),
    Check("V11_payment_semantics", "money", "Order payment total equals the sum of item price + freight over the order's item rows.",
          """with it as (select order_id, sum(price::numeric+freight_value::numeric) expected from raw.olist_order_items group by 1),
             pay as (select order_id, sum(payment_value::numeric) paid from raw.olist_order_payments group by 1),
             j as (select round(pay.paid-it.expected,2) diff from it join pay using(order_id))
             select count(*) comparable, count(*) filter (where diff=0) exact, count(*) filter (where abs(diff)<=0.01) within_1_centavo,
             count(*) filter (where diff>0.01) overpaid, count(*) filter (where diff<-0.01) underpaid,
             coalesce(sum(diff) filter (where abs(diff)>0.01),0) net_diff_beyond_tolerance from j""",
          lambda m: ("OBSERVED", f"{_n(m['within_1_centavo'])} of {_n(m['comparable'])} comparable orders ({100.0*m['within_1_centavo']/max(m['comparable'],1):.2f}%) are within 0.01 BRL; "
                     f"overpaid={_n(m['overpaid'])}, underpaid={_n(m['underpaid'])}, net difference beyond tolerance={m['net_diff_beyond_tolerance']} BRL")),
    Check("V12_join_fanout_risk", "money", "Joining items to payments directly would multiply amounts (one-to-many x one-to-many).",
          """select (select sum(payment_value::numeric) from raw.olist_order_payments) correct_total_payments,
             (select sum(p.payment_value::numeric) from raw.olist_order_items i join raw.olist_order_payments p using(order_id)) naive_joined_total""",
          lambda m: ("CONFIRMED", f"naive join total {m['naive_joined_total']} vs correct {m['correct_total_payments']} BRL (inflation {100.0*(float(m['naive_joined_total'])/float(m['correct_total_payments'])-1):.1f}%)")
          if m["naive_joined_total"] != m["correct_total_payments"] else ("REFUTED", "naive join did not change the total on this data")),
    Check("V13_payment_domains", "money", f"payment_type is one of {', '.join(KNOWN_PAYMENT_TYPES)}; payment rows have positive value.",
          f"""select count(*) filter (where payment_type not in {KNOWN_PAYMENT_TYPES}) unknown_type_rows,
             count(*) filter (where payment_type='not_defined') not_defined_rows, count(*) filter (where payment_value::numeric=0) zero_value_rows,
             count(*) filter (where payment_installments::int=0) zero_installment_rows,
             (select jsonb_object_agg(payment_type, n) from (select payment_type, count(*) n from raw.olist_order_payments group by 1) t) distribution
             from raw.olist_order_payments""",
          lambda m: ("CONFIRMED" if not (m["unknown_type_rows"] or m["zero_value_rows"] or m["zero_installment_rows"]) else "REFUTED",
                     f"distribution={m['distribution']}; zero-value rows={_n(m['zero_value_rows'])}, 'not_defined' rows={_n(m['not_defined_rows'])}, zero-instalment rows={_n(m['zero_installment_rows'])}")),
    Check("V14_item_sequence", "grain", "order_item_id runs 1..n without gaps within each order.",
          """with g as (select order_id, count(*) n, min(order_item_id::int) mn, max(order_item_id::int) mx from raw.olist_order_items group by 1)
             select count(*) orders_with_items, count(*) filter (where mn<>1 or mx<>n) broken_sequences, max(n) max_items_per_order from g""",
          lambda m: ("CONFIRMED" if not m["broken_sequences"] else "REFUTED", f"broken sequences={_n(m['broken_sequences'])} of {_n(m['orders_with_items'])} orders with items (max {m['max_items_per_order']} items/order)")),
    Check("V15_order_coverage", "relationships", "Every order has item rows and payment rows.",
          """with i as (select distinct order_id from raw.olist_order_items), p as (select distinct order_id from raw.olist_order_payments)
             select count(*) filter (where i.order_id is null) orders_without_items,
             count(*) filter (where p.order_id is null) orders_without_payments,
             count(*) filter (where i.order_id is null and p.order_id is not null) payments_without_items,
             (select jsonb_object_agg(order_status, n) from (select o2.order_status, count(*) n from raw.olist_orders o2
                left join i i2 using(order_id) where i2.order_id is null group by 1) t) no_items_by_status
             from raw.olist_orders o left join i using(order_id) left join p using(order_id)""",
          lambda m: ("CONFIRMED", "every order has items and payments") if not (m["orders_without_items"] or m["orders_without_payments"]) else
          ("REFUTED", f"orders without items={_n(m['orders_without_items'])} (by status {m['no_items_by_status']}), of which with payment rows={_n(m['payments_without_items'])}; orders without payments={_n(m['orders_without_payments'])}")),
    Check("V16_product_nulls_and_translation", "products", "Every product has a category with an English translation.",
          """select count(*) products, count(*) filter (where p.product_category_name is null) null_category,
             count(*) filter (where p.product_category_name is null and (p.product_name_lenght is not null or p.product_photos_qty is not null)) null_category_but_other_attrs,
             count(*) filter (where p.product_weight_g is null) null_weight, count(*) filter (where p.product_weight_g::numeric=0) zero_weight,
             count(*) filter (where p.product_category_name is not null and t.product_category_name is null) untranslated_products,
             (select jsonb_agg(distinct p2.product_category_name) from raw.olist_products p2
                left join raw.olist_product_category_name_translation t2 using(product_category_name)
                where p2.product_category_name is not null and t2.product_category_name is null) untranslated_categories,
             count(*) filter (where p.product_name_lenght ~ '\\.' or p.product_description_lenght ~ '\\.' or p.product_photos_qty ~ '\\.' or p.product_weight_g ~ '\\.' or p.product_length_cm ~ '\\.' or p.product_height_cm ~ '\\.' or p.product_width_cm ~ '\\.') decimal_looking_counts
             from raw.olist_products p left join raw.olist_product_category_name_translation t using(product_category_name)""",
          lambda m: ("REFUTED", f"{_n(m['null_category'])} products have no category (all other descriptive attributes NULL together: {m['null_category_but_other_attrs'] == 0}); "
                     f"{_n(m['untranslated_products'])} products in {m['untranslated_categories']} have no translation; NULL weight={_n(m['null_weight'])}, zero weight={_n(m['zero_weight'])}; decimal-looking counts={_n(m['decimal_looking_counts'])}")
          if (m["null_category"] or m["untranslated_products"]) else ("CONFIRMED", "complete categories and translations")),
    Check("V17_customer_identity", "customers", "customer_id is order-scoped; customer_unique_id identifies a person across orders (used for repeat-purchase analysis).",
          """select (select max(c) from (select customer_id, count(*) c from raw.olist_orders group by 1) t) max_orders_per_customer_id,
             (select count(distinct customer_unique_id) from raw.olist_customers) unique_customers,
             (select count(*) from raw.olist_customers) customer_ids,
             (select count(*) from (select c.customer_unique_id from raw.olist_orders o join raw.olist_customers c using(customer_id) group by 1 having count(*)>1) t) repeat_customers,
             (select max(c) from (select c.customer_unique_id, count(*) c from raw.olist_orders o join raw.olist_customers c using(customer_id) group by 1) t) max_orders_per_unique_id,
             (select count(*) from raw.olist_customers where length(customer_zip_code_prefix)<>5) zip_not_5_chars""",
          lambda m: ("CONFIRMED" if m["max_orders_per_customer_id"] == 1 and m["unique_customers"] < m["customer_ids"] else "REFUTED",
                     f"max orders per customer_id={m['max_orders_per_customer_id']}; {_n(m['customer_ids'])} customer_ids map to {_n(m['unique_customers'])} unique customers; "
                     f"{_n(m['repeat_customers'])} repeat customers (max {m['max_orders_per_unique_id']} orders); zip not 5 chars={_n(m['zip_not_5_chars'])}")),
    Check("V18_geolocation", "geolocation", "Geolocation has one row per zip prefix and plausible Brazilian coordinates.",
          f"""select count(*) rows, count(distinct geolocation_zip_code_prefix) distinct_zips,
             (select coalesce(sum(n-1),0)::bigint from (select count(*) n from raw.olist_geolocation group by geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state having count(*)>1) d) exact_duplicate_extra_rows,
             count(*) filter (where geolocation_lat::numeric not between {BR_LAT[0]} and {BR_LAT[1]} or geolocation_lng::numeric not between {BR_LNG[0]} and {BR_LNG[1]}) outside_brazil_box
             from raw.olist_geolocation""",
          lambda m: ("REFUTED" if m["rows"] > m["distinct_zips"] or m["outside_brazil_box"] else "CONFIRMED",
                     f"{_n(m['rows'])} rows for {_n(m['distinct_zips'])} distinct zip prefixes; exact-duplicate extra rows={_n(m['exact_duplicate_extra_rows'])}; "
                     f"coordinates outside the rough Brazil box={_n(m['outside_brazil_box'])} -> aggregate per prefix before any join; do not trust raw coordinates blindly")),
    Check("V19_text_hygiene", "hygiene", "Status/type/state/city text has no leading/trailing whitespace and consistent case.",
          """select (select count(*) from raw.olist_orders where order_status<>btrim(order_status)) status_ws,
             (select count(*) from raw.olist_order_payments where payment_type<>btrim(payment_type)) paytype_ws,
             (select count(*) from raw.olist_customers where customer_city<>btrim(customer_city) or customer_state<>btrim(customer_state)) customer_ws,
             (select count(*) from raw.olist_customers where customer_state<>upper(customer_state)) customer_state_not_upper,
             (select count(*) from raw.olist_customers where customer_city<>lower(customer_city)) customer_city_not_lower,
             (select count(*) from raw.olist_sellers where seller_city<>btrim(seller_city) or seller_state<>btrim(seller_state)) seller_ws""",
          _zero("status_ws", "paytype_ws", "customer_ws", "customer_state_not_upper", "customer_city_not_lower", "seller_ws",
                ok="no whitespace or case inconsistencies in the checked text columns", bad="rows:")),
    Check("V20_time_window", "volume", "Purchases cover a bounded historical window.",
          "select min(order_purchase_timestamp) first_purchase, max(order_purchase_timestamp) last_purchase, count(distinct substr(order_purchase_timestamp,1,7)) distinct_months from raw.olist_orders",
          _observe("first purchase {first_purchase}, last {last_purchase}, {distinct_months} distinct calendar months (early/late months are sparse: check before trends)")),
    Check("V21_freight_vs_price", "money", "Freight is a small fraction of item price.",
          """select count(*) item_rows, count(*) filter (where freight_value::numeric>price::numeric) freight_above_price,
             round(percentile_cont(0.5) within group (order by freight_value::numeric/price::numeric)::numeric,4) median_ratio,
             round(percentile_cont(0.99) within group (order by freight_value::numeric/price::numeric)::numeric,4) p99_ratio,
             round(max(freight_value::numeric/price::numeric),2) max_ratio from raw.olist_order_items""",
          _observe("median freight/price per item row={median_ratio}, p99={p99_ratio}, max={max_ratio}; item rows with freight above price={freight_above_price} of {item_rows}")),
    Check("V22_review_dates", "reviews", "Review dates follow purchase and answer follows creation.",
          """select count(*) reviews, count(*) filter (where r.review_answer_timestamp::timestamp < r.review_creation_date::timestamp) answer_before_creation,
             count(*) filter (where r.review_creation_date::timestamp < o.order_purchase_timestamp::timestamp) created_before_purchase,
             count(*) filter (where o.order_delivered_customer_date is not null and r.review_creation_date::timestamp < o.order_delivered_customer_date::timestamp) created_before_delivery
             from raw.olist_order_reviews r join raw.olist_orders o using(order_id)""",
          lambda m: ("CONFIRMED" if not (m["answer_before_creation"] or m["created_before_purchase"]) else "REFUTED",
                     f"answer before creation={_n(m['answer_before_creation'])}, created before purchase={_n(m['created_before_purchase'])}; created before delivery={_n(m['created_before_delivery'])} (survey may precede delivery; not an error by itself)")),
]


def run_checks(conn: psycopg.Connection, only: Optional[list] = None) -> list:
    out = []
    conn.execute("SET statement_timeout = '120s'")  # a slow check must fail fast, not hang the run
    conn.commit()
    for c in CHECKS:
        if only and c.id not in only:
            continue
        t0 = time.monotonic()
        try:
            cur = conn.execute(c.sql)
            row = cur.fetchone()
            metrics = dict(zip([d.name for d in cur.description], row))
            verdict, summary = c.judge(metrics)
        except Exception as exc:  # one bad check must not hide the others
            conn.rollback()
            metrics, verdict, summary = {}, "ERROR", f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
        conn.commit()
        out.append(CheckOutcome(c.id, c.area, c.assumption, verdict, summary, _jsonable(metrics), round(time.monotonic() - t0, 3)))
    return out


def _jsonable(m: dict) -> dict:
    from decimal import Decimal
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in m.items()}


def to_report(outcomes: list, provenance: Optional[dict] = None) -> dict:
    counts = {}
    for o in outcomes:
        counts[o.verdict] = counts.get(o.verdict, 0) + 1
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provenance": provenance or {},
            "verdict_counts": counts, "checks": [asdict(o) for o in outcomes]}


def to_markdown(report: dict) -> str:
    out = ["# Data verification report", "",
           f"Generated: {report['generated_at']}", "",
           "Verdicts describe **the files that were loaded**, not the dataset in general. "
           "Re-run `blackbox verify-data` on your own download and compare.", ""]
    if report.get("provenance"):
        out += ["## Provenance of the inspected files", "", "```json", __import__("json").dumps(report["provenance"], indent=2), "```", ""]
    out += ["## Summary", "", ", ".join(f"{k}: {v}" for k, v in sorted(report["verdict_counts"].items())), "",
            "| check | area | verdict | finding |", "|---|---|---|---|"]
    for c in report["checks"]:
        out.append(f"| {c['id']} | {c['area']} | **{c['verdict']}** | {c['summary'].replace('|', '/')} |")
    out += ["", "## Assumptions tested", ""]
    for c in report["checks"]:
        out.append(f"- **{c['id']}**: {c['assumption']}")
    return "\n".join(out) + "\n"
