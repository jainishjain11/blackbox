"""Project-specific exceptions. The CLI turns these into short, actionable messages (no stack traces)."""
from __future__ import annotations


class BlackBoxError(Exception):
    """Base class. `exit_code` is used by the CLI."""

    exit_code = 1


class ConfigError(BlackBoxError):
    exit_code = 2


class MissingSourceFilesError(BlackBoxError):
    exit_code = 2


class SourceFileError(BlackBoxError):
    """A source CSV is unreadable or structurally invalid (header, encoding, ragged rows)."""

    exit_code = 2


class DatabaseConnectionError(BlackBoxError):
    exit_code = 2


class IngestionError(BlackBoxError):
    exit_code = 1
