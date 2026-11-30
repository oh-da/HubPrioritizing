"""`hubs network check` and `hubs network build` from the command line."""

import json

import pandas as pd
import pytest

from src.cli import main
from tests.network_synthetic import edit_csv, make_registry
from tests.synthetic import make_synthetic_dirs


@pytest.fixture()
def ref(tmp_path):
    ref_dir = make_synthetic_dirs(tmp_path / "syn")[1]  # holds h3_base.parquet
    base = pd.read_parquet(ref_dir / "h3_base.parquet")
    extra = base.iloc[[0]].assign(h3_index="8a2d00000007fff", area="AreaX")   # the area named by the synthetic rule
    pd.concat([base, extra], ignore_index=True).to_parquet(ref_dir / "h3_base.parquet", index=False)
    return ref_dir


def test_build_writes_inputs_and_db(tmp_path, ref, capsys):
    reg = make_registry(tmp_path / "reg")
    out = tmp_path / "out"
    code = main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref), "--out", str(out), "--version", "T1"])
    assert code == 0
    assert {p.name for p in out.glob("*.csv")} >= {"All_nodeslines_T1.csv", "Lines_and_Planned_Mode_T1.csv", "Demand_resolved_T1.csv"}
    assert (out / "db" / "resolved_nodes.parquet").exists() and (out / "db" / "databricks_load.sql").exists()
    printed = capsys.readouterr().out
    assert "rule" in printed and "single" in printed and "All_nodeslines_T1.csv" in printed


def test_build_passes_database_names_to_the_load_script(tmp_path, ref):
    reg = make_registry(tmp_path / "reg")
    out = tmp_path / "out"
    assert main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref), "--out", str(out), "--version", "T1",
                 "--db-catalog", "transport", "--db-schema", "mtn", "--db-volume", "/Volumes/transport/mtn/net"]) == 0
    assert "COPY INTO transport.mtn.lines" in (out / "db" / "databricks_load.sql").read_text("utf-8")


def test_build_fails_with_problems_listed(tmp_path, ref, capsys):
    reg = make_registry(tmp_path / "reg")
    edit_csv(reg / "demand_rules.csv", lambda df: df[~df.system.isin(["alpha", "beta"])])
    out = tmp_path / "out"
    assert main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref), "--out", str(out), "--version", "T1"]) == 1
    text = capsys.readouterr()
    assert "alpha/m1:103" in text.out + text.err
    assert not list(out.glob("All_nodeslines*")) if out.exists() else True


def test_build_refuses_a_directory_with_another_build(tmp_path, ref, capsys):
    reg = make_registry(tmp_path / "reg")
    out = tmp_path / "out"
    common = ["network", "build", "--registry", str(reg), "--reference-dir", str(ref), "--out", str(out)]
    assert main(common + ["--version", "T1"]) == 0
    assert main(common + ["--version", "T2"]) == 1
    assert main(common + ["--version", "T2", "--overwrite"]) == 0
    assert not list(out.glob("*T1*"))


def test_set_overrides_reach_the_build(tmp_path, ref):
    reg = make_registry(tmp_path / "reg")
    out = tmp_path / "out"
    assert main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref), "--out", str(out), "--version", "T1", "--set", "demand_ratio_warn=1.2"]) == 0
    assert json.loads((out / "network_manifest.json").read_text("utf-8"))["config"]["demand_ratio_warn"] == 1.2


def test_check_exit_codes(tmp_path, ref, capsys):
    reg = make_registry(tmp_path / "reg")
    assert main(["network", "check", "--registry", str(reg), "--reference-dir", str(ref)]) == 0
    assert "no problems" in capsys.readouterr().out
    edit_csv(reg / "packages/alpha/m1/lines.csv", lambda df: pd.concat([df, df], ignore_index=True))
    assert main(["network", "check", "--registry", str(reg), "--reference-dir", str(ref)]) == 1
    assert "A1" in capsys.readouterr().out


def test_missing_registry_or_base_layer_is_a_clear_error(tmp_path, ref, capsys):
    assert main(["network", "check", "--registry", str(tmp_path / "nope"), "--reference-dir", str(ref)]) == 1
    assert "does not exist" in capsys.readouterr().out
    reg = make_registry(tmp_path / "reg")
    assert main(["network", "check", "--registry", str(reg), "--reference-dir", str(tmp_path / "empty")]) == 1
    assert "prepare-base" in capsys.readouterr().out


# ---------------------------------------------------------------------------- bootstrap
def _bootstrap(tmp_path, capsys=None):
    input_dir, ref_dir = make_synthetic_dirs(tmp_path / "syn")
    line_map = tmp_path / "line_map.csv"
    assert main(["network", "draft-line-map", "--input-dir", str(input_dir), "--out", str(line_map)]) == 0
    # the planner's correction: the synthetic rail line of area 'Tel Aviv' is a system of its own
    m = pd.read_csv(line_map, encoding="utf-8-sig")
    m.loc[(m.space == "tel_aviv") & (m.system == "israel_rail"), "system"] = "tel_aviv_rail"
    m.to_csv(line_map, index=False, encoding="utf-8-sig")
    reg = tmp_path / "reg"
    code = main(["network", "bootstrap", "--input-dir", str(input_dir), "--reference-dir", str(ref_dir), "--line-map", str(line_map), "--registry", str(reg)])
    return code, input_dir, ref_dir, line_map, reg


def test_draft_line_map_cli_writes_one_row_per_line(tmp_path):
    _, _, _, line_map, _ = _bootstrap(tmp_path)
    m = pd.read_csv(line_map, encoding="utf-8-sig")
    assert m.line_id.is_unique and {"Red-N", "rail_1_1", "m0810a"} <= set(m.line_id)
    assert m.set_index("line_id").loc["rail_2_1", ["space", "system"]].tolist() == ["national", "israel_rail"]
    assert "אדום" in set(m.line_name)


def test_bootstrap_cli_writes_a_registry_that_builds(tmp_path, capsys):
    code, _, ref_dir, _, reg = _bootstrap(tmp_path)
    assert code == 0
    assert (reg / "packages/tel_aviv/ta5087/lines.csv").exists() and (reg / "packages/national/rail_compiled/package.yaml").exists()
    decisions = pd.read_csv(reg / "bootstrap_decisions.csv", encoding="utf-8-sig")
    assert {"duplicate_line_row", "line_without_nodes", "nodes_without_line_row"} <= set(decisions.kind)
    out = tmp_path / "build"
    assert main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref_dir), "--out", str(out), "--version", "S1"]) == 0
    resolved = pd.read_csv(out / "Demand_resolved_S1.csv", encoding="utf-8-sig").set_index("node")
    assert resolved.loc[1, "total_demand"] == 60000 and resolved.loc[9, "package"] == "national/rail_compiled"
    printed = capsys.readouterr().out
    assert "bootstrap_decisions.csv" in printed


def test_bootstrap_refuses_a_registry_that_is_not_empty(tmp_path, capsys):
    code, input_dir, ref_dir, line_map, reg = _bootstrap(tmp_path)
    assert code == 0
    again = main(["network", "bootstrap", "--input-dir", str(input_dir), "--reference-dir", str(ref_dir), "--line-map", str(line_map), "--registry", str(reg)])
    assert again == 1 and "not empty" in capsys.readouterr().out


def test_bootstrap_reports_a_line_missing_from_the_map(tmp_path, capsys):
    input_dir, ref_dir = make_synthetic_dirs(tmp_path / "syn")
    line_map = tmp_path / "line_map.csv"
    main(["network", "draft-line-map", "--input-dir", str(input_dir), "--out", str(line_map)])
    m = pd.read_csv(line_map, encoding="utf-8-sig")
    m[m.line_id != "Red-N"].to_csv(line_map, index=False, encoding="utf-8-sig")
    code = main(["network", "bootstrap", "--input-dir", str(input_dir), "--reference-dir", str(ref_dir), "--line-map", str(line_map), "--registry", str(tmp_path / "reg")])
    assert code == 1 and "Red-N" in capsys.readouterr().out
    assert not (tmp_path / "reg" / "packages").exists()
