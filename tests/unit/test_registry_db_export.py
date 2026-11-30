"""The relational tables of a build: Parquet for SQL and Databricks."""

import pandas as pd
import pytest

from src.network_registry.build import build_network
from src.network_registry.db_export import TABLE_KEYS, db_tables, write_db
from src.network_registry.package import read_registry
from src.network_registry.settings import RegistryConfig
from src.pipeline.report import RunReport
from tests.network_synthetic import HEBREW_STATION, make_registry

EMPTY_BASE = pd.DataFrame({"area": ["AreaX"], "location": ["core"]}, index=pd.Index(["8a2d00000007fff"], name="h3_index"))
TABLES = {"spaces", "systems", "packages", "deliveries", "lines", "nodes", "line_nodes", "node_demand", "stations",
          "station_nodes", "demand_rules", "demand_overrides", "resolved_nodes", "resolved_line_nodes", "demand_candidates"}


@pytest.fixture()
def tables(tmp_path):
    reg = read_registry(make_registry(tmp_path / "reg"))
    result = build_network(reg, EMPTY_BASE, RegistryConfig(), "T1", RunReport())
    return db_tables(reg, result)


def test_fifteen_tables_each_with_build_version(tables):
    assert set(tables) == set(TABLE_KEYS) == TABLES
    for name, df in tables.items():
        assert df.columns[0] == "build_version", name
        assert (df.build_version == "T1").all(), name


def test_primary_keys_are_unique_and_not_null(tables):
    for name, keys in TABLE_KEYS.items():
        pk = list(keys["pk"])
        assert pk[0] == "build_version", name
        assert not tables[name][pk].isna().any().any(), name
        assert not tables[name].duplicated(pk).any(), name


def test_foreign_keys_resolve(tables):
    for name, keys in TABLE_KEYS.items():
        for cols, (parent, parent_cols) in keys["fk"].items():
            child = tables[name][list(cols)].dropna().drop_duplicates()
            child = child[(child != "").all(axis=1)]
            found = child.merge(tables[parent][list(parent_cols)].drop_duplicates(), left_on=list(cols), right_on=list(parent_cols))
            assert len(found) == len(child), (name, cols, parent)


def test_package_tables_carry_space_and_source(tables):
    for name in ("lines", "nodes", "line_nodes", "node_demand", "deliveries"):
        assert {"space", "source"} <= set(tables[name].columns), name
    assert len(tables["lines"]) == 3 and len(tables["nodes"]) == 8 and len(tables["node_demand"]) == 8
    assert set(tables["packages"].numbering) == {"fam1", "rail"}


def test_nodes_carry_position_four_ways(tables):
    for name in ("nodes", "resolved_nodes"):
        n = tables[name]
        assert {"x", "y", "lon", "lat", "h3_index", "wkt"} <= set(n.columns), name
        assert n.lon.between(34, 36).all() and n.lat.between(29, 34).all(), name
        assert n.wkt.str.startswith("POINT (").all() and n.h3_index.str.len().eq(15).all(), name


def test_resolved_tables_hold_the_build(tables):
    r = tables["resolved_nodes"].set_index("node")
    assert r.loc[103, ["total_demand", "package", "decided_by", "area"]].tolist() == [300.0, "alpha/m1", "rule", "Unknown"]
    ln = tables["resolved_line_nodes"]
    assert list(zip(ln.line_id, ln.seq, ln.node))[:3] == [("A1", 1, 101), ("A1", 2, 102), ("A1", 3, 103)]
    c = tables["demand_candidates"]
    assert c[c.station_id == "S000001"].set_index("package").chosen.to_dict() == {"alpha/m1": False, "national/rail": True}
    s = tables["stations"].set_index("station_id")
    assert (s.loc["S000001", "n_nodes"], s.loc["S000001", "n_network_nodes"]) == (2, 1)


def test_written_files_and_load_script(tables, tmp_path):
    db = write_db(tables, tmp_path / "out")
    assert db == tmp_path / "out" / "db"
    assert {p.stem for p in db.glob("*.parquet")} == TABLES
    sql = (db / "databricks_load.sql").read_text("utf-8")
    assert sql.count("COPY INTO") == 15 and sql.count("CREATE TABLE IF NOT EXISTS") == 15
    assert "COPY INTO main.mtn_network.lines" in sql and "'/Volumes/main/mtn_network/builds/T1/lines.parquet'" in sql
    assert "FILEFORMAT = PARQUET" in sql
    assert pd.read_parquet(db / "nodes.parquet").name.eq(HEBREW_STATION).any()
    assert pd.read_parquet(db / "nodes.parquet").node.dtype.kind == "i"


def test_load_script_takes_catalog_schema_and_volume(tables, tmp_path):
    db = write_db(tables, tmp_path, catalog="transport", schema="mtn", volume="/Volumes/transport/mtn/net/")
    sql = (db / "databricks_load.sql").read_text("utf-8")
    assert "COPY INTO transport.mtn.resolved_nodes" in sql and "'/Volumes/transport/mtn/net/T1/resolved_nodes.parquet'" in sql


def test_schema_sql_documents_keys(tables, tmp_path):
    schema = (write_db(tables, tmp_path) / "schema.sql").read_text("utf-8")
    assert schema.count("CREATE TABLE") == 15
    assert "PRIMARY KEY (build_version, space, source, line_id, seq)" in schema
    assert "FOREIGN KEY (build_version, space, source, node) REFERENCES nodes (build_version, space, source, node)" in schema
    assert "total_demand DOUBLE" in schema and "node BIGINT" in schema and "chosen BOOLEAN" in schema


def test_empty_and_all_null_text_columns_are_written_as_strings(tables, tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    db = write_db(tables, tmp_path)
    for table, column in (("demand_overrides", "notes"), ("demand_overrides", "use_package"), ("lines", "export_id"), ("stations", "area")):
        field = pq.read_schema(db / f"{table}.parquet").field(column)
        assert pa.types.is_string(field.type) or pa.types.is_large_string(field.type), (table, column, field.type)
    assert pa.types.is_integer(pq.read_schema(db / "demand_overrides.parquet").field("node").type)
