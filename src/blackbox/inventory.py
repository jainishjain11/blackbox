"""Inventory of expected vs discovered source files (read-only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

from blackbox.errors import MissingSourceFilesError
from blackbox.olist_schema import DATASET_URL, TableSpec, select_tables


@dataclass
class SourceFile:
    spec: TableSpec
    path: Path
    exists: bool
    size_bytes: Optional[int] = None
    found_elsewhere: Optional[Path] = None


@dataclass
class Inventory:
    data_dir: Path
    data_dir_exists: bool
    files: list = field(default_factory=list)
    unexpected: list = field(default_factory=list)

    @property
    def present(self) -> list:
        return [f for f in self.files if f.exists]

    @property
    def missing(self) -> list:
        return [f for f in self.files if not f.exists]


def build_inventory(data_dir: Path, tables: Optional[Sequence[str]] = None) -> Inventory:
    specs = select_tables(tables)
    inv = Inventory(data_dir=data_dir, data_dir_exists=data_dir.is_dir())
    nested = {}
    if inv.data_dir_exists:
        for p in sorted(data_dir.rglob("*.csv")):
            if p.parent != data_dir:
                nested.setdefault(p.name, p)
    for spec in specs:
        path = data_dir / spec.file_name
        if path.is_file():
            inv.files.append(SourceFile(spec, path, True, path.stat().st_size))
        else:
            inv.files.append(SourceFile(spec, path, False, found_elsewhere=nested.get(spec.file_name)))
    if inv.data_dir_exists:
        known = {s.file_name for s in select_tables(None)}
        inv.unexpected = sorted(p for p in data_dir.glob("*.csv") if p.name not in known)
    return inv


def format_inventory(inv: Inventory) -> str:
    lines = [f"Data directory: {inv.data_dir}" + ("" if inv.data_dir_exists else "  (does not exist)")]
    lines.append(f"{'table':<36} {'file':<45} {'status':<9} size")
    for f in inv.files:
        status = "found" if f.exists else "MISSING"
        size = f"{f.size_bytes:,} B" if f.size_bytes is not None else "-"
        lines.append(f"{f.spec.name:<36} {f.spec.file_name:<45} {status:<9} {size}")
    if inv.unexpected:
        lines.append("Unexpected CSV files (ignored): " + ", ".join(p.name for p in inv.unexpected))
    lines.append(f"Found {len(inv.present)} of {len(inv.files)} expected files.")
    return "\n".join(lines)


def missing_files_message(inv: Inventory) -> str:
    names = "\n".join(f"  - {f.spec.file_name}" for f in inv.missing)
    msg = [
        f"{len(inv.missing)} expected source file(s) not found in {inv.data_dir}:",
        names,
    ]
    hints = [f for f in inv.missing if f.found_elsewhere]
    if hints:
        msg.append("Some were found in a sub-folder; move them directly into the data directory:")
        msg.extend(f"  - {f.found_elsewhere}" for f in hints)
    msg += [
        "",
        "How to fix:",
        f"  1. Download the Olist dataset from {DATASET_URL}",
        "  2. Extract the CSV files directly into the data directory above",
        "     (or set BLACKBOX_DATA_DIR in .env to the folder that contains them).",
        "  3. Re-run the command. `blackbox inventory` lists what is found.",
    ]
    return "\n".join(msg)


def require_files(inv: Inventory) -> None:
    if inv.missing:
        raise MissingSourceFilesError(missing_files_message(inv))
