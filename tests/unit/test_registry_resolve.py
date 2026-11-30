"""One demand value per station: single candidate, override, rule; never a sum."""

import pandas as pd

from src.network_registry.package import read_registry
from src.network_registry.resolve import demand_candidates, resolve_demand
from src.network_registry.settings import RegistryConfig
from src.network_registry.stations import form_stations
from src.pipeline.report import RunReport
from tests.network_synthetic import edit_csv, make_registry, read_csv, write_csv

OVERRIDES = ["space", "source", "node", "use_package", "notes"]


def run(root, areas=None, cfg=RegistryConfig(), report=None):
    reg = read_registry(root)
    st = form_stations(reg, cfg)
    ids = st.loc[st.on_line, "station_id"].unique()
    ar = pd.Series(areas or {}, dtype=object).reindex(ids).fillna("Unknown")
    return resolve_demand(demand_candidates(reg, st), st, ar, reg.demand_rules, reg.demand_overrides, cfg, report)


def by_station(resolved):
    return resolved.set_index("station_id")


def drop_rules(root, systems):
    edit_csv(root / "demand_rules.csv", lambda df: df[~df.system.isin(systems)])


def test_candidates_one_row_per_station_and_package(tmp_path):
    reg = read_registry(make_registry(tmp_path))
    st = form_stations(reg, RegistryConfig())
    c = demand_candidates(reg, st)
    got = {(r.station_id, r.package): r.total_demand for r in c.itertuples()}
    assert got[("alpha/m1:103", "alpha/m1")] == 300.0 and got[("alpha/m1:103", "beta/m1b")] == 700.0
    assert got[("S000001", "alpha/m1")] == 5000.0 and got[("S000001", "national/rail")] == 8000.0
    assert c.loc[(c.station_id == "alpha/m1:102"), "total_transfers"].item() == 0.0


def test_single_candidate(tmp_path):
    r, _, problems = run(make_registry(tmp_path))
    assert problems == []
    assert by_station(r).loc["alpha/m1:101", ["package", "total_demand", "total_transfers", "n_candidates", "decided_by"]].tolist() == ["alpha/m1", 1000.0, 100.0, 1, "single"]


def test_one_row_per_station_with_a_network_node(tmp_path):
    r, _, _ = run(make_registry(tmp_path))
    assert sorted(r.station_id) == ["S000001", "alpha/m1:101", "alpha/m1:102", "alpha/m1:103", "beta/m1b:201", "national/rail:7002"]


def test_candidates_are_never_summed(tmp_path):
    r, cand, _ = run(make_registry(tmp_path))
    row = by_station(r).loc["alpha/m1:103"]
    assert (row.total_demand, row.package, row.decided_by, row.n_candidates) == (300.0, "alpha/m1", "rule", 2)
    chosen = cand[cand.station_id == "alpha/m1:103"].set_index("package").chosen
    assert chosen["alpha/m1"] and not chosen["beta/m1b"]


def test_exact_area_rule_beats_star(tmp_path):
    r, _, _ = run(make_registry(tmp_path), areas={"S000001": "AreaX"})
    assert by_station(r).loc["S000001", ["package", "total_demand", "decided_by"]].tolist() == ["alpha/m1", 5000.0, "rule"]


def test_unknown_area_uses_star_rule(tmp_path):
    r, _, problems = run(make_registry(tmp_path))
    assert problems == []
    assert by_station(r).loc["S000001", ["package", "total_demand"]].tolist() == ["national/rail", 8000.0]


def test_rule_skips_a_preferred_package_that_is_not_a_candidate(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "demand_rules.csv", lambda df: df.assign(prefer=df.prefer.replace("alpha/m1;national/rail", "beta/m1b; national/rail")))
    r, _, problems = run(root, areas={"S000001": "AreaX"})
    assert problems == [] and by_station(r).loc["S000001", "package"] == "national/rail"


def test_override_beats_rule(tmp_path):
    root = make_registry(tmp_path)
    write_csv(root / "demand_overrides.csv", [dict(zip(OVERRIDES, ("national", "rail", 7001, "national/rail", "planner")))], OVERRIDES)
    r, _, problems = run(root, areas={"S000001": "AreaX"})
    assert problems == []
    assert by_station(r).loc["S000001", ["package", "total_demand", "decided_by"]].tolist() == ["national/rail", 8000.0, "override"]


def test_override_to_non_candidate_is_a_problem(tmp_path):
    root = make_registry(tmp_path)
    write_csv(root / "demand_overrides.csv", [dict(zip(OVERRIDES, ("national", "rail", 7001, "beta/m1b", "")))], OVERRIDES)
    _, _, problems = run(root)
    assert len(problems) == 1 and "S000001" in problems[0] and "beta/m1b" in problems[0]


def test_no_rule_is_a_problem_listing_candidates(tmp_path):
    root = make_registry(tmp_path)
    drop_rules(root, ["alpha", "beta"])
    r, _, problems = run(root)
    assert len(problems) == 1
    assert all(s in problems[0] for s in ("alpha/m1:103", "alpha/m1", "beta/m1b", "300", "700"))
    assert "alpha/m1:103" not in set(r.station_id[r.decided_by != "undecided"])


def test_two_systems_disagreeing_is_a_problem(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "demand_rules.csv", lambda df: df.assign(prefer=df.prefer.where(df.system != "beta", "beta/m1b")))
    _, _, problems = run(root)
    assert len(problems) == 1 and "alpha/m1:103" in problems[0] and "override" in problems[0]


def test_equal_values_need_no_rule(tmp_path):
    root = make_registry(tmp_path)
    drop_rules(root, ["alpha", "beta"])
    edit_csv(root / "packages/beta/m1b/node_demand.csv", lambda df: df.assign(total_demand=df.total_demand.where(df.node != "103", "300.2")))
    r, _, problems = run(root)
    assert problems == []
    assert by_station(r).loc["alpha/m1:103", ["package", "total_demand", "decided_by"]].tolist() == ["alpha/m1", 300.0, "single"]


def test_missing_candidate_gives_zero_and_missing(tmp_path):
    root = make_registry(tmp_path)
    edit_csv(root / "packages/beta/m1b/node_demand.csv", lambda df: df[df.node != "201"])
    r, _, problems = run(root)
    assert problems == []
    assert by_station(r).loc["beta/m1b:201", ["package", "total_demand", "n_candidates", "decided_by"]].tolist() == ["", 0.0, 0, "missing"]


def test_ratio_warning_names_winner(tmp_path):
    def warnings(ratio):
        report = RunReport()
        run(make_registry(tmp_path / str(ratio)), cfg=RegistryConfig(demand_ratio_warn=ratio), report=report)
        return [e.message for e in report.warnings]

    assert not any("S000001" in m for m in warnings(3.0))            # 8000 / 5000 = 1.6
    hit = [m for m in warnings(1.5) if "S000001" in m]
    assert len(hit) == 1 and "national/rail" in hit[0]


def test_override_to_non_candidate_is_a_problem_even_with_one_candidate(tmp_path):
    root = make_registry(tmp_path)
    write_csv(root / "demand_overrides.csv", [dict(zip(OVERRIDES, ("alpha", "m1", 101, "national/rail", "typo")))], OVERRIDES)
    r, _, problems = run(root)
    assert len(problems) == 1 and "alpha/m1:101" in problems[0] and "national/rail" in problems[0]
    assert by_station(r).loc["alpha/m1:101", "decided_by"] == "undecided"


def test_valid_override_on_a_single_candidate_is_recorded_as_override(tmp_path):
    root = make_registry(tmp_path)
    write_csv(root / "demand_overrides.csv", [dict(zip(OVERRIDES, ("alpha", "m1", 101, "alpha/m1", "")))], OVERRIDES)
    r, _, problems = run(root)
    assert problems == [] and by_station(r).loc["alpha/m1:101", ["total_demand", "decided_by"]].tolist() == [1000.0, "override"]
