import re

from blackbox.verification import CHECKS, CheckOutcome, to_markdown, to_report


def test_check_ids_are_unique_and_documented():
    ids = [c.id for c in CHECKS]
    assert len(ids) == len(set(ids)) and len(ids) >= 20
    for c in CHECKS:
        assert re.match(r"^V\d{2}_[a-z0-9_]+$", c.id), c.id
        assert c.assumption.strip() and c.area


def test_no_correlated_exists_inside_aggregate_filter():
    """Regression guard: `count(*) filter (where not exists (select ... correlated))` runs a sub-plan per
    row (it cannot become an anti-join) and made V15 run for >10 minutes on ~100k orders."""
    bad = re.compile(r"filter\s*\(\s*where[^)]*\b(not\s+)?exists\s*\(", re.I | re.S)
    offenders = [c.id for c in CHECKS if bad.search(c.sql)]
    assert offenders == []


def test_every_check_returns_a_single_row_shape_and_has_no_write_statements():
    for c in CHECKS:
        low = c.sql.lower()
        assert low.lstrip().startswith(("select", "with")), c.id
        assert not re.search(r"\b(insert|update|delete|drop|truncate|alter|create)\b", low), c.id


def test_judges_handle_clean_and_dirty_metrics():
    by_id = {c.id: c for c in CHECKS}
    assert by_id["V02_declared_keys_unique"].judge(dict(orders=0, customers=0, products=0, sellers=0, items=0, payments=0, reviews_pair=0, translation=0))[0] == "CONFIRMED"
    verdict, msg = by_id["V02_declared_keys_unique"].judge(dict(orders=3, customers=0, products=0, sellers=0, items=0, payments=0, reviews_pair=0, translation=0))
    assert verdict == "REFUTED" and "orders=3" in msg
    assert by_id["V03_review_id_alone_unique"].judge(dict(rows=10, distinct_review_id=9, review_ids_repeated=1))[0] == "REFUTED"


def test_report_and_markdown_rendering():
    out = [CheckOutcome("V99_x", "demo", "an assumption", "REFUTED", "found | pipe", {"a": 1}, 0.1)]
    rep = to_report(out, {"source_note": "unit test"})
    assert rep["verdict_counts"] == {"REFUTED": 1}
    md = to_markdown(rep)
    assert "V99_x" in md and "found / pipe" in md and "re-run" in md.lower()
