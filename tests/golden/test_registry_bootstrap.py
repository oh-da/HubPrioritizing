"""Acceptance of the network registry (design, Q12): bootstrapped from the V1.1 files and
built again, the registry gives the results today's run gives.

Allowed differences are written down, not tolerated silently:

- rows the registry cannot hold are in the bootstrap's decisions table;
- a node that sits at two places more than 150 m apart keeps one position, so the hubs that
  contain such a node may change. Nothing else may.
"""

from pathlib import Path

import pandas as pd
import pytest

from src.network_registry.bootstrap import bootstrap_registry
from src.network_registry.build import build_network, write_build
from src.network_registry.package import read_registry, write_registry
from src.network_registry.run import load_base
from src.network_registry.settings import RegistryConfig
from src.pipeline.inputs import discover_inputs, read_csv_auto, read_excel_sheets
from src.pipeline.report import RunReport
from src.pipeline.run import run_pipeline, write_outputs
from src.pipeline.settings import PipelineConfig, load_config
from src.pipeline.versioning import compare_runs

ROOT = Path(__file__).resolve().parents[2]
REAL_DIR = ROOT / "tests" / "fixtures" / "real"
REFERENCE_DIR = ROOT / "data" / "reference"
LINE_MAP = ROOT / "data" / "network" / "bootstrap" / "line_map_v1_1.csv"
NODES_FILE = REAL_DIR / "All_nodes+lines_V1.1.csv"

pytestmark = pytest.mark.skipif(not NODES_FILE.exists() or not LINE_MAP.exists(), reason="V1.1 fixture files or the line map are not present")


def _run(input_dir: Path, out_dir: Path, demand_source: str, version: str) -> Path:
    cfg = load_config(None, {"demand_source": demand_source})
    result = run_pipeline(cfg, discover_inputs(input_dir, REFERENCE_DIR), RunReport())
    write_outputs(result, out_dir, version=version)
    return out_dir


@pytest.fixture(scope="module")
def acceptance(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("registry_acceptance")
    inputs = discover_inputs(REAL_DIR, REFERENCE_DIR)
    nodes_df, _ = read_csv_auto(inputs.path("nodeslines"))
    lines_df, _ = read_csv_auto(inputs.path("lines_mode"), hebrew_columns=["Line_Name", "Line_Description"])
    line_map, _ = read_csv_auto(LINE_MAP, dtype=str, keep_default_na=False)
    base = load_base(REFERENCE_DIR)

    reg, decisions = bootstrap_registry(nodes_df, lines_df, read_excel_sheets(inputs.path("demand")), base, line_map, PipelineConfig(), RunReport(), root=tmp / "reg")
    write_registry(reg, tmp / "reg")
    build = build_network(read_registry(tmp / "reg"), base, RegistryConfig(), "V1.1r", RunReport())
    write_build(build, tmp / "in")

    run_a = _run(REAL_DIR, tmp / "A", "workbook", "V1.1")
    run_b = _run(tmp / "in", tmp / "B", "resolved", "V1.1r")
    return {"nodes": nodes_df, "lines": lines_df, "decisions": decisions, "build": build, "comparison": compare_runs(run_a, run_b), "run_a": run_a}


def test_every_v1_1_row_is_in_the_build_or_in_the_decisions(acceptance):
    nodes, lines, decisions, build = acceptance["nodes"], acceptance["lines"], acceptance["decisions"], acceptance["build"]
    built_rows = set(zip(build.nodeslines["LINE_ID"], build.nodeslines["node"].astype(int)))
    left_out_lines = set(decisions.loc[decisions.kind == "nodes_without_line_row", "line_id"])
    v11_rows = {(str(l).strip(), int(n)) for l, n in zip(nodes["LINE_ID"], nodes["node"]) if str(l).strip() not in left_out_lines}
    assert v11_rows - built_rows == set()
    assert len(build.nodeslines) == sum(1 for l in nodes["LINE_ID"] if str(l).strip() not in left_out_lines)

    built_lines = set(build.lines_mode["Line_ModelName"])
    retired = set(decisions.loc[decisions.kind == "line_without_nodes", "line_id"])
    assert set(lines["Line_ModelName"].astype(str).str.strip()) - built_lines - retired == set()
    assert built_lines & retired == set()


def test_registry_reproduces_v1_1(acceptance):
    comp, decisions = acceptance["comparison"], acceptance["decisions"]
    table = comp["table"]
    assert comp["summary"]["tier_changes"] == 0

    two_places = {int(n) for n in decisions.loc[decisions.kind == "two_positions", "node"]}
    identity = pd.read_csv(acceptance["run_a"] / "hub_identity.csv", encoding="utf-8-sig")
    allowed = {h for h, nodes in zip(identity["hub_id"], identity["nodes"]) if two_places & {int(x) for x in str(nodes).split(",") if x.strip()}}

    changed = table[table["match"].isin(["added", "removed"]) | (table["TotalScore_MC_delta"].abs() > 1e-9) | (table["TotalDemand_delta"].abs() > 1e-6)]
    changed_ids = set(changed["hub_id_a"].dropna()) | set(changed.loc[changed["match"] == "added", "hub_id_b"].dropna())
    assert changed_ids <= allowed, f"hubs changed outside the allowed set: {sorted(changed_ids - allowed)}"
    # the differences are few and all come from one node number at two places
    assert len(changed_ids) <= 2 * len(two_places)
    assert (table["match"] == "hub_id").sum() >= len(table) - len(changed_ids)

    # ranks: a hub that is not formed shifts the hubs below it, so rank numbers move; the
    # order of the unchanged hubs among themselves must not
    same = table[(table["match"] == "hub_id") & ~table["hub_id_a"].isin(changed_ids)]
    assert len(same) >= 160
    overall = same.dropna(subset=["Rank_TS_MC_a", "Rank_TS_MC_b"]).sort_values("Rank_TS_MC_a")
    assert overall["Rank_TS_MC_b"].is_monotonic_increasing
    ranked = same.dropna(subset=["RankByHubTypeMetro_a", "RankByHubTypeMetro_b"])
    for _, grp in ranked.groupby(["HubType_a", "Metro_a"]):
        assert grp.sort_values("RankByHubTypeMetro_a")["RankByHubTypeMetro_b"].is_monotonic_increasing


def test_bootstrap_reproduces_the_demand_fault_it_is_meant_to_keep(acceptance):
    """The 75 Ashdod-Ashkelon nodes inside the Tel Aviv area have no demand today; the
    bootstrap keeps that, so the correction is a recorded change of its own (plan, Task 14)."""
    build = acceptance["build"]
    missing = build.demand_resolved[build.demand_resolved["decided_by"] == "missing"]
    net = build.stations[build.stations.on_line]
    of_ashdod = set(net.loc[net.package == "ashdod_ashkelon/ta5093_ashdod", "export_node"].astype(int))   # 29 of them are also on Tel Aviv lines
    assert len(set(missing["node"].astype(int)) & of_ashdod) == 75
    assert set(build.demand_resolved["decided_by"]) == {"single", "missing"}
