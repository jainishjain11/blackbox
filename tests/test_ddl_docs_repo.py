"""Generated artefacts must match the registry; repo hygiene files must be safe."""
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from blackbox.config import load_settings
from blackbox.ddl import SCHEMAS, full_ddl, raw_table_sql, raw_tables_sql, schemas_sql
from blackbox.docs_gen import export_ddl, render_data_dictionary, render_er_diagram, write_docs
from blackbox.olist_schema import TABLES

ROOT = Path(__file__).resolve().parents[1]


def test_committed_ddl_files_match_registry():
    assert export_ddl(ROOT, check=True) == []


def test_committed_docs_match_registry():
    assert write_docs(ROOT, check=True) == []


def test_five_required_schemas_and_simulation_is_labelled_synthetic():
    assert list(SCHEMAS) == ["raw", "staging", "intermediate", "marts", "simulation"]
    assert "SYNTHETIC" in SCHEMAS["simulation"]
    for name in SCHEMAS:
        assert f"CREATE SCHEMA IF NOT EXISTS {name};" in schemas_sql()


@pytest.mark.parametrize("spec", TABLES, ids=lambda t: t.name)
def test_raw_tables_are_text_only_without_constraints(spec):
    ddl = raw_table_sql(spec)
    for c in spec.column_names:
        assert f"    {c} TEXT" in ddl
    for forbidden in ("PRIMARY KEY", "UNIQUE", "REFERENCES", "NUMERIC", "INTEGER", "FLOAT", "DOUBLE"):
        assert forbidden not in ddl
    assert "_source_file TEXT NOT NULL" in ddl and "_source_row_number BIGINT NOT NULL" in ddl


def test_ddl_is_idempotent_by_construction():
    assert "CREATE TABLE IF NOT EXISTS raw._load_log" in raw_tables_sql()
    assert "DROP" not in full_ddl().upper()


def test_er_diagram_mentions_every_table_and_is_mermaid():
    er = render_er_diagram()
    assert "```mermaid" in er and "erDiagram" in er
    for t in TABLES:
        assert f"{t.raw_table} {{" in er
    assert "verified on the inspected copy" in er


def test_data_dictionary_states_verification_scope_and_currency():
    dd = render_data_dictionary()
    assert "Verified on one inspected copy" in dd and "BRL" in dd and "Verified observations" in dd
    assert "data_verification.md" in dd


# ---------------- docker-compose / env / gitignore ----------------
def test_compose_structure_and_no_secrets():
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    compose = yaml.safe_load(text)
    pg, mb = compose["services"]["postgres"], compose["services"]["metabase"]
    assert "healthcheck" in pg and pg["image"].startswith("postgres:")
    assert mb["profiles"] == ["bi"], "Metabase must be opt-in so it never blocks the database foundation"
    assert mb["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert "${POSTGRES_PASSWORD:?" in text and "change_me" not in text
    assert "blackbox_pgdata" in compose["volumes"]


def test_env_example_covers_config_keys_with_placeholder_password():
    lines = {ln.split("=", 1)[0] for ln in (ROOT / ".env.example").read_text().splitlines()
             if "=" in ln and not ln.startswith("#")}
    assert {"POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD",
            "BLACKBOX_DATA_DIR", "BLACKBOX_REPORTS_DIR", "BLACKBOX_LOG_LEVEL"} <= lines
    assert "POSTGRES_PASSWORD=change_me_locally" in (ROOT / ".env.example").read_text()


def test_env_example_loads_through_settings(tmp_path):
    shutil.copy(ROOT / ".env.example", tmp_path / ".env")
    s = load_settings(env={}, project_root=tmp_path)
    assert s.db.password == "change_me_locally" and s.data_dir == (tmp_path / "data/raw/olist").resolve()


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_gitignore_behaviour_in_a_scratch_repo(tmp_path):
    shutil.copy(ROOT / ".gitignore", tmp_path / ".gitignore")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)

    def ignored(rel):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x", encoding="utf-8")
        return subprocess.run(["git", "check-ignore", "-q", rel], cwd=tmp_path).returncode == 0

    assert ignored(".env")
    assert ignored("data/raw/olist/olist_orders_dataset.csv")
    assert ignored("reports/quality/quality_report.json")
    assert not ignored(".env.example")
    assert not ignored("tests/fixtures/olist_mini/olist_orders_dataset.csv")
    assert not ignored("data/raw/olist/.gitkeep")


def test_investigation_catalog_lists_every_investigation_and_flags_non_observed_evidence():
    from blackbox.docs_gen import render_investigations_catalog
    from blackbox.investigations import discover
    cat = render_investigations_catalog(ROOT / "sql" / "investigations")
    for inv in discover(ROOT / "sql" / "investigations"):
        assert f"### {inv.id}" in cat
    assert "evidence class: `estimate`" in cat and "evidence class: `simulated`" in cat
