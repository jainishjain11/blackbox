"""SQL business investigations: discovery, header validation, execution, result capture.

Each .sql file starts with a structured comment header (the contract below). The runner refuses files whose
header is incomplete so every investigation states its question, grain, denominators, assumptions and caveats.
"""
from __future__ import annotations

import csv
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

import psycopg

from blackbox.errors import ConfigError

log = logging.getLogger(__name__)
REQUIRED_KEYS = ("id", "title", "business_question", "why_it_matters", "grain", "metrics", "denominators",
                 "assumptions", "caveats", "methodology", "exposure_method", "affected_records", "next_step",
                 "evidence_class", "depends_on")
EVIDENCE_CLASSES = ("observed", "estimate", "simulated")
HEADER_RE = re.compile(r"^--\s*([a-z_]+):\s*(.*)$")


@dataclass
class Investigation:
    path: Path
    meta: dict
    sql: str

    @property
    def id(self) -> str:
        return self.meta["id"]

    @property
    def area(self) -> str:
        return self.path.parent.name

    @property
    def dependencies(self) -> list:
        return [d.strip() for d in self.meta["depends_on"].split(",") if d.strip()]


@dataclass
class InvestigationResult:
    id: str
    area: str
    title: str
    evidence_class: str
    status: str  # OK | SKIPPED | ERROR
    message: str = ""
    row_count: Optional[int] = None
    seconds: Optional[float] = None
    columns: list = field(default_factory=list)
    preview: list = field(default_factory=list)


def parse_investigation(path: Path) -> Investigation:
    text = path.read_text(encoding="utf-8")
    meta, body = {}, []
    for line in text.splitlines():
        m = HEADER_RE.match(line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        elif line.strip() and not line.startswith("--"):
            body.append(line)
        elif body:
            body.append(line)
    missing = [k for k in REQUIRED_KEYS if not meta.get(k)]
    if missing:
        raise ConfigError(f"{path.name}: header is missing {', '.join(missing)}")
    if meta["id"] != path.stem:
        raise ConfigError(f"{path.name}: header id {meta['id']!r} must equal the file name")
    if meta["evidence_class"] not in EVIDENCE_CLASSES:
        raise ConfigError(f"{path.name}: evidence_class must be one of {', '.join(EVIDENCE_CLASSES)}")
    sql = "\n".join(body).strip()
    if not sql.lower().startswith(("select", "with")):
        raise ConfigError(f"{path.name}: body must be a single read-only SELECT/WITH statement")
    if re.search(r"\b(insert|update|delete|drop|truncate|alter|create)\b", sql, re.I):
        raise ConfigError(f"{path.name}: investigations are read-only (found a write keyword)")
    return Investigation(path, meta, sql)


def discover(sql_dir: Path, only: Optional[Sequence[str]] = None, area: Optional[str] = None) -> list:
    files = sorted(sql_dir.glob("*/*.sql"))
    invs = [parse_investigation(p) for p in files]
    if area:
        invs = [i for i in invs if i.area.startswith(area)]
    if only:
        wanted = set(only)
        unknown = wanted - {i.id for i in invs}
        if unknown:
            raise ConfigError(f"Unknown investigation id(s): {', '.join(sorted(unknown))}")
        invs = [i for i in invs if i.id in wanted]
    return invs


def _exists(conn: psycopg.Connection, qualified: str) -> bool:
    return conn.execute("SELECT to_regclass(%s)", (qualified,)).fetchone()[0] is not None


def run_investigation(conn: psycopg.Connection, inv: Investigation, out_dir: Optional[Path] = None,
                      row_limit: int = 500, timeout_s: int = 120) -> InvestigationResult:
    res = InvestigationResult(inv.id, inv.area, inv.meta["title"], inv.meta["evidence_class"], "OK")
    missing = [d for d in inv.dependencies if not _exists(conn, d)]
    if missing:
        hint = "run `blackbox sim generate`" if any(d.startswith("simulation.") for d in missing) else "run `dbt build`"
        res.status, res.message = "SKIPPED", f"missing {', '.join(missing)}; {hint}"
        return res
    t0 = time.monotonic()
    try:
        conn.execute(f"SET statement_timeout = '{int(timeout_s)}s'")
        cur = conn.execute(inv.sql)
        res.columns = [d.name for d in cur.description]
        rows = cur.fetchall()
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        res.status, res.message = "ERROR", f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
        return res
    res.seconds = round(time.monotonic() - t0, 3)
    res.row_count = len(rows)
    res.preview = [[None if v is None else str(v) for v in r] for r in rows[:10]]
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / f"{inv.id}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(res.columns)
            w.writerows(rows[:row_limit])
    return res


def run_all(conn: psycopg.Connection, invs: Sequence[Investigation], out_dir: Optional[Path] = None) -> list:
    return [run_investigation(conn, i, out_dir) for i in invs]


def summary_dict(results: Sequence[InvestigationResult]) -> dict:
    counts = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status_counts": counts,
            "results": [asdict(r) for r in results]}
