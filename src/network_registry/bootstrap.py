"""
Bootstrap: the national flat files and the demand workbook become a registry (design, Q12).

The bootstrap changes nothing about what a run computes. Every line goes to the package its
row of the line map names; every node keeps the position the pipeline gives it today; every
node receives, in each package that holds it, the one demand value today's run gives it.
Whatever the registry cannot hold as it is (a duplicated line row, a line without nodes, a
node with two positions) is written to the decisions table with what was done.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Sequence

import pandas as pd

from ..pipeline.base_layer import tag_area_and_location_from_base
from ..pipeline.demand import NODE_MODELS_COL, assign_demand, load_demand_workbook
from ..pipeline.network import AREA_COL, LINE_COL, LINE_KEY_COL, MODE_COL, NODE_COL, aggregate_to_hexes, attach_modes, check_node_positions, load_nodeslines, node_position_table
from ..pipeline.report import RunReport
from ..pipeline.settings import PipelineConfig
from .package import (
    LINE_NODES_COLS,
    LINES_COLS,
    NODE_DEMAND_COLS,
    NODES_COLS,
    SPACES_COLS,
    STATUS_ACTIVE,
    STATUS_RETIRED,
    SYSTEMS_COLS,
    Package,
    Registry,
    RegistryError,
    normalise_table,
    package_key,
)

BOOTSTRAP_DELIVERY = "bootstrap_v1_1"
RAIL_SYSTEM = "israel_rail"

# Area of the lines file -> (space, source, numbering); a first draft the planner corrects.
# The Tel Aviv model and its Ashdod-Ashkelon and Netanya-Hadera project versions share nodes.
AREA_DEFAULTS: dict[str, tuple[str, str, str]] = {
    "Tel Aviv": ("tel_aviv", "ta5087", "tel_aviv_model"),
    "Netanya": ("netanya", "ta_netanya_hadera", "tel_aviv_model"),
    "Hadera": ("hadera", "ta_netanya_hadera", "tel_aviv_model"),
    "Ashdod-ashkelon": ("ashdod_ashkelon", "ta5093_ashdod", "tel_aviv_model"),
    "Haifa": ("haifa", "h5040", "haifa_model"),
    "Jerusalem": ("jerusalem", "jerusalem", "jerusalem_model"),
    "Beer Sheva": ("beer_sheva", "beer_sheva", "beer_sheva_model"),
    "National": ("national", "rail_compiled", "rail_compiled"),
}

LINE_MAP_COLS = ["line_id", "space", "source", "system", "numbering", "area", "mode_planned", "line_name"]
DECISION_COLS = ["kind", "line_id", "node", "detail", "needs_planner"]


def slug(text: str) -> str:
    """Lower-case identifier: ``"Ashdod-Ashkelon"`` -> ``"ashdod_ashkelon"``."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")


def _text(value) -> str:
    return "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value).strip()


def draft_line_map(lines_mode: pd.DataFrame) -> pd.DataFrame:
    """A first ``line -> space, source, system, numbering`` table from the lines file.

    Args:
        lines_mode: The ``Lines_and_Planned_Mode`` frame.

    Returns:
        One row per line ID (the first row of a duplicated ID): ``line_id, space, source,
        system, numbering`` plus ``area, mode_planned, line_name`` for the reader. A rail
        mode goes to system ``israel_rail``; any other line to the system named after its
        space. An area outside :data:`AREA_DEFAULTS` becomes a space, source and numbering
        of its own.
    """
    rows = []
    seen: set[str] = set()
    for line_id, mode, name, area in zip(lines_mode[LINE_KEY_COL], lines_mode[MODE_COL], lines_mode.get("Line_Name", ""), lines_mode[AREA_COL]):
        line_id, mode, area = _text(line_id), _text(mode), _text(area)
        if line_id in seen:
            continue
        seen.add(line_id)
        space, source, numbering = AREA_DEFAULTS.get(area, (slug(area), slug(area), f"{slug(area)}_model"))
        system = RAIL_SYSTEM if "rail" in mode.lower() else space
        rows.append((line_id, space, source, system, numbering, area, mode, _text(name)))
    return pd.DataFrame(rows, columns=LINE_MAP_COLS)


def v11_node_demand(nodes_df: pd.DataFrame, lines_df: pd.DataFrame, sheets: dict, base: pd.DataFrame, cfg: PipelineConfig) -> pd.DataFrame:
    """The demand today's run gives every node.

    Runs the pipeline's own stages up to ``assign_demand`` (positions, modes, hexagons,
    area, the area's candidate models and the overlay models).

    Returns:
        ``node, model, total_demand, total_transfers``; a node without demand is absent.
    """
    nodes = load_nodeslines(nodes_df)
    nodes, _ = check_node_positions(nodes, cfg.node_position_tolerance_m, "warn", None)
    nodes = attach_modes(nodes, lines_df, cfg.drop_line_rules, None)
    hexes = tag_area_and_location_from_base(aggregate_to_hexes(nodes, cfg.h3_resolution), base, None)
    by_region = load_demand_workbook(sheets, None)
    hexes = assign_demand(hexes, by_region, cfg.overlay_regions, None)
    lookup = {region: df.set_index("node") for region, df in by_region.items()}
    rows: dict[int, tuple] = {}
    for node_models in hexes[NODE_MODELS_COL]:
        for node, model in node_models.items():
            if node in rows:
                continue
            hit = lookup[model].loc[node]
            rows[int(node)] = (int(node), model, float(hit["demand"]), float(hit["transfers"]))
    return pd.DataFrame(sorted(rows.values()), columns=["node", "model", "total_demand", "total_transfers"])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def bootstrap_registry(
    nodes_df: pd.DataFrame,
    lines_df: pd.DataFrame,
    sheets: dict,
    base: pd.DataFrame,
    line_map: pd.DataFrame,
    cfg: PipelineConfig,
    report: RunReport,
    source_files: Sequence[Path] = (),
    date: str = "",
    root: Path | str = "data/network",
) -> tuple[Registry, pd.DataFrame]:
    """Split the national flat files into packages.

    Args:
        nodes_df: The ``All_nodeslines`` frame (node x line rows).
        lines_df: The ``Lines_and_Planned_Mode`` frame.
        sheets: The demand workbook, sheet name -> frame.
        base: The H3 base layer indexed by ``h3_index``.
        line_map: ``line_id, space, source, system, numbering`` for every line
            (:func:`draft_line_map`, corrected by the planner).
        cfg: The pipeline configuration today's run uses.
        report: Receives a metric per kind of decision.
        source_files: The files the frames were read from, recorded with their SHA-256.
        date: Date written into the bootstrap delivery.
        root: The directory the registry will be written to.

    Returns:
        ``(registry, decisions)``; ``decisions`` has ``kind, line_id, node, detail,
        needs_planner`` for everything that was not carried over as it was.

    Raises:
        RegistryError: If a line has no row in the map, a system's lines fall in two
            packages, or a space would carry two different ``Area`` labels.
    """
    decisions: list[tuple] = []
    problems: list[str] = []

    # --- lines: first row of a duplicated ID, as the pipeline keeps it ----------------------
    lm = lines_df.copy()
    lm[LINE_KEY_COL] = lm[LINE_KEY_COL].map(_text)
    for row in lm[lm.duplicated(LINE_KEY_COL, keep="first")].itertuples(index=False):
        d = row._asdict()
        decisions.append(("duplicate_line_row", d[LINE_KEY_COL], "", f"second row not carried over: {_text(d.get('Line_Name'))} / {_text(d.get('Line_Description'))}; the first row is kept, as the pipeline does", "no"))
    lm = lm.drop_duplicates(LINE_KEY_COL, keep="first").reset_index(drop=True)

    mapping = line_map.copy()
    mapping["line_id"] = mapping["line_id"].map(_text)
    mapping = mapping.drop_duplicates("line_id").set_index("line_id")
    unmapped = sorted(set(lm[LINE_KEY_COL]) - set(mapping.index))
    if unmapped:
        raise RegistryError(f"line map: no row for line(s) {unmapped}")

    # --- nodes: one position per node, the one the pipeline uses today ----------------------
    raw = load_nodeslines(nodes_df)
    table = node_position_table(raw)
    snapped, _ = check_node_positions(raw, cfg.node_position_tolerance_m, "warn", None)
    for row in table.itertuples():
        lines_by_pos = "; ".join(f"({p['x']:.1f}, {p['y']:.1f}) {', '.join(p['lines'])}" for p in row.positions)
        if row.spread_m <= cfg.node_position_tolerance_m:
            decisions.append(("position_snapped", "", int(row.node), f"{row.n_positions} positions {row.spread_m:.0f} m apart, snapped as the pipeline does: {lines_by_pos}", "no"))
        else:
            decisions.append(("two_positions", "", int(row.node), f"{row.n_positions} positions {row.spread_m:.0f} m apart; the first row's position is kept: {lines_by_pos}. Decide: one position, or two stations (node_aliases.csv)", "yes"))
    position: dict[int, tuple[float, float]] = {}
    for node, geom in zip(snapped[NODE_COL], snapped.geometry):
        position.setdefault(int(node), (float(geom.x), float(geom.y)))

    known_lines = set(lm[LINE_KEY_COL])
    for line_id in sorted(set(raw[LINE_COL]) - known_lines):
        n = int((raw[LINE_COL] == line_id).sum())
        decisions.append(("nodes_without_line_row", line_id, "", f"{n} node rows of a line that has no row in the lines file; not carried over (the pipeline drops them too)", "yes"))

    demand = v11_node_demand(nodes_df, lines_df, sheets, base, cfg).set_index("node")

    # --- packages ----------------------------------------------------------------------------
    order_in_file = {line_id: i for i, line_id in enumerate(dict.fromkeys(raw[LINE_COL]))}
    nodes_of_line: dict[str, list[int]] = {}
    for line_id, node in zip(raw[LINE_COL], raw[NODE_COL]):
        nodes_of_line.setdefault(line_id, []).append(int(node))

    grouped: dict[tuple[str, str], list[dict]] = {}
    area_of_space: dict[str, set[str]] = {}
    package_of_system: dict[str, set[str]] = {}
    numbering_of: dict[tuple[str, str], set[str]] = {}
    for row in lm.itertuples(index=False):
        d = row._asdict()
        m = mapping.loc[d[LINE_KEY_COL]]
        space, source, system = _text(m["space"]), _text(m["source"]), _text(m["system"])
        grouped.setdefault((space, source), []).append(d | {"_system": system})
        area_of_space.setdefault(space, set()).add(_text(d.get(AREA_COL)))
        package_of_system.setdefault(system, set()).add(package_key(space, source))
        numbering_of.setdefault((space, source), set()).add(_text(m["numbering"]))
    for space, areas in sorted(area_of_space.items()):
        if len(areas) > 1:
            problems.append(f"space '{space}' would carry two Area labels {sorted(areas)}; the pipeline's line rules match on Area, so a space keeps one")
    for system, keys in sorted(package_of_system.items()):
        if len(keys) > 1:
            problems.append(f"system '{system}' has lines in {sorted(keys)}; a system's network lives in one package")
    for key, names in sorted(numbering_of.items()):
        if len(names) > 1:
            problems.append(f"package {package_key(*key)} has two numberings {sorted(names)}")
    if problems:
        raise RegistryError(problems)

    files = [{"name": Path(f).name, "sha256": _sha256(f)} for f in source_files]
    reg = Registry(root=Path(root))
    for (space, source), rows in sorted(grouped.items()):
        line_rows, line_node_rows, used = [], [], []
        for d in sorted(rows, key=lambda r: order_in_file.get(r[LINE_KEY_COL], len(order_in_file))):
            line_id = d[LINE_KEY_COL]
            members = nodes_of_line.get(line_id, [])
            status = STATUS_ACTIVE if members else STATUS_RETIRED
            if not members:
                decisions.append(("line_without_nodes", line_id, "", "the line has a mode row and no nodes; kept as retired, left out of the build", "yes"))
            line_rows.append((line_id, d["_system"], _text(d.get(MODE_COL)), _text(d.get("Line_Name")), _text(d.get("Line_Description")), status, BOOTSTRAP_DELIVERY))
            line_node_rows += [(line_id, seq, node, 1) for seq, node in enumerate(members, start=1)]
            used += members
        nodes_here = list(dict.fromkeys(used))
        node_rows = [(n, position[n][0], position[n][1], "", "", BOOTSTRAP_DELIVERY) for n in nodes_here]
        demand_rows = [
            (n, float(demand.at[n, "total_demand"]), float(demand.at[n, "total_transfers"]), "", "", f"{BOOTSTRAP_DELIVERY}_{slug(demand.at[n, 'model'])}")
            for n in nodes_here if n in demand.index
        ]
        meta = {
            "space": space,
            "source": source,
            "model": source,
            "numbering": sorted(numbering_of[(space, source)])[0],
            "columns": {},
            "deliveries": [{"id": BOOTSTRAP_DELIVERY, "date": date, "sender": "bootstrap", "files": files, "lines": [], "notes": "split from the national flat files; demand = the value the run gave each node"}],
        }
        pkg = Package(
            space=space, source=source, meta=meta,
            lines=normalise_table(pd.DataFrame(line_rows, columns=list(LINES_COLS)), LINES_COLS, "lines"),
            nodes=normalise_table(pd.DataFrame(node_rows, columns=list(NODES_COLS)), NODES_COLS, "nodes"),
            line_nodes=normalise_table(pd.DataFrame(line_node_rows, columns=list(LINE_NODES_COLS)), LINE_NODES_COLS, "line_nodes"),
            node_demand=normalise_table(pd.DataFrame(demand_rows, columns=list(NODE_DEMAND_COLS)), NODE_DEMAND_COLS, "node_demand"),
        )
        reg.packages[pkg.key] = pkg

    reg.spaces = normalise_table(pd.DataFrame([(s, sorted(a)[0], "") for s, a in sorted(area_of_space.items())], columns=list(SPACES_COLS)), SPACES_COLS, "spaces")
    reg.systems = normalise_table(pd.DataFrame([(s, s, sorted(k)[0]) for s, k in sorted(package_of_system.items())], columns=list(SYSTEMS_COLS)), SYSTEMS_COLS, "systems")

    out = pd.DataFrame(decisions, columns=DECISION_COLS)
    for kind, n in out["kind"].value_counts().sort_index().items():
        report.set_metric(f"bootstrap_{kind}", int(n))
    report.set_metric("bootstrap_packages", len(reg.packages))
    report.set_metric("bootstrap_nodes_with_demand", int(len(demand)))
    return reg, out
