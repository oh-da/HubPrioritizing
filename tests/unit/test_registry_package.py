"""Registry package format: reading, writing, normalisation of keys."""

import pytest

from src.network_registry.package import RegistryError, read_registry, write_package
from src.network_registry.settings import RegistryConfig, load_registry_config
from src.pipeline.settings import ConfigError
from tests.network_synthetic import HEBREW_STATION, edit_csv, make_registry


def test_round_trip_keeps_hebrew_and_ints(tmp_path):
    reg = read_registry(make_registry(tmp_path))
    assert set(reg.packages) == {"alpha/m1", "beta/m1b", "national/rail"}
    nodes = reg.packages["alpha/m1"].nodes
    assert nodes.loc[nodes.node == 900, "name"].iloc[0] == HEBREW_STATION
    assert nodes.node.dtype.kind == "i"


def test_package_key_and_meta(tmp_path):
    pkg = read_registry(make_registry(tmp_path)).packages["beta/m1b"]
    assert (pkg.space, pkg.source, pkg.key) == ("beta", "m1b", "beta/m1b")
    assert pkg.meta["numbering"] == "fam1"


def test_float_and_padded_node_numbers_are_normalised(tmp_path):
    root = make_registry(tmp_path)
    f = root / "packages/alpha/m1/node_demand.csv"
    text = f.read_text("utf-8-sig")
    assert "\n101," in text
    f.write_text(text.replace("\n101,", "\n 101.0,"), "utf-8-sig")
    d = read_registry(root).packages["alpha/m1"].node_demand
    assert 101 in set(d.node)
    assert d.loc[d.node == 101, "total_demand"].iloc[0] == 1000.0


def test_blank_transfers_read_as_missing_not_zero_text(tmp_path):
    d = read_registry(make_registry(tmp_path)).packages["alpha/m1"].node_demand.set_index("node")
    assert d.loc[101, "total_transfers"] == 100.0
    assert d.total_demand.dtype.kind == "f"


def test_missing_column_names_file_and_column(tmp_path):
    root = make_registry(tmp_path)
    (root / "systems.csv").write_text("system,name\nalpha,Alpha\n", "utf-8-sig")
    with pytest.raises(RegistryError, match=r"systems\.csv.*network_package"):
        read_registry(root)


def test_missing_curated_table_reads_as_empty(tmp_path):
    root = make_registry(tmp_path)
    (root / "node_aliases.csv").unlink()
    reg = read_registry(root)
    assert reg.node_aliases.empty
    assert list(reg.node_aliases.columns) == ["space", "source", "node", "export_node", "notes"]


def test_blank_status_reads_as_active(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/alpha/m1/lines.csv", lambda df: df.assign(status=""))
    assert read_registry(root).packages["alpha/m1"].lines.status.tolist() == ["active"]


def test_write_package_round_trips(tmp_path):
    reg = read_registry(make_registry(tmp_path / "a"))
    pkg = reg.packages["alpha/m1"]
    write_package(pkg, tmp_path / "b")
    again = read_registry(tmp_path / "b").packages["alpha/m1"]
    assert again.nodes.equals(pkg.nodes)
    assert again.lines.equals(pkg.lines)
    assert again.meta == pkg.meta
    assert (tmp_path / "b/packages/alpha/m1/nodes.csv").read_bytes().startswith(b"\xef\xbb\xbf")


def test_registry_config_defaults_and_overrides():
    cfg = load_registry_config(None, {"station_link_tolerance_m": "250"})
    assert cfg.station_link_tolerance_m == 250.0
    assert RegistryConfig().node_position_tolerance_m == 150.0
    assert RegistryConfig().demand_ratio_warn == 3.0


def test_registry_config_rejects_non_positive_tolerance():
    with pytest.raises(ConfigError):
        load_registry_config(None, {"station_link_tolerance_m": "0"})


def test_registry_config_rejects_unknown_key():
    with pytest.raises(ConfigError):
        load_registry_config(None, {"no_such_key": "1"})
