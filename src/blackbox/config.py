"""Configuration via environment variables (optionally loaded from a `.env` file).

Relative paths are resolved against the *project root*, never the current directory, and no
absolute OS-specific path is hard-coded anywhere.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

from dotenv import dotenv_values

from blackbox.errors import ConfigError

DEFAULT_DATA_DIR = "data/raw/olist"
DEFAULT_REPORTS_DIR = "reports"
VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def find_project_root(start: Optional[Path] = None) -> Path:
    """BLACKBOX_PROJECT_ROOT, else the checkout containing this package, else a pyproject walk-up."""
    explicit = os.environ.get("BLACKBOX_PROJECT_ROOT")
    if explicit:
        return Path(explicit).expanduser().resolve()
    pkg_root = Path(__file__).resolve().parents[2]
    if (pkg_root / "pyproject.toml").is_file():
        return pkg_root
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return here


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str = field(repr=False, default="")

    def conninfo_kwargs(self, connect_timeout: int = 5) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.dbname,
            "user": self.user,
            "password": self.password,
            "connect_timeout": connect_timeout,
        }

    def masked(self) -> str:
        return f"postgresql://{self.user}:***@{self.host}:{self.port}/{self.dbname}"


@dataclass(frozen=True)
class Settings:
    project_root: Path
    data_dir: Path
    reports_dir: Path
    log_level: str
    db: DbConfig

    def require_db_password(self) -> None:
        if not self.db.password:
            raise ConfigError(
                "POSTGRES_PASSWORD is not set. Copy .env.example to .env and choose a local password "
                "(never commit .env)."
            )


def _resolve_path(value: str, root: Path) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else (root / p).resolve()


def load_settings(
    env: Optional[Mapping[str, str]] = None,
    env_file: Optional[Path] = None,
    project_root: Optional[Path] = None,
) -> Settings:
    """Build Settings. Precedence: real environment (or `env`) > `.env` file > defaults."""
    root = (project_root or find_project_root()).resolve()
    if env_file is not None and not Path(env_file).is_file():
        raise ConfigError(f"--env-file {env_file} does not exist.")
    file_path = Path(env_file) if env_file is not None else root / ".env"
    file_values = {}
    if file_path.is_file():
        file_values = {k: v for k, v in dotenv_values(file_path).items() if v is not None}
    source = dict(os.environ if env is None else env)
    merged = {**file_values, **source}

    raw_port = merged.get("POSTGRES_PORT", "5432").strip()
    try:
        port = int(raw_port)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise ConfigError(f"POSTGRES_PORT must be an integer between 1 and 65535, got {raw_port!r}.") from None

    level = merged.get("BLACKBOX_LOG_LEVEL", "INFO").strip().upper()
    if level not in VALID_LOG_LEVELS:
        raise ConfigError(f"BLACKBOX_LOG_LEVEL must be one of {', '.join(VALID_LOG_LEVELS)}, got {level!r}.")

    return Settings(
        project_root=root,
        data_dir=_resolve_path(merged.get("BLACKBOX_DATA_DIR", DEFAULT_DATA_DIR), root),
        reports_dir=_resolve_path(merged.get("BLACKBOX_REPORTS_DIR", DEFAULT_REPORTS_DIR), root),
        log_level=level,
        db=DbConfig(
            host=merged.get("POSTGRES_HOST", "localhost").strip(),
            port=port,
            dbname=merged.get("POSTGRES_DB", "blackbox").strip(),
            user=merged.get("POSTGRES_USER", "blackbox").strip(),
            password=merged.get("POSTGRES_PASSWORD", ""),
        ),
    )
