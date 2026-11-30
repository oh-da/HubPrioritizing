"""Input discovery, validation and encoding-aware readers."""

from pathlib import Path

import pandas as pd
import pytest

from src.pipeline.inputs import (
    INPUT_SPECS,
    InputError,
    discover_inputs,
    parse_date_from_name,
    pick_latest,
    read_csv_auto,
    read_shapefile,
    require_valid_inputs,
    validate_inputs,
)

REFERENCE_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"


# ---------------------------------------------------------------------------- dates / picking
@pytest.mark.parametrize(
    "name, expected",
    [
        ("All_nodeslines_18062026.csv", "2026-06-18"),
        ("Lines_and_Planned_Mode_18-06-2026.csv", "2026-06-18"),
        ("Nodes_w_results_04022026.xlsx", "2026-02-04"),
        ("Routes_and_Nodes_07-04-2025.xlsx", "2025-04-07"),
        ("hubs_final_results_20260618_1140.csv", "2026-06-18"),
        ("linesNames_noDuplicates.csv", None),
    ],
)
def test_parse_date_from_name(name, expected):
    assert parse_date_from_name(name) == expected


def test_pick_latest_prefers_name_date_over_mtime(tmp_path):
    old = tmp_path / "All_nodeslines_01012025.csv"
    new = tmp_path / "All_nodeslines_18062026.csv"
    new.write_text("a")
    old.write_text("a")  # written later -> newer mtime, but older name date
    chosen, ignored = pick_latest([old, new])
    assert chosen == new and ignored == (old,)


def test_pick_latest_falls_back_to_mtime(tmp_path):
    import os, time

    a = tmp_path / "linesNames_a.csv"
    b = tmp_path / "linesNames_b.csv"
    a.write_text("a")
    b.write_text("b")
    os.utime(a, (time.time() - 100, time.time() - 100))
    chosen, _ = pick_latest([a, b])
    assert chosen == b


# ---------------------------------------------------------------------------- discovery
def _write_minimal_inputs(d: Path) -> None:
    (d / "All_nodeslines_18062026.csv").write_text("node,LINE_ID,X,Y\n1,L1,180000,665000\n", encoding="utf-8")
    (d / "Lines_and_Planned_Mode_18-06-2026.csv").write_text(
        "Line_ModelName,Mode_Planned,Area\nL1,LRT,Tel Aviv\n", encoding="utf-8"
    )
    pd.DataFrame({"Node": [1], "TotalBoardings": [10], "TotalAlight": [5]}).to_excel(
        d / "Nodes_w_results_04022026.xlsx", sheet_name="Daily_5087", index=False
    )


def test_discover_uses_input_dir_then_reference(tmp_path):
    _write_minimal_inputs(tmp_path)
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    assert inputs.path("nodeslines").name == "All_nodeslines_18062026.csv"
    assert inputs.files["metro"].source == "reference"
    assert inputs.files["hub_names"].source == "reference"
    for key in ("districts", "bus_terminals", "taz"):
        assert inputs.files[key].source == "reference"
    assert inputs.missing_required() == []


def test_input_dir_overrides_reference_copy(tmp_path):
    _write_minimal_inputs(tmp_path)
    (tmp_path / "is_same_group.csv").write_text("Nodes in group\n\"1, 2\"\n", encoding="utf-8")
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    assert inputs.files["is_same_group"].source == "input"
    assert inputs.path("is_same_group").parent == tmp_path


RAGGED_GROUPS = (
    "Nodes in group\n"
    "400018, 521063, 523019\n"
    "400020, 511128\n"
    "52032, 51179\n"
    "400350, 512111, 512161, 521006, 525043, 517023\n"
)


def test_read_manual_groups_unquoted_rows_of_different_length(tmp_path):
    from src.pipeline.grouping import parse_manual_group_rows
    from src.pipeline.inputs import read_manual_groups

    p = tmp_path / "IsSameGroup_V1.1.csv"
    p.write_text(RAGGED_GROUPS, encoding="utf-8")
    df, _ = read_manual_groups(p)
    assert [ids for ids, _ in parse_manual_group_rows(df)] == [
        [400018, 521063, 523019],
        [400020, 511128],
        [52032, 51179],
        [400350, 512111, 512161, 521006, 525043, 517023],
    ]


def test_read_manual_groups_keeps_quoted_cells_and_model(tmp_path):
    from src.pipeline.grouping import parse_manual_group_rows
    from src.pipeline.inputs import read_manual_groups

    p = tmp_path / "is_same_group.csv"
    p.write_text('Nodes in group,model\n"1, 2",Tel Aviv\n"3;4",\n5,,6\n', encoding="utf-8")
    df, _ = read_manual_groups(p)
    assert parse_manual_group_rows(df) == [([1, 2], "Tel Aviv"), ([3, 4], None), ([5, 6], None)]


def test_validate_accepts_unquoted_manual_groups(tmp_path):
    _write_minimal_inputs(tmp_path)
    (tmp_path / "IsSameGroup_V1.1.csv").write_text(RAGGED_GROUPS, encoding="utf-8")
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    problems = validate_inputs(inputs)
    assert not [p for p in problems if "is_same_group" in p]


def test_explicit_file_override(tmp_path):
    _write_minimal_inputs(tmp_path)
    pinned = tmp_path / "custom_names.csv"
    pinned.write_text("h3_index,HubNameHE\n8a2db0a52227fff,x\n", encoding="utf-8")
    inputs = discover_inputs(tmp_path, REFERENCE_DIR, {"hub_names": pinned})
    assert inputs.files["hub_names"].source == "override"
    with pytest.raises(InputError):
        discover_inputs(tmp_path, REFERENCE_DIR, {"nope": pinned})


# ---------------------------------------------------------------------------- validation
def test_validate_lists_every_problem_at_once(tmp_path):
    (tmp_path / "All_nodeslines_18062026.csv").write_text("foo,bar\n1,2\n", encoding="utf-8")
    inputs = discover_inputs(tmp_path, tmp_path / "no_reference")
    problems = validate_inputs(inputs)
    text = "\n".join(problems)
    assert "missing required columns ['node', 'LINE_ID']" in text
    assert "'lines_mode'" in text and "'demand'" in text
    assert "'metro'" in text and "'taz'" in text
    assert "nodeslines" in text  # column problem reported alongside missing files
    with pytest.raises(InputError) as exc:
        require_valid_inputs(inputs)
    assert len(exc.value.problems) == len(problems)


def test_shapefiles_not_required_when_base_layer_present(tmp_path):
    _write_minimal_inputs(tmp_path)
    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "h3_base.parquet").write_bytes(b"")  # discovery only looks at names
    inputs = discover_inputs(tmp_path, ref)
    by_key = {s.key: s for s in INPUT_SPECS}
    for key in ("metro", "districts", "bus_terminals", "taz"):
        assert not inputs.is_required(by_key[key])  # no configured source: the base layer stands in
        assert not inputs.is_required(by_key[key], "h3_base")
        assert inputs.is_required(by_key[key], "shapefiles")
    assert inputs.is_required(by_key["h3_base"], "h3_base") and not inputs.is_required(by_key["h3_base"])
    assert inputs.missing_required() == [] and inputs.missing_required("h3_base") == []
    assert {s.key for s in inputs.missing_required("shapefiles")} == {"metro", "districts", "bus_terminals", "taz"}
    rows = {r["key"]: r["required"] for r in inputs.summary_rows("h3_base")}
    assert rows["h3_base"] is True and rows["taz"] is False
    # without the base layer the shapefiles are required again
    (ref / "h3_base.parquet").unlink()
    inputs = discover_inputs(tmp_path, ref)
    assert {s.key for s in inputs.missing_required()} == {"metro", "districts", "bus_terminals", "taz"}
    assert [s.key for s in inputs.missing_required("h3_base")] == ["h3_base"]


def test_validate_passes_for_complete_set(tmp_path):
    _write_minimal_inputs(tmp_path)
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    # every reference layer ships with the repo, so a minimal input directory is complete
    assert validate_inputs(inputs) == []


# ---------------------------------------------------------------------------- readers
def test_read_csv_auto_detects_cp1255_and_utf8(tmp_path):
    heb = tmp_path / "heb.csv"
    heb.write_bytes("Line_ModelName,Line_Name\nL1,רכבלית\n".encode("cp1255"))
    df, enc = read_csv_auto(heb, hebrew_columns=["Line_Name"])
    assert enc == "cp1255" and df.loc[0, "Line_Name"] == "רכבלית"

    utf = tmp_path / "utf.csv"
    utf.write_text("Line_ModelName,Line_Name\nL1,רכבלית\n", encoding="utf-8-sig")
    df, enc = read_csv_auto(utf, hebrew_columns=["Line_Name"])
    assert enc == "utf-8-sig" and df.loc[0, "Line_Name"] == "רכבלית"


def test_read_shapefile_returns_full_hebrew():
    metro, enc = read_shapefile(REFERENCE_DIR / "metro_2008.shp", hebrew_columns=["METRO_NAME", "ZONE_NAME"])
    assert enc == "cp1255"
    assert set(metro["METRO_NAME"]) == {"באר שבע", "חיפה", "ירושלים", "תל אביב"}
    assert set(metro["ZONE_NAME"]) == {"גלעין", "טבעת פנימית", "טבעת תיכונה", "טבעת חיצונית"}
    assert metro.crs is not None and metro.crs.to_epsg() == 4326

    districts, enc = read_shapefile(REFERENCE_DIR / "Districts.shp", hebrew_columns=["MACHOZ"])
    assert enc == "utf-8"
    assert "מחוז ירושלים" in set(districts["MACHOZ"])


def test_read_shapefile_ignores_wrong_cpg_hint(tmp_path):
    import shutil

    for ext in (".shp", ".shx", ".dbf", ".prj"):
        shutil.copy(REFERENCE_DIR / f"metro_2008{ext}", tmp_path / f"m{ext}")
    (tmp_path / "m.cpg").write_text("UTF-8")  # wrong on purpose: bytes are cp1255
    metro, enc = read_shapefile(tmp_path / "m.shp", hebrew_columns=["METRO_NAME"])
    assert enc == "cp1255" and "תל אביב" in set(metro["METRO_NAME"])


# ---------------------------------------------------------------------------- real samples
def test_real_samples_discover_and_validate(real_fixtures_dir):
    inputs = discover_inputs(real_fixtures_dir, REFERENCE_DIR)
    for key in ("nodeslines", "lines_mode", "demand", "line_names", "line_status", "line_corrections", "routes"):
        assert inputs.has(key), key
    problems = validate_inputs(inputs)
    assert all(("bus_terminals" in p) or ("taz" in p) for p in problems), problems
    df, enc = read_csv_auto(inputs.path("lines_mode"), hebrew_columns=["Line_Name"])
    assert enc == "cp1255" and "Line_ModelName" in df.columns


# ---------------------------------------------------------------------------- demand source
def _write_resolved_only(d: Path) -> None:
    _write_minimal_inputs(d)
    (d / "Nodes_w_results_04022026.xlsx").unlink()
    (d / "Demand_resolved_V1.csv").write_text("node,total_demand,total_transfers,package\n1,15,0,tel_aviv/x\n", encoding="utf-8-sig")


def test_demand_workbook_not_required_with_resolved_table(tmp_path):
    from src.pipeline.inputs import effective_demand_source

    _write_resolved_only(tmp_path)
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    assert inputs.has("demand_resolved") and not inputs.has("demand")
    assert effective_demand_source(inputs, "auto") == "resolved"
    assert "demand" not in {s.key for s in inputs.missing_required(demand_source="auto")}
    assert validate_inputs(inputs, demand_source="auto") == []
    rows = {r["key"]: r["required"] for r in inputs.summary_rows(demand_source="auto")}
    assert rows["demand"] is False


def test_demand_workbook_required_on_workbook_path(tmp_path):
    from src.pipeline.inputs import effective_demand_source

    _write_resolved_only(tmp_path)
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    assert effective_demand_source(inputs, "workbook") == "workbook"
    assert "demand" in {s.key for s in inputs.missing_required(demand_source="workbook")}
    assert any("'demand'" in p for p in validate_inputs(inputs, demand_source="workbook"))


def test_resolved_required_when_forced(tmp_path):
    from src.pipeline.inputs import effective_demand_source

    _write_minimal_inputs(tmp_path)
    inputs = discover_inputs(tmp_path, REFERENCE_DIR)
    assert effective_demand_source(inputs, "auto") == "workbook" and effective_demand_source(inputs, "resolved") == "resolved"
    assert validate_inputs(inputs, demand_source="auto") == []
    missing = {s.key for s in inputs.missing_required(demand_source="resolved")}
    assert "demand_resolved" in missing and "demand" not in missing


def test_resolved_table_needs_its_columns(tmp_path):
    _write_resolved_only(tmp_path)
    (tmp_path / "Demand_resolved_V1.csv").write_text("node,demand\n1,15\n", encoding="utf-8-sig")
    problems = validate_inputs(discover_inputs(tmp_path, REFERENCE_DIR), demand_source="auto")
    assert any("total_demand" in p for p in problems)
