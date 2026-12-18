from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "olist_mini"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def fixture_dir() -> Path:
    return FIXTURES


@pytest.fixture
def fixture_copy(tmp_path: Path) -> Path:
    """A writable copy of the synthetic fixtures (tests may corrupt it freely)."""
    dest = tmp_path / "olist"
    shutil.copytree(FIXTURES, dest, ignore=shutil.ignore_patterns("README.md"))
    return dest


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    """No inherited POSTGRES_*/BLACKBOX_* variables, and an empty --env-file to point the CLI at."""
    for key in list(os.environ):
        if key.startswith(("POSTGRES_", "BLACKBOX_")):
            monkeypatch.delenv(key)
    env_file = tmp_path / "empty.env"
    env_file.write_text("", encoding="utf-8")
    return env_file


def pytest_collection_modifyitems(config, items):
    if os.environ.get("BLACKBOX_RUN_INTEGRATION") == "1":
        return
    skip = pytest.mark.skip(reason="integration test: set BLACKBOX_RUN_INTEGRATION=1 and point POSTGRES_* at a *_test database")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)
