"""
Part 2, steps 2.4-2.6: 2050 demand per hexagon.

Ports cells 30, 36, 38, 40, 43, 45 and 47 of ``COMPLETE_TRANSIT_PIPELINE.ipynb``:

- :data:`SHEET_NAME_MAPPING` / :data:`SHEET_COLUMN_CONFIG`  workbook layout per regional model
- :func:`load_demand_workbook`  sheets -> region -> (node, demand, transfers)
- :func:`assign_demand`         per hexagon, sum demand of its nodes using the area's
  candidate models; overlay models (Hadera, Haifa Metronit) override the base model
- :func:`apply_manual_demand`   node-level overrides from ``manual_demand_updates.csv``
  (the formerly hardcoded National-Model and Shefaim corrections live there now)
"""

from __future__ import annotations

from typing import Iterable, Mapping, Sequence

import pandas as pd

from .report import RunReport
from .spatial_tags import AREA_COL, get_regions_for_area

DEMAND_COL = "TotalDemand"
TRANSFERS_COL = "TotalTransfers"
NODE_MODELS_COL = "node_models"  # {node: model that supplied its demand} per hexagon
MODELS_COL = "DemandModels"  # distinct models per hexagon, in order

SHEET_NAME_MAPPING: dict[str, str] = {
    "5040_Daily": "Haifa",
    "Daily_5087": "Tel Aviv",
    "Daily_BS": "Beer Sheva",
    "Daily_Hadera": "Hadera",
    "Daily_Jerusalem": "Jerusalem",
    "HaifaNewMetronit": "Haifa Metronit",
    "Daily_5093": "Ashdod-Ashkelon",
    "National": "Rail",
    # already-mapped names
    "Haifa": "Haifa",
    "TelAviv": "Tel Aviv",
    "Tel Aviv": "Tel Aviv",
    "BeerSheva": "Beer Sheva",
    "Beer Sheva": "Beer Sheva",
    "Hadera": "Hadera",
    "Jerusalem": "Jerusalem",
    "Ashdod": "Ashdod-Ashkelon",
    "Ashdod-Ashkelon": "Ashdod-Ashkelon",
    "Ashkelon": "Ashdod-Ashkelon",
    "HaifaMetronit": "Haifa Metronit",
    "Haifa Metronit": "Haifa Metronit",
}

SHEET_COLUMN_CONFIG: dict[str, dict[str, list[str]]] = {
    "Beer Sheva": {
        "node_cols": ["NODE_ID", "Node", "node"],
        "boardings_cols": ["Boardings", "Boardings_Daily", "TotalBoardings"],
        "alightings_cols": ["Alightings", "Alightings_Daily", "TotalAlight"],
        "transfer_cols": [],
    },
    "Hadera": {
        "node_cols": ["NodeID", "Node", "node"],
        "boardings_cols": ["On", "Boardings", "Boardings_Daily"],
        "alightings_cols": ["Off", "Alightings", "Alightings_Daily"],
        "transfer_cols": [],
    },
    "Tel Aviv": {
        "node_cols": ["Node", "node"],
        "boardings_cols": ["TotalBoardings", "Boardings", "Boardings_Daily"],
        "alightings_cols": ["TotalAlight", "Alightings", "Alightings_Daily"],
        "transfer_cols": ["TransferBoardings", "TransferAlight"],
    },
    "Ashdod-Ashkelon": {
        "node_cols": ["Node", "node"],
        "boardings_cols": ["InitialBoardings", "Boardings", "TotalBoardings"],
        "alightings_cols": ["FinalAlight", "Alightings", "TotalAlight"],
        "transfer_cols": [],
    },
    "Haifa": {
        "node_cols": ["Node", "node"],
        "boardings_cols": ["TotalBoardings", "Boardings", "Boardings_Daily"],
        "alightings_cols": ["TotalAlight", "Alightings", "Alightings_Daily"],
        "transfer_cols": ["TransferBoardings", "TransferAlight"],
    },
    "Haifa Metronit": {
        "node_cols": ["ModelNode", "Node", "node"],
        "boardings_cols": ["Boardings_Daily", "Boardings", "TotalBoardings"],
        "alightings_cols": ["Alightings_Daily", "Alightings", "TotalAlight"],
        "transfer_cols": [],
    },
    "Jerusalem": {
        "node_cols": ["ID", "Node", "node"],
        "boardings_cols": ["DailyBoard_2050", "Boardings", "Boardings_Daily"],
        "alightings_cols": ["DailyAlight_2050", "Alightings", "Alightings_Daily"],
        "transfer_cols": [],
    },
    "Rail": {
        "node_cols": ["Node", "node", "NODE_ID"],
        "boardings_cols": ["Boardings", "TotalBoardings", "Boardings_Daily"],
        "alightings_cols": ["Alightings", "TotalAlight", "Alightings_Daily"],
        "transfer_cols": [],
    },
}

DEFAULT_COLUMN_CONFIG: dict[str, list[str]] = {
    "node_cols": ["Node", "node", "NODE_ID", "NodeID", "ID", "ModelNode", "N"],
    "boardings_cols": ["Boardings", "TotalBoardings", "Boardings_Daily", "InitialBoardings", "On", "DailyBoard_2050"],
    "alightings_cols": ["Alightings", "TotalAlight", "Alightings_Daily", "FinalAlight", "Off", "DailyAlight_2050"],
    "transfer_cols": ["Transfers", "TotalTransfers", "TransferBoardings", "TransferAlight"],
}

DEFAULT_OVERLAY_REGIONS: tuple[str, ...] = ("Hadera", "Haifa Metronit")


# ----------------------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------------------


def region_for_sheet(sheet_name: str) -> str | None:
    """Map a workbook sheet name to a demand-model region (case-insensitive)."""
    if sheet_name in SHEET_NAME_MAPPING:
        return SHEET_NAME_MAPPING[sheet_name]
    lower = sheet_name.lower()
    for k, v in SHEET_NAME_MAPPING.items():
        if k.lower() == lower:
            return v
    return None


def _find_column(columns: Iterable[str], candidates: Sequence[str]) -> str | None:
    cols = list(columns)
    lower = {str(c).lower(): c for c in cols}
    for name in candidates:
        if name in cols:
            return name
        if name.lower() in lower:
            return lower[name.lower()]
    return None


def process_sheet(df: pd.DataFrame, region: str) -> pd.DataFrame | None:
    """Standardise one sheet to ``node, demand, transfers`` (summed per node).

    demand = boardings + alightings; transfers = sum of the region's transfer columns.
    Returns None when no node column can be found.
    """
    config = SHEET_COLUMN_CONFIG.get(region, DEFAULT_COLUMN_CONFIG)
    node_col = _find_column(df.columns, config["node_cols"])
    if node_col is None:
        return None
    boardings_col = _find_column(df.columns, config["boardings_cols"])
    alightings_col = _find_column(df.columns, config["alightings_cols"])
    transfer_cols = [c for c in (_find_column(df.columns, [t]) for t in config.get("transfer_cols", [])) if c]

    node = pd.to_numeric(df[node_col], errors="coerce")
    keep = node.notna()
    out = pd.DataFrame({"node": node[keep].astype(int)})

    def numeric(col: str | None) -> pd.Series:
        if col is None:
            return pd.Series(0.0, index=out.index)
        return pd.to_numeric(df.loc[keep, col], errors="coerce").fillna(0.0).astype(float).set_axis(out.index)

    out["demand"] = numeric(boardings_col) + numeric(alightings_col)
    out["transfers"] = sum((numeric(c) for c in transfer_cols), pd.Series(0.0, index=out.index))
    return out.groupby("node", as_index=False)[["demand", "transfers"]].sum()


def load_demand_workbook(
    sheets: Mapping[str, pd.DataFrame],
    report: RunReport | None = None,
) -> dict[str, pd.DataFrame]:
    """Sheets -> region -> ``node, demand, transfers``; unknown sheets are ignored with a note."""
    by_region: dict[str, pd.DataFrame] = {}
    for sheet_name, df in sheets.items():
        region = region_for_sheet(sheet_name)
        if region is None:
            if report is not None:
                report.info("demand", f"sheet '{sheet_name}' is not a known demand model; ignored")
            continue
        processed = process_sheet(df, region)
        if processed is None or processed.empty:
            if report is not None:
                report.warn("demand", f"sheet '{sheet_name}' ({region}) has no usable node/demand columns", columns=list(df.columns)[:12])
            continue
        if region in by_region:
            processed = pd.concat([by_region[region], processed]).groupby("node", as_index=False).sum()
        by_region[region] = processed
        if report is not None:
            report.info("demand", f"sheet '{sheet_name}' -> {region}: {len(processed)} nodes, total demand {processed['demand'].sum():,.0f}")
    return by_region


# ----------------------------------------------------------------------------------------
# Matching
# ----------------------------------------------------------------------------------------


def assign_demand(
    hexes: pd.DataFrame,
    demand_by_region: Mapping[str, pd.DataFrame],
    overlay_regions: Sequence[str] = DEFAULT_OVERLAY_REGIONS,
    report: RunReport | None = None,
) -> pd.DataFrame:
    """Sum node demand into ``TotalDemand`` / ``TotalTransfers`` per hexagon.

    For every node of a hexagon: an overlay model containing the node is authoritative
    (its value replaces the base model, never adds); otherwise the first candidate
    region of the hexagon's ``area`` that contains the node is used.

    The model that supplied each node is recorded: ``node_models`` (``{node: model}``
    per hexagon) and ``DemandModels`` (the distinct models, in order). A node found
    in several candidate models with different values is a possible node-id collision
    between models and is reported.
    """
    lookup: dict[str, dict[int, tuple[float, float]]] = {
        region: dict(zip(df["node"].astype(int), zip(df["demand"], df["transfers"]))) for region, df in demand_by_region.items()
    }
    overlays = [r for r in overlay_regions if r in lookup]

    out = hexes.copy()
    demand_vals, transfer_vals, node_models_col, models_col = [], [], [], []
    unmatched: dict[str, set[int]] = {}
    collisions: list[dict] = []
    n_nodes = n_matched = 0
    by_model: dict[str, int] = {}

    for nodes, area in zip(out["node"], out[AREA_COL] if AREA_COL in out.columns else [None] * len(out)):
        regions = get_regions_for_area(area)
        total_d = total_t = 0.0
        node_models: dict[int, str] = {}
        for node in nodes if isinstance(nodes, list) else [nodes]:
            n_nodes += 1
            try:
                node = int(node)
            except (TypeError, ValueError):
                continue
            hit = None
            for r in overlays:
                if node in lookup[r]:
                    hit = (r, lookup[r][node])
                    break
            if hit is None:
                candidates = [r for r in regions if r in lookup and node in lookup[r]]
                if candidates:
                    hit = (candidates[0], lookup[candidates[0]][node])
                    values = {r: round(lookup[r][node][0]) for r in candidates}
                    if len(candidates) > 1 and len(set(values.values())) > 1:
                        collisions.append({"node": node, "area": str(area), "used": candidates[0], "demand_by_model": values})
            if hit is None:
                unmatched.setdefault(str(area), set()).add(node)
                continue
            model, (d, t) = hit
            total_d += d
            total_t += t
            n_matched += 1
            node_models[node] = model
            by_model[model] = by_model.get(model, 0) + 1
        demand_vals.append(total_d)
        transfer_vals.append(total_t)
        node_models_col.append(node_models)
        models_col.append(list(dict.fromkeys(node_models.values())))

    out[DEMAND_COL] = demand_vals
    out[TRANSFERS_COL] = transfer_vals
    out[NODE_MODELS_COL] = node_models_col
    out[MODELS_COL] = models_col

    if report is not None:
        report.set_metric("demand_nodes_checked", n_nodes)
        report.set_metric("demand_nodes_matched", n_matched)
        report.set_metric("demand_nodes_by_model", dict(sorted(by_model.items())))
        report.set_metric("hexes_with_demand", int((out[DEMAND_COL] > 0).sum()))
        for area, nodes in sorted(unmatched.items()):
            report.warn("demand", f"{len(nodes)} nodes in area '{area}' have no demand in models {get_regions_for_area(area)}", nodes=sorted(nodes)[:50])
        for c in collisions:
            report.warn(
                "demand",
                f"node {c['node']} exists in several candidate models of area '{c['area']}' with different demand; used {c['used']} (possible node-id collision between models)",
                demand_by_model=c["demand_by_model"],
            )
        report.set_metric("demand_node_id_collisions", len(collisions))
        if n_matched == 0:
            report.error("demand", "no node matched any demand model; check node IDs and sheet names")
    return out


RESOLVED_REQUIRED_COLUMNS = ("node", "total_demand")


def assign_resolved_demand(hexes: pd.DataFrame, table: pd.DataFrame, report: RunReport | None = None) -> pd.DataFrame:
    """Sum resolved node demand into ``TotalDemand`` / ``TotalTransfers`` per hexagon.

    The table comes from ``hubs network build``: one row per node with the value its
    station was given. The lookup is exact, by node number; the hexagon's area plays no
    part and overlay models are not used.

    Args:
        hexes: Hexagons with a ``node`` list column (and ``area`` for the report).
        table: ``node, total_demand`` and optionally ``total_transfers`` (blank = 0) and
            ``package`` (the source that supplied the value). A row with an empty
            ``package`` is a node without demand.
        report: Receives the same metrics and messages as :func:`assign_demand`.

    Returns:
        ``hexes`` with ``TotalDemand``, ``TotalTransfers``, ``node_models`` (``{node:
        package}``) and ``DemandModels``. A node absent from the table, or without a
        package, contributes 0, is left out of ``node_models`` and is reported per area.

    Raises:
        ValueError: If the table lacks ``node`` or ``total_demand``.
    """
    missing = [c for c in RESOLVED_REQUIRED_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"resolved demand table is missing columns {missing}; has {list(table.columns)}")
    nodes = pd.to_numeric(table["node"], errors="coerce")
    keep = nodes.notna()
    demand = pd.to_numeric(table.loc[keep, "total_demand"], errors="coerce").fillna(0.0)
    transfers = pd.to_numeric(table.loc[keep, "total_transfers"], errors="coerce").fillna(0.0) if "total_transfers" in table.columns else pd.Series(0.0, index=demand.index)
    if "package" in table.columns:
        packages = table.loc[keep, "package"].map(lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip())
    else:
        packages = pd.Series("resolved", index=demand.index)
    lookup = {int(n): (float(d), float(t), p) for n, d, t, p in zip(nodes[keep], demand, transfers, packages) if p}

    out = hexes.copy()
    demand_vals, transfer_vals, node_models_col, models_col = [], [], [], []
    unmatched: dict[str, set[int]] = {}
    n_nodes = n_matched = 0
    by_model: dict[str, int] = {}
    for node_list, area in zip(out["node"], out[AREA_COL] if AREA_COL in out.columns else [None] * len(out)):
        total_d = total_t = 0.0
        node_models: dict[int, str] = {}
        for node in node_list if isinstance(node_list, list) else [node_list]:
            n_nodes += 1
            try:
                node = int(node)
            except (TypeError, ValueError):
                continue
            hit = lookup.get(node)
            if hit is None:
                unmatched.setdefault(str(area), set()).add(node)
                continue
            total_d += hit[0]
            total_t += hit[1]
            n_matched += 1
            node_models[node] = hit[2]
            by_model[hit[2]] = by_model.get(hit[2], 0) + 1
        demand_vals.append(total_d)
        transfer_vals.append(total_t)
        node_models_col.append(node_models)
        models_col.append(list(dict.fromkeys(node_models.values())))

    out[DEMAND_COL] = demand_vals
    out[TRANSFERS_COL] = transfer_vals
    out[NODE_MODELS_COL] = node_models_col
    out[MODELS_COL] = models_col
    if report is not None:
        report.set_metric("demand_nodes_checked", n_nodes)
        report.set_metric("demand_nodes_matched", n_matched)
        report.set_metric("demand_nodes_by_model", dict(sorted(by_model.items())))
        report.set_metric("hexes_with_demand", int((out[DEMAND_COL] > 0).sum()))
        for area, missing_nodes in sorted(unmatched.items()):
            report.warn("demand", f"{len(missing_nodes)} nodes in area '{area}' have no demand in the resolved demand table", nodes=sorted(missing_nodes)[:50])
        if n_matched == 0:
            report.error("demand", "no node matched the resolved demand table; check that it belongs to this network build")
    return out


def _row_model(row) -> str | None:
    model = row.get("model") if hasattr(row, "get") else None
    if model is None or (isinstance(model, float) and pd.isna(model)):
        return None
    model = str(model).strip()
    return model or None


def hex_accepts_model(area, node_models: Mapping[int, str] | None, node: int, model: str | None) -> bool:
    """Whether a manual row written for ``model`` applies to ``node`` in a hexagon of ``area``.

    Empty model = any. Otherwise the model must be the one that supplied the node's demand
    or one of the hexagon's candidate models (its location stands in for the model).
    """
    if model is None:
        return True
    if node_models and node_models.get(node) == model:
        return True
    return model in get_regions_for_area(area)


# ----------------------------------------------------------------------------------------
# Manual overrides
# ----------------------------------------------------------------------------------------


def apply_manual_demand(hexes: pd.DataFrame, updates: pd.DataFrame | None, report: RunReport | None = None) -> pd.DataFrame:
    """Override ``TotalDemand`` / ``TotalTransfers`` for every hexagon containing a listed node.

    ``updates`` columns: ``node``, ``total_demand``, optional ``total_transfers``
    (blank keeps the computed value), optional ``model`` (the row applies only where the
    node belongs to that demand model; blank = any), optional ``station_name`` /
    ``notes`` for the report. Rows are applied in file order; later rows win.
    """
    out = hexes.copy()
    if updates is None or updates.empty:
        return out
    required = {"node", "total_demand"}
    if not required <= set(updates.columns):
        raise ValueError(f"manual demand updates need columns {sorted(required)}; got {list(updates.columns)}")

    node_sets = [set(int(n) for n in (ns if isinstance(ns, list) else [ns])) for ns in out["node"]]
    areas = out[AREA_COL].tolist() if AREA_COL in out.columns else [None] * len(out)
    node_models = out[NODE_MODELS_COL].tolist() if NODE_MODELS_COL in out.columns else [None] * len(out)
    applied = 0
    for _, row in updates.iterrows():
        try:
            node = int(row["node"])
        except (TypeError, ValueError):
            if report is not None:
                report.warn("demand", f"manual demand row with invalid node skipped: {row.to_dict()}")
            continue
        label = str(row.get("station_name", "") or "")
        model = _row_model(row)
        present = [node in s for s in node_sets]
        mask = [p and hex_accepts_model(a, nm, node, model) for p, a, nm in zip(present, areas, node_models)]
        if not any(present):
            if report is not None:
                report.warn("demand", f"manual demand: node {node} ({label}) not found in the network; skipped")
            continue
        if not any(mask):
            if report is not None:
                report.warn("demand", f"manual demand: node {node} ({label}) is in the network but not in model '{model}'; skipped")
            continue
        out.loc[mask, DEMAND_COL] = float(row["total_demand"])
        transfers = row.get("total_transfers")
        if transfers is not None and pd.notna(transfers) and str(transfers).strip() != "":
            out.loc[mask, TRANSFERS_COL] = float(transfers)
        applied += 1
        if report is not None:
            report.info("demand", f"manual demand applied to node {node} ({label}): {float(row['total_demand']):,.1f}", hexes=int(sum(mask)))
    if report is not None:
        report.set_metric("manual_demand_rows_applied", applied)
    return out
