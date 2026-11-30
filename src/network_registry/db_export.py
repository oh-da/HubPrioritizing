"""
The registry and one build as relational tables (design, Q10).

``db_tables`` returns fifteen frames, each starting with ``build_version`` so that several
builds can share the same database tables and be compared by query. ``write_db`` writes
them as Parquet with ``schema.sql`` (types and keys, as documentation) and
``databricks_load.sql`` (creates the Delta tables from the Parquet files in a volume).

Positions are carried as ``x`` / ``y`` (EPSG:2039), ``lon`` / ``lat`` (EPSG:4326), ``h3_index``
(the build's H3 resolution) and ``wkt`` (a point in EPSG:2039).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import h3
import pandas as pd
from pyproj import Transformer

from ..config import CRS_ISRAEL_TM, CRS_WGS84
from .build import BuildResult
from .package import DEMAND_OVERRIDES_COLS, DEMAND_RULES_COLS, LINE_NODES_COLS, LINES_COLS, NODE_DEMAND_COLS, SPACES_COLS, Registry

BV = "build_version"
_PKG = (BV, "space", "source")

# table -> primary key and foreign keys {child columns: (parent table, parent columns)}
TABLE_KEYS: dict[str, dict[str, Any]] = {
    "spaces": {"pk": (BV, "space"), "fk": {}},
    "packages": {"pk": _PKG, "fk": {(BV, "space"): ("spaces", (BV, "space"))}},
    "systems": {"pk": (BV, "system"), "fk": {(BV, "network_space", "network_source"): ("packages", _PKG)}},
    "deliveries": {"pk": (*_PKG, "delivery_id"), "fk": {_PKG: ("packages", _PKG)}},
    "lines": {"pk": (*_PKG, "line_id"), "fk": {_PKG: ("packages", _PKG), (BV, "system"): ("systems", (BV, "system"))}},
    "nodes": {"pk": (*_PKG, "node"), "fk": {_PKG: ("packages", _PKG)}},
    "line_nodes": {"pk": (*_PKG, "line_id", "seq"), "fk": {(*_PKG, "line_id"): ("lines", (*_PKG, "line_id")), (*_PKG, "node"): ("nodes", (*_PKG, "node"))}},
    "node_demand": {"pk": (*_PKG, "node"), "fk": {(*_PKG, "node"): ("nodes", (*_PKG, "node"))}},
    "stations": {"pk": (BV, "station_id"), "fk": {}},
    "station_nodes": {"pk": (*_PKG, "node"), "fk": {(BV, "station_id"): ("stations", (BV, "station_id")), (*_PKG, "node"): ("nodes", (*_PKG, "node"))}},
    "demand_rules": {"pk": (BV, "system", "station_area"), "fk": {(BV, "system"): ("systems", (BV, "system"))}},
    "demand_overrides": {"pk": (*_PKG, "node"), "fk": {(*_PKG, "node"): ("nodes", (*_PKG, "node"))}},
    "resolved_nodes": {"pk": (BV, "node"), "fk": {(BV, "station_id"): ("stations", (BV, "station_id"))}},
    "resolved_line_nodes": {"pk": (BV, "line_id", "seq"), "fk": {(BV, "node"): ("resolved_nodes", (BV, "node")), (BV, "line_id"): ("lines", (BV, "export_id"))}},
    "demand_candidates": {"pk": (BV, "station_id", "space", "source"), "fk": {(BV, "station_id"): ("stations", (BV, "station_id")), (*_PKG, "node"): ("node_demand", (*_PKG, "node"))}},
}


def _with_position(df: pd.DataFrame, resolution: int) -> pd.DataFrame:
    """Add ``lon, lat, h3_index, wkt`` from ``x`` / ``y`` (EPSG:2039)."""
    out = df.copy()
    if out.empty:
        return out.assign(lon=pd.Series(dtype="float64"), lat=pd.Series(dtype="float64"), h3_index=pd.Series(dtype=object), wkt=pd.Series(dtype=object))
    lon, lat = Transformer.from_crs(CRS_ISRAEL_TM, CRS_WGS84, always_xy=True).transform(out["x"].to_numpy(), out["y"].to_numpy())
    out["lon"], out["lat"] = lon, lat
    out["h3_index"] = [h3.latlng_to_cell(float(la), float(lo), resolution) for la, lo in zip(lat, lon)]
    out["wkt"] = [f"POINT ({x:.2f} {y:.2f})" for x, y in zip(out["x"], out["y"])]
    return out


def _split_package(series: pd.Series) -> tuple[list[str], list[str]]:
    parts = [str(v).split("/", 1) + [""] for v in series]
    return [p[0] for p in parts], [p[1] for p in parts]


def db_tables(reg: Registry, result: BuildResult) -> dict[str, pd.DataFrame]:
    """The fifteen tables of one build.

    Args:
        reg: The registry the build was made from.
        result: The build.

    Returns:
        ``table name -> frame`` with the keys of :data:`TABLE_KEYS`; every frame's first
        column is ``build_version``.
    """
    resolution = int(result.manifest.get("config", {}).get("h3_resolution", 10))
    packages = [reg.packages[k] for k in sorted(reg.packages)]

    def per_package(name: str, columns) -> pd.DataFrame:
        frames = [getattr(p, name).loc[:, list(columns)].assign(space=p.space, source=p.source) for p in packages]
        out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=list(columns) + ["space", "source"])
        return out[["space", "source", *columns]]

    t: dict[str, pd.DataFrame] = {}
    t["spaces"] = reg.spaces.loc[:, list(SPACES_COLS)].copy()
    t["packages"] = pd.DataFrame(
        [(p.space, p.source, p.key, str(p.meta.get("model") or ""), p.numbering) for p in packages],
        columns=["space", "source", "package", "model", "numbering"],
    )
    systems = reg.systems.copy()
    systems["network_space"], systems["network_source"] = _split_package(systems["network_package"])
    t["systems"] = systems
    t["deliveries"] = pd.DataFrame(
        [
            (p.space, p.source, str(d.get("id", "")), str(d.get("date", "")), str(d.get("sender", "")),
             ";".join(map(str, d.get("lines") or [])), json.dumps(d.get("files") or [], ensure_ascii=False), str(d.get("notes", "")))
            for p in packages for d in (p.meta.get("deliveries") or []) if isinstance(d, dict)
        ],
        columns=["space", "source", "delivery_id", "date", "sender", "lines", "files", "notes"],
    )
    lines = per_package("lines", LINES_COLS)
    export_id = {(p, l): e for p, l, e in zip(result.line_export["package"], result.line_export["line_id"], result.line_export["export_id"])}
    lines["export_id"] = [export_id.get((f"{s}/{src}", l)) for s, src, l in zip(lines["space"], lines["source"], lines["line_id"])]
    t["lines"] = lines
    nodes = per_package("nodes", ("node", "X", "Y", "name", "system", "delivery")).rename(columns={"X": "x", "Y": "y"})
    t["nodes"] = _with_position(nodes, resolution)
    t["line_nodes"] = per_package("line_nodes", LINE_NODES_COLS)
    t["node_demand"] = per_package("node_demand", NODE_DEMAND_COLS)

    st = result.stations
    counts = st.groupby("station_id").agg(n_nodes=("node", "size"), n_network_nodes=("on_line", "sum")).reset_index()
    counts["n_network_nodes"] = counts["n_network_nodes"].astype("int64")
    counts["area"] = [result.areas.get(s) for s in counts["station_id"]]
    t["stations"] = counts[["station_id", "area", "n_nodes", "n_network_nodes"]]
    t["station_nodes"] = st[["station_id", "space", "source", "node", "on_line", "systems", "export_node"]].copy()
    t["demand_rules"] = reg.demand_rules.loc[:, list(DEMAND_RULES_COLS)].copy()
    t["demand_overrides"] = reg.demand_overrides.loc[:, list(DEMAND_OVERRIDES_COLS)].copy()

    net = st[st["on_line"]].drop_duplicates("export_node")
    position = net.assign(node=net["export_node"].astype("int64"))[["node", "x", "y"]]
    resolved = result.demand_resolved.merge(position, on="node", how="left")
    resolved["area"] = [result.areas.get(s, "Unknown") for s in resolved["station_id"]]
    resolved = resolved[["node", "station_id", "package", "total_demand", "total_transfers", "n_candidates", "decided_by", "area", "x", "y"]]
    t["resolved_nodes"] = _with_position(resolved, resolution)
    rln = result.nodeslines.rename(columns={"LINE_ID": "line_id"})[["line_id", "node"]].copy()
    rln.insert(1, "seq", rln.groupby("line_id").cumcount() + 1)
    t["resolved_line_nodes"] = rln
    cand = result.demand_candidates.copy()
    cand["space"], cand["source"] = _split_package(cand["package"])
    t["demand_candidates"] = cand[["station_id", "package", "space", "source", "node", "total_demand", "total_transfers", "chosen"]]

    out = {}
    for name in TABLE_KEYS:
        df = t[name].reset_index(drop=True)
        df.insert(0, BV, result.version)
        out[name] = df
    return out


def _sql_type(series: pd.Series) -> str:
    kind = series.dtype.kind
    if kind == "b":
        return "BOOLEAN"
    if kind in "iu" or str(series.dtype) == "Int64":
        return "BIGINT"
    if kind == "f":
        return "DOUBLE"
    return "STRING"


def schema_sql(tables: dict[str, pd.DataFrame]) -> str:
    """``CREATE TABLE`` statements with column types, primary keys and foreign keys.

    A foreign key to columns that are not the parent's primary key is written as a comment.
    """
    parts = ["-- Tables of the mass-transit network database. Positions: x, y and wkt in EPSG:2039; lon, lat in EPSG:4326.", ""]
    for name, df in tables.items():
        keys = TABLE_KEYS[name]
        lines = [f"  {c} {_sql_type(df[c])}{' NOT NULL' if c in keys['pk'] else ''}" for c in df.columns]
        lines.append(f"  CONSTRAINT pk_{name} PRIMARY KEY ({', '.join(keys['pk'])})")
        comments = []
        for cols, (parent, parent_cols) in keys["fk"].items():
            clause = f"FOREIGN KEY ({', '.join(cols)}) REFERENCES {parent} ({', '.join(parent_cols)})"
            if tuple(parent_cols) == tuple(TABLE_KEYS[parent]["pk"]):
                lines.append(f"  CONSTRAINT fk_{name}_{parent}_{'_'.join(c for c in cols if c != BV)} {clause}")
            else:
                comments.append(f"-- {name}: {clause} (not the parent's primary key; not declared)")
        parts.append(f"CREATE TABLE {name} (\n" + ",\n".join(lines) + "\n);")
        parts.extend(comments)
        parts.append("")
    return "\n".join(parts)


def databricks_load_sql(tables: dict[str, pd.DataFrame], version: str, catalog: str, schema: str, volume: str) -> str:
    """Statements that load the Parquet files of one build into Delta tables.

    The files are expected at ``<volume>/<version>/<table>.parquet``. ``COPY INTO`` skips
    files it has already loaded, so the script can be run again.
    """
    volume = volume.rstrip("/")
    parts = [
        f"-- Load build '{version}' of the mass-transit network database into {catalog}.{schema}.",
        f"-- 1. Upload the db/ folder of the build to {volume}/{version}/",
        "-- 2. Run this script in Databricks SQL. Every table carries build_version, so builds accumulate.",
        "",
    ]
    for name in tables:
        target = f"{catalog}.{schema}.{name}"
        parts.append(f"CREATE TABLE IF NOT EXISTS {target};")
        parts.append(f"COPY INTO {target}\n  FROM '{volume}/{version}/{name}.parquet'\n  FILEFORMAT = PARQUET\n  COPY_OPTIONS ('mergeSchema' = 'true');")
        parts.append("")
    return "\n".join(parts)


def write_db(
    tables: dict[str, pd.DataFrame],
    out_dir: Path | str,
    catalog: str = "main",
    schema: str = "mtn_network",
    volume: str = "/Volumes/main/mtn_network/builds",
) -> Path:
    """Write the tables as Parquet with ``schema.sql`` and ``databricks_load.sql``.

    Args:
        tables: Output of :func:`db_tables`.
        out_dir: The build directory; the files go to ``<out_dir>/db``.
        catalog: Databricks catalog named in the load script.
        schema: Databricks schema named in the load script.
        volume: Volume path under which the build's ``db`` folder is uploaded.

    Returns:
        The ``db`` directory.
    """
    db = Path(out_dir) / "db"
    db.mkdir(parents=True, exist_ok=True)
    version = ""
    for name, df in tables.items():
        if len(df):
            version = str(df[BV].iloc[0])
        # text columns are written as strings even when empty or all null, as schema.sql says
        text = [c for c in df.columns if df[c].dtype == object]
        df.astype({c: "string" for c in text}).to_parquet(db / f"{name}.parquet", index=False, compression="zstd")
    (db / "schema.sql").write_text(schema_sql(tables), encoding="utf-8")
    (db / "databricks_load.sql").write_text(databricks_load_sql(tables, version, catalog, schema, volume), encoding="utf-8")
    return db
