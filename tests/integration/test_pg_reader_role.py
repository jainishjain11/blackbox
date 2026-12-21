"""The read-only role Metabase connects as: reads the analytical layers, never `raw`, never writes."""
import psycopg
import pytest

from blackbox.config import DbConfig
from blackbox.db import connect, grant_reader, init_database

pytestmark = pytest.mark.integration
ROLE, PW = "bb_reader_test", "reader_pw_for_tests"


@pytest.fixture
def prepared(conn, pg_settings):
    if not conn.execute("select rolcreaterole or rolsuper from pg_roles where rolname = current_user").fetchone()[0]:
        pytest.skip("the test database user may not create roles (needs CREATEROLE); see sql/ddl/02_metabase_reader.sql")
    init_database(conn)
    conn.execute("create table marts.t_before (x int)")
    conn.execute("insert into marts.t_before values (1)")
    conn.execute("insert into raw.olist_orders (order_id, _source_file, _source_row_number) values ('secret', 'f', 1)")
    yield conn
    # PostgreSQL 16: a role's creator may not DROP OWNED BY it, so undo exactly what grant_reader granted, then drop the role
    for sch in ("staging", "intermediate", "marts", "simulation"):
        if conn.execute("select 1 from information_schema.schemata where schema_name = %s", (sch,)).fetchone():
            conn.execute(f"alter default privileges in schema {sch} revoke select on tables from {ROLE}")
            conn.execute(f"revoke all on all tables in schema {sch} from {ROLE}")
            conn.execute(f"revoke usage on schema {sch} from {ROLE}")
    conn.execute(f"revoke connect on database {conn.execute('select current_database()').fetchone()[0]} from {ROLE}")
    conn.execute(f"drop role if exists {ROLE}")


def reader(pg_settings):
    d = pg_settings.db
    return connect(DbConfig(d.host, d.port, d.dbname, ROLE, PW))


def test_reader_reads_analytics_but_not_raw_and_cannot_write(prepared, pg_settings):
    res = grant_reader(prepared, ROLE, PW)
    assert set(res["granted_schemas"]) == {"staging", "intermediate", "marts", "simulation"}
    with reader(pg_settings) as r:
        assert r.execute("select x from marts.t_before").fetchone()[0] == 1
        for bad in ("select * from raw.olist_orders", "insert into marts.t_before values (2)", "delete from marts.t_before",
                    "create table marts.hack (x int)", "drop table marts.t_before"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                r.execute(bad)
            r.rollback()


def test_reader_sees_tables_created_after_the_grant_and_regrant_is_idempotent(prepared, pg_settings):
    grant_reader(prepared, ROLE, PW)
    prepared.execute("create table marts.t_after (x int)")        # as dbt would on a rebuild
    prepared.execute("insert into marts.t_after values (7)")
    grant_reader(prepared, ROLE, PW)                              # second run must not fail
    with reader(pg_settings) as r:
        assert r.execute("select x from marts.t_after").fetchone()[0] == 7


def test_reader_password_is_not_stored_in_clear_in_the_repo_templates():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    assert "change_me_reader_locally" in (root / ".env.example").read_text()
    assert "<reader_password>" in (root / "sql" / "ddl" / "02_metabase_reader.sql").read_text()
