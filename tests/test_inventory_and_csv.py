import hashlib

import pytest

from blackbox.csv_utils import RowStats, check_header, iter_data_rows, read_header, sha256_file
from blackbox.errors import MissingSourceFilesError, SourceFileError
from blackbox.inventory import build_inventory, format_inventory, missing_files_message, require_files
from blackbox.olist_schema import DATASET_URL, get_table


# ---------------- inventory ----------------
def test_inventory_finds_all_fixture_files(fixture_dir):
    inv = build_inventory(fixture_dir)
    assert len(inv.present) == 9 and inv.missing == []
    require_files(inv)  # must not raise
    assert "Found 9 of 9" in format_inventory(inv)


def test_inventory_missing_dir_gives_instructions(tmp_path):
    inv = build_inventory(tmp_path / "does_not_exist")
    assert not inv.data_dir_exists and len(inv.missing) == 9
    with pytest.raises(MissingSourceFilesError) as e:
        require_files(inv)
    msg = str(e.value)
    assert DATASET_URL in msg and "BLACKBOX_DATA_DIR" in msg and "olist_orders_dataset.csv" in msg


def test_inventory_detects_files_in_subfolder(tmp_path):
    nested = tmp_path / "archive"
    nested.mkdir()
    (nested / "olist_orders_dataset.csv").write_text("order_id\n", encoding="utf-8")
    inv = build_inventory(tmp_path, ["orders"])
    assert inv.missing[0].found_elsewhere == nested / "olist_orders_dataset.csv"
    assert "sub-folder" in missing_files_message(inv)


def test_inventory_lists_unexpected_csvs_and_respects_table_filter(fixture_copy):
    (fixture_copy / "stray.csv").write_text("a\n1\n", encoding="utf-8")
    inv = build_inventory(fixture_copy, ["orders"])
    assert [f.spec.name for f in inv.files] == ["orders"]
    assert [p.name for p in inv.unexpected] == ["stray.csv"]


# ---------------- csv helpers ----------------
def test_header_ok_on_fixture(fixture_dir):
    spec = get_table("orders")
    hc = check_header(fixture_dir / spec.file_name, spec)
    assert hc.ok and hc.missing_required == [] and hc.unexpected == []


def test_bom_is_stripped(tmp_path):
    p = tmp_path / "product_category_name_translation.csv"
    p.write_bytes(b"\xef\xbb\xbfproduct_category_name,product_category_name_english\na,b\n")
    assert read_header(p)[0] == "product_category_name"


def test_missing_required_unexpected_and_optional(tmp_path):
    spec = get_table("products")
    p = tmp_path / spec.file_name
    p.write_text("product_id,extra_col,product_photos_qty\np1,x,1\n", encoding="utf-8")
    hc = check_header(p, spec)
    assert not hc.ok
    assert "product_category_name" in hc.missing_required
    assert hc.unexpected == ["extra_col"]
    assert "product_name_lenght" in hc.missing_optional


def test_duplicate_header_names_detected(tmp_path):
    spec = get_table("sellers")
    p = tmp_path / spec.file_name
    p.write_text("seller_id,seller_id,seller_zip_code_prefix,seller_city,seller_state\n", encoding="utf-8")
    hc = check_header(p, spec)
    assert hc.duplicated == ["seller_id"] and not hc.ok


def test_empty_file_and_bad_encoding_raise_helpful_errors(tmp_path):
    empty = tmp_path / "e.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(SourceFileError, match="empty"):
        read_header(empty)
    bad = tmp_path / "b.csv"
    bad.write_bytes(b"col\n\xff\xfe\xfa\n")
    with pytest.raises(SourceFileError, match="UTF-8"):
        list(iter_data_rows(bad, 1))


def test_ragged_row_error_names_record_and_line(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("a,b\n1,2\n3\n", encoding="utf-8")
    with pytest.raises(SourceFileError, match=r"record 2 \(file line 3\) has 1 fields"):
        list(iter_data_rows(p, 2))


def test_blank_lines_skipped_and_counted_and_quoted_newlines_are_one_record(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text('a,b\n1,"x\ny"\n\n2,z\n', encoding="utf-8")
    stats = RowStats()
    rows = list(iter_data_rows(p, 2, stats))
    assert [r for _, r in rows] == [["1", "x\ny"], ["2", "z"]]
    assert [n for n, _ in rows] == [1, 2]
    assert stats.blank_lines == 1 and stats.records == 2


def test_sha256_matches_hashlib(fixture_dir):
    p = fixture_dir / "olist_sellers_dataset.csv"
    assert sha256_file(p) == hashlib.sha256(p.read_bytes()).hexdigest()
