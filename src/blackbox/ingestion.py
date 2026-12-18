"""CSV -> PostgreSQL `raw` schema.

Guarantees
- Source files are only read. Values are loaded verbatim; the single transformation is
  empty field -> NULL (documented in docs/methodology.md).
- Each table loads in ONE transaction: a bad file leaves the table exactly as it was.
- Header problems in ANY selected file abort the run before the database is touched.
- Existing data is never overwritten silently (mode: fail | skip | replace).
"""
from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

import psycopg
from psycopg import sql

from blackbox.config import Settings
from blackbox.csv_utils import RowStats, check_header, describe_header_problems, iter_data_rows, sha256_file
from blackbox.db import connect, init_database
from blackbox.errors import BlackBoxError, IngestionError, MissingSourceFilesError, SourceFileError
from blackbox.inventory import build_inventory, missing_files_message
from blackbox.olist_schema import TableSpec, select_tables

log = logging.getLogger(__name__)
MODES = ("fail", "skip", "replace")
PROGRESS_EVERY = 250_000


@dataclass
class TableLoadResult:
    table: str
    raw_table: str
    source_file: str
    status: str  # loaded | skipped | failed | not_attempted | missing
    rows_loaded: Optional[int] = None
    file_sha256: Optional[str] = None
    duration_seconds: Optional[float] = None
    message: str = ""
    warnings: list = field(default_factory=list)


@dataclass
class LoadSummary:
    started_at: str
    mode: str
    results: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(r.status == "failed" for r in self.results)

    def to_dict(self) -> dict:
        return asdict(self)

    def format_text(self) -> str:
        lines = [f"Load summary (mode={self.mode})",
                 f"{'table':<36} {'status':<14} {'rows':>10} {'seconds':>8}"]
        total = 0
        for r in self.results:
            rows = f"{r.rows_loaded:,}" if r.rows_loaded is not None else "-"
            secs = f"{r.duration_seconds:.2f}" if r.duration_seconds is not None else "-"
            lines.append(f"{r.table:<36} {r.status:<14} {rows:>10} {secs:>8}")
            total += r.rows_loaded or 0
            for w in r.warnings:
                lines.append(f"    warning: {w}")
            if r.message:
                lines.append(f"    {r.message}")
        lines.append(f"Total rows loaded this run: {total:,}")
        return "\n".join(lines)


def _count(conn: psycopg.Connection, raw_table: str) -> int:
    q = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("raw", raw_table))
    return conn.execute(q).fetchone()[0]


def _log_load(conn: psycopg.Connection, spec: TableSpec, path: Path, sha: str, size: int,
              rows: Optional[int], status: str, error: Optional[str],
              started_at: datetime, seconds: float) -> None:
    conn.execute(
        "INSERT INTO raw._load_log (table_name, source_file, file_sha256, file_size_bytes, rows_loaded, "
        "status, error_message, started_at, finished_at, duration_seconds) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now(), %s)",
        (spec.raw_table, path.name, sha, size, rows, status, error, started_at, round(seconds, 3)),
    )


def ingest_table(conn: psycopg.Connection, spec: TableSpec, path: Path, mode: str = "fail") -> TableLoadResult:
    """Load one CSV into raw.<spec.raw_table>. Raises BlackBoxError on failure (table unchanged)."""
    if mode not in MODES:
        raise IngestionError(f"Unknown mode {mode!r}; use one of {', '.join(MODES)}.")
    hc = check_header(path, spec)
    problem = describe_header_problems(path, hc)
    if problem:
        raise SourceFileError(problem)

    result = TableLoadResult(spec.name, spec.raw_table, path.name, "loaded")
    if hc.unexpected:
        result.warnings.append(f"ignored column(s) not in the registry: {', '.join(hc.unexpected)}")
    if hc.missing_optional:
        result.warnings.append(f"optional column(s) absent, stored as NULL: {', '.join(hc.missing_optional)}")

    existing = _count(conn, spec.raw_table)
    conn.commit()
    if existing and mode == "fail":
        raise IngestionError(
            f"raw.{spec.raw_table} already contains {existing:,} rows. Re-run with --mode replace to reload "
            "it, or --mode skip to keep it."
        )
    if existing and mode == "skip":
        result.status, result.rows_loaded = "skipped", existing
        result.message = "already loaded; kept as is"
        return result

    cols = [c for c in spec.column_names if c in hc.columns]
    positions = [hc.columns.index(c) for c in cols]
    width = len(hc.columns)
    sha, size = sha256_file(path), path.stat().st_size
    started_at, t0 = datetime.now(timezone.utc), time.monotonic()
    result.file_sha256 = sha
    fq = sql.Identifier("raw", spec.raw_table)
    copy_sql = sql.SQL("COPY {} ({}) FROM STDIN").format(
        fq, sql.SQL(", ").join(sql.Identifier(c) for c in cols + ["_source_file", "_source_row_number"]))

    stats = RowStats()
    try:
        with conn.transaction():
            if existing:
                conn.execute(sql.SQL("TRUNCATE TABLE {}").format(fq))
            with conn.cursor() as cur, cur.copy(copy_sql) as copy:
                for rec_no, row in iter_data_rows(path, width, stats):
                    copy.write_row([(row[p] if row[p] != "" else None) for p in positions] + [path.name, rec_no])
                    if rec_no % PROGRESS_EVERY == 0:
                        log.info("  %s: %s rows streamed...", spec.name, f"{rec_no:,}")
            loaded = _count(conn, spec.raw_table)
            if loaded != stats.records:
                raise IngestionError(
                    f"{path.name}: parsed {stats.records:,} records but the table holds {loaded:,}; load rolled back.")
            seconds = time.monotonic() - t0
            _log_load(conn, spec, path, sha, size, loaded, "loaded", None, started_at, seconds)
    except (BlackBoxError, psycopg.Error) as exc:
        seconds = time.monotonic() - t0
        conn.rollback()
        try:
            with conn.transaction():
                _log_load(conn, spec, path, sha, size, None, "failed", str(exc)[:1000], started_at, seconds)
        except psycopg.Error:  # audit logging must never mask the real error
            log.warning("Could not write failure record to raw._load_log.")
        if isinstance(exc, BlackBoxError):
            raise
        raise IngestionError(f"{path.name}: database error while loading raw.{spec.raw_table}: {exc}") from exc

    if stats.blank_lines:
        result.warnings.append(f"skipped {stats.blank_lines} completely blank line(s)")
    result.rows_loaded, result.duration_seconds = loaded, round(seconds, 3)
    log.info("Loaded %s: %s rows in %.2fs", spec.name, f"{loaded:,}", seconds)
    return result


def ingest_all(settings: Settings, tables: Optional[Sequence[str]] = None, mode: str = "fail",
               allow_missing: bool = False) -> LoadSummary:
    """Pre-flight every selected file, then load table by table, stopping at the first failure."""
    if mode not in MODES:
        raise IngestionError(f"Unknown mode {mode!r}; use one of {', '.join(MODES)}.")
    specs = select_tables(tables)
    inv = build_inventory(settings.data_dir, [s.name for s in specs])
    if inv.missing and not allow_missing:
        raise MissingSourceFilesError(missing_files_message(inv))

    problems = []
    for f in inv.present:
        problem = describe_header_problems(f.path, check_header(f.path, f.spec))
        if problem:
            problems.append(problem)
    if problems:
        raise SourceFileError("Source file check failed; nothing was loaded:\n  - " + "\n  - ".join(problems))

    settings.require_db_password()
    summary = LoadSummary(datetime.now(timezone.utc).isoformat(timespec="seconds"), mode)
    with connect(settings.db) as conn:
        init_database(conn)
        failed = False
        for f in inv.files:
            spec = f.spec
            if not f.exists:
                summary.results.append(TableLoadResult(spec.name, spec.raw_table, spec.file_name, "missing",
                                                       message="file not found (--allow-missing)"))
                continue
            if failed:
                summary.results.append(TableLoadResult(spec.name, spec.raw_table, spec.file_name, "not_attempted",
                                                       message="stopped after an earlier failure"))
                continue
            try:
                summary.results.append(ingest_table(conn, spec, f.path, mode))
            except BlackBoxError as exc:
                failed = True
                summary.results.append(TableLoadResult(spec.name, spec.raw_table, spec.file_name, "failed",
                                                       message=str(exc)))
    return summary
