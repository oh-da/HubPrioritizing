"""
Checks of a registry before it is built (design, Q13).

Errors are returned and stop the build; warnings go to the report and are listed with it.
Two checks live elsewhere because they need the result of another step: a station whose
candidates no rule decides (:mod:`.resolve`) and export numbers / IDs that collide
(:mod:`.build`).
"""

from __future__ import annotations

import re
from typing import Iterable

import pandas as pd

from ..pipeline.report import RunReport
from .package import STATUS_ACTIVE, STATUS_RETIRED, Registry
from .resolve import split_packages
from .settings import RegistryConfig

MODES: tuple[str, ...] = ("BRT", "LRT", "Metro", "Suburban Rail", "Interurban Rail", "HighSpeed Rail", "Cable Line", "Funicular")

# (suffix, the suffix its opposite direction carries)
DIRECTION_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("-1", "-2"), ("-2", "-1"), ("_1", "_2"), ("_2", "_1"),
    ("_N", "_S"), ("_S", "_N"), ("-N", "-S"), ("-S", "-N"),
    ("_E", "_W"), ("_W", "_E"), ("-E", "-W"), ("-W", "-E"),
)

_TEXT_COLUMNS: dict[str, tuple[str, ...]] = {"lines": ("line_name", "line_description"), "nodes": ("name",)}
_LEADING_ZEROS = re.compile(r"(?<!\d)0+(?=\d)")


def looks_garbled(text) -> bool:
    """Whether text is Hebrew decoded with the wrong code page (``×ª×—× ×”``, ``úçðú``).

    Such text has no Hebrew letters and at least 30 % of its non-space characters in the
    Latin-1 supplement (U+0080-U+00FF). Plain English and mixed Hebrew / English pass.
    """
    if not isinstance(text, str):
        return False
    chars = [c for c in text if not c.isspace()]
    if not chars or any("֐" <= c <= "׿" for c in chars):
        return False
    return sum(1 for c in chars if "\u0080" <= c <= "ÿ") / len(chars) >= 0.3


def lookalike_key(line_id: str) -> str:
    """Line ID reduced to what a typo would keep: lower case, no ``-`` / ``_`` / spaces, no leading zeros."""
    return _LEADING_ZEROS.sub("", re.sub(r"[-_\s]", "", str(line_id).lower()))


def _garbled(df: pd.DataFrame, columns: Iterable[str]) -> list[tuple[str, str]]:
    return [(c, v) for c in columns if c in df.columns for v in df[c] if looks_garbled(v)]


def check_registry(
    reg: Registry,
    stations: pd.DataFrame,
    cfg: RegistryConfig,
    report: RunReport,
    known_areas: Iterable[str] | None = None,
) -> list[str]:
    """Run every structural check of the registry.

    Args:
        reg: The registry.
        stations: Output of ``form_stations`` for it.
        cfg: ``node_position_tolerance_m`` bounds the same-number warning.
        report: Receives the warnings (section ``registry``).
        known_areas: The area names a station can have (the base layer's, plus
            ``"Unknown"``). When given, a rule for any other area is an error: a
            misspelled area would otherwise never match and the ``*`` row would win.

    Returns:
        The error messages; an empty list means the registry can be built.
    """
    errors: list[str] = []
    packages = set(reg.packages)
    spaces = set(reg.spaces["space"])
    network_package = dict(zip(reg.systems["system"], reg.systems["network_package"]))

    # --- curated tables name things that exist ---------------------------------------------
    for system, pkg in network_package.items():
        if pkg not in packages:
            errors.append(f"systems.csv: system '{system}' names package '{pkg}', which does not exist")
    rule_keys = reg.demand_rules[["system", "station_area"]]
    for system, area in rule_keys[rule_keys.duplicated()].drop_duplicates().itertuples(index=False):
        errors.append(f"demand_rules.csv: more than one row for system '{system}' and area '{area}'; one rule per system and area")
    if known_areas is not None:
        known = set(known_areas) | {"*"}
        for area in sorted(set(reg.demand_rules["station_area"]) - known):
            errors.append(f"demand_rules.csv: station_area '{area}' is not an area of the base layer; write '*' or one of {sorted(known - {'*'})}")
    for system, prefer in zip(reg.demand_rules["system"], reg.demand_rules["prefer"]):
        if system not in network_package:
            errors.append(f"demand_rules.csv: unknown system '{system}'")
        unknown = [p for p in split_packages(prefer) if p not in packages]
        if unknown:
            errors.append(f"demand_rules.csv: system '{system}' prefers package(s) {unknown}, which do not exist")
    for use in reg.demand_overrides["use_package"]:
        if use not in packages:
            errors.append(f"demand_overrides.csv: package '{use}' does not exist")
    for name in ("station_links", "demand_overrides", "node_aliases", "line_aliases"):
        table = getattr(reg, name)
        for key in sorted(set(table["space"] + "/" + table["source"]) - packages):
            errors.append(f"{name}.csv: package '{key}' does not exist")
    for file, table, columns in (("spaces.csv", reg.spaces, ("name_he",)), ("systems.csv", reg.systems, ("name",))):
        for col, value in _garbled(table, columns):
            errors.append(f"{file} column '{col}': text looks garbled (wrong encoding): {value!r}")

    # --- every package -----------------------------------------------------------------------
    line_owner: dict[str, list[tuple[str, str]]] = {}
    for key in sorted(reg.packages):
        pkg = reg.packages[key]
        if pkg.space not in spaces:
            errors.append(f"{key}: space '{pkg.space}' is not in spaces.csv")
        for table, columns in _TEXT_COLUMNS.items():
            for col, value in _garbled(getattr(pkg, table), columns):
                errors.append(f"{key} {table}.csv column '{col}': text looks garbled (wrong encoding): {value!r}")

        dup_lines = sorted(set(pkg.lines["line_id"][pkg.lines["line_id"].duplicated()]))
        if dup_lines:
            errors.append(f"{key}: line(s) {dup_lines} appear more than once in lines.csv")
        dup_nodes = sorted(set(pkg.nodes["node"][pkg.nodes["node"].duplicated()].astype(int)))
        if dup_nodes:
            errors.append(f"{key}: node(s) {dup_nodes} appear more than once in nodes.csv (one position per node)")

        for line_id, status in zip(pkg.lines["line_id"], pkg.lines["status"]):
            if status not in (STATUS_ACTIVE, STATUS_RETIRED):
                errors.append(f"{key}: line '{line_id}' has status '{status}'; write '{STATUS_ACTIVE}' or '{STATUS_RETIRED}' (any other word would leave the line out of the build)")
        floor = -cfg.demand_equal_tol  # model outputs carry float noise such as -0.000143
        negative = sorted(set(pkg.node_demand.loc[(pkg.node_demand["total_demand"] < floor) | (pkg.node_demand["total_transfers"] < floor), "node"].astype(int)))
        if negative:
            errors.append(f"{key}: node_demand.csv has a negative value for node(s) {negative}")
        stray = sorted(set(pkg.node_demand["node"].astype(int)) - set(pkg.nodes["node"].astype(int)))
        if stray:
            report.warn("registry", f"{key}: node_demand.csv has rows for node(s) {stray[:20]}, which are not in nodes.csv; their demand is not used")

        known_lines = set(pkg.lines["line_id"])
        orphan = sorted(set(pkg.line_nodes["line_id"]) - known_lines)
        if orphan:
            errors.append(f"{key}: line_nodes.csv has nodes for line(s) {orphan}, which are not in lines.csv")
        known_nodes = set(pkg.nodes["node"].astype(int))

        active = pkg.lines[pkg.lines["status"] == STATUS_ACTIVE].drop_duplicates("line_id")
        active_ids = set(active["line_id"])
        for line_id, system, mode in zip(active["line_id"], active["system"], active["mode_planned"]):
            line_owner.setdefault(lookalike_key(line_id), []).append((key, line_id))
            if mode not in MODES:
                errors.append(f"{key}: line '{line_id}' has unknown mode_planned '{mode}'; known: {list(MODES)}")
            if system not in network_package:
                errors.append(f"{key}: line '{line_id}' names system '{system}', which is not in systems.csv")
            elif network_package[system] != key:
                errors.append(f"{key}: line '{line_id}' belongs to system '{system}', whose network package is {network_package[system]}; a system's lines live in one package")
            rows = pkg.line_nodes[pkg.line_nodes["line_id"] == line_id]
            if rows.empty:
                errors.append(f"{key}: line '{line_id}' has no nodes")
                continue
            if rows["node"].nunique() < 2:
                report.warn("registry", f"{key}: line '{line_id}' has fewer than 2 nodes")
            if rows["seq"].duplicated().any():
                errors.append(f"{key}: line '{line_id}' repeats a seq value in line_nodes.csv")
            missing = sorted(set(rows["node"].astype(int)) - known_nodes)
            if missing:
                errors.append(f"{key}: line '{line_id}' uses node(s) {missing}, which are not in nodes.csv")

        for line_id in sorted(active_ids):
            for suffix, other in DIRECTION_SUFFIXES:
                if line_id.endswith(suffix) and line_id[: -len(suffix)] + other not in active_ids:
                    report.warn("registry", f"{key}: line '{line_id}' has no opposite direction '{line_id[: -len(suffix)] + other}'")
                    break

    # --- across packages ---------------------------------------------------------------------
    for owners in line_owner.values():
        ids = sorted({line_id for _, line_id in owners})
        if len(ids) > 1:
            report.warn("registry", f"lookalike line IDs {ids} (equal apart from case, separators and leading zeros)", packages=sorted({k for k, _ in owners}))

    has_network_node = set(stations.loc[stations["on_line"], "station_id"])
    for package, node, sid, on_line in zip(stations["package"], stations["node"], stations["station_id"], stations["on_line"]):
        if not on_line and sid not in has_network_node:
            report.warn("registry", f"demand-only node {package}:{int(node)} is in no confirmed station; its demand is not used")

    tol = cfg.node_position_tolerance_m
    for (numbering, node), grp in stations.groupby(["numbering", "node"], sort=True):
        if grp["station_id"].nunique() < 2 or grp["on_line"].sum() > 1:
            continue  # one station, or two exported nodes (the build asks for an alias)
        spread = float((((grp["x"] - grp["x"].iloc[0]) ** 2 + (grp["y"] - grp["y"].iloc[0]) ** 2) ** 0.5).max())
        if spread > tol:
            report.warn("registry", f"node {int(node)} of numbering '{numbering}' is {spread:,.0f} m apart between {sorted(grp['package'])}; treated as different nodes")
    return errors
