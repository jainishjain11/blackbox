from __future__ import annotations

import logging

import psycopg
from psycopg import sql

from blackbox.config import DbConfig
from blackbox.ddl import full_ddl
from blackbox.errors import DatabaseConnectionError

log = logging.getLogger(__name__)


def connect(db: DbConfig, connect_timeout: int = 5) -> psycopg.Connection:
    try:
        return psycopg.connect(**db.conninfo_kwargs(connect_timeout))
    except psycopg.OperationalError as exc:
        first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else "unknown error"
        raise DatabaseConnectionError(
            f"Cannot connect to PostgreSQL at {db.masked()}\n"
            f"  Reason: {first_line}\n"
            "Things to check:\n"
            "  - Is the database running?  `docker compose up -d postgres`  (or start your local PostgreSQL)\n"
            "  - Do POSTGRES_HOST / POSTGRES_PORT / POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD in .env match it?\n"
            "  - Port clash with another PostgreSQL on 5432? Set POSTGRES_PORT (e.g. 5433) in .env and restart.\n"
            "  - If the container was first created with a different password, the old volume keeps it "
            "(`docker compose down -v` resets it and DELETES loaded data)."
        ) from exc


def init_database(conn: psycopg.Connection) -> None:
    """Create schemas, raw tables and the load log. Idempotent; never drops anything."""
    with conn.transaction():
        conn.execute(full_ddl())
    log.info("Schemas and raw tables are in place.")


def table_exists(conn: psycopg.Connection, schema: str, table: str) -> bool:
    row = conn.execute("SELECT to_regclass(%s)", (f"{schema}.{table}",)).fetchone()
    return row[0] is not None


def server_version(conn: psycopg.Connection) -> str:
    return conn.execute("SHOW server_version").fetchone()[0]


READER_SCHEMAS = ("staging", "intermediate", "marts", "simulation")


def grant_reader(conn: psycopg.Connection, role: str, password: str) -> dict:
    """Create/refresh a READ-ONLY role for BI tools (Metabase). It can read the analytical schemas and nothing else:
    explicitly no access to `raw` (free-text review comments live there) and no write privileges anywhere.
    Idempotent. Default privileges make tables created LATER by this user (dbt rebuilds) readable too."""
    ident = sql.Identifier(role)
    with conn.transaction():
        exists = conn.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone()
        verb = "ALTER ROLE {} WITH LOGIN PASSWORD {}" if exists else "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
        try:
            conn.execute(sql.SQL(verb).format(ident, sql.Literal(password)))
        except psycopg.errors.InsufficientPrivilege as exc:
            from blackbox.errors import ConfigError
            raise ConfigError(
                f"The database user you connect as may not create/alter roles ({str(exc).splitlines()[0]}).\n"
                "Docker: the postgres image's POSTGRES_USER is a superuser, so this normally works there.\n"
                "Local PostgreSQL: run sql/ddl/02_metabase_reader.sql once as a superuser (e.g. in pgAdmin's Query Tool, or `psql -U postgres`), "
                "or grant your user the attribute:  ALTER ROLE <your_user> CREATEROLE;  then re-run this command."
            ) from exc
        dbname = conn.execute("select current_database()").fetchone()[0]
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(dbname), ident))
        granted, missing = [], []
        for sch in READER_SCHEMAS:
            if conn.execute("select 1 from information_schema.schemata where schema_name = %s", (sch,)).fetchone() is None:
                missing.append(sch)
                continue
            s = sql.Identifier(sch)
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(s, ident))
            conn.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(s, ident))
            conn.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT SELECT ON TABLES TO {}").format(s, ident))
            granted.append(sch)
        if conn.execute("select 1 from information_schema.schemata where schema_name = 'raw'").fetchone():
            conn.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM {}").format(ident))
            conn.execute(sql.SQL("REVOKE ALL ON SCHEMA raw FROM {}").format(ident))
    log.info("Read-only role %s ready (schemas: %s)", role, ", ".join(granted))
    return {"role": role, "granted_schemas": granted, "missing_schemas": missing}
