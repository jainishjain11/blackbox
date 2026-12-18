from pathlib import Path

import pytest

from blackbox.errors import ConfigError
from blackbox.investigations import EVIDENCE_CLASSES, REQUIRED_KEYS, discover, parse_investigation

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql" / "investigations"
GOOD = "".join(f"-- {k}: value for {k}\n" for k in REQUIRED_KEYS if k not in ("id", "evidence_class")) + "select 1 as x\n"


def write(tmp_path, name, id_=None, evidence="observed", body=GOOD, drop=()):
    head = f"-- id: {id_ or name}\n-- evidence_class: {evidence}\n"
    text = head + body
    for k in drop:
        text = "\n".join(l for l in text.splitlines() if not l.startswith(f"-- {k}:")) + "\n"
    p = tmp_path / f"{name}.sql"
    p.write_text(text, encoding="utf-8")
    return p


def test_there_are_29_investigations_within_the_specified_25_to_30():
    invs = discover(SQL_DIR)
    assert 25 <= len(invs) <= 30 and len(invs) == 29
    assert len({i.id for i in invs}) == len(invs)


def test_every_investigation_has_a_complete_header_and_a_read_only_body():
    for i in discover(SQL_DIR):                       # parse_investigation validates headers, id == filename, read-only body
        assert i.path.stem == i.id
        assert i.meta["evidence_class"] in EVIDENCE_CLASSES
        assert len(i.meta["caveats"]) > 20 and len(i.meta["denominators"]) > 3


def test_simulated_evidence_class_is_used_exactly_for_the_simulation_folder():
    for i in discover(SQL_DIR):
        assert (i.meta["evidence_class"] == "simulated") == i.area.startswith("08_"), i.id
        if i.meta["evidence_class"] == "simulated":
            assert "SYNTHETIC" in i.meta["caveats"] and all(d.startswith("simulation.") for d in i.dependencies)


def test_the_estimate_investigation_says_it_is_not_a_loss():
    est = [i for i in discover(SQL_DIR) if i.meta["evidence_class"] == "estimate"]
    assert [i.id for i in est] == ["04_04_canceled_potential_value_estimate"]
    assert "NOT LOSS" in est[0].meta["caveats"].upper()


def test_header_validation_rejects_bad_files(tmp_path):
    assert parse_investigation(write(tmp_path, "ok")).id == "ok"
    with pytest.raises(ConfigError, match="missing"):
        parse_investigation(write(tmp_path, "nocav", drop=("caveats",)))
    with pytest.raises(ConfigError, match="must equal the file name"):
        parse_investigation(write(tmp_path, "wrongid", id_="other"))
    with pytest.raises(ConfigError, match="evidence_class"):
        parse_investigation(write(tmp_path, "badclass", evidence="guess"))


@pytest.mark.parametrize("body", ["drop table raw.olist_orders\n", "delete from raw.olist_orders\n",
                                  "select 1; truncate raw.olist_orders\n", "update x set a = 1\n"])
def test_write_statements_are_refused(tmp_path, body):
    text = GOOD.replace("select 1 as x\n", body)
    with pytest.raises(ConfigError):
        parse_investigation(write(tmp_path, "bad", body=text))


def test_discover_filters_and_unknown_ids(tmp_path):
    assert {i.area[:2] for i in discover(SQL_DIR, area="03")} == {"03"}
    assert [i.id for i in discover(SQL_DIR, only=["01_01_dataset_overview"])] == ["01_01_dataset_overview"]
    with pytest.raises(ConfigError, match="Unknown"):
        discover(SQL_DIR, only=["nope"])
