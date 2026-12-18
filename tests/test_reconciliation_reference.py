from decimal import Decimal

from blackbox.reconciliation_reference import compare, reference_reconciliation


def test_fixture_expected_statuses(fixture_dir):
    r = reference_reconciliation(fixture_dir)
    assert r["orders"] == 5
    assert r["status_counts"] == {"reconciled": 3, "items_without_payment": 1, "no_items_no_payments": 1}
    assert r["amounts"]["items_without_payment"] == "53.00"          # o004: 45.90 + 7.10
    assert r["total_paid"] == "295.50" and r["total_expected"] == "348.50"


def _mini(tmp_path, items, payments, orders=("o1",)):
    (tmp_path / "olist_orders_dataset.csv").write_text("order_id\n" + "\n".join(orders) + "\n", encoding="utf-8")
    (tmp_path / "olist_order_items_dataset.csv").write_text("order_id,price,freight_value\n" + "\n".join(f"o1,{a},{b}" for a, b in items) + "\n", encoding="utf-8")
    (tmp_path / "olist_order_payments_dataset.csv").write_text("order_id,payment_value\n" + "\n".join(f"o1,{p}" for p in payments) + "\n", encoding="utf-8")
    return reference_reconciliation(tmp_path)


def test_tolerance_boundary_is_exact_decimal(tmp_path):
    assert _mini(tmp_path, [("10.00", "1.00")], ["11.01"])["status_counts"] == {"reconciled": 1}   # +0.01 -> within tolerance
    assert _mini(tmp_path, [("10.00", "1.00")], ["11.02"])["status_counts"] == {"overpaid": 1}      # +0.02 -> exception
    assert _mini(tmp_path, [("10.00", "1.00")], ["10.98"])["status_counts"] == {"underpaid": 1}


def test_no_floating_point_drift(tmp_path):
    # 0.10 + 0.20 != 0.30 in binary floating point; Decimal must reconcile this exactly
    r = _mini(tmp_path, [("0.10", "0.00"), ("0.20", "0.00")], ["0.30"])
    assert r["status_counts"] == {"reconciled": 1} and r["total_expected"] == "0.30"


def test_multiple_payment_rows_are_summed_not_joined(tmp_path):
    r = _mini(tmp_path, [("50.00", "0.00"), ("50.00", "0.00")], ["60.00", "40.00"])   # 2 items x 2 payments: a naive join would give 4 rows
    assert r["status_counts"] == {"reconciled": 1} and r["total_paid"] == "100.00"


def test_compare_reports_each_difference():
    a = {"orders": 2, "status_counts": {"reconciled": 2}, "amounts": {"overpaid": "0"}, "total_paid": "1.00", "total_expected": "1.00", "net_difference_beyond_tolerance": "0"}
    assert compare(a, a) == []
    b = {**a, "status_counts": {"reconciled": 1, "overpaid": 1}, "total_paid": "1.01"}
    msgs = compare(a, b)
    assert any("overpaid" in m for m in msgs) and any("total_paid" in m for m in msgs)
