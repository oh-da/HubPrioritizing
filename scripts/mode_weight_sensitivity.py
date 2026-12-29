"""Sensitivity of the hub ranking to the mode weights of the service criterion.

Reads the results of a finished run (``hub_prioritization_results.csv``), recomputes the
service score, its per-tier normalisation, the Monte Carlo score and ``RankByHubTypeMetro``
under alternative mode-weight sets, and reports how far the ranks move from the run's own
weights (``config.MODE_WEIGHTS``). The other four criteria are left as the run wrote them.

It then reports, per hub type, the Spearman rank correlation of each criterion with the final
score, and for the service criterion a bootstrap interval, a permutation p-value and its
correlation with the other criteria, the number of lines and the number of modes.

    python scripts/mode_weight_sensitivity.py --run-dir OUT [--out FILE.md]

The alternative sets are illustrations for the discussion in
``docs/MODE_WEIGHTS_RATIONALE_HE.md``; they are not proposals.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import MODE_WEIGHTS  # noqa: E402
from src.pipeline.postprocess import rank_by_hubtype_metro  # noqa: E402
from src.pipeline.scoring import SCORING_COLS, add_mode_score, monte_carlo, normalize_by_type  # noqa: E402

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


def _spearman(a, b) -> float:
    """Spearman rank correlation (average ranks for ties); NaN when either side is constant."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return float(pd.Series(np.asarray(a)).rank().corr(pd.Series(np.asarray(b)).rank()))


def _bootstrap_ci(a, b, n: int, rng: np.random.Generator) -> tuple[float, float]:
    """95 % percentile interval of the Spearman correlation over ``n`` resamples of the hubs."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    draws = [_spearman(a[i], b[i]) for i in rng.integers(0, len(a), size=(n, len(a)))]
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return float(low), float(high)


def _permutation_p(a, b, n: int, rng: np.random.Generator) -> float:
    """Two-sided p-value of the Spearman correlation under ``n`` random pairings."""
    ranks_a = pd.Series(np.asarray(a)).rank().to_numpy()
    ranks_b = pd.Series(np.asarray(b)).rank().to_numpy()
    observed = abs(np.corrcoef(ranks_a, ranks_b)[0, 1])
    hits = sum(abs(np.corrcoef(ranks_a, rng.permutation(ranks_b))[0, 1]) >= observed for _ in range(n))
    return (1 + hits) / (n + 1)


def criterion_spearman(
    scored: pd.DataFrame, n_boot: int = 4000, n_perm: int = 5000, seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Spearman correlation of the criteria with the final score, per hub type.

    Args:
        scored: A scored table (``rescore`` output): ``HubType``, the five ``SCORING_COLS``,
            ``Average_Simulated_Score``, the ``<mode> Lines`` columns and ``Num_Modes``.
        n_boot: Bootstrap resamples for the interval of the service criterion.
        n_perm: Permutations for its p-values.
        seed: Seed of the resampling.

    Returns:
        Two tables with one row per hub type. The first holds every criterion against the
        final score. The second is the service criterion (``score_Norm``) alone: against the
        final score with a 95 % interval and p-value, against the mean of the other four
        criteria (the service criterion is part of the final score, so the first figure is
        partly mechanical), and against each other criterion, the line count and ``Num_Modes``.
    """
    rng = np.random.default_rng(seed)
    final, service = "Average_Simulated_Score", "score_Norm"
    others = [c for c in SCORING_COLS if c != service]
    line_cols = [f"{mode} Lines" for mode in MODE_WEIGHTS if f"{mode} Lines" in scored.columns]
    by_criterion, detail = [], []
    for hub_type, g in scored[scored["HubType"] != NOT_HUB].groupby("HubType", sort=False):
        by_criterion.append(
            {"HubType": hub_type, "hubs": len(g), **{c: round(_spearman(g[c], g[final]), 2) for c in SCORING_COLS}}
        )
        rest = g[others].mean(axis=1)
        low, high = _bootstrap_ci(g[service], g[final], n_boot, rng)
        detail.append({
            "HubType": hub_type,
            "hubs": len(g),
            "vs_final": round(_spearman(g[service], g[final]), 2),
            "ci95_low": round(low, 2),
            "ci95_high": round(high, 2),
            "p_value": round(_permutation_p(g[service], g[final], n_perm, rng), 4),
            "vs_other_four": round(_spearman(g[service], rest), 2),
            "p_other_four": round(_permutation_p(g[service], rest, n_perm, rng), 4),
            **{f"vs_{c}": round(_spearman(g[service], g[c]), 2) for c in others},
            "vs_line_count": round(_spearman(g[service], g[line_cols].fillna(0).sum(axis=1)), 2),
            "vs_Num_Modes": round(_spearman(g[service], g["Num_Modes"]), 2),
        })
    return pd.DataFrame(by_criterion), pd.DataFrame(detail)


def _markdown(table: pd.DataFrame) -> str:
    header = "| " + " | ".join(table.columns) + " |\n|" + "---|" * len(table.columns) + "\n"
    body = "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in table.itertuples(index=False))
    return header + body + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", type=Path, help="write the tables as Markdown")
    parser.add_argument("--bootstrap", type=int, default=4000, help="bootstrap resamples (default 4000)")
    parser.add_argument("--permutations", type=int, default=5000, help="permutations (default 5000)")
    parser.add_argument("--seed", type=int, default=0, help="seed of the resampling (default 0)")
    args = parser.parse_args()

    results = pd.read_csv(args.run_dir / "hub_prioritization_results.csv")
    base = rescore(results, {})
    rows = [{"scenario": name, **compare(base, rescore(results, w))} for name, w in SCENARIOS.items()]
    table = pd.DataFrame(rows)
    by_criterion, service = criterion_spearman(base, args.bootstrap, args.permutations, args.seed)
    sections = [
        ("Rank movement under alternative mode weights", table),
        ("Spearman correlation of each criterion with the final score, per hub type", by_criterion),
        ("Service criterion (score_Norm): Spearman correlations, per hub type", service),
    ]
    for title, frame in sections:
        print(f"\n{title}\n{frame.to_string(index=False)}")
    if args.out:
        text = "\n".join(f"## {title}\n\n{_markdown(frame)}" for title, frame in sections)
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
