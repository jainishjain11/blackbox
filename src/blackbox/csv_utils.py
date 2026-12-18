"""Read-only CSV helpers. Source files are opened for reading only and never modified."""
from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from blackbox.errors import SourceFileError
from blackbox.olist_schema import TableSpec

ENCODING = "utf-8-sig"  # strips a leading BOM if present


def _open(path: Path):
    return open(path, "r", encoding=ENCODING, newline="")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read_header(path: Path) -> list:
    try:
        with _open(path) as fh:
            first = next(csv.reader(fh), None)
    except UnicodeDecodeError as exc:
        raise SourceFileError(f"{path.name}: not valid UTF-8 ({exc.reason} at byte {exc.start}).") from exc
    except csv.Error as exc:
        raise SourceFileError(f"{path.name}: cannot parse header ({exc}).") from exc
    if not first:
        raise SourceFileError(f"{path.name}: file is empty (no header row).")
    return [h.strip() for h in first]


@dataclass
class HeaderCheck:
    columns: list
    missing_required: list = field(default_factory=list)
    missing_optional: list = field(default_factory=list)
    unexpected: list = field(default_factory=list)
    duplicated: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing_required and not self.duplicated


def check_header(path: Path, spec: TableSpec) -> HeaderCheck:
    cols = read_header(path)
    seen, dup = set(), []
    for c in cols:
        if c in seen and c not in dup:
            dup.append(c)
        seen.add(c)
    return HeaderCheck(
        columns=cols,
        missing_required=[c for c in spec.required_column_names if c not in seen],
        missing_optional=[c for c in spec.optional_column_names if c not in seen],
        unexpected=[c for c in cols if c not in set(spec.column_names)],
        duplicated=dup,
    )


def describe_header_problems(path: Path, hc: HeaderCheck) -> Optional[str]:
    problems = []
    if hc.missing_required:
        problems.append(f"missing required column(s): {', '.join(hc.missing_required)}")
    if hc.duplicated:
        problems.append(f"duplicated column name(s): {', '.join(hc.duplicated)}")
    if not problems:
        return None
    return f"{path.name}: " + "; ".join(problems) + f". Columns found: {', '.join(hc.columns)}."


@dataclass
class RowStats:
    records: int = 0
    blank_lines: int = 0


def iter_data_rows(path: Path, expected_width: int, stats: Optional[RowStats] = None) -> Iterator:
    """Yield (record_number, fields). Record numbers are 1-based, header excluded.

    Raises SourceFileError (naming the record and file line) on a ragged row, bad encoding or
    a CSV syntax error. Entirely blank lines are skipped and counted.
    """
    stats = stats if stats is not None else RowStats()
    try:
        with _open(path) as fh:
            reader = csv.reader(fh)
            next(reader, None)
            for row in reader:
                if not row:
                    stats.blank_lines += 1
                    continue
                stats.records += 1
                if len(row) != expected_width:
                    raise SourceFileError(
                        f"{path.name}: data record {stats.records} (file line {reader.line_num}) has "
                        f"{len(row)} fields but the header has {expected_width}."
                    )
                yield stats.records, row
    except UnicodeDecodeError as exc:
        raise SourceFileError(f"{path.name}: not valid UTF-8 ({exc.reason} at byte {exc.start}).") from exc
    except csv.Error as exc:
        raise SourceFileError(f"{path.name}: CSV syntax error near record {stats.records + 1} ({exc}).") from exc
