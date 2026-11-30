"""
Orchestration behind ``hubs network ...``.

Every function here reads the registry and the H3 base layer, calls the pure functions of
this package, writes what they return and prints a short summary. Exit code 0 = done,
1 = the registry has problems (all listed).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ..pipeline.base_layer import read_base_layer
from ..pipeline.report import RunReport
from ..pipeline.settings import ConfigError, parse_set_overrides
from .build import BuildResult, build_network, write_build
from .db_export import db_tables, write_db
from .package import Registry, RegistryError, read_registry
from .settings import RegistryConfig, load_registry_config

BASE_LAYER_NAME = "h3_base.parquet"
DEFAULT_REGISTRY = Path("data") / "network"


def load_base(reference_dir: Path | str) -> pd.DataFrame:
    """The H3 base layer of a reference directory, indexed by ``h3_index``.

    Raises:
        RegistryError: If the directory holds no ``h3_base.parquet``.
    """
    path = Path(reference_dir) / BASE_LAYER_NAME
    if not path.exists():
        raise RegistryError(f"{path} not found; the area of each station comes from the H3 base layer (run 'hubs prepare-base')")
    base, _ = read_base_layer(path)
    return base


def _config(args: Any) -> RegistryConfig:
    try:
        return load_registry_config(getattr(args, "config", None), parse_set_overrides(getattr(args, "set", []) or []))
    except ConfigError as exc:
        raise RegistryError(f"configuration: {exc}") from exc


def _open(args: Any) -> tuple[Registry, pd.DataFrame, RegistryConfig]:
    cfg = _config(args)
    reg = read_registry(args.registry)
    base = load_base(args.reference_dir)
    return reg, base, cfg


def _print_problems(problems: list[str]) -> None:
    print(f"{len(problems)} problem(s):")
    for p in problems:
        print(f"  - {p}")


def _print_warnings(report: RunReport) -> None:
    warnings = report.warnings
    if warnings:
        print(f"{len(warnings)} warning(s):")
        for w in warnings:
            print(f"  ! {w.message}")


def run_build(args: Any, version: str = "check") -> BuildResult:
    """Read the registry named by ``args`` and build it in memory."""
    reg, base, cfg = _open(args)
    result = build_network(reg, base, cfg, version, RunReport())
    result.manifest["registry"] = str(Path(args.registry))
    return result


def check_from_cli(args: Any) -> int:
    """``hubs network check``: every check and the demand resolution, no files written."""
    try:
        result = run_build(args)
    except RegistryError as exc:
        _print_problems(exc.problems)
        return 1
    _print_warnings(result.report)
    m = result.report.metrics
    print(f"no problems: {m['lines_exported']} lines, {m['nodes_exported']} nodes, {m['stations']} stations; demand decided by {m['demand_decided_by']}")
    return 0


def build_from_cli(args: Any) -> int:
    """``hubs network build``: write the pipeline inputs, the reports and the ``db`` tables."""
    try:
        reg, base, cfg = _open(args)
        result = build_network(reg, base, cfg, args.version, RunReport())
        paths = write_build(result, args.out, overwrite=bool(getattr(args, "overwrite", False)))
        db = write_db(db_tables(reg, result), args.out, catalog=args.db_catalog, schema=args.db_schema, volume=args.db_volume)
    except RegistryError as exc:
        _print_problems(exc.problems)
        return 1
    _print_warnings(result.report)
    m = result.report.metrics
    print(f"build '{result.version}': {m['lines_exported']} lines, {m['nodes_exported']} nodes, {m['stations']} stations")
    print(f"  demand decided by: {m['demand_decided_by']}  total {m['demand_total']:,.0f}")
    for name, path in paths.items():
        print(f"  {name:18s}: {path}")
    print(f"  {'db':18s}: {db}")
    print(f"next: hubs run --input-dir {args.out} --output-dir <OUT>")
    return 0
