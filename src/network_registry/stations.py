"""
Stations: which nodes of different packages are one physical stop.

A station (תחנה) is formed from

1. the ``confirmed`` rows of ``station_links.csv`` that share a ``station_id``;
2. an implicit link between packages of one node ``numbering``: the same node number at
   positions within ``node_position_tolerance_m`` is the same node (several plans made on
   one model).

Links are transitive. A station without a confirmed link is identified by its first node,
``"<space>/<source>:<node>"``.
"""

from __future__ import annotations

import h3
import pandas as pd
from pyproj import Transformer

from ..config import CRS_ISRAEL_TM, CRS_WGS84
from ..pipeline.report import RunReport
from ..spatial.merging import UnionFind
from .package import STATUS_ACTIVE, Registry
from .settings import RegistryConfig

UNKNOWN_AREA = "Unknown"
LINK_CONFIRMED = "confirmed"
LINK_PROPOSED = "proposed"
LINK_REJECTED = "rejected"

NETWORK_NODE_COLS = ["package", "space", "source", "numbering", "node", "x", "y", "systems"]
STATION_COLS = ["station_id", "package", "space", "source", "numbering", "node", "x", "y", "on_line", "systems"]


def node_key(package: str, node: int) -> str:
    """Return ``"<space>/<source>:<node>"``."""
    return f"{package}:{int(node)}"


def network_nodes(reg: Registry) -> pd.DataFrame:
    """One row per node on an active line of its package.

    Returns:
        ``package, space, source, numbering, node, x, y, systems`` sorted by package and
        node; ``systems`` is the ``;``-joined sorted systems of the node's active lines. A
        node of ``line_nodes`` that has no row in ``nodes.csv`` is left out (a check
        reports it).
    """
    rows = []
    for key in sorted(reg.packages):
        pkg = reg.packages[key]
        active = pkg.lines[pkg.lines["status"] == STATUS_ACTIVE]
        system_of = dict(zip(active["line_id"], active["system"]))
        ln = pkg.line_nodes[pkg.line_nodes["line_id"].isin(system_of)]
        systems: dict[int, set[str]] = {}
        for line_id, node in zip(ln["line_id"], ln["node"]):
            systems.setdefault(int(node), set()).add(system_of[line_id])
        pos = pkg.nodes.drop_duplicates("node").set_index("node")
        for node in sorted(systems):
            if node not in pos.index:
                continue
            rows.append((key, pkg.space, pkg.source, pkg.numbering, node, float(pos.at[node, "X"]), float(pos.at[node, "Y"]), ";".join(sorted(systems[node]))))
    return pd.DataFrame(rows, columns=NETWORK_NODE_COLS).astype({"node": "int64", "x": "float64", "y": "float64"})


def demand_only_nodes(reg: Registry) -> pd.DataFrame:
    """Nodes that are on no active line of their package and name the system they belong to."""
    on_line = network_nodes(reg)
    taken = set(zip(on_line["package"], on_line["node"]))
    rows = []
    for key in sorted(reg.packages):
        pkg = reg.packages[key]
        for node, x, y, system in zip(pkg.nodes["node"], pkg.nodes["X"], pkg.nodes["Y"], pkg.nodes["system"]):
            if (key, int(node)) in taken or not str(system).strip():
                continue
            rows.append((key, pkg.space, pkg.source, pkg.numbering, int(node), float(x), float(y), str(system).strip()))
    return pd.DataFrame(rows, columns=NETWORK_NODE_COLS).astype({"node": "int64", "x": "float64", "y": "float64"})


def form_stations(reg: Registry, cfg: RegistryConfig, report: RunReport | None = None) -> pd.DataFrame:
    """Group network nodes and demand-only nodes into stations.

    Args:
        reg: The registry.
        cfg: ``node_position_tolerance_m`` bounds the implicit link.
        report: Receives one info entry per implicit link and a warning when confirmed
            links chain two station ids together.

    Returns:
        One row per node: ``station_id, package, space, source, numbering, node, x, y,
        on_line, systems``, sorted by package and node.
    """
    net = network_nodes(reg).assign(on_line=True)
    extra = demand_only_nodes(reg).assign(on_line=False)
    nodes = pd.concat([net, extra], ignore_index=True).sort_values(["package", "node"], kind="stable").reset_index(drop=True)
    index_of = {(p, int(n)): i for i, (p, n) in enumerate(zip(nodes["package"], nodes["node"]))}
    uf = UnionFind(len(nodes))

    # 1. confirmed links
    links = reg.station_links[reg.station_links["status"].str.lower() == LINK_CONFIRMED]
    linked_id: dict[int, str] = {}
    for station_id, grp in links.groupby("station_id", sort=True):
        members = [index_of[k] for k in zip(grp["space"] + "/" + grp["source"], grp["node"].astype(int)) if k in index_of]
        for i in members:
            linked_id.setdefault(i, str(station_id))
        for a, b in zip(members, members[1:]):
            uf.union(a, b)

    # 2. the same number in packages of one numbering, at the same place
    tol = cfg.node_position_tolerance_m
    for (numbering, node), grp in nodes.groupby(["numbering", "node"], sort=True):
        if len(grp) < 2:
            continue
        idx = grp.index.tolist()
        for pos, a in enumerate(idx):
            for b in idx[pos + 1:]:
                dist = ((nodes.at[a, "x"] - nodes.at[b, "x"]) ** 2 + (nodes.at[a, "y"] - nodes.at[b, "y"]) ** 2) ** 0.5
                if dist <= tol:
                    uf.union(a, b)
                    if report is not None:
                        report.info("stations", f"node {int(node)} of numbering '{numbering}' is one node in {nodes.at[a, 'package']} and {nodes.at[b, 'package']}", distance_m=round(float(dist), 1))

    # 3. one id per component
    members_of: dict[int, list[int]] = {}
    for i in range(len(nodes)):
        members_of.setdefault(uf.find(i), []).append(i)
    station_id = [""] * len(nodes)
    for members in members_of.values():
        ids = sorted({linked_id[i] for i in members if i in linked_id})
        if ids:
            sid = ids[0]
            if len(ids) > 1 and report is not None:
                report.warn("stations", f"confirmed links join stations {ids}; all their nodes are station {sid}")
        else:
            first = min(members)  # rows are sorted by (package, node)
            sid = node_key(nodes.at[first, "package"], nodes.at[first, "node"])
        for i in members:
            station_id[i] = sid
    nodes["station_id"] = station_id
    return nodes[STATION_COLS]


def station_areas(stations: pd.DataFrame, base: pd.DataFrame, resolution: int) -> pd.Series:
    """Area of each station that has a network node.

    Args:
        stations: Output of :func:`form_stations`.
        base: The H3 base layer indexed by ``h3_index`` with an ``area`` column
            (``read_base_layer``).
        resolution: H3 resolution of the base layer.

    Returns:
        ``station_id -> area`` of the cell containing the station's first network node;
        ``"Unknown"`` for a cell that is not in the base layer.
    """
    first = stations[stations["on_line"]].drop_duplicates("station_id")
    if first.empty:
        return pd.Series(dtype=object, name="area")
    lon, lat = Transformer.from_crs(CRS_ISRAEL_TM, CRS_WGS84, always_xy=True).transform(first["x"].to_numpy(), first["y"].to_numpy())
    cells = [h3.latlng_to_cell(float(la), float(lo), resolution) for la, lo in zip(lat, lon)]
    area_of = base["area"] if "area" in base.columns else pd.Series(dtype=object)
    areas = [area_of.get(c) for c in cells]
    values = [UNKNOWN_AREA if a is None or (isinstance(a, float) and a != a) else str(a) for a in areas]
    return pd.Series(values, index=first["station_id"].to_numpy(), name="area", dtype=object)
