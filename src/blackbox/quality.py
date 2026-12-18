"""Database quality checks on the `raw` layer.

These are DIAGNOSTICS about the supplied data, not business findings: a failed check means
"modelling assumptions need review", never "money was lost". Statuses:
PASS / INFO (informational, never fails) / WARN / FAIL / SKIP (could not run, with reason).
Type checks test shape only (see olist_schema.TYPE_PATTERNS); calendar validity is checked when
timestamps are cast in staging (Phase 2).
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional, Sequence

import psycopg
from psycopg import sql

from blackbox.db import table_exists
from blackbox.olist_schema import COVERAGE_LINKS, TYPE_PATTERNS, TableSpec, get_table, select_tables

log = logging.getLogger(__name__)
STATUS_ORDER = {"PASS": 0, "INFO": 0, "SKIP": 1, "WARN": 2, "FAIL": 3}


@dataclass
class CheckResult:
    check_id: str
    category: str
    target: str
    status: str
    message: str
    affected_rows: Optional[int] = None
    total_rows: Optional[int] = None
    samples: list = field(default_factory=list)


@dataclass
class QualityReport:
    generated_at: str
    results: list = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    def worst(self) -> str:
        return max((r.status for r in self.results), key=lambda s: STATUS_ORDER[s], default="PASS")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["summary"] = {s: self.count(s) for s in ("PASS", "INFO", "SKIP", "WARN", "FAIL")}
        return d

    def format_text(self, show_pass: bool = True) -> str:
        lines = []
        for r in self.results:
            if r.status == "PASS" and not show_pass:
                continue
            lines.append(f"[{r.status:<4}] {r.category:<20} {r.target}: {r.message}")
            for s in r.samples:
                lines.append(f"         sample: {s}")
        lines.append("")
        lines.append("Summary: " + ", ".join(f"{s}={self.count(s)}" for s in ("PASS", "INFO", "SKIP", "WARN", "FAIL")))
        return "\n".join(lines)

    def format_markdown(self) -> str:
        out = ["# Quality report", "", f"Generated: {self.generated_at}", "",
               "> Diagnostics on the loaded raw data. A failed check means a modelling assumption needs review; "
               "it is not evidence of loss or wrongdoing.", "",
               "| status | category | target | message |", "|---|---|---|---|"]
        for r in self.results:
            out.append(f"| {r.status} | {r.category} | `{r.target}` | {r.message} |")
        out += ["", "Summary: " + ", ".join(f"{s}={self.count(s)}" for s in ("PASS", "INFO", "SKIP", "WARN", "FAIL"))]
        return "\n".join(out)


def _fq(spec: TableSpec) -> sql.Identifier:
    return sql.Identifier("raw", spec.raw_table)


def _ident(*names: str) -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(n) for n in names)


def _n(x: int) -> str:
    return f"{x:,}"


def _scalar(conn: psycopg.Connection, query, params=None):
    return conn.execute(query, params).fetchone()[0]


def _samples(conn: psycopg.Connection, query, limit: int) -> list:
    return [" | ".join("NULL" if v is None else str(v) for v in row)
            for row in conn.execute(query, (limit,)).fetchall()]


def _check_required_columns(conn, spec: TableSpec) -> CheckResult:
    present = {r[0] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='raw' AND table_name=%s",
        (spec.raw_table,))}
    missing = [c for c in spec.column_names if c not in present]
    status = "FAIL" if missing else "PASS"
    msg = f"missing column(s) in database table: {', '.join(missing)}" if missing else \
        f"all {len(spec.column_names)} registry columns exist"
    return CheckResult("required_columns", "required_columns", f"raw.{spec.raw_table}", status, msg)


def _check_load_audit(conn, spec: TableSpec, total: int) -> CheckResult:
    row = conn.execute(
        "SELECT rows_loaded FROM raw._load_log WHERE table_name=%s AND status='loaded' "
        "ORDER BY load_id DESC LIMIT 1", (spec.raw_table,)).fetchone()
    target = f"raw.{spec.raw_table}"
    if row is None:
        return CheckResult("load_audit", "load_audit", target, "INFO", "no successful load recorded in raw._load_log")
    if row[0] != total:
        return CheckResult("load_audit", "load_audit", target, "WARN",
                           f"table has {_n(total)} rows but the last recorded load wrote {_n(row[0])} "
                           "(table changed after loading?)", abs(total - row[0]), total)
    return CheckResult("load_audit", "load_audit", target, "PASS", f"row count matches the last recorded load ({_n(total)})")


def _check_nulls(conn, spec: TableSpec, total: int) -> list:
    """One pass: NULL counts for key / foreign-key columns, plus all-NULL column detection."""
    cols = spec.column_names
    q = sql.SQL("SELECT {} FROM {}").format(
        sql.SQL(", ").join(sql.SQL("count({})").format(sql.Identifier(c)) for c in cols), _fq(spec))
    non_null = dict(zip(cols, conn.execute(q).fetchone()))
    target = f"raw.{spec.raw_table}"
    out = []
    key_fail = "FAIL" if spec.key_confidence == "expected" else "WARN"
    for c in spec.key_columns:
        nulls = total - non_null[c]
        out.append(CheckResult("key_nulls", "key_nulls", f"{target}.{c}", key_fail if nulls else "PASS",
                               f"{_n(nulls)} of {_n(total)} rows have NULL in key column" if nulls
                               else f"no NULLs in key column ({_n(total)} rows)", nulls, total))
    for fk in spec.foreign_keys:
        if fk.kind != "fk" or fk.column in spec.key_columns:
            continue
        nulls = total - non_null[fk.column]
        out.append(CheckResult("fk_nulls", "key_nulls", f"{target}.{fk.column}", fk.severity if nulls else "PASS",
                               f"{_n(nulls)} of {_n(total)} rows have NULL in reference column" if nulls
                               else f"no NULLs in reference column ({_n(total)} rows)", nulls, total))
    for c in spec.required_column_names:
        if non_null[c] == 0:
            out.append(CheckResult("all_null_column", "key_nulls", f"{target}.{c}", "WARN",
                                   f"required column is entirely NULL across {_n(total)} rows", total, total))
    return out


def _check_key_uniqueness(conn, spec: TableSpec, total: int, limit: int) -> CheckResult:
    target = f"raw.{spec.raw_table}"
    if not spec.key_columns:
        return CheckResult("key_uniqueness", "key_uniqueness", target, "INFO", "no key declared for this table")
    keys = _ident(*spec.key_columns)
    not_null = sql.SQL(" AND ").join(sql.SQL("{} IS NOT NULL").format(sql.Identifier(k)) for k in spec.key_columns)
    q = sql.SQL("SELECT coalesce(sum(n - 1), 0)::bigint, count(*) FROM "
                "(SELECT count(*) AS n FROM {} WHERE {} GROUP BY {} HAVING count(*) > 1) d"
                ).format(_fq(spec), not_null, keys)
    extra, dup_keys = conn.execute(q).fetchone()
    label = f"({', '.join(spec.key_columns)})"
    if not extra:
        return CheckResult("key_uniqueness", "key_uniqueness", target, "PASS",
                           f"{label} is unique across {_n(total)} rows ({spec.key_confidence} key)", 0, total)
    sq = sql.SQL("SELECT {} , count(*) FROM {} WHERE {} GROUP BY {} HAVING count(*) > 1 ORDER BY count(*) DESC, 1 LIMIT %s"
                 ).format(keys, _fq(spec), not_null, keys)
    status = "FAIL" if spec.key_confidence == "expected" else "WARN"
    return CheckResult("key_uniqueness", "key_uniqueness", target, status,
                       f"{label} duplicated: {_n(dup_keys)} key value(s) repeat, {_n(extra)} extra row(s) of {_n(total)} "
                       f"({spec.key_confidence} key)", extra, total, _samples(conn, sq, limit))


def _check_duplicate_rows(conn, spec: TableSpec, total: int) -> CheckResult:
    q = sql.SQL("SELECT coalesce(sum(n - 1), 0)::bigint FROM (SELECT count(*) AS n FROM {} GROUP BY {} "
                "HAVING count(*) > 1) d").format(_fq(spec), _ident(*spec.column_names))
    extra = _scalar(conn, q)
    target = f"raw.{spec.raw_table}"
    if extra:
        return CheckResult("duplicate_rows", "duplicates", target, "WARN",
                           f"{_n(extra)} of {_n(total)} rows are exact copies of another row (all source columns equal)",
                           extra, total)
    return CheckResult("duplicate_rows", "duplicates", target, "PASS", f"no exact duplicate rows ({_n(total)} rows)", 0, total)


def _check_type_conformance(conn, spec: TableSpec, total: int, limit: int) -> list:
    out = []
    for c in spec.columns:
        pattern = TYPE_PATTERNS.get(c.target_type)
        if pattern is None:
            continue
        ident = sql.Identifier(c.name)
        base = sql.SQL("FROM {} WHERE {} IS NOT NULL AND {} !~ %s").format(_fq(spec), ident, ident)
        bad = _scalar(conn, sql.SQL("SELECT count(*) ") + base, (pattern,))
        target = f"raw.{spec.raw_table}.{c.name}"
        if not bad:
            out.append(CheckResult("type_conformance", "type_conformance", target, "PASS",
                                   f"all non-NULL values look like {c.target_type}", 0, total))
            continue
        sq = sql.SQL("SELECT DISTINCT {} ") .format(ident) + base + sql.SQL(" ORDER BY 1 LIMIT %s")
        samples = [r[0] for r in conn.execute(sq, (pattern, limit)).fetchall()]
        out.append(CheckResult("type_conformance", "type_conformance", target, "FAIL",
                               f"{_n(bad)} of {_n(total)} values do not look like {c.target_type} "
                               "(staging casts would fail)", bad, total, [repr(s) for s in samples]))
    return out


def _check_fk(conn, child: TableSpec, parent: TableSpec, fk, limit: int) -> CheckResult:
    target = f"raw.{child.raw_table}.{fk.column} -> raw.{parent.raw_table}.{fk.ref_column}"
    cat = "referential_integrity" if fk.kind == "fk" else "lookup_coverage"
    base = sql.SQL("FROM {c} c WHERE c.{col} IS NOT NULL AND NOT EXISTS "
                   "(SELECT 1 FROM {p} p WHERE p.{pcol} = c.{col})").format(
        c=_fq(child), p=_fq(parent), col=sql.Identifier(fk.column), pcol=sql.Identifier(fk.ref_column))
    nn = _scalar(conn, sql.SQL("SELECT count(c.{}) FROM {} c").format(sql.Identifier(fk.column), _fq(child)))
    orphans = _scalar(conn, sql.SQL("SELECT count(*) ") + base)
    if not orphans:
        return CheckResult("fk_orphans", cat, target, "PASS",
                           f"all {_n(nn)} non-NULL values have a match", 0, nn)
    sq = sql.SQL("SELECT DISTINCT c.{} ").format(sql.Identifier(fk.column)) + base + sql.SQL(" ORDER BY 1 LIMIT %s")
    kind = "orphan row(s)" if fk.kind == "fk" else "row(s) without a match (lookup coverage)"
    return CheckResult("fk_orphans", cat, target, fk.severity,
                       f"{_n(orphans)} of {_n(nn)} non-NULL values: {kind}", orphans, nn, _samples(conn, sq, limit))


def _check_coverage(conn, link, limit: int) -> CheckResult:
    parent, child = get_table(link.parent), get_table(link.child)
    q = sql.SQL("FROM {p} p WHERE NOT EXISTS (SELECT 1 FROM {c} c WHERE c.{cc} = p.{pc})").format(
        p=_fq(parent), c=_fq(child), pc=sql.Identifier(link.parent_column), cc=sql.Identifier(link.child_column))
    total = _scalar(conn, sql.SQL("SELECT count(*) FROM {}").format(_fq(parent)))
    n = _scalar(conn, sql.SQL("SELECT count(*) ") + q)
    target = f"raw.{parent.raw_table} without raw.{child.raw_table}"
    return CheckResult("coverage", "coverage", target, "INFO",
                       f"{_n(n)} of {_n(total)} {parent.name} have no {child.name} rows "
                       "(diagnostic only; interpret with order_status in Phase 2)", n, total)


def run_quality_checks(conn: psycopg.Connection, tables: Optional[Sequence[str]] = None,
                       sample_limit: int = 5) -> QualityReport:
    report = QualityReport(datetime.now(timezone.utc).isoformat(timespec="seconds"))
    specs = select_tables(tables)
    loaded = {}
    for spec in specs:
        target = f"raw.{spec.raw_table}"
        if not table_exists(conn, "raw", spec.raw_table):
            report.results.append(CheckResult("table_exists", "required_columns", target, "SKIP",
                                              "table does not exist; run `blackbox db init`"))
            continue
        total = _scalar(conn, sql.SQL("SELECT count(*) FROM {}").format(_fq(spec)))
        loaded[spec.name] = total
        report.results.append(CheckResult("row_count", "row_count", target, "INFO", f"{_n(total)} rows loaded", total, total))
        if total == 0:
            report.results.append(CheckResult("not_loaded", "row_count", target, "SKIP",
                                              "no rows loaded; run `blackbox ingest`"))
            continue
        report.results.append(_check_required_columns(conn, spec))
        report.results.append(_check_load_audit(conn, spec, total))
        report.results.extend(_check_nulls(conn, spec, total))
        report.results.append(_check_key_uniqueness(conn, spec, total, sample_limit))
        report.results.append(_check_duplicate_rows(conn, spec, total))
        report.results.extend(_check_type_conformance(conn, spec, total, sample_limit))

    def parent_ready(name: str) -> bool:
        spec = get_table(name)
        return table_exists(conn, "raw", spec.raw_table) and _scalar(
            conn, sql.SQL("SELECT count(*) FROM {}").format(_fq(spec))) > 0

    for spec in specs:
        if not loaded.get(spec.name):
            continue
        for fk in spec.foreign_keys:
            if parent_ready(fk.ref_table):
                report.results.append(_check_fk(conn, spec, get_table(fk.ref_table), fk, sample_limit))
            else:
                report.results.append(CheckResult("fk_orphans", "referential_integrity",
                                                  f"raw.{spec.raw_table}.{fk.column} -> {fk.ref_table}", "SKIP",
                                                  f"parent table {fk.ref_table} is not loaded"))
    selected = {s.name for s in specs}
    for link in COVERAGE_LINKS:
        if link.parent in selected and loaded.get(link.parent) and parent_ready(link.child):
            report.results.append(_check_coverage(conn, link, sample_limit))
    conn.commit()
    return report
