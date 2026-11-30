"""Checks that stop a build (errors) or are listed with it (warnings)."""

import pandas as pd
import pytest

from src.network_registry.checks import check_registry, looks_garbled
from src.network_registry.package import read_registry
from src.network_registry.settings import RegistryConfig
from src.network_registry.stations import form_stations
from src.pipeline.report import RunReport
from tests.network_synthetic import LINE_NODES, LINES, NODES, edit_csv, make_registry

PKG = "packages/alpha/m1"


def check(root, known_areas=None):
    reg = read_registry(root)
    report = RunReport()
    cfg = RegistryConfig()
    errors = check_registry(reg, form_stations(reg, cfg), cfg, report, known_areas=known_areas)
    return errors, [e.message for e in report.warnings]


def add_rows(path, columns, rows):
    edit_csv(path, lambda df: pd.concat([df, pd.DataFrame([dict(zip(columns, map(str, r))) for r in rows])], ignore_index=True))


def add_line(root, pkg, line_id, system, mode, nodes):
    add_rows(root / pkg / "lines.csv", LINES, [(line_id, system, mode, "", "", "active", "d0")])
    add_rows(root / pkg / "line_nodes.csv", LINE_NODES, [(line_id, i + 1, n, 1) for i, n in enumerate(nodes)])


def test_clean_registry_has_no_errors_or_warnings(tmp_path):
    assert check(make_registry(tmp_path)) == ([], [])


def test_line_outside_network_package(tmp_path):
    root = make_registry(tmp_path)
    add_line(root, PKG, "R9", "rail", "Suburban Rail", [101, 102])
    errors, _ = check(root)
    assert len(errors) == 1 and "R9" in errors[0] and "national/rail" in errors[0]


def test_unknown_system_on_a_line(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "lines.csv", lambda df: df.assign(system="gamma"))
    errors, _ = check(root)
    assert len(errors) == 1 and "gamma" in errors[0] and "A1" in errors[0]


def test_duplicate_line_id_in_package(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "lines.csv", lambda df: pd.concat([df, df], ignore_index=True))
    errors, _ = check(root)
    assert len(errors) == 1 and "A1" in errors[0] and "alpha/m1" in errors[0]


def test_duplicate_node_in_package(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / PKG / "nodes.csv", NODES, [(101, 180500, 660000, "again", "", "d0")])
    errors, _ = check(root)
    assert len(errors) == 1 and "101" in errors[0]


def test_line_without_nodes(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "line_nodes.csv", lambda df: df[df.line_id != "A1"])
    errors, _ = check(root)
    assert len(errors) == 1 and "A1" in errors[0] and "no nodes" in errors[0]


def test_line_nodes_for_an_unknown_line(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / PKG / "line_nodes.csv", LINE_NODES, [("ZZ", 1, 101, 1), ("ZZ", 2, 102, 1)])
    errors, _ = check(root)
    assert len(errors) == 1 and "ZZ" in errors[0]


def test_line_node_missing_from_nodes(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / PKG / "line_nodes.csv", LINE_NODES, [("A1", 4, 555, 1)])
    errors, _ = check(root)
    assert len(errors) == 1 and "555" in errors[0]


def test_unknown_mode(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "lines.csv", lambda df: df.assign(mode_planned="Tram"))
    errors, _ = check(root)
    assert len(errors) == 1 and "Tram" in errors[0]


def test_unknown_package_in_rule(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "demand_rules.csv", lambda df: df.assign(prefer=df.prefer.replace("national/rail", "gamma/x")))
    errors, _ = check(root)
    assert len(errors) == 1 and "gamma/x" in errors[0] and "demand_rules" in errors[0]


def test_unknown_package_in_systems_and_unknown_space(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "systems.csv", lambda df: df.assign(network_package=df.network_package.replace("beta/m1b", "beta/zzz")))
    edit_csv(root / "spaces.csv", lambda df: df[df.space != "national"])
    errors, _ = check(root)
    assert any("beta/zzz" in e for e in errors) and any("national" in e and "spaces.csv" in e for e in errors)


def test_duplicate_seq(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "line_nodes.csv", lambda df: df.assign(seq="1"))
    errors, _ = check(root)
    assert len(errors) == 1 and "seq" in errors[0] and "A1" in errors[0]


def test_line_with_one_node(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "line_nodes.csv", lambda df: df[df.seq == "1"])
    errors, warnings = check(root)
    # V1.1 has two such lines (R326-1, R326-2); they count at their node today, so the build keeps them
    assert errors == [] and len([w for w in warnings if "fewer than 2" in w and "A1" in w]) == 1


def test_retired_line_is_not_checked(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / PKG / "lines.csv", LINES, [("OLD", "alpha", "Tram", "", "", "retired", "d0")])
    assert check(root)[0] == []


def test_lookalike_ids_warn(tmp_path):
    root = make_registry(tmp_path)
    add_line(root, "packages/beta/m1b", "a-01", "beta", "BRT", [103, 201])
    errors, warnings = check(root)
    assert errors == []
    hit = [w for w in warnings if "A1" in w and "a-01" in w]
    assert len(hit) == 1


def test_incomplete_direction_pair_warns(tmp_path):
    root = make_registry(tmp_path)
    add_line(root, PKG, "C-1", "alpha", "LRT", [101, 102])
    errors, warnings = check(root)
    assert errors == [] and len([w for w in warnings if "C-1" in w and "C-2" in w]) == 1


def test_complete_direction_pair_does_not_warn(tmp_path):
    root = make_registry(tmp_path)
    add_line(root, PKG, "C_N", "alpha", "LRT", [101, 102])
    add_line(root, PKG, "C_S", "alpha", "LRT", [102, 101])
    assert check(root) == ([], [])


def test_unlinked_demand_only_node_warns(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "station_links.csv", lambda df: df.assign(status="proposed"))
    errors, warnings = check(root)
    assert errors == [] and len([w for w in warnings if "900" in w and "alpha/m1" in w]) == 1


def test_same_number_far_apart_in_one_numbering_warns(tmp_path):
    root = make_registry(tmp_path)
    # beta gets a demand-only node numbered 101, 5 km from alpha's 101
    add_rows(root / "packages/beta/m1b/nodes.csv", NODES, [(101, 185000, 660000, "far", "alpha", "d0")])
    errors, warnings = check(root)
    assert errors == []
    assert len([w for w in warnings if "101" in w and "fam1" in w]) == 1


def test_garbled_hebrew_is_an_error(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "nodes.csv", lambda df: df.assign(name=df.name.where(df.node != "101", "×ª×—× ×”")))
    errors, _ = check(root)
    assert len(errors) == 1 and "nodes.csv" in errors[0] and "name" in errors[0]


@pytest.mark.parametrize("text,expected", [
    ("תחנת בדיקה", False), ("Alpha line", False), ("A-101", False), ("", False), ("קו R1 מהיר", False),
    ("×ª×—× ×”", True), ("úçðú áãé÷ä", True),
])
def test_looks_garbled(text, expected):
    assert looks_garbled(text) is expected


# ---------------------------------------------------------------------------- hand-edit mistakes
def test_status_is_read_case_insensitively(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/lines.csv", lambda df: df.assign(status=" Active "))
    assert read_registry(root).packages["beta/m1b"].lines.status.tolist() == ["active"]
    assert check(root) == ([], [])


def test_mistyped_status_is_an_error_not_a_dropped_line(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/lines.csv", lambda df: df.assign(status="actve"))
    errors, _ = check(root)
    assert len(errors) == 1 and "B1" in errors[0] and "actve" in errors[0] and "beta/m1b" in errors[0]


def test_duplicate_rule_for_one_system_and_area_is_an_error(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / "demand_rules.csv", ["system", "station_area", "prefer", "notes"], [("rail", "AreaX", "national/rail", "second")])
    errors, _ = check(root)
    assert len(errors) == 1 and "rail" in errors[0] and "AreaX" in errors[0] and "demand_rules" in errors[0]


def test_rule_area_must_be_an_area_of_the_base_layer(tmp_path):
    root = make_registry(tmp_path)
    assert check(root, known_areas={"AreaX", "AreaY"})[0] == []
    errors, _ = check(root, known_areas={"Area-X", "AreaY"})
    assert len(errors) == 1 and "AreaX" in errors[0] and "Area-X" in errors[0]


def test_negative_demand_is_an_error(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "node_demand.csv", lambda df: df.assign(total_demand=df.total_demand.where(df.node != "102", "-5")))
    errors, _ = check(root)
    assert len(errors) == 1 and "102" in errors[0] and "negative" in errors[0]


def test_demand_row_for_a_node_that_is_not_in_the_package_warns(tmp_path):
    root = make_registry(tmp_path)
    add_rows(root / PKG / "node_demand.csv", ["node", "total_demand", "total_transfers", "boardings", "alightings", "delivery"], [(1012, 900, "", "", "", "d0")])
    errors, warnings = check(root)
    assert errors == [] and len([w for w in warnings if "1012" in w and "node_demand" in w]) == 1


def test_model_noise_below_zero_is_not_a_negative_value(tmp_path):
    # the Haifa model sheet of V1.1 carries TransferBoardings = -0.000143 for node 400681
    root = make_registry(tmp_path)
    edit_csv(root / PKG / "node_demand.csv", lambda df: df.assign(total_transfers=df.total_transfers.where(df.node != "102", "-0.000143")))
    assert check(root)[0] == []
