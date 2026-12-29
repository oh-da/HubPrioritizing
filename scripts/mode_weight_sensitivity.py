"""Sensitivity of the hub ranking to the mode weights of the service criterion.

Reads the results of a finished run (``hub_prioritization_results.csv``), recomputes the
service score, its per-tier normalisation, the Monte Carlo score and ``RankByHubTypeMetro``
under alternative mode-weight sets, and reports how far the ranks move from the run's own
weights (``config.MODE_WEIGHTS``). The other four criteria are left as the run wrote them.

    python scripts/mode_weight_sensitivity.py --run-dir OUT [--out FILE.md]

The alternative sets are illustrations for the discussion in
``docs/MODE_WEIGHTS_RATIONALE_HE.md``; they are not proposals.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import MODE_WEIGHTS  # noqa: E402
from src.pipeline.postprocess import rank_by_hubtype_metro  # noqa: E402
from src.pipeline.scoring import add_mode_score, monte_carlo, normalize_by_type  # noqa: E402

NOT_HUB = "Not Hub"

# Indicative line capacities (thousand passengers per hour per direction) used only to show
# what "weights proportional to capacity" would do; see the sources in the rationale document.
CAPACITY_KPPHPD = {
    "Funicular": 2, "Cable Line": 3, "BRT": 5, "LRT": 12, "Metro": 40,
    "Suburban Rail": 20, "Interurban Rail": 20, "HighSpeed Rail": 20,
}

SCENARIOS: dict[str, dict[str, float]] = {
    "BRT = LRT = Cable = 4": {"BRT": 4, "LRT": 4, "Cable Line": 4},
    "BRT = LRT = Cable = Funicular = 5": {"BRT": 5, "LRT": 5, "Cable Line": 5, "Funicular": 5},
    "Proportional to capacity": CAPACITY_KPPHPD,
    "All modes = 1 (line count only)": {mode: 1 for mode in MODE_WEIGHTS},
}


def rescore(results: pd.DataFrame, overrides: dict[str, float]) -> pd.DataFrame:
    """Score and rank ``results`` with ``MODE_WEIGHTS`` updated by ``overrides``."""
    weights = {**MODE_WEIGHTS, **overrides}
    out = add_mode_score(results, weights)
    out["score_Norm"] = normalize_by_type(out, "score")
    out = monte_carlo(out)
    out["TotalScore_MC"] = out["Average_Simulated_Score"]
    out["RankByHubTypeMetro"] = rank_by_hubtype_metro(out)
    return out


def compare(base: pd.DataFrame, alt: pd.DataFrame) -> dict[str, float]:
    """Rank movement of the scored hubs between two scorings of the same table."""
    hubs = base["HubType"] != NOT_HUB
    shift = (alt["RankByHubTypeMetro"] - base["RankByHubTypeMetro"])[hubs].abs()
    rho = min(
        base.loc[base["HubType"] == t, "Average_Simulated_Score"].rank().corr(
            alt.loc[alt["HubType"] == t, "Average_Simulated_Score"].rank()
        )
        for t in base.loc[hubs, "HubType"].unique()
    )
    return {
        "hubs": int(hubs.sum()),
        "unchanged": int((shift == 0).sum()),
        "within_1": int((shift <= 1).sum()),
        "max_shift": int(shift.max()),
        "mean_shift": round(float(shift.mean()), 2),
        "min_spearman_by_tier": round(float(rho), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", type=Path, help="write the table as Markdown")
    args = parser.parse_args()

    results = pd.read_csv(args.run_dir / "hub_prioritization_results.csv")
    base = rescore(results, {})
    rows = [{"scenario": name, **compare(base, rescore(results, w))} for name, w in SCENARIOS.items()]
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    if args.out:
        header = "| " + " | ".join(table.columns) + " |\n|" + "---|" * len(table.columns) + "\n"
        body = "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in table.itertuples(index=False))
        args.out.write_text(header + body + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
