from __future__ import annotations

import logging

import psycopg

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
