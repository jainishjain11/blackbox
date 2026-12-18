"""Integration tests need a real PostgreSQL. They DROP the project schemas, so they refuse to run
unless the configured database name ends with `_test`."""
from __future__ import annotations

import pytest

from blackbox.config import load_settings
from blackbox.db import connect
from blackbox.ddl import SCHEMAS


@pytest.fixture(scope="session")
def pg_settings():
    s = load_settings()
    if not s.db.dbname.endswith("_test"):
        pytest.fail(f"Refusing to run destructive integration tests against database {s.db.dbname!r}. "
                    "Set POSTGRES_DB to a database whose name ends with '_test'.")
    s.require_db_password()
    return s


@pytest.fixture
def conn(pg_settings):
    c = connect(pg_settings.db)
    # autocommit: a read inside a test must not leave a transaction open holding locks that would
    # block TRUNCATE/DROP issued by the code under test on another connection.
    c.autocommit = True
    c.execute("SET lock_timeout = '15s'")
    for schema in SCHEMAS:
        c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    yield c
    c.close()
