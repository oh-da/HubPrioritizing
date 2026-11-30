"""
One demand value per station.

Every ``node_demand`` row of a node that belongs to a station is a *candidate*. The value of
a station is decided in this order (design, Q6):

1. a row of ``demand_overrides.csv`` for one of the station's network nodes (it must name
   a package that holds a value for the station, also where there is only one);
2. one candidate, or candidates that all carry the same value;
3. ``demand_rules.csv``: for each system of the station, the row of its area (an exact
   area wins over ``*``) names the preferred packages; every system must name the same one;
4. nothing decides: a problem, the build stops;
5. no candidate: demand 0, ``decided_by = "missing"``.

Candidates are never added together.
"""

from __future__ import annotations

import pandas as pd

from ..pipeline.report import RunReport
from .package import Registry
from .settings import RegistryConfig

ANY_AREA = "*"
DECIDED_SINGLE = "single"
DECIDED_OVERRIDE = "override"
DECIDED_RULE = "rule"
DECIDED_MISSING = "missing"
DECIDED_UNDECIDED = "undecided"

CANDIDATE_COLS = ["station_id", "package", "node", "total_demand", "total_transfers"]
RESOLVED_COLS = ["station_id", "package", "total_demand", "total_transfers", "n_candidates", "decided_by"]


def split_packages(prefer: str) -> list[str]:
    """Split a ``prefer`` cell (``"a/x; b/y"``) into package keys."""
    return [p.strip() for p in str(prefer).split(";") if p.strip()]


def demand_candidates(reg: Registry, stations: pd.DataFrame) -> pd.DataFrame:
    """Every demand row that could supply a station.

    Returns:
        ``station_id, package, node, total_demand, total_transfers`` sorted by station and
        package; blank transfers are 0. A row with a blank ``total_demand`` is no candidate.
    """
    station_of = {(p, int(n)): s for p, n, s in zip(stations["package"], stations["node"], stations["station_id"])}
    rows = []
    for key in sorted(reg.packages):
        d = reg.packages[key].node_demand
        for node, demand, transfers in zip(d["node"], d["total_demand"], d["total_transfers"]):
            sid = station_of.get((key, int(node)))
            if sid is None or pd.isna(demand):
                continue
            rows.append((sid, key, int(node), float(demand), 0.0 if pd.isna(transfers) else float(transfers)))
    out = pd.DataFrame(rows, columns=CANDIDATE_COLS)
    return out.sort_values(["station_id", "package", "node"], kind="stable").reset_index(drop=True)


def _rule_choice(system: str, area: str, rules: pd.DataFrame, candidate_packages: list[str]) -> str | None:
    """The package the rules of one system prefer for a station in ``area``, or None."""
    mine = rules[rules["system"] == system]
    row = mine[mine["station_area"] == area]
    if row.empty:
        row = mine[mine["station_area"] == ANY_AREA]
    if row.empty:
        return None
    for package in split_packages(row.iloc[0]["prefer"]):
        if package in candidate_packages:
            return package
    return None


def resolve_demand(
    candidates: pd.DataFrame,
    stations: pd.DataFrame,
    areas: pd.Series,
    rules: pd.DataFrame,
    overrides: pd.DataFrame,
    cfg: RegistryConfig,
    report: RunReport | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Decide the demand of every station that has a network node.

    Args:
        candidates: Output of :func:`demand_candidates`.
        stations: Output of ``form_stations``.
        areas: ``station_id -> area`` (``station_areas``); a station absent from it is
            ``"Unknown"``.
        rules: ``demand_rules.csv``.
        overrides: ``demand_overrides.csv``.
        cfg: ``demand_equal_tol`` and ``demand_ratio_warn``.
        report: Receives the ratio warnings.

    Returns:
        ``(resolved, candidates_with_chosen, problems)``. ``resolved`` has one row per
        station: ``station_id, package, total_demand, total_transfers, n_candidates,
        decided_by``; an undecided station has ``decided_by = "undecided"`` and a line in
        ``problems``.
    """
    problems: list[str] = []
    net = stations[stations["on_line"]]
    station_ids = sorted(net["station_id"].unique())
    systems_of: dict[str, list[str]] = {}
    nodes_of: dict[str, list[str]] = {}
    for sid, package, node, systems in zip(net["station_id"], net["package"], net["node"], net["systems"]):
        nodes_of.setdefault(sid, []).append(f"{package}:{int(node)}")
        for s in str(systems).split(";"):
            if s and s not in systems_of.setdefault(sid, []):
                systems_of[sid].append(s)

    override_of: dict[str, list[str]] = {}
    station_of_net = {(p, int(n)): s for p, n, s in zip(net["package"], net["node"], net["station_id"])}
    for space, source, node, use in zip(overrides["space"], overrides["source"], overrides["node"], overrides["use_package"]):
        sid = station_of_net.get((f"{space}/{source}", int(node)))
        if sid is None:
            problems.append(f"demand_overrides.csv: {space}/{source}:{int(node)} is not a node on an active line")
            continue
        override_of.setdefault(sid, []).append(str(use).strip())

    by_station = {sid: grp for sid, grp in candidates.groupby("station_id", sort=False)}
    chosen: set[tuple[str, str]] = set()
    rows = []
    for sid in station_ids:
        cand = by_station.get(sid)
        if cand is None or cand.empty:
            rows.append((sid, "", 0.0, 0.0, 0, DECIDED_MISSING))
            continue
        described = ", ".join(f"{p}:{int(n)} = {d:,.1f}" for p, n, d in zip(cand["package"], cand["node"], cand["total_demand"]))
        doubled = cand["package"][cand["package"].duplicated()].unique().tolist()
        if doubled:
            problems.append(f"station {sid}: package(s) {doubled} hold demand for two of its nodes ({described}); a station takes one value per package")
            rows.append((sid, "", 0.0, 0.0, len(cand), DECIDED_UNDECIDED))
            continue
        packages = cand["package"].tolist()
        values = cand.set_index("package")
        n = len(cand)
        winner: str | None = None
        how = DECIDED_UNDECIDED

        spread = float(cand["total_demand"].max() - cand["total_demand"].min())
        if sid in override_of:
            # an override is checked even where it changes nothing: a mistyped one must not pass
            wanted = sorted(set(override_of[sid]))
            if len(wanted) > 1:
                problems.append(f"station {sid}: demand_overrides.csv names several packages {wanted}")
            elif wanted[0] not in packages:
                problems.append(f"station {sid}: the override names {wanted[0]}, which holds no demand for it; candidates: {described}")
            else:
                winner, how = wanted[0], DECIDED_OVERRIDE
        elif n == 1 or spread <= cfg.demand_equal_tol:
            winner, how = packages[0], DECIDED_SINGLE
        else:
            area = str(areas.get(sid, "Unknown"))
            answers = {s: _rule_choice(s, area, rules, packages) for s in systems_of.get(sid, [])}
            named = sorted({a for a in answers.values() if a})
            silent = sorted(s for s, a in answers.items() if not a)
            where = f"nodes {nodes_of[sid]}, area '{area}'"
            if len(named) == 1 and not silent:
                winner, how = named[0], DECIDED_RULE
            elif len(named) > 1:
                problems.append(f"station {sid} ({where}): its systems prefer different packages {answers}; add a row to demand_overrides.csv. Candidates: {described}")
            else:
                problems.append(f"station {sid} ({where}): no row of demand_rules.csv for system(s) {silent} decides between its candidates: {described}")

        if winner is None:
            rows.append((sid, "", 0.0, 0.0, n, DECIDED_UNDECIDED))
            continue
        chosen.add((sid, winner))
        rows.append((sid, winner, float(values.at[winner, "total_demand"]), float(values.at[winner, "total_transfers"]), n, how))
        low, high = float(cand["total_demand"].min()), float(cand["total_demand"].max())
        if report is not None and n > 1 and high > 0 and (low <= 0 or high / low > cfg.demand_ratio_warn):
            report.warn("demand", f"station {sid}: candidates differ by more than {cfg.demand_ratio_warn:g}x; used {winner} ({how})", candidates=described)

    resolved = pd.DataFrame(rows, columns=RESOLVED_COLS).astype({"total_demand": "float64", "total_transfers": "float64", "n_candidates": "int64"})
    marked = candidates.copy()
    marked["chosen"] = [(s, p) in chosen for s, p in zip(marked["station_id"], marked["package"])]
    return resolved, marked, problems
