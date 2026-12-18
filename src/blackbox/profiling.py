"""CSV profiling. Read-only: source files are never modified and nothing is written next to them.

Null convention (identical to ingestion): an EMPTY field is NULL; every other string, including
'NA' or whitespace, is kept as a value. Profiling statistics use floats for descriptive purposes
only; money arithmetic in later phases uses NUMERIC.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

import pandas as pd

from blackbox.csv_utils import check_header, sha256_file
from blackbox.errors import SourceFileError
from blackbox.olist_schema import (INTEGER, NUMERIC, TEXT, TIMESTAMP, TYPE_PATTERNS, TableSpec, select_tables)

log = logging.getLogger(__name__)


@dataclass
class ColumnProfile:
    name: str
    expected: bool
    target_type: Optional[str]
    inferred_type: str
    null_count: int
    null_pct: Optional[float]
    distinct_count: int
    non_conforming_count: Optional[int] = None  # values that would not cast to target_type
    stats: Optional[dict] = None
    top_values: Optional[dict] = None


@dataclass
class TableProfile:
    table: str
    file_name: str
    status: str  # profiled | missing | error
    message: str = ""
    path: Optional[str] = None
    file_sha256: Optional[str] = None
    row_count: Optional[int] = None
    column_count: Optional[int] = None
    missing_required: list = field(default_factory=list)
    missing_optional: list = field(default_factory=list)
    unexpected_columns: list = field(default_factory=list)
    duplicate_row_count: Optional[int] = None  # redundant copies beyond the first
    key_columns: list = field(default_factory=list)
    key_confidence: str = "none"
    null_key_rows: Optional[int] = None
    duplicate_key_values: Optional[int] = None
    duplicate_key_extra_rows: Optional[int] = None
    columns: list = field(default_factory=list)


@dataclass
class ProfileReport:
    generated_at: str
    data_dir: str
    tables: list

    def to_dict(self) -> dict:
        return asdict(self)


def infer_type(non_null: pd.Series) -> str:
    """Narrowest of integer < numeric < timestamp that ALL non-null values match, else text."""
    if len(non_null) == 0:
        return "empty"
    for t in (INTEGER, NUMERIC, TIMESTAMP):
        if bool(non_null.str.fullmatch(TYPE_PATTERNS[t]).all()):
            return t
    return TEXT


def _non_conforming(non_null: pd.Series, target: str) -> Optional[int]:
    if target == TEXT or len(non_null) == 0:
        return 0
    shape_bad = ~non_null.str.fullmatch(TYPE_PATTERNS[target])
    if target != TIMESTAMP:
        return int(shape_bad.sum())
    parsed = pd.to_datetime(non_null, format="ISO8601", errors="coerce")
    return int((shape_bad | parsed.isna()).sum())


def _round(x: float) -> float:
    return round(float(x), 6)


def _profile_column(df: pd.DataFrame, name: str, spec: TableSpec, max_categories: int) -> ColumnProfile:
    series = df[name]
    non_null = series.dropna()
    n = len(series)
    nulls = int(series.isna().sum())
    declared = name in spec.column_names
    target = spec.column(name).target_type if declared else None
    inferred = infer_type(non_null)
    cp = ColumnProfile(
        name=name,
        expected=declared,
        target_type=target,
        inferred_type=inferred,
        null_count=nulls,
        null_pct=round(100.0 * nulls / n, 4) if n else None,
        distinct_count=int(non_null.nunique()),
        non_conforming_count=_non_conforming(non_null, target) if target else None,
    )
    if len(non_null) == 0:
        return cp
    effective = target or inferred
    if effective in (INTEGER, NUMERIC):
        nums = pd.to_numeric(non_null, errors="coerce").dropna()
        if len(nums):
            q = nums.quantile([0.25, 0.5, 0.75, 0.95])
            cp.stats = {
                "min": _round(nums.min()), "p25": _round(q[0.25]), "median": _round(q[0.5]),
                "p75": _round(q[0.75]), "p95": _round(q[0.95]), "max": _round(nums.max()),
                "mean": _round(nums.mean()),
            }
    elif effective == TIMESTAMP:
        cp.stats = {"min": str(non_null.min()), "max": str(non_null.max())}
    else:
        lengths = non_null.str.len()
        cp.stats = {"min_length": int(lengths.min()), "max_length": int(lengths.max())}
        if cp.distinct_count <= max_categories:
            cp.top_values = {str(k): int(v) for k, v in non_null.value_counts().items()}
    return cp


def profile_table(spec: TableSpec, path: Path, max_categories: int = 25) -> TableProfile:
    tp = TableProfile(table=spec.name, file_name=spec.file_name, status="profiled", path=str(path),
                      key_columns=list(spec.key_columns), key_confidence=spec.key_confidence)
    if not path.is_file():
        tp.status = "missing"
        tp.message = f"File not found: {path}. Download the dataset and place it in the data directory."
        return tp
    try:
        hc = check_header(path, spec)
        tp.missing_required, tp.missing_optional = hc.missing_required, hc.missing_optional
        tp.unexpected_columns = hc.unexpected
        tp.file_sha256 = sha256_file(path)
        df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8-sig")
    except (SourceFileError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
        tp.status = "error"
        tp.message = f"Could not read {path.name}: {exc}"
        return tp

    tp.row_count, tp.column_count = int(len(df)), int(df.shape[1])
    tp.duplicate_row_count = int(df.duplicated(keep="first").sum())
    if spec.key_columns and all(k in df.columns for k in spec.key_columns):
        keys = df[list(spec.key_columns)]
        tp.null_key_rows = int(keys.isna().any(axis=1).sum())
        valid = keys.dropna()
        tp.duplicate_key_extra_rows = int(valid.duplicated(keep="first").sum())
        tp.duplicate_key_values = int(len(valid[valid.duplicated(keep=False)].drop_duplicates()))
    tp.columns = [_profile_column(df, c, spec, max_categories) for c in df.columns]
    log.info("Profiled %s: %s rows, %s columns", spec.name, f"{tp.row_count:,}", tp.column_count)
    return tp


def profile_all(data_dir: Path, tables: Optional[Sequence[str]] = None, max_categories: int = 25) -> ProfileReport:
    results = [profile_table(s, data_dir / s.file_name, max_categories) for s in select_tables(tables)]
    return ProfileReport(datetime.now(timezone.utc).isoformat(timespec="seconds"), str(data_dir), results)


def format_profile_summary(report: ProfileReport) -> str:
    lines = [f"Data directory: {report.data_dir}",
             f"{'table':<36} {'status':<9} {'rows':>10} {'cols':>5} {'miss.req':>8} {'dup.rows':>9}"]
    for t in report.tables:
        rows = f"{t.row_count:,}" if t.row_count is not None else "-"
        cols = str(t.column_count) if t.column_count is not None else "-"
        dups = f"{t.duplicate_row_count:,}" if t.duplicate_row_count is not None else "-"
        lines.append(f"{t.table:<36} {t.status:<9} {rows:>10} {cols:>5} {len(t.missing_required):>8} {dups:>9}")
        if t.message:
            lines.append(f"    ! {t.message}")
        if t.missing_required:
            lines.append(f"    ! missing required columns: {', '.join(t.missing_required)}")
    return "\n".join(lines)


def format_profile_markdown(report: ProfileReport) -> str:
    out = [f"# Source profile", "", f"Generated: {report.generated_at}  ", f"Data directory: `{report.data_dir}`", "",
           "> Descriptive profile of the supplied files only. Not a finding about the business.", ""]
    for t in report.tables:
        out += [f"## {t.table} (`{t.file_name}`)", "", f"- Status: **{t.status}**"]
        if t.message:
            out.append(f"- Message: {t.message}")
        if t.status == "profiled":
            out += [f"- Rows: {t.row_count:,}; columns: {t.column_count}",
                    f"- Exact duplicate rows (extra copies): {t.duplicate_row_count:,}",
                    f"- SHA-256: `{t.file_sha256}`"]
            if t.key_columns:
                out.append(f"- Declared key ({t.key_confidence}): {', '.join(t.key_columns)} - "
                           f"null-key rows: {t.null_key_rows}; duplicated key values: {t.duplicate_key_values}; "
                           f"extra rows from duplicate keys: {t.duplicate_key_extra_rows}")
            for label, vals in (("Missing required columns", t.missing_required),
                                ("Missing optional columns", t.missing_optional),
                                ("Unexpected columns", t.unexpected_columns)):
                if vals:
                    out.append(f"- {label}: {', '.join(vals)}")
            out += ["", "| column | target | inferred | null % | distinct | non-conforming | stats |", "|---|---|---|---|---|---|---|"]
            for c in t.columns:
                stats = ", ".join(f"{k}={v}" for k, v in (c.stats or {}).items())
                out.append(f"| {c.name} | {c.target_type or 'n/a'} | {c.inferred_type} | {c.null_pct} | "
                           f"{c.distinct_count:,} | {c.non_conforming_count if c.non_conforming_count is not None else 'n/a'} | {stats} |")
        out.append("")
    return "\n".join(out)
