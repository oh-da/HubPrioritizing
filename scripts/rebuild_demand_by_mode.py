#!/usr/bin/env python3
"""Rewrite a run's hub_demand_by_mode.xlsx with the current rules, without a new run.

The workbook's Nodes sheet holds every node's allotted demand, so the current rules (today:
every rail mode reported as one 'Rail' mode) can be applied to it and the hub tables
rebuilt. Hub totals are unchanged.

Usage:
    python scripts/rebuild_demand_by_mode.py OUT/hub_demand_by_mode.xlsx [--out NEW.xlsx] [--split lines|even] [--rail all|station|split]

Without --out the workbook is rewritten in place.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.pipeline.demand_by_mode import rebuild_demand_by_mode_xlsx  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx", help="hub_demand_by_mode.xlsx of a run")
    ap.add_argument("--out", help="where to write (default: rewrite the input)")
    ap.add_argument("--split", choices=("lines", "even"), help="split rule for shared nodes (default: the one the workbook records)")
    ap.add_argument("--rail", choices=("all", "station", "split"), default="all",
                    help="rail modes as one 'Rail' mode (all, default), only at stations served by several (station), or apart (split)")
    args = ap.parse_args()
    out = Path(args.out or args.xlsx)
    wide, long = rebuild_demand_by_mode_xlsx(args.xlsx, out, args.split, rail=args.rail)
    off = wide[wide["Check_Diff"].abs() > 0.5]
    modes = [c.removeprefix("Demand_") for c in wide.columns if c.startswith("Demand_") and c not in ("Demand_ModesSum", "Demand_SharedNodes")]
    print(f"✓ {len(wide)} hubs written: {out}")
    print(f"  modes: {', '.join(modes)}")
    print(f"  demand at shared nodes: {wide['Demand_SharedNodes'].sum():,.0f} of {wide['TotalDemand'].sum():,.0f}")
    if len(off):
        print(f"  WARNING: {len(off)} hubs whose modes do not add up to TotalDemand: {off['group'].tolist()[:20]}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
