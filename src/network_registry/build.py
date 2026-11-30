"""
The build: a registry becomes the input files ``hubs run`` reads.

``build_network`` forms the stations, runs the checks, decides one demand value per station
and gives every exported node and line its number / ID; any problem of any step stops it
with all problems listed. ``write_build`` writes the result into a directory that is then
used as the run's ``--input-dir``.

Exported numbers and IDs are the bare ones wherever they are unique; a collision is settled
only by a row of ``node_aliases.csv`` / ``line_aliases.csv`` (no automatic renaming).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from ..pipeline.inputs import SPEC_BY_KEY
from ..pipeline.report import RunReport
from .checks import check_registry
from .package import CSV_ENCODING, STATUS_ACTIVE, Registry, RegistryError
from .resolve import DECIDED_MISSING, demand_candidates, resolve_demand
from .settings import RegistryConfig
from .stations import UNKNOWN_AREA, form_stations, station_areas

NODESLINES_COLS = ["node", "LINE_ID", "X", "Y"]
LINES_MODE_COLS = ["Line_ModelName", "Mode_Planned", "Line_Name", "Line_Description", "Area"]
DEMAND_RESOLVED_COLS = ["node", "total_demand", "total_transfers", "package", "station_id", "n_candidates", "decided_by"]
LINE_EXPORT_COLS = ["package", "line_id", "export_id"]

# the build files hubs run discovers by name; another version's copies must not stay beside them
PIPELINE_FILE_STEMS = ("All_nodeslines", "Lines_and_Planned_Mode", "Demand_resolved")
# every name hubs run accepts for those three inputs (All_nodes+lines*, All_nodes_lines*, ...)
PIPELINE_INPUT_PATTERNS: tuple[str, ...] = tuple(p for key in ("nodeslines", "lines_mode", "demand_resolved") for p in SPEC_BY_KEY[key].patterns)
MANIFEST_NAME = "network_manifest.json"


@dataclass
class BuildResult:
    """Everything one build produced (frames in memory; ``write_build`` puts them on disk)."""

    version: str
    nodeslines: pd.DataFrame
    lines_mode: pd.DataFrame
    demand_resolved: pd.DataFrame
    demand_candidates: pd.DataFrame
    demand_missing: pd.DataFrame
    stations: pd.DataFrame
    areas: pd.Series
    line_export: pd.DataFrame
    manifest: dict[str, Any]
    report: RunReport


def assign_export_ids(stations: pd.DataFrame, reg: Registry) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Give every network node its exported number and every active line its exported ID.

    Args:
        stations: Output of ``form_stations``.
        reg: The registry (its alias tables are applied).

    Returns:
        ``(stations, line_export, problems)``: ``stations`` gains ``export_node`` (nullable
        integer; empty for demand-only nodes); ``line_export`` is ``package, line_id,
        export_id`` for the active lines. Problems: one number on two stations, one ID on
        two lines, an alias row for a node or line that is not exported.
    """
    problems: list[str] = []
    out = stations.copy()
    alias = {(f"{s}/{src}", int(n)): int(e) for s, src, n, e in zip(reg.node_aliases["space"], reg.node_aliases["source"], reg.node_aliases["node"], reg.node_aliases["export_node"])}
    exported = {(p, int(n)) for p, n, on in zip(out["package"], out["node"], out["on_line"]) if on}
    for key in sorted(set(alias) - exported):
        problems.append(f"node_aliases.csv: {key[0]}:{key[1]} is not a node on an active line")
    out["export_node"] = pd.array(
        [alias.get((p, int(n)), int(n)) if on else pd.NA for p, n, on in zip(out["package"], out["node"], out["on_line"])], dtype="Int64"
    )
    net = out[out["on_line"]]
    for number, grp in net.groupby("export_node", sort=True):
        if grp["station_id"].nunique() > 1:
            where = ", ".join(f"{p}:{int(n)} at ({x:,.0f}, {y:,.0f})" for p, n, x, y in zip(grp["package"], grp["node"], grp["x"], grp["y"]))
            problems.append(f"node number {int(number)} would be exported for {grp['station_id'].nunique()} different stations ({where}); give all but one an export_node in node_aliases.csv")

    line_alias = {(f"{s}/{src}", str(l)): str(e) for s, src, l, e in zip(reg.line_aliases["space"], reg.line_aliases["source"], reg.line_aliases["line_id"], reg.line_aliases["export_id"])}
    rows = []
    for key in sorted(reg.packages):
        lines = reg.packages[key].lines
        for line_id in lines.loc[lines["status"] == STATUS_ACTIVE, "line_id"].drop_duplicates():
            rows.append((key, line_id, line_alias.get((key, line_id), line_id)))
    line_export = pd.DataFrame(rows, columns=LINE_EXPORT_COLS)
    active = set(zip(line_export["package"], line_export["line_id"]))
    for key in sorted(set(line_alias) - active):
        problems.append(f"line_aliases.csv: {key[0]} has no active line '{key[1]}'")
    for export_id, grp in line_export.groupby("export_id", sort=True):
        if len(grp) > 1:
            owners = ", ".join(f"{p}:{l}" for p, l in zip(grp["package"], grp["line_id"]))
            problems.append(f"line ID '{export_id}' would be exported for {len(grp)} lines ({owners}); give all but one an export_id in line_aliases.csv")
    return out, line_export, problems


def _git_commit(start: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(start), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def build_network(reg: Registry, base: pd.DataFrame, cfg: RegistryConfig, version: str, report: RunReport) -> BuildResult:
    """Assemble the registry into the pipeline's inputs.

    Args:
        reg: The registry.
        base: The H3 base layer indexed by ``h3_index`` (area of each station).
        cfg: Registry configuration.
        version: Name written into the file names and the manifest.
        report: Receives findings and metrics.

    Returns:
        The build.

    Raises:
        RegistryError: If a check fails, a station's demand is undecided or an exported
            number / ID collides; ``problems`` lists everything found.
    """
    stations = form_stations(reg, cfg, report)
    known_areas = {str(a) for a in base["area"].dropna().unique()} | {UNKNOWN_AREA} if "area" in base.columns else None
    problems = check_registry(reg, stations, cfg, report, known_areas=known_areas)
    areas = station_areas(stations, base, cfg.h3_resolution)
    resolved, candidates, more = resolve_demand(demand_candidates(reg, stations), stations, areas, reg.demand_rules, reg.demand_overrides, cfg, report)
    problems += more
    stations, line_export, more = assign_export_ids(stations, reg)
    problems += more
    if problems:
        raise RegistryError(problems)

    net = stations[stations["on_line"]].copy()
    net["export_node"] = net["export_node"].astype("int64")
    export_of = {(p, int(n)): int(e) for p, n, e in zip(net["package"], net["node"], net["export_node"])}
    position = net.drop_duplicates("export_node").set_index("export_node")[["x", "y"]]  # rows are sorted by package, node
    export_id = {(p, l): e for p, l, e in zip(line_export["package"], line_export["line_id"], line_export["export_id"])}
    area_label = dict(zip(reg.spaces["space"], reg.spaces["area_label"]))

    node_rows, line_rows, manifest_lines = [], [], []
    for key in sorted(reg.packages):
        pkg = reg.packages[key]
        active = pkg.lines[pkg.lines["status"] == STATUS_ACTIVE]
        for line in active.itertuples(index=False):
            eid = export_id[(key, line.line_id)]
            members = pkg.line_nodes[pkg.line_nodes["line_id"] == line.line_id].sort_values("seq", kind="stable")
            rows = [(export_of[(key, int(n))], eid, float(position.at[export_of[(key, int(n))], "x"]), float(position.at[export_of[(key, int(n))], "y"])) for n in members["node"]]
            node_rows += rows
            line_rows.append((eid, line.mode_planned, line.line_name, line.line_description, area_label.get(pkg.space, pkg.space)))
            digest = hashlib.sha256(repr((eid, line.mode_planned, line.line_name, rows)).encode("utf-8")).hexdigest()
            manifest_lines.append({"package": key, "line_id": line.line_id, "export_id": eid, "delivery": line.delivery, "n_nodes": len(rows), "sha256": digest})
    nodeslines = pd.DataFrame(node_rows, columns=NODESLINES_COLS).astype({"node": "int64"})
    lines_mode = pd.DataFrame(line_rows, columns=LINES_MODE_COLS)

    # one demand row per exported node; a station with several exported nodes carries it once
    decided = resolved.set_index("station_id")
    demand_rows = []
    for sid, grp in net.groupby("station_id", sort=True):
        d = decided.loc[sid]
        exports = list(dict.fromkeys(int(e) for e in grp["export_node"]))
        of_winner = [int(e) for p, e in zip(grp["package"], grp["export_node"]) if p == d["package"]]
        carrier = of_winner[0] if of_winner else exports[0]
        for e in exports:
            if e == carrier:
                demand_rows.append((e, float(d["total_demand"]), float(d["total_transfers"]), d["package"], sid, int(d["n_candidates"]), d["decided_by"]))
            else:
                demand_rows.append((e, 0.0, 0.0, d["package"], sid, int(d["n_candidates"]), f"counted_at:{carrier}"))
    demand_resolved = pd.DataFrame(demand_rows, columns=DEMAND_RESOLVED_COLS).sort_values("node", kind="stable").reset_index(drop=True)

    lines_of = nodeslines.groupby("node")["LINE_ID"].agg(lambda s: ";".join(dict.fromkeys(s)))
    missing = demand_resolved[demand_resolved["decided_by"] == DECIDED_MISSING][["node", "station_id"]].copy()
    missing["x"] = [float(position.at[n, "x"]) for n in missing["node"]]
    missing["y"] = [float(position.at[n, "y"]) for n in missing["node"]]
    missing["lines"] = [lines_of.get(n, "") for n in missing["node"]]
    missing = missing.reset_index(drop=True)

    by_decision = demand_resolved["decided_by"].str.replace(r"^counted_at:.*", "counted_at", regex=True).value_counts().to_dict()
    report.set_metric("lines_exported", int(len(lines_mode)))
    report.set_metric("nodes_exported", int(nodeslines["node"].nunique()))
    report.set_metric("stations", int(net["station_id"].nunique()))
    report.set_metric("demand_decided_by", {k: int(v) for k, v in sorted(by_decision.items())})
    report.set_metric("demand_total", float(demand_resolved["total_demand"].sum()))
    if len(missing):
        report.warn("demand", f"{len(missing)} exported nodes have no demand in any package (see demand_missing.csv)", nodes=missing["node"].tolist()[:50])

    manifest = {
        "version": version,
        "registry": str(reg.root),
        "registry_commit": _git_commit(reg.root),
        "config": cfg.to_dict(),
        "packages": [
            {"package": k, "model": p.meta.get("model"), "numbering": p.numbering, "deliveries": [d.get("id") for d in p.meta.get("deliveries") or [] if isinstance(d, dict)]}
            for k, p in sorted(reg.packages.items())
        ],
        "lines": manifest_lines,
        "metrics": dict(report.metrics),
    }
    return BuildResult(
        version=version, nodeslines=nodeslines, lines_mode=lines_mode, demand_resolved=demand_resolved, demand_candidates=candidates,
        demand_missing=missing, stations=stations, areas=areas, line_export=line_export, manifest=manifest, report=report,
    )


def write_build(result: BuildResult, out_dir: Path | str, overwrite: bool = False) -> dict[str, Path]:
    """Write a build into ``out_dir``.

    Args:
        result: The build.
        out_dir: Target directory, later used as ``hubs run --input-dir``.
        overwrite: Delete the pipeline input files of another build version found there.
            Only a directory an earlier build wrote (it holds ``network_manifest.json``)
            is ever cleaned; hand-kept input files are never deleted.

    Returns:
        ``name -> path`` of the files written.

    Raises:
        RegistryError: If ``out_dir`` holds, under any name ``hubs run`` accepts, input files
            other than this version's, and ``overwrite`` is false or the directory is not
            a build directory (``hubs run`` chooses inputs by file name, so two sets in
            one directory would make the choice depend on the names).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = {stem: f"{stem}_{result.version}.csv" for stem in PIPELINE_FILE_STEMS}
    mine = set(names.values())
    others = sorted({p for pattern in PIPELINE_INPUT_PATTERNS for p in out_dir.glob(pattern) if p.name not in mine})
    if others:
        found = ", ".join(p.name for p in others)
        if not (out_dir / MANIFEST_NAME).exists():
            raise RegistryError(f"{out_dir} holds input files hubs run would read ({found}) and is not a build directory; build into another directory")
        if not overwrite:
            raise RegistryError(f"{out_dir} already holds another build's input files that hubs run would read ({found}); use another directory or --overwrite")
    for p in others:
        p.unlink()

    paths = {
        "nodeslines": out_dir / names["All_nodeslines"],
        "lines_mode": out_dir / names["Lines_and_Planned_Mode"],
        "demand_resolved": out_dir / names["Demand_resolved"],
        "demand_candidates": out_dir / "demand_candidates.csv",
        "demand_missing": out_dir / "demand_missing.csv",
        "manifest": out_dir / MANIFEST_NAME,
        "check": out_dir / "network_check.md",
    }
    result.nodeslines.to_csv(paths["nodeslines"], index=False, encoding=CSV_ENCODING)
    result.lines_mode.to_csv(paths["lines_mode"], index=False, encoding=CSV_ENCODING)
    result.demand_resolved.to_csv(paths["demand_resolved"], index=False, encoding=CSV_ENCODING)
    result.demand_candidates.to_csv(paths["demand_candidates"], index=False, encoding=CSV_ENCODING)
    result.demand_missing.to_csv(paths["demand_missing"], index=False, encoding=CSV_ENCODING)
    paths["manifest"].write_text(json.dumps(result.manifest, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    paths["check"].write_text(result.report.to_markdown(), encoding="utf-8")
    return paths
