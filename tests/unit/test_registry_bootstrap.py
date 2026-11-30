"""Bootstrap: the two national flat files and the demand workbook become a registry."""

import h3
import pandas as pd
import pytest
from pyproj import Transformer

from src.network_registry.bootstrap import bootstrap_registry, draft_line_map, v11_node_demand
from src.network_registry.build import build_network
from src.network_registry.package import RegistryError, read_registry, write_registry
from src.network_registry.settings import RegistryConfig
from src.pipeline.report import RunReport
from src.pipeline.settings import PipelineConfig

_TO_WGS = Transformer.from_crs(2039, 4326, always_xy=True)


def cell(x, y):
    lon, lat = _TO_WGS.transform(x, y)
    return h3.latlng_to_cell(lat, lon, 10)


NODE_ROWS = [
    # Tel Aviv: T1 and its reverse T2
    (11, "T1", 180000, 665000), (12, "T1", 181000, 665000), (12, "T2", 181000, 665000), (11, "T2", 180000, 665000),
    # Netanya, on the same model: N1 shares node 12; N2 carries node 13 ten metres off
    (12, "N1", 181000, 665000), (13, "N1", 182000, 665000), (13, "N2", 182010, 665000), (12, "N2", 181000, 665000),
    # rail: 21 inside the Tel Aviv area, 22 outside every area
    (21, "R1", 180000, 666000), (22, "R1", 190000, 700000),
    # Haifa: node 31 sits 500 m away on H2
    (31, "H1", 200000, 740000), (32, "H1", 201000, 740000), (31, "H2", 200500, 740000), (33, "H2", 202000, 740000),
]
LINE_ROWS = [
    ("T1", "LRT", "קו ת1", "d", "Tel Aviv"), ("T2", "LRT", "קו ת1", "d", "Tel Aviv"),
    ("N1", "BRT", "קו נ1", "d", "Netanya"), ("N2", "BRT", "קו נ1", "d", "Netanya"),
    ("R1", "Suburban Rail", "רכבת", "d", "National"),
    ("H1", "BRT", "מטרונית", "d", "Haifa"), ("H2", "BRT", "מטרונית", "d", "Haifa"),
    ("H1", "BRT", "מטרונית אחרת", "another route", "Haifa"),      # duplicated ID
    ("G9", "LRT", "קו בלי תחנות", "d", "Tel Aviv"),                # no nodes
]


@pytest.fixture()
def v11():
    nodes = pd.DataFrame(NODE_ROWS, columns=["node", "LINE_ID", "X", "Y"])
    lines = pd.DataFrame(LINE_ROWS, columns=["Line_ModelName", "Mode_Planned", "Line_Name", "Line_Description", "Area"])
    sheets = {
        "Daily_5087": pd.DataFrame({"Node": [11, 12, 13, 21], "TotalBoardings": [60, 200, 10, 5000], "TotalAlight": [40, 100, 15, 4000],
                                    "TransferBoardings": [5, 0, 0, 100], "TransferAlight": [5, 0, 0, 50]}),
        "5040_Daily": pd.DataFrame({"Node": [31, 32, 33, 21], "TotalBoardings": [7, 8, 9, 1], "TotalAlight": [3, 2, 1, 1]}),
    }
    tel_aviv = [(180000, 665000), (181000, 665000), (182000, 665000), (182010, 665000), (180000, 666000)]
    haifa = [(200000, 740000), (201000, 740000), (200500, 740000), (202000, 740000)]
    base = pd.DataFrame(
        {"area": ["תל אביב"] * len(tel_aviv) + ["חיפה"] * len(haifa), "location": ["גלעין"] * (len(tel_aviv) + len(haifa))},
        index=pd.Index([cell(*p) for p in tel_aviv + haifa], name="h3_index"),
    )
    base = base[~base.index.duplicated()]
    return nodes, lines, sheets, base


def boot(v11, line_map=None, report=None):
    nodes, lines, sheets, base = v11
    line_map = draft_line_map(lines) if line_map is None else line_map
    return bootstrap_registry(nodes, lines, sheets, base, line_map, PipelineConfig(), report or RunReport())


def test_draft_line_map_puts_rail_in_israel_rail(v11):
    m = draft_line_map(v11[1]).set_index("line_id")
    assert list(m.columns) == ["space", "source", "system", "numbering", "area", "mode_planned", "line_name"]
    assert m.loc["R1", ["space", "source", "system", "numbering"]].tolist() == ["national", "rail_compiled", "israel_rail", "rail_compiled"]
    assert m.loc["T1", ["space", "source", "system", "numbering"]].tolist() == ["tel_aviv", "ta5087", "tel_aviv", "tel_aviv_model"]
    assert m.loc["N1", ["space", "source", "system", "numbering"]].tolist() == ["netanya", "ta_netanya_hadera", "netanya", "tel_aviv_model"]
    assert m.loc["H1", ["space", "source", "numbering"]].tolist() == ["haifa", "h5040", "haifa_model"]
    assert m.index.is_unique and len(m) == 8                       # the duplicated H1 row appears once


def test_draft_line_map_unknown_area_gets_its_own_space():
    lines = pd.DataFrame([("X1", "LRT", "n", "d", "Eilat South")], columns=["Line_ModelName", "Mode_Planned", "Line_Name", "Line_Description", "Area"])
    m = draft_line_map(lines).iloc[0]
    assert (m.space, m.source, m.numbering) == ("eilat_south", "eilat_south", "eilat_south_model")


def test_v11_node_demand_is_what_the_run_gives_each_node(v11):
    nodes, lines, sheets, base = v11
    d = v11_node_demand(nodes, lines, sheets, base, PipelineConfig()).set_index("node")
    assert d.loc[12, ["model", "total_demand", "total_transfers"]].tolist() == ["Tel Aviv", 300.0, 0.0]
    assert d.loc[21, ["model", "total_demand", "total_transfers"]].tolist() == ["Tel Aviv", 9000.0, 150.0]   # by area, not the Haifa 2
    assert d.loc[31, ["model", "total_demand"]].tolist() == ["Haifa", 10.0]
    assert 22 not in d.index                                          # outside every area: no demand


def test_packages_follow_the_line_map(v11):
    reg, _ = boot(v11)
    assert set(reg.packages) == {"tel_aviv/ta5087", "netanya/ta_netanya_hadera", "national/rail_compiled", "haifa/h5040"}
    assert dict(zip(reg.systems.system, reg.systems.network_package))["israel_rail"] == "national/rail_compiled"
    assert dict(zip(reg.spaces.space, reg.spaces.area_label)) == {"tel_aviv": "Tel Aviv", "netanya": "Netanya", "national": "National", "haifa": "Haifa"}
    ta = reg.packages["tel_aviv/ta5087"]
    assert ta.meta["numbering"] == "tel_aviv_model" and ta.meta["deliveries"][0]["id"] == "bootstrap_v1_1"
    assert ta.lines.set_index("line_id").loc["T1", ["system", "mode_planned", "line_name", "status", "delivery"]].tolist() == ["tel_aviv", "LRT", "קו ת1", "active", "bootstrap_v1_1"]
    assert list(zip(ta.line_nodes.line_id, ta.line_nodes.seq, ta.line_nodes.node)) == [("T1", 1, 11), ("T1", 2, 12), ("T2", 1, 12), ("T2", 2, 11)]


def test_every_input_row_is_in_the_registry_or_in_decisions(v11):
    nodes, lines, _, _ = v11
    reg, decisions = boot(v11)
    in_registry = {(l, int(n)) for p in reg.packages.values() for l, n in zip(p.line_nodes.line_id, p.line_nodes.node)}
    assert {(l, int(n)) for n, l in zip(nodes.node, nodes.LINE_ID)} <= in_registry
    kept = {l for p in reg.packages.values() for l in p.lines.line_id}
    assert set(lines.Line_ModelName) <= kept
    kinds = decisions.set_index("kind")
    assert kinds.loc["duplicate_line_row", "line_id"] == "H1" and "מטרונית אחרת" in kinds.loc["duplicate_line_row", "detail"]
    assert kinds.loc["line_without_nodes", "line_id"] == "G9"
    g9 = reg.packages["tel_aviv/ta5087"].lines.set_index("line_id").loc["G9"]
    assert g9.status == "retired"


def test_shared_node_is_in_both_packages_with_the_same_value(v11):
    reg, _ = boot(v11)
    for key in ("tel_aviv/ta5087", "netanya/ta_netanya_hadera"):
        pkg = reg.packages[key]
        assert 12 in set(pkg.nodes.node)
        row = pkg.node_demand.set_index("node").loc[12]
        assert (row.total_demand, row.delivery) == (300.0, "bootstrap_v1_1_tel_aviv")
    rail = reg.packages["national/rail_compiled"].node_demand.set_index("node")
    assert rail.loc[21, ["total_demand", "total_transfers", "delivery"]].tolist() == [9000.0, 150.0, "bootstrap_v1_1_tel_aviv"]
    assert 22 not in rail.index


def test_small_spread_takes_the_snapped_position(v11):
    reg, decisions = boot(v11)
    n = reg.packages["netanya/ta_netanya_hadera"].nodes.set_index("node")
    assert (n.loc[13, "X"], n.loc[13, "Y"]) == (182000.0, 665000.0)
    assert "position_snapped" in set(decisions.kind)


def test_two_positions_needs_planner(v11):
    reg, decisions = boot(v11)
    row = decisions[decisions.kind == "two_positions"].iloc[0]
    assert (int(row.node), row.needs_planner) == (31, "yes") and "500" in row.detail
    n = reg.packages["haifa/h5040"].nodes.set_index("node")
    assert (n.loc[31, "X"], n.loc[31, "Y"]) == (200000.0, 740000.0)       # the first row's position


def test_bootstrap_registry_builds_without_problems(v11, tmp_path):
    reg, _ = boot(v11)
    write_registry(reg, tmp_path / "reg")
    again = read_registry(tmp_path / "reg")
    result = build_network(again, v11[3], RegistryConfig(), "B1", RunReport())
    d = result.demand_resolved.set_index("node")
    assert set(d.decided_by) == {"single", "missing"}
    assert d.loc[12, "total_demand"] == 300.0 and d.loc[22, "decided_by"] == "missing"
    assert set(result.lines_mode.Line_ModelName) == {"T1", "T2", "N1", "N2", "R1", "H1", "H2"}
    assert len(result.nodeslines) == len(NODE_ROWS)
    assert dict(zip(result.lines_mode.Line_ModelName, result.lines_mode.Area))["N1"] == "Netanya"


def test_system_split_over_two_packages_is_an_error(v11):
    m = draft_line_map(v11[1])
    m.loc[m.line_id == "T2", "source"] = "another_source"
    with pytest.raises(RegistryError, match="tel_aviv"):
        boot(v11, line_map=m)


def test_space_with_two_area_labels_is_an_error(v11):
    m = draft_line_map(v11[1])
    m.loc[m.line_id.isin(["N1", "N2"]), ["space", "system"]] = "tel_aviv_north"
    m.loc[m.line_id.isin(["H1", "H2"]), ["space", "source", "system"]] = ["tel_aviv_north", "ta_netanya_hadera", "haifa"]
    with pytest.raises(RegistryError, match="Area"):
        boot(v11, line_map=m)


def test_line_missing_from_the_map_is_an_error(v11):
    m = draft_line_map(v11[1])
    with pytest.raises(RegistryError, match="R1"):
        boot(v11, line_map=m[m.line_id != "R1"])
