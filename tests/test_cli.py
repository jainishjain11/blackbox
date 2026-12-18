import json

import pytest

from blackbox.cli import main


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_config_masks_password(capsys, clean_env, monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "topsecret-123")
    code, out, err = run(capsys, "--env-file", str(clean_env), "config")
    assert code == 0 and "topsecret-123" not in out + err and "***" in out


def test_inventory_ok_and_missing(capsys, clean_env, fixture_dir, tmp_path):
    code, out, _ = run(capsys, "--env-file", str(clean_env), "inventory", "--data-dir", str(fixture_dir))
    assert code == 0 and "Found 9 of 9" in out
    code, out, _ = run(capsys, "--env-file", str(clean_env), "inventory", "--data-dir", str(tmp_path / "none"))
    assert code == 2 and "How to fix" in out


def test_profile_writes_reports_and_leaves_source_untouched(capsys, clean_env, fixture_copy, tmp_path):
    before = {p.name: p.read_bytes() for p in fixture_copy.iterdir()}
    out_dir = tmp_path / "rep"
    code, out, _ = run(capsys, "--env-file", str(clean_env), "profile", "--data-dir", str(fixture_copy),
                       "--output-dir", str(out_dir))
    assert code == 0
    data = json.loads((out_dir / "source_profile.json").read_text())
    assert {t["table"]: t["row_count"] for t in data["tables"]}["orders"] == 5
    assert (out_dir / "source_profile.md").is_file()
    assert {p.name: p.read_bytes() for p in fixture_copy.iterdir()} == before


def test_profile_with_no_files_prints_instructions_not_a_traceback(capsys, clean_env, tmp_path):
    code, out, err = run(capsys, "--env-file", str(clean_env), "profile", "--data-dir", str(tmp_path))
    assert code == 2 and "Download the Olist dataset" in err and "Traceback" not in err


def test_profile_partial_dataset_reports_missing_and_exits_nonzero(capsys, clean_env, fixture_copy, tmp_path):
    (fixture_copy / "olist_sellers_dataset.csv").unlink()
    code, out, err = run(capsys, "--env-file", str(clean_env), "profile", "--data-dir", str(fixture_copy), "--no-report")
    assert code == 2 and "sellers" in out and "missing" in out


def test_generated_artefact_checks_pass(capsys, clean_env):
    assert run(capsys, "--env-file", str(clean_env), "docs", "generate", "--check")[0] == 0
    assert run(capsys, "--env-file", str(clean_env), "db", "export-ddl", "--check")[0] == 0


def test_db_commands_without_password_explain_how_to_fix(capsys, clean_env):
    code, _, err = run(capsys, "--env-file", str(clean_env), "db", "check")
    assert code == 2 and ".env.example" in err


def test_unreachable_database_gives_actionable_message(capsys, clean_env, monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    monkeypatch.setenv("POSTGRES_PORT", "1")
    code, _, err = run(capsys, "--env-file", str(clean_env), "db", "check")
    assert code == 2 and "Cannot connect to PostgreSQL" in err and "docker compose up" in err
    assert "Traceback" not in err and ":x@" not in err


def test_ingest_missing_files_fails_before_touching_database(capsys, clean_env, monkeypatch, tmp_path):
    monkeypatch.setenv("POSTGRES_PORT", "1")  # unreachable: proves the DB is never contacted
    code, _, err = run(capsys, "--env-file", str(clean_env), "ingest", "--data-dir", str(tmp_path))
    assert code == 2 and "not found" in err and "Cannot connect" not in err


def test_ingest_bad_header_aborts_everything_before_database(capsys, clean_env, monkeypatch, fixture_copy):
    monkeypatch.setenv("POSTGRES_PORT", "1")
    (fixture_copy / "olist_orders_dataset.csv").write_text("order_id,customer_id\no1,c1\n", encoding="utf-8")
    code, _, err = run(capsys, "--env-file", str(clean_env), "ingest", "--data-dir", str(fixture_copy))
    assert code == 2 and "nothing was loaded" in err and "order_status" in err and "Cannot connect" not in err


def test_unknown_table_name_is_rejected_by_argparse(capsys, clean_env):
    with pytest.raises(SystemExit) as e:
        main(["--env-file", str(clean_env), "profile", "--tables", "bogus"])
    assert e.value.code == 2
