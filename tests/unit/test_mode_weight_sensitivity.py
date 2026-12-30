"""scripts/mode_weight_sensitivity.py: rescoring a results table under other mode weights."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "mode_weight_sensitivity.py"


def _load():
    spec = importlib.util.spec_from_file_location("mode_weight_sensitivity", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _results() -> pd.DataFrame:
    rows = [
        # group, BRT, LRT, Metro, modes
        (1, 6, 0, 1, 2),
        (2, 0, 4, 1, 2),
        (3, 2, 2, 0, 2),
        (4, 0, 2, 2, 2),
    ]
    df = pd.DataFrame(rows, columns=["group", "BRT Lines", "LRT Lines", "Metro Lines", "Num_Modes"])
    df["HubType"] = "מטרופוליני"
    df["Metro"] = "תל אביב"
    for col in ("RegionLocation_Norm", "TotalDemand_Norm", "PopEmp_Score_Norm", "bus_terminal_Norm"):
        df[col] = 5.0
    return df


def test_no_override_is_the_baseline():
    mod = _load()
    base = mod.rescore(_results(), {})
    stats = mod.compare(base, mod.rescore(_results(), {}))
    assert stats["unchanged"] == stats["hubs"] == 4
    assert stats["max_shift"] == 0
    # (sqrt(6) BRT x 5 + sqrt(1) Metro x 6), +10 % for the second mode
    assert base.loc[base["group"] == 1, "score"].iloc[0] == pytest.approx((6**0.5 * 5 + 6) * 1.1)


def test_equal_weights_change_the_order():
    mod = _load()
    base = mod.rescore(_results(), {})
    alt = mod.rescore(_results(), {"BRT": 1, "LRT": 10})
    assert base.set_index("group")["RankByHubTypeMetro"][1] == 1
    assert alt.set_index("group")["RankByHubTypeMetro"][2] == 1
    assert mod.compare(base, alt)["max_shift"] >= 1


def test_criterion_spearman_per_hub_type():
    mod = _load()
    df = _results()
    df["TotalDemand_Norm"] = [1.0, 4.0, 2.0, 9.0]
    scored = mod.rescore(df, {})
    by_criterion, service = mod.criterion_spearman(scored, n_boot=50, n_perm=50, seed=1)
    assert list(by_criterion["HubType"]) == ["מטרופוליני"] and by_criterion["hubs"].iloc[0] == 4
    # the final score is a weighted sum of the criteria, and only two of them vary here
    assert by_criterion["TotalDemand_Norm"].iloc[0] > 0
    row = service.iloc[0]
    assert -1 <= row["ci95_low"] <= row["ci95_high"] <= 1
    assert 0 < row["p_value"] <= 1
    # service raw scores 33, 28.6, 19.8, 24.2 against 7, 5, 4, 4 lines
    assert row["vs_line_count"] == round(mod._spearman([33, 28.6, 19.8, 24.2], [7, 5, 4, 4]), 2)
    again = mod.criterion_spearman(scored, n_boot=50, n_perm=50, seed=1)[1]
    assert again.equals(service)
