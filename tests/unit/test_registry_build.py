"""The build: registry -> the files hubs run reads, with one demand value per node."""

import dataclasses
import json

import pandas as pd
import pytest

from src.network_registry.build import assign_export_ids, build_network, write_build
from src.network_registry.package import RegistryError, read_registry
from src.network_registry.settings import RegistryConfig
from src.network_registry.stations import form_stations
from src.pipeline.inputs import read_csv_auto
from src.pipeline.report import RunReport
from tests.network_synthetic import LINE_NODES, LINES, edit_csv, make_registry, read_csv, write_csv

# a base layer that knows the area named by the synthetic rule; no station lies in its one cell
EMPTY_BASE = pd.DataFrame({"area": ["AreaX"], "location": ["core"]}, index=pd.Index(["8a2d00000007fff"], name="h3_index"))
NODE_ALIASES = ["space", "source", "node", "export_node", "notes"]
LINE_ALIASES = ["space", "source", "line_id", "export_id", "notes"]
LINKS = ["station_id", "space", "source", "node", "status", "distance_m", "same_number", "notes"]


def build(root, version="T1"):
    return build_network(read_registry(root), EMPTY_BASE, RegistryConfig(), version, RunReport())


def renumber_7002_to_101(root):
    """A rail node numbered 101, far from alpha's 101 and in another numbering."""
    for name in ("nodes.csv", "line_nodes.csv", "node_demand.csv"):
        edit_csv(root / "packages/national/rail" / name, lambda df: df.assign(node=df.node.replace("7002", "101")))


def add_rows(path, columns, rows):
    edit_csv(path, lambda df: pd.concat([df, pd.DataFrame([dict(zip(columns, map(str, r))) for r in rows])], ignore_index=True))


def test_pipeline_files_have_the_columns_hubs_run_reads(tmp_path):
    r = build(make_registry(tmp_path))
    assert list(r.nodeslines.columns) == ["node", "LINE_ID", "X", "Y"]
    assert list(r.lines_mode.columns) == ["Line_ModelName", "Mode_Planned", "Line_Name", "Line_Description", "Area"]
    assert dict(zip(r.lines_mode.Line_ModelName, r.lines_mode.Area)) == {"A1": "Alpha", "B1": "Beta", "R1": "National"}
    assert dict(zip(r.lines_mode.Line_ModelName, r.lines_mode.Mode_Planned)) == {"A1": "LRT", "B1": "BRT", "R1": "Suburban Rail"}
    assert r.lines_mode.loc[r.lines_mode.Line_ModelName == "A1", "Line_Name"].item() == "קו א"


def test_nodeslines_follow_package_line_and_seq_order(tmp_path):
    r = build(make_registry(tmp_path))
    assert list(zip(r.nodeslines.LINE_ID, r.nodeslines.node)) == [
        ("A1", 101), ("A1", 102), ("A1", 103), ("B1", 103), ("B1", 201), ("R1", 7001), ("R1", 7002)]
    assert r.nodeslines.node.dtype.kind == "i"
    assert r.nodeslines.loc[r.nodeslines.node == 7001, ["X", "Y"]].iloc[0].tolist() == [190050.0, 670000.0]


def test_shared_node_is_exported_once_with_one_value(tmp_path):
    r = build(make_registry(tmp_path))
    d = r.demand_resolved.set_index("node")
    assert (r.demand_resolved.node == 103).sum() == 1
    assert d.loc[103, ["total_demand", "package", "decided_by", "n_candidates"]].tolist() == [300.0, "alpha/m1", "rule", 2]
    assert set(r.nodeslines.loc[r.nodeslines.node == 103, "LINE_ID"]) == {"A1", "B1"}


def test_demand_resolved_has_one_row_per_export_node(tmp_path):
    r = build(make_registry(tmp_path))
    assert list(r.demand_resolved.columns) == ["node", "total_demand", "total_transfers", "package", "station_id", "n_candidates", "decided_by"]
    assert sorted(r.demand_resolved.node) == sorted(set(r.nodeslines.node)) == [101, 102, 103, 201, 7001, 7002]
    d = r.demand_resolved.set_index("node")
    assert d.loc[7001, ["total_demand", "total_transfers", "package", "station_id"]].tolist() == [8000.0, 800.0, "national/rail", "S000001"]


def test_demand_only_node_is_not_exported(tmp_path):
    r = build(make_registry(tmp_path))
    assert 900 not in set(r.nodeslines.node) and 900 not in set(r.demand_resolved.node)


def test_candidates_table_marks_the_chosen_one(tmp_path):
    c = build(make_registry(tmp_path)).demand_candidates
    s = c[c.station_id == "S000001"].set_index("package")
    assert s.chosen.to_dict() == {"alpha/m1": False, "national/rail": True}


def test_same_number_two_stations_needs_alias(tmp_path):
    root = make_registry(tmp_path)
    renumber_7002_to_101(root)
    with pytest.raises(RegistryError, match="101") as exc:
        build(root)
    assert any("node_aliases.csv" in p for p in exc.value.problems)


def test_alias_resolves_collision(tmp_path):
    root = make_registry(tmp_path)
    renumber_7002_to_101(root)
    write_csv(root / "node_aliases.csv", [dict(zip(NODE_ALIASES, ("national", "rail", 101, 990101, "second 101")))], NODE_ALIASES)
    r = build(root)
    assert set(r.nodeslines.loc[r.nodeslines.LINE_ID == "R1", "node"]) == {7001, 990101}
    assert r.demand_resolved.set_index("node").loc[990101, "total_demand"] == 400.0
    assert r.demand_resolved.set_index("node").loc[101, "total_demand"] == 1000.0


def test_alias_for_a_node_that_is_not_exported_is_a_problem(tmp_path):
    root = make_registry(tmp_path)
    write_csv(root / "node_aliases.csv", [dict(zip(NODE_ALIASES, ("alpha", "m1", 4242, 990001, "")))], NODE_ALIASES)
    with pytest.raises(RegistryError, match="4242"):
        build(root)


def test_same_line_id_in_two_packages_needs_alias(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / "packages/beta/m1b/lines.csv", LINES, [("A1", "beta", "BRT", "", "", "active", "d0")])
    add_rows(root / "packages/beta/m1b/line_nodes.csv", LINE_NODES, [("A1", 1, 103, 1), ("A1", 2, 201, 1)])
    with pytest.raises(RegistryError, match="line_aliases.csv"):
        build(root)
    write_csv(root / "line_aliases.csv", [dict(zip(LINE_ALIASES, ("beta", "m1b", "A1", "A1-beta", "")))], LINE_ALIASES)
    r = build(root)
    assert {"A1", "A1-beta", "B1", "R1"} == set(r.lines_mode.Line_ModelName)
    assert set(r.nodeslines.loc[r.nodeslines.LINE_ID == "A1-beta", "node"]) == {103, 201}


def test_station_with_two_export_nodes_carries_demand_once(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / "station_links.csv", LINKS, [("S000002", "alpha", "m1", 102, "confirmed", 0, "no", ""), ("S000002", "beta", "m1b", 201, "confirmed", 0, "no", "")])
    d = build(root).demand_resolved.set_index("node")
    assert d.loc[102, ["total_demand", "package", "decided_by"]].tolist() == [2000.0, "alpha/m1", "rule"]
    assert d.loc[201, ["total_demand", "decided_by"]].tolist() == [0.0, "counted_at:102"]
    assert d.total_demand.sum() == 1000.0 + 2000.0 + 300.0 + 8000.0 + 400.0


def test_missing_demand_is_listed_with_position_and_lines(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/node_demand.csv", lambda df: df[df.node != "201"])
    r = build(root)
    assert r.demand_resolved.set_index("node").loc[201, ["total_demand", "package", "decided_by"]].tolist() == [0.0, "", "missing"]
    m = r.demand_missing
    assert m.node.tolist() == [201] and m.lines.tolist() == ["B1"] and m.x.tolist() == [183000.0]


def test_retired_line_is_left_out(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/lines.csv", lambda df: df.assign(status="retired"))
    r = build(root)
    assert "B1" not in set(r.lines_mode.Line_ModelName) and 201 not in set(r.nodeslines.node)
    assert r.demand_resolved.set_index("node").loc[103, ["total_demand", "decided_by"]].tolist() == [300.0, "single"]


def test_problems_of_every_step_are_reported_together(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "demand_rules.csv", lambda df: df[~df.system.isin(["alpha", "beta"])])      # undecided 103
    edit_csv(root / "packages/alpha/m1/lines.csv", lambda df: df.assign(mode_planned="Tram"))   # a check error
    with pytest.raises(RegistryError) as exc:
        build(root)
    text = "\n".join(exc.value.problems)
    assert "Tram" in text and "alpha/m1:103" in text


def test_build_is_deterministic(tmp_path):
    a, b = build(make_registry(tmp_path / "a")), build(make_registry(tmp_path / "b"))
    assert a.nodeslines.equals(b.nodeslines) and a.demand_resolved.equals(b.demand_resolved)
    assert a.manifest["lines"] == b.manifest["lines"]
    line = {l["export_id"]: l for l in a.manifest["lines"]}["A1"]
    assert (line["package"], line["n_nodes"], line["delivery"]) == ("alpha/m1", 3, "d0") and len(line["sha256"]) == 64


def test_write_build_files(tmp_path):
    out = tmp_path / "out"
    paths = write_build(build(make_registry(tmp_path / "reg")), out)
    assert {p.name for p in out.iterdir()} == {
        "All_nodeslines_T1.csv", "Lines_and_Planned_Mode_T1.csv", "Demand_resolved_T1.csv",
        "demand_candidates.csv", "demand_missing.csv", "network_manifest.json", "network_check.md"}
    assert set(paths) == {"nodeslines", "lines_mode", "demand_resolved", "demand_candidates", "demand_missing", "manifest", "check"}
    lines, _ = read_csv_auto(out / "Lines_and_Planned_Mode_T1.csv", hebrew_columns=["Line_Name"])
    assert "קו א" in set(lines.Line_Name)
    assert (out / "All_nodeslines_T1.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert json.loads((out / "network_manifest.json").read_text("utf-8"))["version"] == "T1"


def test_write_refuses_dir_with_another_build(tmp_path):
    result = build(make_registry(tmp_path / "reg"))
    out = tmp_path / "out"
    write_build(result, out)
    write_build(result, out)                      # the same version may be rewritten
    other = dataclasses.replace(result, version="T2")
    with pytest.raises(RegistryError, match="T1"):
        write_build(other, out)
    write_build(other, out, overwrite=True)
    assert not list(out.glob("*T1*")) and (out / "All_nodeslines_T2.csv").exists()


def test_export_ids_only_on_network_nodes(tmp_path):
    reg = read_registry(make_registry(tmp_path))
    st, line_export, problems = assign_export_ids(form_stations(reg, RegistryConfig()), reg)
    assert problems == []
    assert pd.isna(st.loc[st.node == 900, "export_node"]).all()
    assert st.loc[st.on_line, "export_node"].tolist() == st.loc[st.on_line, "node"].tolist()
    assert set(zip(line_export.package, line_export.line_id, line_export.export_id)) == {("alpha/m1", "A1", "A1"), ("beta/m1b", "B1", "B1"), ("national/rail", "R1", "R1")}


def test_misspelled_rule_area_stops_the_build(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "demand_rules.csv", lambda df: df.assign(station_area=df.station_area.replace("AreaX", "Area-X")))
    with pytest.raises(RegistryError, match="Area-X"):
        build(root)


def test_write_refuses_a_directory_with_hand_kept_inputs_under_any_name(tmp_path):
    result = build(make_registry(tmp_path / "reg"))
    for name in ("All_nodes+lines_18062026.csv", "All_nodes_lines_old.csv", "Lines_and_Planned_Mode_V0.csv", "Demand_resolved_V0.csv"):
        out = tmp_path / name.replace(".", "_")
        out.mkdir()
        (out / name).write_text("x\n", "utf-8")
        with pytest.raises(RegistryError, match="hubs run"):
            write_build(result, out)


def test_overwrite_never_deletes_files_of_a_directory_that_is_not_a_build(tmp_path):
    result = build(make_registry(tmp_path / "reg"))
    out = tmp_path / "originals"
    out.mkdir()
    kept = out / "Lines_and_Planned_Mode_V1.1.csv"
    kept.write_text("hand kept\n", "utf-8")
    with pytest.raises(RegistryError, match="not a build directory"):
        write_build(result, out, overwrite=True)
    assert kept.read_text("utf-8") == "hand kept\n"
