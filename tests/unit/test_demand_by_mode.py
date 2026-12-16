"""Unit tests for the per-mode split of hub demand (src/pipeline/demand_by_mode.py)."""

import pandas as pd
import pytest
from openpyxl import load_workbook

from src.pipeline.demand_by_mode import (
    hub_demand_by_mode,
    mode_sort_key,
    node_demand_by_mode,
    write_demand_by_mode_xlsx,
)
from src.pipeline.report import RunReport
from src.pipeline.settings import ConfigError, load_config


def _nodes(rows):
    """node x line rows: (node, line, mode)."""
    return pd.DataFrame(rows, columns=["node", "LINE_ID", "Mode_Planned"])


def _hexes(rows):
    """hexagons: (h3_index, group, nodes, node_models, TotalDemand, area)."""
    df = pd.DataFrame(rows, columns=["h3_index", "group", "node", "node_models", "TotalDemand", "area"])
    df["hub_id"] = df["group"].map(lambda g: f"H{g}")
    return df


def _demand(region_rows):
    return {r: pd.DataFrame(rows, columns=["node", "demand", "transfers"]) for r, rows in region_rows.items()}


@pytest.fixture
def network():
    nodes = _nodes(
        [
            (1, "M1-N", "Metro"), (1, "M1-S", "Metro"),
            (2, "R-N", "LRT"), (2, "R-S", "LRT"),
            # node 3 is shared: two bus lines and one LRT line
            (3, "B10", "Bus"), (3, "B20", "Bus"), (3, "G-N", "LRT"),
            (4, "Rail1", "Suburban Rail"), (5, "B30", "Bus"),
        ]
    )  # fmt: skip
    hexes = _hexes(
        [
            ("h1", 0, [1, 2], {1: "Tel Aviv", 2: "Tel Aviv"}, 120000.0, "תל אביב"),
            ("h2", 0, [3], {3: "Tel Aviv"}, 900.0, "תל אביב"),
            ("h3", 1, [4, 5], {4: "Tel Aviv", 5: "Tel Aviv"}, 150.0, "תל אביב"),
        ]
    )
    demand = _demand({"Tel Aviv": [(1, 100000.0, 0.0), (2, 20000.0, 0.0), (3, 900.0, 0.0), (4, 100.0, 0.0), (5, 50.0, 0.0)]})
    return hexes, nodes, demand


def _by_mode(rows, group):
    return rows[rows["group"] == group].groupby("Mode_Planned")["demand"].sum().to_dict()


def test_single_mode_nodes_give_all_demand_to_their_mode(network):
    rows = node_demand_by_mode(*network)
    assert _by_mode(rows, 0)["Metro"] == pytest.approx(100000)
    assert rows[(rows["node"] == 2)]["demand"].sum() == pytest.approx(20000)
    assert not rows["manual_override"].any()


def test_shared_node_split_by_lines_and_even(network):
    by_lines = node_demand_by_mode(*network, split="lines")
    node3 = by_lines[by_lines["node"] == 3].set_index("Mode_Planned")
    assert node3.loc["Bus", "demand"] == pytest.approx(600) and node3.loc["LRT", "demand"] == pytest.approx(300)
    assert (node3["modes_at_node"] == 2).all()

    even = node_demand_by_mode(*network, split="even").query("node == 3").set_index("Mode_Planned")
    assert even.loc["Bus", "demand"] == pytest.approx(450) and even.loc["LRT", "demand"] == pytest.approx(450)


def test_each_hexagon_adds_up_to_its_total(network):
    hexes = network[0]
    rows = node_demand_by_mode(*network)
    sums = rows.groupby("h3_index")["demand"].sum()
    assert sums.to_dict() == pytest.approx(dict(zip(hexes["h3_index"], hexes["TotalDemand"])))


def test_manual_override_goes_to_the_overriding_node(network):
    hexes, nodes, demand = network
    hexes = hexes.copy()
    hexes.loc[hexes["h3_index"] == "h3", "TotalDemand"] = 500.0  # what apply_manual_demand left
    updates = pd.DataFrame({"node": [4], "total_demand": [500], "station_name": ["rail station"]})
    report = RunReport()
    rows = node_demand_by_mode(hexes, nodes, demand, manual_updates=updates, report=report)
    h3 = rows[rows["h3_index"] == "h3"].set_index("node")
    assert h3.loc[4, "demand"] == pytest.approx(500)  # the rail station's value
    assert h3.loc[5, "demand"] == 0  # the bus node is wiped, as in TotalDemand
    assert h3["manual_override"].all()
    assert not rows[rows["h3_index"] != "h3"]["manual_override"].any()
    assert report.metrics["demand_by_mode_hexes_overridden"] == 1


def test_manual_override_for_another_model_is_ignored(network):
    hexes, nodes, demand = network
    updates = pd.DataFrame({"node": [4], "total_demand": [500], "model": ["Haifa"]})
    rows = node_demand_by_mode(hexes, nodes, demand, manual_updates=updates)
    assert not rows["manual_override"].any()
    assert _by_mode(rows, 1) == pytest.approx({"Rail": 100, "Bus": 50})  # suburban reported as Rail


def test_override_of_a_node_without_model_demand(network):
    hexes, nodes, demand = network
    hexes = hexes.copy()
    hexes.loc[hexes["h3_index"] == "h3", "node_models"] = [{5: "Tel Aviv"}]  # node 4 not in any model
    hexes.loc[hexes["h3_index"] == "h3", "TotalDemand"] = 800.0
    updates = pd.DataFrame({"node": [4], "total_demand": [800]})
    rows = node_demand_by_mode(hexes, nodes, demand, manual_updates=updates)
    assert _by_mode(rows, 1) == pytest.approx({"Rail": 800, "Bus": 0})


def test_unknown_split_rule_raises(network):
    with pytest.raises(ValueError):
        node_demand_by_mode(*network, split="weights")


def _results():
    return pd.DataFrame(
        {
            "hub_id": ["H1", "H0"],
            "group": [1, 0],
            "HubNameHE": ["תחנה ב", "תחנה א"],
            "HubTypeHE": ["עירוני", "מטרופוליני"],
            "Metro": ["תל אביב", "תל אביב"],
            "Overall_Rank": [2, 1],
            "TotalDemand": [150.0, 120900.0],
        }
    )


def test_hub_tables(network):
    rows = node_demand_by_mode(*network)
    wide, long = hub_demand_by_mode(rows, _results())

    assert wide["group"].tolist() == [1, 0]  # the order of the results table
    mode_cols = [c for c in wide.columns if c.startswith("Demand_") and c not in ("Demand_ModesSum", "Demand_SharedNodes")]
    assert mode_cols == ["Demand_Rail", "Demand_Metro", "Demand_LRT", "Demand_Bus"]  # rail first, bus last
    a = wide.set_index("group").loc[0]
    assert a["Demand_Metro"] == pytest.approx(100000) and a["Demand_LRT"] == pytest.approx(20300) and a["Demand_Bus"] == pytest.approx(600)
    assert a["Demand_SharedNodes"] == pytest.approx(900)
    assert (wide["Check_Diff"] == 0).all()
    assert wide.columns[:7].tolist() == ["hub_id", "group", "HubNameHE", "HubTypeHE", "Metro", "Overall_Rank", "TotalDemand"]

    la = long[long["group"] == 0].set_index("Mode")
    assert la.loc["LRT", "ModeHE"] == 'רק"ל' and la.loc["Bus", "ModeHE"] == "אוטובוס"
    assert la["Share"].sum() == pytest.approx(1.0)
    assert la.loc["LRT", "n_nodes"] == 2 and la.loc["Metro", "n_lines"] == 2
    assert long["group"].tolist() == [1, 1, 0, 0, 0]
    assert long[long["group"] == 0]["Mode"].tolist() == ["Metro", "LRT", "Bus"]


def test_hub_tables_keep_only_scored_hubs(network):
    rows = node_demand_by_mode(*network)
    wide, long = hub_demand_by_mode(rows, _results().iloc[[1]])
    assert wide["group"].tolist() == [0] and set(long["group"]) == {0}
    assert "Demand_Rail" not in wide.columns  # only modes of the hubs kept


def test_check_mismatch_is_reported(network):
    rows = node_demand_by_mode(*network)
    results = _results().assign(TotalDemand=[150.0, 999.0])
    report = RunReport()
    wide, _ = hub_demand_by_mode(rows, results, report)
    assert wide.set_index("group").loc[0, "Check_Diff"] != 0
    assert any("does not add up" in w.message for w in report.warnings)


def test_mode_sort_key_puts_unknown_modes_last():
    assert sorted(["Bus", "Zeppelin", "Metro", "Aerial"], key=mode_sort_key) == ["Metro", "Bus", "Aerial", "Zeppelin"]


def test_workbook(network, tmp_path):
    rows = node_demand_by_mode(*network)
    wide, long = hub_demand_by_mode(rows, _results())
    path = write_demand_by_mode_xlsx(wide, long, rows, tmp_path / "hub_demand_by_mode.xlsx", "lines")
    wb = load_workbook(path)
    assert wb.sheetnames == ["ByMode", "ByMode_Long", "Nodes", "About"]
    assert list(wb["ByMode"].tables) == ["DemandByMode"]
    header = [c.value for c in wb["ByMode"][1]]
    assert header == list(wide.columns)
    assert wb["ByMode"].cell(row=2, column=header.index("Demand_Metro") + 1).number_format == "#,##0"
    assert "'lines'" in " ".join(str(c.value) for c in wb["About"]["B"])
    back = pd.read_excel(path, sheet_name="ByMode")
    assert back["Demand_ModesSum"].tolist() == pytest.approx(wide["Demand_ModesSum"].tolist())


def test_config_keys():
    cfg = load_config(None, {"demand_by_mode_split": "even", "demand_by_mode_basename": ""})
    assert cfg.demand_by_mode_split == "even" and cfg.demand_by_mode_basename == ""
    with pytest.raises(ConfigError):
        load_config(None, {"demand_by_mode_split": "weights"})


# --- rail stations: several rail modes at one node are one 'Rail' entry ----------------------


@pytest.fixture
def rail_network():
    nodes = _nodes(
        [
            # node 10: one rail station served by high-speed (1 line), interurban (2), suburban (3)
            (10, "HSR1", "HighSpeed Rail"), (10, "IR1", "Interurban Rail"), (10, "IR2", "Interurban Rail"),
            (10, "SR1", "Suburban Rail"), (10, "SR2", "Suburban Rail"), (10, "SR3", "Suburban Rail"),
            # node 11: suburban only, keeps its name
            (11, "SR4", "Suburban Rail"),
            # node 12: interurban + suburban + an LRT line at the same node
            (12, "IR3", "Interurban Rail"), (12, "SR5", "Suburban Rail"), (12, "L1", "LRT"),
        ]
    )  # fmt: skip
    hexes = _hexes(
        [
            ("r1", 0, [10, 11], {10: "Rail", 11: "Rail"}, 60500.0, "תל אביב"),
            ("r2", 1, [12], {12: "Rail"}, 900.0, "תל אביב"),
        ]
    )
    demand = _demand({"Rail": [(10, 60000.0, 0.0), (11, 500.0, 0.0), (12, 900.0, 0.0)]})
    return hexes, nodes, demand


def test_rail_station_is_one_rail_entry(rail_network):
    rows = node_demand_by_mode(*rail_network, rail="station")
    n10 = rows[rows["node"] == 10]
    assert len(n10) == 1
    r = n10.iloc[0]
    assert r["Mode_Planned"] == "Rail" and r["demand"] == pytest.approx(60000)  # not 1/6 to high-speed
    assert r["merged_modes"] == "HighSpeed Rail;Interurban Rail;Suburban Rail"
    assert r["n_lines"] == 6 and r["modes_at_node"] == 1 and r["split_share"] == 1
    n11 = rows[rows["node"] == 11].iloc[0]
    assert n11["Mode_Planned"] == "Suburban Rail" and n11["merged_modes"] == "Suburban Rail"


def test_all_rail_modes_are_rail(rail_network):
    rows = node_demand_by_mode(*rail_network)  # rail='all', the default
    assert set(rows["Mode_Planned"]) == {"Rail", "LRT"}
    n11 = rows[rows["node"] == 11].iloc[0]
    assert n11["Mode_Planned"] == "Rail" and n11["merged_modes"] == "Suburban Rail" and n11["demand"] == pytest.approx(500)
    assert rows[rows["node"] == 10].iloc[0]["demand"] == pytest.approx(60000)


def test_rail_station_with_another_mode_is_split_with_rail_as_one(rail_network):
    rows = node_demand_by_mode(*rail_network).query("node == 12").set_index("Mode_Planned")
    assert set(rows.index) == {"Rail", "LRT"}
    assert rows.loc["Rail", "demand"] == pytest.approx(600) and rows.loc["LRT", "demand"] == pytest.approx(300)  # 2 rail lines vs 1
    assert (rows["modes_at_node"] == 2).all()
    even = node_demand_by_mode(*rail_network, split="even").query("node == 12").set_index("Mode_Planned")
    assert even.loc["Rail", "demand"] == pytest.approx(450)


def test_rail_split_keeps_rail_modes_apart(rail_network):
    rows = node_demand_by_mode(*rail_network, rail="split")
    n10 = rows[rows["node"] == 10].set_index("Mode_Planned")
    assert n10.loc["HighSpeed Rail", "demand"] == pytest.approx(10000)  # the old line-count split
    assert "Rail" not in set(rows["Mode_Planned"])


def test_rail_merge_keeps_hub_totals_and_shared_demand(rail_network):
    report = RunReport()
    rows = node_demand_by_mode(*rail_network, rail="station", report=report)
    assert report.metrics["demand_by_mode_rail_nodes_merged"] == 2
    results = pd.DataFrame({"group": [0, 1], "HubNameHE": ["תחנה", "צומת"], "TotalDemand": [60500.0, 900.0]})
    wide, _ = hub_demand_by_mode(rows, results)
    w = wide.set_index("group")
    assert (w.loc[0, "Demand_Rail"], w.loc[0, "Demand_Suburban Rail"]) == (pytest.approx(60000), pytest.approx(500))
    assert w.loc[0, "Demand_SharedNodes"] == 0  # a merged station is not split any more
    assert w.loc[1, "Demand_SharedNodes"] == pytest.approx(900)
    assert (wide["Check_Diff"] == 0).all()


def test_rail_merge_of_an_overridden_station(rail_network):
    hexes, nodes, demand = rail_network
    hexes = hexes.copy()
    hexes.loc[hexes["h3_index"] == "r1", "TotalDemand"] = 70000.0
    updates = pd.DataFrame({"node": [10], "total_demand": [70000]})
    rows = node_demand_by_mode(hexes, nodes, demand, manual_updates=updates).query("h3_index == 'r1'").set_index("node")
    assert rows.loc[10, "demand"] == pytest.approx(70000) and bool(rows.loc[10, "manual_override"])
    assert rows.loc[11, "demand"] == 0


def test_rebuild_an_existing_workbook(rail_network, tmp_path):
    """A workbook written before the rail merge is rebuilt from its Nodes sheet."""
    from src.pipeline.demand_by_mode import rebuild_demand_by_mode_xlsx

    old_rows = node_demand_by_mode(*rail_network, rail="split").drop(columns="merged_modes")
    results = pd.DataFrame({"hub_id": ["H0", "H1"], "group": [0, 1], "HubNameHE": ["תחנה", "צומת"], "TotalDemand": [60500.0, 900.0]})
    wide, long = hub_demand_by_mode(old_rows, results)
    src = write_demand_by_mode_xlsx(wide, long, old_rows, tmp_path / "old.xlsx", "lines")

    new_wide, _ = rebuild_demand_by_mode_xlsx(src, tmp_path / "new.xlsx")
    w = new_wide.set_index("group")
    assert w.loc[0, "Demand_Rail"] == pytest.approx(60500)  # the suburban-only node too
    assert [c for c in new_wide.columns if c.endswith(" Rail")] == []
    assert (new_wide["Check_Diff"] == 0).all() and new_wide["group"].tolist() == [0, 1]
    nodes = pd.read_excel(tmp_path / "new.xlsx", sheet_name="Nodes")
    assert "Rail" in set(nodes["Mode_Planned"]) and "merged_modes" in nodes.columns
    about = " ".join(pd.read_excel(tmp_path / "new.xlsx", sheet_name="About")["Description"])
    assert "Rail rule 'all'" in about and "'lines'" in about
    station, _ = rebuild_demand_by_mode_xlsx(src, tmp_path / "station.xlsx", rail="station")
    assert station.set_index("group").loc[0, "Demand_Suburban Rail"] == pytest.approx(500)
    with pytest.raises(ValueError):
        rebuild_demand_by_mode_xlsx(src, tmp_path / "x.xlsx", rail="none")


def test_rail_config_key():
    assert load_config(None, {}).demand_by_mode_rail == "all"
    assert load_config(None, {"demand_by_mode_rail": "station"}).demand_by_mode_rail == "station"
    with pytest.raises(ConfigError):
        load_config(None, {"demand_by_mode_rail": "none"})
