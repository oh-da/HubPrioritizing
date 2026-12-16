"""
Daily demand of each hub split by mode: ``hub_demand_by_mode.xlsx``.

``TotalDemand`` of a hub is the sum of the model demand (boardings + alightings) of its
nodes (:mod:`.demand`). Every node carries the planned modes of the lines that stop at it
(:mod:`.network`), so the hub total can be told apart by mode:

1. :func:`node_demand_by_mode`  one row per hexagon x node x mode. A node served by one
   mode gives it all its demand. A node served by several modes (a stop shared by bus and
   LRT, say) is split between them by the number of lines of each mode at that node
   (``split='lines'``) or evenly (``split='even'``); the shared-node demand is reported
   apart so the split can be judged. Rail modes are not split (:func:`merge_rail_modes`):
   line counts say nothing about how a station's riders divide between rail services (one
   high-speed line can carry most of them), so high-speed, interurban and suburban rail
   are all reported as one ``Rail`` mode (``rail='all'``, the default; ``'station'``
   merges them only at a node served by several of them, ``'split'`` keeps them apart).
2. A manual demand override (``manual_demand_updates.csv``) is a station value for one
   node, and :func:`.demand.apply_manual_demand` makes it the total of every hexagon that
   holds the node. Here the value goes to the modes of that node and the other nodes of
   the hexagon get 0, as they do in ``TotalDemand`` (the last applicable row wins, as
   there). The per-mode values of every hub therefore add up to its ``TotalDemand``.
3. :func:`hub_demand_by_mode`  per hub: wide (one column per mode) and long (one row per
   hub x mode) tables joined to the hub's name, type and rank from the results table.

All functions are pure; :func:`write_demand_by_mode_xlsx` writes the workbook.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

import pandas as pd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .demand import DEMAND_COL, NODE_MODELS_COL, _row_model, hex_accepts_model
from .network import LINE_COL, MODE_COL, NODE_COL
from .postprocess import MODE_HEBREW_MAP
from .report import RunReport
from .spatial_tags import AREA_COL

SPLIT_METHODS = ("lines", "even")
# 'all': every rail mode is reported as MERGED_RAIL; 'station': only at a node served by
# several rail modes; 'split': rail modes kept apart and split by the split rule.
RAIL_RULES = ("all", "station", "split")

# Rail modes merged into MERGED_RAIL (see RAIL_RULES).
RAIL_MODES = ("HighSpeed Rail", "Interurban Rail", "Rail", "Suburban Rail")
MERGED_RAIL = "Rail"

# Column order of the per-mode columns: rail and rapid modes first, buses last; modes not
# listed here follow in alphabetical order.
MODE_ORDER = (
    "HighSpeed Rail", "Interurban Rail", "Rail", "Suburban Rail", "Metro", "LRT", "Light Rail",
    "BRT", "Cable Line", "Cable", "Funicular", "Express Bus", "Bus",
)  # fmt: skip
MODE_LABELS_HE = {**MODE_HEBREW_MAP, "Rail": "רכבת", "Light Rail": 'רק"ל', "Bus": "אוטובוס", "Express Bus": "אוטובוס מהיר"}

HUB_INFO_COLUMNS = ("hub_id", "group", "HubNameHE", "HubTypeHE", "Metro", "Overall_Rank")
NODE_COLUMNS = (
    "hub_id", "group", "h3_index", "node", "model", "node_demand", "modes_at_node", "Mode_Planned",
    "merged_modes", "n_lines", "split_share", "manual_override", "demand",
)  # fmt: skip

_TOLERANCE = 0.5  # passengers; below this a difference is rounding


def mode_sort_key(mode: str) -> tuple[int, str]:
    """Sort key putting modes in :data:`MODE_ORDER`, unknown modes after it alphabetically."""
    return (MODE_ORDER.index(mode), "") if mode in MODE_ORDER else (len(MODE_ORDER), str(mode))


def node_mode_lines(nodes: pd.DataFrame) -> pd.DataFrame:
    """Distinct lines per node and mode: ``node, Mode_Planned, n_lines``."""
    return nodes.groupby([NODE_COL, MODE_COL], sort=True)[LINE_COL].nunique().rename("n_lines").reset_index()


def node_demand_by_mode(
    hexes: pd.DataFrame,
    nodes: pd.DataFrame,
    demand_by_region: Mapping[str, pd.DataFrame],
    split: str = "lines",
    manual_updates: pd.DataFrame | None = None,
    report: RunReport | None = None,
    rail: str = "all",
) -> pd.DataFrame:
    """One row per hexagon x node x mode with the node demand allotted to that mode.

    Args:
        hexes: hexagons after :func:`.demand.assign_demand` and
            :func:`.demand.apply_manual_demand` (``node``, ``node_models``, ``TotalDemand``,
            ``group``, ``hub_id``).
        nodes: the node x line rows after :func:`.network.attach_modes`.
        demand_by_region: the output of :func:`.demand.load_demand_workbook`.
        split: how a node served by several modes is divided: ``'lines'`` (by the number
            of lines of each mode at the node) or ``'even'``.
        manual_updates: the ``manual_demand_updates.csv`` table given to
            :func:`.demand.apply_manual_demand` (None = no overrides).
        rail: how rail modes are reported (:data:`RAIL_RULES`): ``'all'`` as one ``Rail``
            mode, ``'station'`` as one ``Rail`` entry only at a node served by several of
            them, ``'split'`` apart (see :func:`merge_rail_modes`).

    Returns:
        The columns of :data:`NODE_COLUMNS`. ``demand`` adds up, per hexagon, to the
        hexagon's final ``TotalDemand``.
    """
    if split not in SPLIT_METHODS:
        raise ValueError(f"split must be one of {SPLIT_METHODS}; got {split!r}")
    if rail not in RAIL_RULES:
        raise ValueError(f"rail must be one of {RAIL_RULES}; got {rail!r}")
    lookup = {region: dict(zip(df["node"].astype(int), df["demand"].astype(float))) for region, df in demand_by_region.items()}
    per_node: dict[int, list[tuple[str, int]]] = {}
    for node, mode, n in node_mode_lines(nodes).itertuples(index=False):
        per_node.setdefault(int(node), []).append((mode, int(n)))

    overrides: list[tuple[int, str | None]] = []
    if manual_updates is not None and not manual_updates.empty and "node" in manual_updates.columns:
        for _, row in manual_updates.iterrows():
            try:
                overrides.append((int(row["node"]), _row_model(row)))
            except (TypeError, ValueError):
                continue

    rows: list[dict] = []
    overridden = mismatched = 0
    for hx in hexes.itertuples(index=False):
        hx = hx._asdict()
        node_models = hx.get(NODE_MODELS_COL) or {}
        hex_nodes = {int(n) for n in (hx[NODE_COL] if isinstance(hx[NODE_COL], list) else [hx[NODE_COL]])}
        override_node = None
        for node, model in overrides:  # file order: the last applicable row wins
            if node in hex_nodes and hex_accepts_model(hx.get(AREA_COL), node_models, node, model):
                override_node = node
        hex_rows: list[dict] = []
        for node in hx[NODE_COL] if isinstance(hx[NODE_COL], list) else [hx[NODE_COL]]:
            node = int(node)
            model = node_models.get(node)
            node_demand = lookup.get(model, {}).get(node, 0.0) if model else 0.0
            modes = per_node.get(node, [])
            total_lines = sum(n for _, n in modes)
            for mode, n in modes:
                share = n / total_lines if split == "lines" and total_lines else 1 / len(modes)
                hex_rows.append(
                    {
                        "hub_id": hx.get("hub_id"),
                        "group": hx.get("group"),
                        "h3_index": hx.get("h3_index"),
                        "node": node,
                        "model": model or "",
                        "node_demand": node_demand,
                        "modes_at_node": len(modes),
                        MODE_COL: mode,
                        "merged_modes": mode,
                        "n_lines": n,
                        "split_share": share,
                        "manual_override": False,
                        "demand": node_demand * share,
                    }
                )
        if not hex_rows:
            continue
        final = float(hx.get(DEMAND_COL) or 0.0)
        if override_node is not None:
            overridden += 1
            for r in hex_rows:
                r["manual_override"] = True
                r["demand"] = final * r["split_share"] if r["node"] == override_node else 0.0
        else:
            computed = sum(r["demand"] for r in hex_rows)
            if abs(final - computed) > _TOLERANCE:  # not expected: TotalDemand is the node sum
                mismatched += 1
                for r in hex_rows:
                    r["demand"] = r["demand"] * final / computed if computed > 0 else final / len(hex_rows)
        rows.extend(hex_rows)

    out = pd.DataFrame(rows, columns=list(NODE_COLUMNS))
    merged_nodes = 0
    if rail != "split":
        before = out[out[MODE_COL].isin(RAIL_MODES)].groupby(["h3_index", "node"]).size()
        merged_nodes = int((before > 1).sum())
        out = merge_rail_modes(out, split, scope=rail)
    if report is not None:
        report.set_metric("demand_by_mode_rail", rail)
        report.set_metric("demand_by_mode_rail_nodes_merged", merged_nodes)
        shared = out.loc[out["modes_at_node"] > 1, "demand"].sum()
        report.set_metric("demand_by_mode_split", split)
        report.set_metric("demand_by_mode_shared_node_demand", round(float(shared), 1))
        report.set_metric("demand_by_mode_hexes_overridden", overridden)
        if mismatched:
            report.warn("demand_by_mode", f"{mismatched} hexagons whose TotalDemand differs from the sum of their nodes without a manual override; their per-mode values were scaled to TotalDemand")
    return out


def merge_rail_modes(node_rows: pd.DataFrame, split: str = "lines", scope: str = "all") -> pd.DataFrame:
    """Report rail modes as one ``Rail`` mode: one ``Rail`` row per node for its rail modes.

    ``scope='all'`` does it for every node with a rail mode; ``scope='station'`` only for a
    node that two or more rail modes serve (a node with one rail mode keeps its name). The
    ``Rail`` row carries the node's whole rail demand, the sum of the rail line counts and,
    in ``merged_modes``, the modes it replaces (``;``-joined). Where such a node is also served by a non-rail
    mode, its demand is divided again between ``Rail`` and that mode by ``split``, with
    ``Rail`` counting all of its lines. The demand of each node, and so of each hexagon and
    hub, is unchanged. Works on the output of :func:`node_demand_by_mode`, also when read
    back from the ``Nodes`` sheet of a ``hub_demand_by_mode.xlsx``.
    """
    if split not in SPLIT_METHODS:
        raise ValueError(f"split must be one of {SPLIT_METHODS}; got {split!r}")
    if scope not in ("all", "station"):
        raise ValueError(f"scope must be 'all' or 'station'; got {scope!r}")
    rows = node_rows.reset_index(drop=True).copy()
    if "merged_modes" not in rows.columns:
        rows["merged_modes"] = rows[MODE_COL]
    rows["_ord"] = range(len(rows))
    key = ["h3_index", "node"]
    is_rail = rows[MODE_COL].isin(RAIL_MODES)
    target = is_rail if scope == "all" else is_rail & (is_rail.groupby([rows[k] for k in key]).transform("sum") > 1)
    if not target.any():
        return rows.drop(columns="_ord")[[c for c in NODE_COLUMNS if c in rows.columns]]

    summed = {"merged_modes", "n_lines", "demand", "_ord", "manual_override"}
    first = {c: "first" for c in rows.columns if c not in (*key, MODE_COL, *summed)}
    merged = (
        rows[target]
        .groupby(key, sort=False)
        .agg(
            {
                **first,
                "merged_modes": lambda s: ";".join(sorted({m for v in s for m in str(v).split(";")}, key=mode_sort_key)),
                "n_lines": "sum",
                "demand": "sum",
                "manual_override": "any",
                "_ord": "min",
            }
        )
        .reset_index()
        .assign(**{MODE_COL: MERGED_RAIL})
    )
    out = pd.concat([rows[~target], merged], ignore_index=True)
    touched = out.set_index(key).index.isin(merged.set_index(key).index)

    by_node = out.groupby(key)
    k = by_node[MODE_COL].transform("size")
    lines = by_node["n_lines"].transform("sum")
    total = by_node["demand"].transform("sum")
    share = (out["n_lines"] / lines).where(lines > 0, 1 / k) if split == "lines" else 1 / k
    out.loc[touched, "modes_at_node"] = k[touched]
    out.loc[touched, "split_share"] = share[touched]
    out.loc[touched, "demand"] = (total * share)[touched]
    out = out.sort_values("_ord", kind="stable").drop(columns="_ord").reset_index(drop=True)
    return out[[c for c in NODE_COLUMNS if c in out.columns]]


def _hub_info(results: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in HUB_INFO_COLUMNS if c in results.columns]
    return results[cols + [DEMAND_COL]].drop_duplicates("group").reset_index(drop=True)


def hub_demand_by_mode(node_rows: pd.DataFrame, results: pd.DataFrame, report: RunReport | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-hub demand by mode for the hubs of ``results`` (the final table).

    Returns:
        ``(wide, long)``. ``wide``: one row per hub with its name, type and rank,
        ``TotalDemand``, one ``Demand_<mode>`` column per mode found, ``Demand_ModesSum``,
        ``Check_Diff`` (``Demand_ModesSum - TotalDemand``, 0 up to rounding),
        ``Demand_SharedNodes`` (demand at nodes served by more than one mode, whose split
        follows the ``split`` rule) and ``ManualOverride``. ``long``: one row per hub x mode
        with ``ModeHE``, ``Demand``, ``Share`` (of the hub total), ``n_nodes`` and
        ``n_lines``. Both keep the order of ``results``.
    """
    info = _hub_info(results)
    rows = node_rows[node_rows["group"].isin(info["group"])]
    rows = rows.assign(_shared=rows["demand"].where(rows["modes_at_node"] > 1, 0.0))
    modes = sorted(rows[MODE_COL].unique(), key=mode_sort_key)

    by_mode = rows.pivot_table(index="group", columns=MODE_COL, values="demand", aggfunc="sum", fill_value=0.0)
    by_mode = by_mode.reindex(columns=modes, fill_value=0.0)
    by_mode.columns = [f"Demand_{m}" for m in modes]
    per_group = rows.groupby("group").agg(
        Demand_SharedNodes=("_shared", "sum"),
        ManualOverride=("manual_override", "any"),
    )
    wide = info.merge(by_mode, left_on="group", right_index=True, how="left").merge(per_group, left_on="group", right_index=True, how="left")
    demand_cols = list(by_mode.columns)
    wide[demand_cols] = wide[demand_cols].fillna(0.0)
    wide["Demand_ModesSum"] = wide[demand_cols].sum(axis=1)
    wide["Check_Diff"] = (wide["Demand_ModesSum"] - wide[DEMAND_COL]).round(3)
    wide["Demand_SharedNodes"] = wide["Demand_SharedNodes"].fillna(0.0)
    wide["ManualOverride"] = wide["ManualOverride"].astype("boolean").fillna(False).astype(bool)
    head = [c for c in HUB_INFO_COLUMNS if c in wide.columns] + [DEMAND_COL]
    wide = wide[head + demand_cols + ["Demand_ModesSum", "Check_Diff", "Demand_SharedNodes", "ManualOverride"]]

    long = (
        rows.groupby(["group", MODE_COL])
        .agg(Demand=("demand", "sum"), n_nodes=("node", "nunique"), n_lines=("n_lines", "sum"))
        .reset_index()
        .rename(columns={MODE_COL: "Mode"})
    )
    long = info.merge(long, on="group", how="inner")
    long["ModeHE"] = long["Mode"].map(lambda m: MODE_LABELS_HE.get(m, m))
    long["Share"] = (long["Demand"] / long[DEMAND_COL].where(long[DEMAND_COL] > 0)).fillna(0.0)
    order = {g: i for i, g in enumerate(info["group"])}
    long = long.assign(_h=long["group"].map(order), _m=long["Mode"].map(mode_sort_key)).sort_values(["_h", "_m"]).drop(columns=["_h", "_m"])
    long = long[[c for c in HUB_INFO_COLUMNS if c in long.columns] + [DEMAND_COL, "Mode", "ModeHE", "Demand", "Share", "n_nodes", "n_lines"]].reset_index(drop=True)

    if report is not None:
        off = wide[wide["Check_Diff"].abs() > _TOLERANCE]
        if len(off):
            report.warn("demand_by_mode", f"{len(off)} hubs whose per-mode demand does not add up to TotalDemand", groups=off["group"].tolist()[:50])
        report.set_metric("demand_by_mode_modes", modes)
    return wide, long


ABOUT_ROWS = (
    ("What", "Daily 2050 demand (boardings + alightings) of each hub split by the planned mode of the lines at its nodes."),
    ("ByMode", "One row per hub: TotalDemand as in the results workbook, one Demand_<mode> column per mode, their sum and the check against TotalDemand."),
    ("ByMode_Long", "One row per hub x mode: demand, share of the hub total, number of nodes and of node x line pairs of that mode."),
    ("Nodes", "One row per node x mode: the model that supplied the node's demand, the node demand, the share given to the mode and the demand allotted."),
    ("Single-mode node", "All the node's demand goes to its mode."),
    ("Rail", "Rail rule '{rail}'. 'all': high-speed, interurban and suburban rail are reported as one mode, 'Rail' (רכבת), with all of their demand. 'station': only at a node served by several rail modes; a node with one rail mode keeps its name. 'split': rail modes kept apart and split like other modes. Line counts say nothing about how a station's riders divide between rail services (one high-speed line can carry most of them). merged_modes on the Nodes sheet lists the modes behind each 'Rail' row."),
    ("Shared node", "A node still served by several modes after that is split between them: split rule '{split}' ('lines' = by the number of lines of each mode at the node, 'even' = equally). Demand_SharedNodes shows how much of a hub's demand depends on that rule."),
    ("Manual override", "A row of manual_demand_updates.csv is a station value for one node and becomes the total of the hexagon holding it (as in TotalDemand). That value goes to the modes of that node; the other nodes of the hexagon get 0, as in TotalDemand. ManualOverride marks the hubs concerned."),
    ("Check_Diff", "Demand_ModesSum - TotalDemand; 0 up to rounding for every hub."),
)


def _write_sheet(wb: Workbook, title: str, table_name: str, frame: pd.DataFrame, number_formats: Mapping[str, str]) -> None:
    ws = wb.create_sheet(title)
    ws.append(list(frame.columns))
    for row in frame.itertuples(index=False):
        ws.append([None if (v is None or (isinstance(v, float) and pd.isna(v))) else (v.item() if hasattr(v, "item") else v) for v in row])
    n_rows, n_cols = len(frame) + 1, len(frame.columns)
    table = Table(displayName=table_name, ref=f"A1:{get_column_letter(n_cols)}{max(n_rows, 2)}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)
    ws.freeze_panes = "C2"
    for i, col in enumerate(frame.columns, start=1):
        letter = get_column_letter(i)
        ws.column_dimensions[letter].width = min(max(10, len(str(col)) + 2), 40)
        fmt = next((f for prefix, f in number_formats.items() if str(col).startswith(prefix)), None)
        if fmt:
            for cell in ws[letter][1:]:
                cell.number_format = fmt


def write_demand_by_mode_xlsx(wide: pd.DataFrame, long: pd.DataFrame, node_rows: pd.DataFrame, path: Path | str, split: str, rail: str = "all") -> Path:
    """Write ``ByMode``, ``ByMode_Long``, ``Nodes`` and ``About`` (values only, Excel Tables)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    counts = "#,##0"
    _write_sheet(wb, "ByMode", "DemandByMode", wide, {"TotalDemand": counts, "Demand_": counts, "Check_Diff": "0.000"})
    _write_sheet(wb, "ByMode_Long", "DemandByModeLong", long, {"TotalDemand": counts, "Demand": counts, "Share": "0.0%"})
    _write_sheet(wb, "Nodes", "DemandByModeNodes", node_rows, {"node_demand": counts, "demand": counts, "split_share": "0.0%"})
    about = wb.create_sheet("About")
    about.append(["Item", "Description"])
    for item, text in ABOUT_ROWS:
        about.append([item, text.format(split=split, rail=rail)])
    about.column_dimensions["A"].width = 18
    about.column_dimensions["B"].width = 120
    wb.save(path)
    return path


def _split_rule_from_about(wb_path: Path) -> str | None:
    """The split rule a workbook was written with, read from its ``About`` sheet."""
    import re

    about = pd.read_excel(wb_path, sheet_name="About")
    for text in about.iloc[:, 1].astype(str):
        m = re.search(r"split rule '(\w+)'", text)
        if m and m.group(1) in SPLIT_METHODS:
            return m.group(1)
    return None


def rebuild_demand_by_mode_xlsx(src: Path | str, out: Path | str, split: str | None = None, rail: str = "all") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rewrite a ``hub_demand_by_mode.xlsx`` with the current rules, without a new run.

    The ``Nodes`` sheet holds every node's allotted demand, so the rail rule
    (:func:`merge_rail_modes`) can be applied to it and the hub tables rebuilt; the hubs,
    their order and ``TotalDemand`` come from the ``ByMode`` sheet. ``split`` defaults to
    the rule recorded in the workbook's ``About`` sheet (``'lines'`` if none). A rule can
    only merge further: ``rail='split'`` cannot separate rail modes that a workbook already
    merged. Returns ``(wide, long)``.
    """
    if rail not in RAIL_RULES:
        raise ValueError(f"rail must be one of {RAIL_RULES}; got {rail!r}")
    src, out = Path(src), Path(out)
    split = split or _split_rule_from_about(src) or "lines"
    nodes = pd.read_excel(src, sheet_name="Nodes")
    hubs = pd.read_excel(src, sheet_name="ByMode")
    info = hubs[[c for c in (*HUB_INFO_COLUMNS, DEMAND_COL) if c in hubs.columns]]
    if rail != "split":
        nodes = merge_rail_modes(nodes, split, scope=rail)
    elif "merged_modes" not in nodes.columns:
        nodes = nodes.assign(merged_modes=nodes[MODE_COL])[[c for c in NODE_COLUMNS if c in nodes.columns or c == "merged_modes"]]
    wide, long = hub_demand_by_mode(nodes, info)
    write_demand_by_mode_xlsx(wide, long, nodes, out, split, rail)
    return wide, long
