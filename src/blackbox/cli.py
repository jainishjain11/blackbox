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
from blackbox.verification import run_checks, to_markdown, to_report
from blackbox.investigations import discover, run_all, summary_dict
from blackbox.analysis import olist_anomalies
from blackbox.dashboards import model as dash_model
from blackbox import reconciliation_reference as recon_ref
from blackbox.simulation import evaluation as sim_eval
from blackbox.simulation.config import ANOMALY_TYPES, SimConfig
from blackbox.simulation.db import load_ledger
from blackbox.simulation.detection import DetectionParams, run_rules
from blackbox.simulation.generator import generate_ledger
from blackbox.simulation.persist import persist_detections, persist_evaluation
from blackbox.csv_utils import sha256_file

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
        elif args.db_command == "grant-reader":
            from blackbox.db import grant_reader
            import os
            pw = os.environ.get("METABASE_READER_PASSWORD")
            if not pw:
                from blackbox.errors import ConfigError
                raise ConfigError("METABASE_READER_PASSWORD is not set. Add it to .env (see .env.example); it is the password of the read-only role Metabase will use.")
            res = grant_reader(conn, os.environ.get("METABASE_READER_USER", "metabase_reader"), pw)
            print(f"Read-only role '{res['role']}' ready: SELECT on {', '.join(res['granted_schemas'])}; no access to raw; no write privileges."
                  + (f" Schemas not found (run db init / dbt build first, then re-run): {', '.join(res['missing_schemas'])}" if res["missing_schemas"] else ""))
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


def cmd_verify_data(args, settings: Settings) -> int:
    """Test schema/semantic assumptions against the loaded raw data and record provenance of the files."""
    settings.require_db_password()
    data_dir = _data_dir(args, settings)
    provenance = {"source_note": args.source_note or "not stated", "data_dir": str(data_dir), "files": {}}
    for spec in TABLES:
        path = data_dir / spec.file_name
        if path.is_file():
            provenance["files"][spec.file_name] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    with connect(settings.db) as conn:
        outcomes = run_checks(conn, args.only)
    report = to_report(outcomes, provenance)
    for o in outcomes:
        print(f"[{o.verdict:<9}] {o.id}: {o.summary}")
    print("\nVerdicts: " + ", ".join(f"{k}={v}" for k, v in sorted(report["verdict_counts"].items())))
    if not args.no_report:
        out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "verification"
        for p in _write_reports(out_dir, "data_verification", report, to_markdown(report), args.format):
            print(f"Report written: {p}")
    return 1 if report["verdict_counts"].get("ERROR") else 0


def cmd_sql(args, settings: Settings) -> int:
    sql_dir = settings.project_root / "sql" / "investigations"
    invs = discover(sql_dir, args.only, args.area)
    if args.sql_command == "list":
        for i in invs:
            print(f"{i.id:<52} [{i.meta['evidence_class']:<9}] {i.meta['title']}")
        print(f"\n{len(invs)} investigation(s).")
        return 0
    settings.require_db_password()
    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "investigations"
    with connect(settings.db) as conn:
        results = run_all(conn, invs, out_dir)
    for r in results:
        extra = f"{r.row_count} rows, {r.seconds}s" if r.status == "OK" else r.message
        print(f"[{r.status:<7}] {r.id:<52} {extra}")
    summary = summary_dict(results)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print("\nStatus: " + ", ".join(f"{k}={v}" for k, v in sorted(summary["status_counts"].items())) + f"  (CSVs in {out_dir})")
    return 1 if summary["status_counts"].get("ERROR") else 0


def cmd_analyze(args, settings: Settings) -> int:
    """Statistical / peer-relative analysis of the real Olist marts (requires `dbt build`)."""
    settings.require_db_password()
    with connect(settings.db) as conn:
        report = olist_anomalies.run_analysis(conn)
    for name, a in report["analyses"].items():
        counts = {k: v for k, v in a.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        print(f"{name}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "analysis"
    for p in _write_reports(out_dir, "olist_anomaly_analysis", report, olist_anomalies.to_markdown(report), args.format):
        print(f"Report written: {p}")
    return 0


def _sim_config(args) -> SimConfig:
    return SimConfig(seed=args.seed, n_orders=args.orders, anomaly_rate_scale=args.anomaly_scale, confuser_scale=args.confuser_scale,
                     injection_severity=args.severity)


def cmd_sim(args, settings: Settings) -> int:
    """Synthetic ledger: generate / detect / evaluate. ALL output is SYNTHETIC, never Olist observations."""
    settings.require_db_password()
    cfg = _sim_config(args)
    with connect(settings.db) as conn:
        if args.sim_command == "generate":
            ledger = generate_ledger(cfg)
            load_ledger(conn, ledger)
            print(f"SYNTHETIC ledger loaded into schema 'simulation' (seed={cfg.seed}, as of {cfg.as_of_date}).")
            print(f"  orders={len(ledger.orders):,} payments={len(ledger.payments):,} settlements={len(ledger.settlements):,} refunds={len(ledger.refunds):,}")
            for t, n in ledger.labels.groupby("anomaly_type").size().items():
                print(f"  injected {t}: {n}")
            return 0
        if args.sim_command == "detect":
            results = run_rules(conn, DetectionParams(dup_use_item_ref=args.dup_use_item_ref), repeats=1)
            for name, r in results.items():
                print(f"{name:<26} flagged={len(r.flagged):>5}  exposure={r.flagged.exposure_cents.sum() / 100:>12,.2f}  ({r.seconds:.3f}s)")
            print("(rules never read the ground-truth labels; run `blackbox sim evaluate` to score them)")
            if args.persist:
                seed = int(conn.execute("select value from simulation.sim_run_metadata where key = 'seed'").fetchone()[0])
                n = persist_detections(conn, results, seed)
                print(f"{n} SYNTHETIC detections written to simulation.sim_detections (rebuild dbt tag:simulation to refresh sim_findings).")
            return 0
        seeds = list(range(args.first_seed, args.first_seed + args.seeds))
        params = DetectionParams(dup_use_item_ref=args.dup_use_item_ref)
        multi = sim_eval.evaluate_seeds(conn, cfg, seeds, params)
        sens = sim_eval.sensitivity(conn, cfg, params, seeds[:args.sweep_seeds]) if args.sweep else None
        # leave the PRIMARY seed loaded so the schema state is deterministic
        load_ledger(conn, generate_ledger(cfg.with_(seed=seeds[0])))
        report = sim_eval.build_report(cfg, params, multi, sens)
        # persist for BI: detections of the loaded primary seed (no labels) and the aggregated evaluation metrics
        n_det = persist_detections(conn, run_rules(conn, params), seeds[0])
        n_met = persist_evaluation(conn, report)
        print(f"Persisted {n_det} SYNTHETIC detections and {n_met} evaluation metric rows to schema 'simulation'.")
    print(sim_eval.to_markdown(report))
    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else settings.reports_dir / "simulation"
    for p in _write_reports(out_dir, "sim_evaluation", report, sim_eval.to_markdown(report), "both"):
        print(f"Report written: {p}")
    return 0


def cmd_verify_recon(args, settings: Settings) -> int:
    """Compare the dbt reconciliation with an independent CSV-based Decimal re-implementation."""
    settings.require_db_password()
    data_dir = _data_dir(args, settings)
    ref = recon_ref.reference_reconciliation(data_dir)
    with connect(settings.db) as conn:
        db = recon_ref.db_reconciliation(conn)
    print(json.dumps({"reference_python_decimal": ref, "dbt_models": db}, indent=2, default=str))
    problems = recon_ref.compare(ref, db)
    if problems:
        print("\nMISMATCH between the independent implementation and dbt:\n  - " + "\n  - ".join(problems), file=sys.stderr)
        return 1
    print("\nEXACT AGREEMENT (orders, status counts, totals and exposure amounts, compared as Decimals).")
    return 0


def cmd_dashboards(args, settings: Settings) -> int:
    """Metabase assets: validate (static, optionally live), generate the inventory docs, provision (experimental)."""
    root = settings.project_root / "metabase"
    reg = dash_model.load_registry(root)
    if args.dash_command == "validate":
        problems = dash_model.validate_registry(reg, settings.project_root)
        d = dash_model.investigation_dashboard(reg)
        print(f"{len(reg.questions)} questions, {len(reg.dashboards) + 1} dashboards ({len(d['cards'])} generated cards in D), "
              f"{len(reg.metrics)} metrics, {len(reg.variables)} variables.")
        for p in problems:
            print(f"  PROBLEM: {p}")
        if problems:
            print(f"{len(problems)} static problem(s).")
            return 1
        print("Static validation: OK (structure, variables, metric expressions, layout, evidence separation).")
        if args.run_sql:
            settings.require_db_password()
            with connect(settings.db) as conn:
                results = dash_model.run_sql_validation(conn, reg, args.only)
            bad = [r for r in results if r["status"] == "ERROR"]
            for r in results:
                if r["status"] != "OK" or args.verbose_results:
                    print(f"  [{r['status']:<7}] {r['question']} ({r['case']}) rows={r['rows']} {r['message']}")
            counts = {}
            for r in results:
                counts[r["status"]] = counts.get(r["status"], 0) + 1
            print("Live SQL validation: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
            return 1 if bad else 0
        return 0
    if args.dash_command == "inventory":
        from blackbox.dashboards.inventory import write_inventory_docs
        stale = write_inventory_docs(settings.project_root, reg, check=args.check)
        if args.check:
            print("Dashboard docs are up to date." if not stale else f"Stale: {', '.join(stale)}")
            return 1 if stale else 0
        print(f"Regenerated: {', '.join(stale)}" if stale else "Dashboard docs already up to date.")
        return 0
    from blackbox.dashboards.provision import provision_main
    return provision_main(args, settings, reg)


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
    dsub.add_parser("grant-reader", help="Create/refresh a READ-ONLY role for Metabase (no access to raw). Needs METABASE_READER_PASSWORD.")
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

    sp = sub.add_parser("verify-data", help="Test schema/semantic assumptions against the LOADED raw data (needs `ingest` first).")
    data_dir_arg(sp)
    sp.add_argument("--only", nargs="+", metavar="CHECK_ID", help="Run only these check ids (e.g. V10_lifecycle_ordering).")
    sp.add_argument("--source-note", help="Free text recording where the files came from (stored in the report).")
    sp.add_argument("--output-dir")
    sp.add_argument("--format", choices=("json", "md", "both"), default="both")
    sp.add_argument("--no-report", action="store_true")
    sp.set_defaults(func=cmd_verify_data)

    sp = sub.add_parser("sql", help="List or run the SQL business investigations (sql/investigations/).")
    ssub = sp.add_subparsers(dest="sql_command", required=True)
    for name, h in (("list", "List investigations."), ("run", "Run investigations; write one CSV each.")):
        q = ssub.add_parser(name, help=h)
        q.add_argument("--only", nargs="+", metavar="ID")
        q.add_argument("--area", help="Folder prefix, e.g. 03 or 03_payment_reconciliation.")
        if name == "run":
            q.add_argument("--output-dir")
    sp.set_defaults(func=cmd_sql)

    sp = sub.add_parser("analyze", help="Statistical and peer-relative analysis of the real Olist marts.")
    sp.add_argument("--output-dir")
    sp.add_argument("--format", choices=("json", "md", "both"), default="both")
    sp.set_defaults(func=cmd_analyze)

    sp = sub.add_parser("sim", help="SYNTHETIC ledger: generate, detect, evaluate (never Olist data).")
    ssim = sp.add_subparsers(dest="sim_command", required=True)
    for name, h in (("generate", "Generate and load a synthetic ledger with injected anomalies."),
                    ("detect", "Run the detection rules on the loaded ledger (no labels read)."),
                    ("evaluate", "Score the rules against ground truth over several seeds.")):
        q = ssim.add_parser(name, help=h)
        q.add_argument("--seed", type=int, default=42)
        q.add_argument("--orders", type=int, default=20000)
        q.add_argument("--anomaly-scale", type=float, default=1.0, help="Multiply all injection rates.")
        q.add_argument("--confuser-scale", type=float, default=1.0, help="Multiply legitimate look-alike rates (0 = none).")
        q.add_argument("--severity", type=float, default=1.0, help="1 = extreme injected anomalies; smaller = subtler (closer to normal).")
        q.add_argument("--dup-use-item-ref", action="store_true", help="Duplicate-refund rule also requires the same item_ref (ablation).")
        if name == "detect":
            q.add_argument("--persist", action="store_true", help="Write the detections to simulation.sim_detections (for BI).")
        if name == "evaluate":
            q.add_argument("--seeds", type=int, default=10, help="Number of consecutive seeds to evaluate.")
            q.add_argument("--first-seed", type=int, default=1)
            q.add_argument("--sweep", action="store_true", help="Also run the sensitivity sweep.")
            q.add_argument("--sweep-seeds", type=int, default=3)
            q.add_argument("--output-dir")
    sp.set_defaults(func=cmd_sim)

    sp = sub.add_parser("verify-recon", help="Check the dbt reconciliation against an independent CSV/Decimal implementation.")
    data_dir_arg(sp)
    sp.set_defaults(func=cmd_verify_recon)

    sp = sub.add_parser("dashboards", help="Metabase dashboard assets (questions, metrics, layouts).")
    dsub2 = sp.add_subparsers(dest="dash_command", required=True)
    v = dsub2.add_parser("validate", help="Validate the assets (static); --run-sql also executes every question against the database.")
    v.add_argument("--run-sql", action="store_true")
    v.add_argument("--only", nargs="+", metavar="QUESTION_ID")
    v.add_argument("--verbose-results", action="store_true")
    iv = dsub2.add_parser("inventory", help="Write docs/dashboard_inventory.md and docs/metric_glossary.md from the assets.")
    iv.add_argument("--check", action="store_true", help="Do not write; exit 1 if stale.")
    pv = dsub2.add_parser("provision", help="EXPERIMENTAL, NOT TESTED against a live Metabase: create collection, questions and dashboards via the REST API.")
    pv.add_argument("--url", default="http://localhost:3000")
    pv.add_argument("--user", help="Metabase admin e-mail (or env METABASE_USER).")
    pv.add_argument("--password", help="Metabase admin password (or env METABASE_PASSWORD). Prefer the env var.")
    pv.add_argument("--database-name", default="BlackBox warehouse")
    pv.add_argument("--db-host", default="postgres", help="Host as seen FROM the Metabase container (compose service name).")
    pv.add_argument("--db-port", type=int, default=5432)
    pv.add_argument("--db-name", default="blackbox")
    pv.add_argument("--reader-user", default=None, help="Read-only role (default env METABASE_READER_USER or metabase_reader).")
    pv.add_argument("--collection", default="Project BlackBox")
    pv.add_argument("--apply", action="store_true", help="Actually call the API. Without it, only write the payloads (dry run).")
    pv.add_argument("--payload-dir", default=None, help="Where dry-run payload JSON is written (default <reports>/metabase_payloads).")
    sp.set_defaults(func=cmd_dashboards)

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
