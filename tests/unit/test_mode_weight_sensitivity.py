"""scripts/mode_weight_sensitivity.py: rescoring a results table under other mode weights."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd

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
    # 6 BRT x 4 + 1 Metro x 6 = 30, +10 % for the second mode
    assert base.loc[base["group"] == 1, "score"].iloc[0] == 33.0


def test_equal_weights_change_the_order():
    mod = _load()
    base = mod.rescore(_results(), {})
    alt = mod.rescore(_results(), {"BRT": 1, "LRT": 10})
    assert base.set_index("group")["RankByHubTypeMetro"][1] == 1
    assert alt.set_index("group")["RankByHubTypeMetro"][2] == 1
    assert mod.compare(base, alt)["max_shift"] >= 1
