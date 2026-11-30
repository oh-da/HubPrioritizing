"""
The registry on disk: packages per space and source, and the curated tables.

Layout (``docs/superpowers/specs/2026-11-30-mtn-network-database-design.md``, Q5)::

    <root>/spaces.csv, systems.csv, station_links.csv, demand_rules.csv,
           demand_overrides.csv, node_aliases.csv, line_aliases.csv
    <root>/packages/<space>/<source>/package.yaml, lines.csv, nodes.csv,
                                     line_nodes.csv, node_demand.csv

A node is identified by ``(space, source, node)`` and a line by ``(space, source, line_id)``;
the package key is the string ``"<space>/<source>"``. All CSV files are UTF-8 with BOM.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import pandas as pd
import yaml

from ..pipeline.inputs import read_csv_auto

CSV_ENCODING = "utf-8-sig"

LINES_COLS = ("line_id", "system", "mode_planned", "line_name", "line_description", "status", "delivery")
NODES_COLS = ("node", "X", "Y", "name", "system", "delivery")
LINE_NODES_COLS = ("line_id", "seq", "node", "is_stop")
NODE_DEMAND_COLS = ("node", "total_demand", "total_transfers", "boardings", "alightings", "delivery")
SPACES_COLS = ("space", "area_label", "name_he")
SYSTEMS_COLS = ("system", "name", "network_package")
STATION_LINKS_COLS = ("station_id", "space", "source", "node", "status", "distance_m", "same_number", "notes")
DEMAND_RULES_COLS = ("system", "station_area", "prefer", "notes")
DEMAND_OVERRIDES_COLS = ("space", "source", "node", "use_package", "notes")
NODE_ALIASES_COLS = ("space", "source", "node", "export_node", "notes")
LINE_ALIASES_COLS = ("space", "source", "line_id", "export_id", "notes")

STATUS_ACTIVE = "active"
STATUS_RETIRED = "retired"

_INT_COLS = frozenset({"node", "export_node", "seq", "is_stop"})
_FLOAT_COLS = frozenset({"X", "Y", "total_demand", "total_transfers", "boardings", "alightings", "distance_m"})

PACKAGE_TABLES: dict[str, tuple[str, ...]] = {
    "lines": LINES_COLS,
    "nodes": NODES_COLS,
    "line_nodes": LINE_NODES_COLS,
    "node_demand": NODE_DEMAND_COLS,
}
CURATED_TABLES: dict[str, tuple[str, ...]] = {
    "spaces": SPACES_COLS,
    "systems": SYSTEMS_COLS,
    "station_links": STATION_LINKS_COLS,
    "demand_rules": DEMAND_RULES_COLS,
    "demand_overrides": DEMAND_OVERRIDES_COLS,
    "node_aliases": NODE_ALIASES_COLS,
    "line_aliases": LINE_ALIASES_COLS,
}


class RegistryError(ValueError):
    """The registry cannot be read or built; ``problems`` lists every reason."""

    def __init__(self, problems: Sequence[str] | str):
        self.problems: list[str] = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("\n".join(self.problems))


@dataclass
class Package:
    """Everything one source delivered for one space."""

    space: str
    source: str
    meta: dict
    lines: pd.DataFrame
    nodes: pd.DataFrame
    line_nodes: pd.DataFrame
    node_demand: pd.DataFrame

    @property
    def key(self) -> str:
        """The package key ``"<space>/<source>"``."""
        return package_key(self.space, self.source)

    @property
    def numbering(self) -> str:
        """The node-numbering family; a package without one has a numbering of its own."""
        return str(self.meta.get("numbering") or self.key)


@dataclass
class Registry:
    """The packages and the curated tables of one registry directory."""

    root: Path
    packages: dict[str, Package] = field(default_factory=dict)
    spaces: pd.DataFrame = field(default_factory=lambda: empty_table(SPACES_COLS))
    systems: pd.DataFrame = field(default_factory=lambda: empty_table(SYSTEMS_COLS))
    station_links: pd.DataFrame = field(default_factory=lambda: empty_table(STATION_LINKS_COLS))
    demand_rules: pd.DataFrame = field(default_factory=lambda: empty_table(DEMAND_RULES_COLS))
    demand_overrides: pd.DataFrame = field(default_factory=lambda: empty_table(DEMAND_OVERRIDES_COLS))
    node_aliases: pd.DataFrame = field(default_factory=lambda: empty_table(NODE_ALIASES_COLS))
    line_aliases: pd.DataFrame = field(default_factory=lambda: empty_table(LINE_ALIASES_COLS))


def package_key(space: str, source: str) -> str:
    """Return ``"<space>/<source>"``."""
    return f"{space}/{source}"


def package_dir(root: Path | str, space: str, source: str) -> Path:
    """Directory of one package under a registry root."""
    return Path(root) / "packages" / space / source


def to_node_number(value, where: str = "") -> int:
    """Turn ``400020``, ``"400020.0"`` or ``" 400020 "`` into ``400020``.

    Raises:
        RegistryError: If the value is blank, not a number or not a whole number.
    """
    text = str(value).strip()
    try:
        number = float(text)
    except ValueError as exc:
        raise RegistryError(f"{where}: '{value}' is not a whole number") from exc
    if number != number or not number.is_integer():
        raise RegistryError(f"{where}: '{value}' is not a whole number")
    return int(number)


def normalise_table(df: pd.DataFrame, columns: Sequence[str], where: str) -> pd.DataFrame:
    """Give a table read as text its columns, order and types.

    Text is stripped; integer columns become ``int64`` (``is_stop`` blank = 1); float columns
    become ``float64`` with blanks as NaN; a line's ``status`` is lower-cased and a blank one
    becomes ``active``. Columns outside ``columns`` are dropped.

    Raises:
        RegistryError: If a column is missing or a key cannot be read as a whole number.
    """
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise RegistryError(f"{where} is missing column(s) {missing}; has {list(df.columns)}")
    out = pd.DataFrame(index=range(len(df)))
    for col in columns:
        raw = df[col].reset_index(drop=True)
        text = raw.map(lambda v: "" if v is None or (isinstance(v, float) and v != v) else str(v).strip())
        if col in _INT_COLS:
            if col == "is_stop":
                text = text.replace("", "1")
            out[col] = pd.Series([to_node_number(v, f"{where} column '{col}'") for v in text], dtype="int64")
        elif col in _FLOAT_COLS:
            numbers = pd.to_numeric(text.replace("", pd.NA), errors="coerce")
            bad = text[(text != "") & numbers.isna()]
            if len(bad):
                raise RegistryError(f"{where} column '{col}': not a number: {bad.tolist()[:5]}")
            out[col] = numbers.astype("float64")
        else:
            out[col] = text.astype(object)
    if "status" in out.columns and "line_id" in out.columns:
        # 'Active' and ' active ' are the same word; any other spelling is kept for the check
        out["status"] = out["status"].str.lower().replace("", STATUS_ACTIVE)
    return out


def empty_table(columns: Sequence[str]) -> pd.DataFrame:
    """An empty table with the columns and types :func:`normalise_table` gives."""
    return normalise_table(pd.DataFrame(columns=list(columns)), columns, "empty table")


def read_table(path: Path, columns: Sequence[str]) -> pd.DataFrame:
    """Read one registry CSV; a file that does not exist reads as an empty table."""
    path = Path(path)
    if not path.exists():
        return empty_table(columns)
    df, _ = read_csv_auto(path, dtype=str, keep_default_na=False)
    return normalise_table(df, columns, path.name)


def write_table(df: pd.DataFrame, path: Path, columns: Sequence[str] | None = None) -> None:
    """Write a table as UTF-8-BOM CSV, columns in the given order (default: the frame's)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(columns) if columns is not None else list(df.columns)
    df.loc[:, cols].to_csv(path, index=False, encoding=CSV_ENCODING)


def read_package(directory: Path) -> Package:
    """Read one package directory.

    Raises:
        RegistryError: If ``package.yaml`` is missing or disagrees with the folder names, or
            a table cannot be read.
    """
    directory = Path(directory)
    space, source = directory.parent.name, directory.name
    meta_path = directory / "package.yaml"
    if not meta_path.exists():
        raise RegistryError(f"{directory}: package.yaml is missing")
    meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
    if not isinstance(meta, dict):
        raise RegistryError(f"{meta_path}: top level must be a mapping")
    for name, expected in (("space", space), ("source", source)):
        if str(meta.get(name, expected)) != expected:
            raise RegistryError(f"{meta_path}: {name} '{meta.get(name)}' does not match the folder '{expected}'")
    meta.setdefault("space", space)
    meta.setdefault("source", source)
    tables = {}
    for name, columns in PACKAGE_TABLES.items():
        path = directory / f"{name}.csv"
        try:
            tables[name] = read_table(path, columns)
        except RegistryError as exc:
            raise RegistryError([f"{space}/{source}: {p}" for p in exc.problems]) from exc
    return Package(space=space, source=source, meta=meta, **tables)


def read_registry(root: Path | str) -> Registry:
    """Read every package and curated table under ``root``.

    Raises:
        RegistryError: If ``root`` does not exist or any file cannot be read; every problem
            found is listed.
    """
    root = Path(root)
    if not root.exists():
        raise RegistryError(f"registry directory does not exist: {root}")
    problems: list[str] = []
    reg = Registry(root=root)
    for name, columns in CURATED_TABLES.items():
        try:
            setattr(reg, name, read_table(root / f"{name}.csv", columns))
        except RegistryError as exc:
            problems.extend(exc.problems)
    for meta_path in sorted((root / "packages").glob("*/*/package.yaml")):
        try:
            pkg = read_package(meta_path.parent)
        except RegistryError as exc:
            problems.extend(exc.problems)
            continue
        reg.packages[pkg.key] = pkg
    if problems:
        raise RegistryError(problems)
    return reg


def write_package(pkg: Package, root: Path | str) -> Path:
    """Write one package under ``root`` and return its directory."""
    directory = package_dir(root, pkg.space, pkg.source)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "package.yaml").write_text(yaml.safe_dump(pkg.meta, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for name, columns in PACKAGE_TABLES.items():
        write_table(getattr(pkg, name), directory / f"{name}.csv", columns)
    return directory


def write_registry(reg: Registry, root: Path | str | None = None) -> Path:
    """Write every curated table and package of ``reg`` under ``root`` (default: its own)."""
    root = Path(root) if root is not None else reg.root
    root.mkdir(parents=True, exist_ok=True)
    for name, columns in CURATED_TABLES.items():
        write_table(getattr(reg, name), root / f"{name}.csv", columns)
    for pkg in reg.packages.values():
        write_package(pkg, root)
    return root
