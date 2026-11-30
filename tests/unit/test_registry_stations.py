"""Stations: nodes of different packages that are one physical stop."""

import pandas as pd

from src.network_registry.package import read_registry
from src.network_registry.settings import RegistryConfig
from src.network_registry.stations import form_stations, network_nodes, station_areas
from src.pipeline.report import RunReport
from tests.network_synthetic import edit_csv, make_registry


def _stations(root, cfg=RegistryConfig(), report=None):
    return form_stations(read_registry(root), cfg, report)


def test_network_nodes_are_the_nodes_of_active_lines(tmp_path):
    n = network_nodes(read_registry(make_registry(tmp_path)))
    assert set(zip(n.package, n.node)) == {
        ("alpha/m1", 101), ("alpha/m1", 102), ("alpha/m1", 103),
        ("beta/m1b", 103), ("beta/m1b", 201), ("national/rail", 7001), ("national/rail", 7002),
    }
    row = n[(n.package == "alpha/m1") & (n.node == 101)].iloc[0]
    assert (row.x, row.y, row.systems, row.numbering) == (180000.0, 660000.0, "alpha", "fam1")


def test_confirmed_link_forms_one_station(tmp_path):
    s = _stations(make_registry(tmp_path))
    linked = s[s.station_id == "S000001"]
    assert set(zip(linked.package, linked.node)) == {("national/rail", 7001), ("alpha/m1", 900)}
    assert not linked.loc[linked.node == 900, "on_line"].item()
    assert linked.loc[linked.node == 7001, "on_line"].item()
    assert linked.loc[linked.node == 900, "systems"].item() == "rail"


def test_same_numbering_same_number_same_place_is_one_station(tmp_path):
    report = RunReport()
    s = _stations(make_registry(tmp_path), report=report)
    assert set(s.loc[s.node == 103, "station_id"]) == {"alpha/m1:103"}
    assert (s.node == 103).sum() == 2
    assert any("103" in e.message for e in report.entries if e.level == "info")


def test_same_number_far_apart_stays_two_stations(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/nodes.csv", lambda df: df.assign(X=df.X.where(df.node != "103", "184000")))
    s = _stations(root)
    assert set(s.loc[s.node == 103, "station_id"]) == {"alpha/m1:103", "beta/m1b:103"}


def test_same_number_other_numbering_is_not_linked(tmp_path):
    root = make_registry(tmp_path)
    # a rail node numbered 101 at alpha's 101 position: other numbering, so another station
    edit_csv(root / "packages/national/rail/nodes.csv",
             lambda df: df.assign(node=df.node.replace("7002", "101"), X=df.X.where(df.node != "7002", "180000"), Y=df.Y.where(df.node != "7002", "660000")))
    edit_csv(root / "packages/national/rail/line_nodes.csv", lambda df: df.assign(node=df.node.replace("7002", "101")))
    s = _stations(root)
    assert s.loc[s.node == 101, "station_id"].nunique() == 2


def test_unlinked_station_id_is_its_node_key(tmp_path):
    s = _stations(make_registry(tmp_path))
    assert s.loc[(s.package == "beta/m1b") & (s.node == 201), "station_id"].item() == "beta/m1b:201"


def test_proposed_and_rejected_links_are_ignored(tmp_path):
    for status in ("proposed", "rejected"):
        root = make_registry(tmp_path / status)
        edit_csv(root / "station_links.csv", lambda df: df.assign(status=status))
        s = _stations(root)
        assert s.loc[s.node == 900, "station_id"].item() == "alpha/m1:900"
        assert s.loc[s.node == 7001, "station_id"].item() == "national/rail:7001"


def test_retired_line_nodes_are_not_network_nodes(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/alpha/m1/lines.csv", lambda df: df.assign(status="retired"))
    reg = read_registry(root)
    n = network_nodes(reg)
    assert set(n.loc[n.package == "alpha/m1", "node"]) == set()
    s = form_stations(reg, RegistryConfig())
    # 103 stays through beta's line; 101 and 102 are gone; the demand-only 900 stays
    assert set(s.node) == {103, 201, 7001, 7002, 900}
    assert set(s.loc[s.node == 103, "package"]) == {"beta/m1b"}


def test_every_station_row_has_one_id_and_ids_are_deterministic(tmp_path):
    a = _stations(make_registry(tmp_path / "a"))
    b = _stations(make_registry(tmp_path / "b"))
    assert a.station_id.notna().all() and a.equals(b)
    assert not a.duplicated(["package", "node"]).any()


def test_station_area_unknown_outside_base(tmp_path):
    s = _stations(make_registry(tmp_path))
    empty_base = pd.DataFrame(columns=["area", "location"]).rename_axis("h3_index")
    areas = station_areas(s, empty_base, 10)
    assert set(areas) == {"Unknown"}
    assert set(areas.index) == set(s.loc[s.on_line, "station_id"])


def test_station_area_from_the_cell_of_its_network_node(tmp_path):
    import h3
    from pyproj import Transformer

    s = _stations(make_registry(tmp_path))
    lon, lat = Transformer.from_crs(2039, 4326, always_xy=True).transform(190050, 670000)
    cell = h3.latlng_to_cell(lat, lon, 10)
    base = pd.DataFrame({"area": ["AreaX"], "location": ["core"]}, index=pd.Index([cell], name="h3_index"))
    areas = station_areas(s, base, 10)
    assert areas["S000001"] == "AreaX"
    assert areas["alpha/m1:101"] == "Unknown"
