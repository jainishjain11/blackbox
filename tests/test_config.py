import re
from pathlib import Path

import pytest

from blackbox.config import DbConfig, load_settings
from blackbox.errors import ConfigError

SRC = Path(__file__).resolve().parents[1] / "src" / "blackbox"


def test_defaults(tmp_path):
    s = load_settings(env={}, project_root=tmp_path)
    assert (s.db.host, s.db.port, s.db.dbname, s.db.user) == ("localhost", 5432, "blackbox", "blackbox")
    assert s.db.password == ""
    assert s.data_dir == (tmp_path / "data/raw/olist").resolve()
    assert s.reports_dir == (tmp_path / "reports").resolve()
    assert s.log_level == "INFO"


def test_env_overrides_defaults(tmp_path):
    s = load_settings(env={"POSTGRES_PORT": "5433", "POSTGRES_DB": "x", "BLACKBOX_DATA_DIR": "my/data"},
                      project_root=tmp_path)
    assert s.db.port == 5433 and s.db.dbname == "x"
    assert s.data_dir == (tmp_path / "my/data").resolve()


def test_absolute_data_dir_is_honoured(tmp_path):
    target = tmp_path / "elsewhere"
    s = load_settings(env={"BLACKBOX_DATA_DIR": str(target)}, project_root=tmp_path / "root")
    assert s.data_dir == target


def test_env_file_is_read_and_real_env_wins(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_DB=from_file\nPOSTGRES_USER=file_user\n", encoding="utf-8")
    s = load_settings(env={"POSTGRES_USER": "env_user"}, project_root=tmp_path)
    assert s.db.dbname == "from_file"
    assert s.db.user == "env_user"


def test_missing_explicit_env_file_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="does not exist"):
        load_settings(env={}, env_file=tmp_path / "nope.env", project_root=tmp_path)


@pytest.mark.parametrize("port", ["abc", "0", "70000", ""])
def test_invalid_port(tmp_path, port):
    with pytest.raises(ConfigError, match="POSTGRES_PORT"):
        load_settings(env={"POSTGRES_PORT": port}, project_root=tmp_path)


def test_invalid_log_level(tmp_path):
    with pytest.raises(ConfigError, match="BLACKBOX_LOG_LEVEL"):
        load_settings(env={"BLACKBOX_LOG_LEVEL": "LOUD"}, project_root=tmp_path)


def test_password_never_in_repr_or_masked_string():
    db = DbConfig("h", 5432, "d", "u", "s3cret-pw")
    assert "s3cret-pw" not in repr(db)
    assert "s3cret-pw" not in db.masked()
    assert "***" in db.masked()


def test_require_db_password(tmp_path):
    s = load_settings(env={}, project_root=tmp_path)
    with pytest.raises(ConfigError, match="POSTGRES_PASSWORD"):
        s.require_db_password()


def test_no_hard_coded_absolute_windows_paths_in_source():
    pattern = re.compile(r"""["'][A-Za-z]:[\\/]""")
    offenders = [f.name for f in SRC.glob("*.py") if pattern.search(f.read_text(encoding="utf-8"))]
    assert offenders == []
