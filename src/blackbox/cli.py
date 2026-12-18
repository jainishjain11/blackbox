"""`blackbox` command line interface.

Exit codes: 0 success; 1 checks failed / load failed; 2 setup problem (config, missing files,
unreachable database, unreadable CSV).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Optional, Sequence

from blackbox import __version__
from blackbox.config import Settings, load_settings
from blackbox.db import connect, init_database, server_version
from blackbox.docs_gen import export_ddl, write_docs
from blackbox.errors import BlackBoxError
from blackbox.ingestion import MODES, ingest_all
from blackbox.inventory import build_inventory, format_inventory, missing_files_message
from blackbox.logging_utils import configure_logging
from blackbox.olist_schema import TABLES
from blackbox.profiling import format_profile_markdown, format_profile_summary, profile_all
from blackbox.quality import run_quality_checks

log = logging.getLogger("blackbox.cli")
TABLE_NAMES = [t.name for t in TABLES]


def _write_reports(out_dir: Path, stem: str, data: dict, markdown: str, formats: str) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    if formats in ("json", "both"):
        p = out_dir / f"{stem}.json"
        p.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        written.append(p)
    if formats in ("md", "both"):
        p = out_dir / f"{stem}.md"
        p.write_text(markdown, encoding="utf-8")
        written.append(p)
    return written


def _data_dir(args, settings: Settings) -> Path:
    return Path(args.data_dir).expanduser().resolve() if getattr(args, "data_dir", None) else settings.data_dir


def cmd_config(args, settings: Settings) -> int:
    print(f"project_root : {settings.project_root}")
    print(f"data_dir     : {settings.data_dir}")
    print(f"reports_dir  : {settings.reports_dir}")
    print(f"log_level    : {settings.log_level}")
    print(f"database     : {settings.db.masked()}")
    print(f"password set : {'yes' if settings.db.password else 'NO (set POSTGRES_PASSWORD in .env)'}")
    return 0


def cmd_inventory(args, settings: Settings) -> int:
    inv = build_inventory(_data_dir(args, settings), args.tables)
    print(format_inventory(inv))
    if inv.missing:
        print("\n" + missing_files_message(inv))
        return 2
    return 0


def cmd_profile(args, settings: Settings) -> int:
    data_dir = _data_dir(args, settings)
    inv = build_inventory(data_dir, args.tables)
    if inv.missing and not inv.present:
        print(missing_files_message(inv), file=sys.stderr)
        return 2
    report = profile_all(data_dir, args.tables, args.max_categories)
    print(format_profile_summary(report))
    if not args.no_report:
        out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "profiling"
        for p in _write_reports(out_dir, "source_profile", report.to_dict(), format_profile_markdown(report), args.format):
            print(f"Report written: {p}")
    bad = [t for t in report.tables if t.status != "profiled" or t.missing_required]
    if bad:
        print(f"\n{len(bad)} table(s) are missing, unreadable or lack required columns.", file=sys.stderr)
        return 2
    return 0


def cmd_db(args, settings: Settings) -> int:
    if args.db_command == "export-ddl":
        stale = export_ddl(settings.project_root, check=args.check)
        if args.check:
            print("DDL files are up to date." if not stale else f"Stale DDL files: {', '.join(stale)}")
            return 1 if stale else 0
        print(f"DDL written to {settings.project_root / 'sql' / 'ddl'}" if stale else "DDL already up to date.")
        return 0
    settings.require_db_password()
    with connect(settings.db) as conn:
        if args.db_command == "check":
            print(f"Connected to {settings.db.masked()} (PostgreSQL {server_version(conn)}).")
        elif args.db_command == "init":
            init_database(conn)
            print("Schemas (raw, staging, intermediate, marts, simulation) and raw tables are in place.")
    return 0


def cmd_ingest(args, settings: Settings) -> int:
    if args.data_dir:
        settings = Settings(settings.project_root, _data_dir(args, settings), settings.reports_dir,
                            settings.log_level, settings.db)
    summary = ingest_all(settings, args.tables, args.mode, args.allow_missing)
    print(summary.format_text())
    out_dir = settings.reports_dir / "ingestion"
    for p in _write_reports(out_dir, "load_summary", summary.to_dict(), "", "json"):
        print(f"Load summary written: {p}")
    return 0 if summary.ok else 1


def cmd_quality(args, settings: Settings) -> int:
    settings.require_db_password()
    with connect(settings.db) as conn:
        report = run_quality_checks(conn, args.tables)
    print(report.format_text())
    if not args.no_report:
        out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "quality"
        for p in _write_reports(out_dir, "quality_report", report.to_dict(), report.format_markdown(), args.format):
            print(f"Report written: {p}")
    threshold = {"fail": ("FAIL",), "warn": ("FAIL", "WARN"), "never": ()}[args.fail_on]
    return 1 if any(r.status in threshold for r in report.results) else 0


def cmd_docs(args, settings: Settings) -> int:
    stale = write_docs(settings.project_root, check=args.check)
    if args.check:
        print("Generated docs are up to date." if not stale else f"Stale docs: {', '.join(stale)}")
        return 1 if stale else 0
    print(f"Regenerated: {', '.join(stale)}" if stale else "Docs already up to date.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="blackbox", description="Project BlackBox - Phase 1 foundation tools.")
    p.add_argument("--version", action="version", version=f"blackbox {__version__}")
    p.add_argument("--env-file", help="Path to a .env file (default: <project root>/.env).")
    p.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")
    sub = p.add_subparsers(dest="command", required=True)

    def tables_arg(sp):
        sp.add_argument("--tables", nargs="+", choices=TABLE_NAMES, metavar="TABLE",
                        help=f"Limit to these tables: {', '.join(TABLE_NAMES)}")

    def data_dir_arg(sp):
        sp.add_argument("--data-dir", help="Override BLACKBOX_DATA_DIR.")

    sub.add_parser("config", help="Show resolved configuration (password masked).").set_defaults(func=cmd_config)

    sp = sub.add_parser("inventory", help="List expected vs discovered source files.")
    data_dir_arg(sp), tables_arg(sp)
    sp.set_defaults(func=cmd_inventory)

    sp = sub.add_parser("profile", help="Profile source CSVs (read-only).")
    data_dir_arg(sp), tables_arg(sp)
    sp.add_argument("--output-dir", help="Where to write reports (default: <reports>/profiling).")
    sp.add_argument("--format", choices=("json", "md", "both"), default="both")
    sp.add_argument("--no-report", action="store_true", help="Print the summary only.")
    sp.add_argument("--max-categories", type=int, default=25, help="Show value counts for text columns with at most this many distinct values.")
    sp.set_defaults(func=cmd_profile)

    sp = sub.add_parser("db", help="Database utilities.")
    dsub = sp.add_subparsers(dest="db_command", required=True)
    dsub.add_parser("check", help="Test the database connection.")
    dsub.add_parser("init", help="Create schemas and raw tables (idempotent, never drops).")
    ex = dsub.add_parser("export-ddl", help="Write sql/ddl/*.sql from the registry.")
    ex.add_argument("--check", action="store_true", help="Do not write; exit 1 if files are stale.")
    sp.set_defaults(func=cmd_db)

    sp = sub.add_parser("ingest", help="Load source CSVs into the raw schema.")
    data_dir_arg(sp), tables_arg(sp)
    sp.add_argument("--mode", choices=MODES, default="fail",
                    help="If a raw table already has rows: fail (default), skip, or replace (reload).")
    sp.add_argument("--allow-missing", action="store_true", help="Load the files that exist; do not abort on missing ones.")
    sp.set_defaults(func=cmd_ingest)

    sp = sub.add_parser("quality", help="Run database quality checks on the raw layer.")
    tables_arg(sp)
    sp.add_argument("--output-dir")
    sp.add_argument("--format", choices=("json", "md", "both"), default="both")
    sp.add_argument("--no-report", action="store_true")
    sp.add_argument("--fail-on", choices=("fail", "warn", "never"), default="fail",
                    help="Exit non-zero on FAIL (default), on WARN or FAIL, or never.")
    sp.set_defaults(func=cmd_quality)

    sp = sub.add_parser("docs", help="Generate docs from the source registry.")
    dg = sp.add_subparsers(dest="docs_command", required=True)
    g = dg.add_parser("generate", help="Write docs/data_dictionary.md and docs/er_diagram.md.")
    g.add_argument("--check", action="store_true", help="Do not write; exit 1 if stale.")
    sp.set_defaults(func=cmd_docs)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings(env_file=Path(args.env_file) if args.env_file else None)
        configure_logging("DEBUG" if args.verbose else settings.log_level)
        return args.func(args, settings)
    except BlackBoxError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
