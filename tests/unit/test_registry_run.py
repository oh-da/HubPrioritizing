"""`hubs network check` and `hubs network build` from the command line."""

import json

import pandas as pd
import pytest

from src.cli import main
from tests.network_synthetic import edit_csv, make_registry
from tests.synthetic import make_synthetic_dirs


@pytest.fixture()
def ref(tmp_path):
    return make_synthetic_dirs(tmp_path / "syn")[1]  # holds h3_base.parquet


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
