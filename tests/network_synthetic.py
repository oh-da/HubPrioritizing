"""A small synthetic network registry shared by the ``test_registry_*`` unit tests.

Written with plain pandas / yaml, independently of ``src.network_registry``, so the tests
exercise the readers against files a person could have typed.

Content (see the plan, Task 1):

- ``alpha/m1`` (numbering ``fam1``): line ``A1`` LRT over nodes 101, 102, 103 and a
  demand-only node 900 of system ``rail``.
- ``beta/m1b`` (numbering ``fam1``): line ``B1`` BRT over nodes 103 (same place as alpha's)
  and 201.
- ``national/rail`` (numbering ``rail``): line ``R1`` Suburban Rail over 7001, 7002.
- station ``S000001`` links ``national/rail:7001`` with ``alpha/m1:900``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

ENC = "utf-8-sig"
HEBREW_STATION = "תחנת בדיקה"


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    """Write ``rows`` as a UTF-8-BOM CSV with exactly ``columns``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding=ENC)


def read_csv(path: Path) -> pd.DataFrame:
    """Read a registry CSV as text (for tests that edit a table and write it back)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=ENC)


def edit_csv(path: Path, fn) -> None:
    """Apply ``fn(df) -> df`` to a registry CSV in place."""
    df = fn(read_csv(path))
    df.to_csv(path, index=False, encoding=ENC)


LINES = ["line_id", "system", "mode_planned", "line_name", "line_description", "status", "delivery"]
NODES = ["node", "X", "Y", "name", "system", "delivery"]
LINE_NODES = ["line_id", "seq", "node", "is_stop"]
NODE_DEMAND = ["node", "total_demand", "total_transfers", "boardings", "alightings", "delivery"]


def _package(root: Path, space: str, source: str, numbering: str, lines, nodes, line_nodes, demand) -> None:
    d = root / "packages" / space / source
    d.mkdir(parents=True, exist_ok=True)
    meta = {
        "space": space,
        "source": source,
        "model": f"model of {source}",
        "numbering": numbering,
        "columns": {},
        "deliveries": [{"id": "d0", "date": "2026-01-01", "sender": "test", "files": [], "lines": [], "notes": ""}],
    }
    (d / "package.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True, sort_keys=False), encoding="utf-8")
    write_csv(d / "lines.csv", [dict(zip(LINES, r)) for r in lines], LINES)
    write_csv(d / "nodes.csv", [dict(zip(NODES, r)) for r in nodes], NODES)
    write_csv(d / "line_nodes.csv", [dict(zip(LINE_NODES, r)) for r in line_nodes], LINE_NODES)
    write_csv(d / "node_demand.csv", [dict(zip(NODE_DEMAND, r)) for r in demand], NODE_DEMAND)


def make_registry(root: Path) -> Path:
    """Write the synthetic registry under ``root`` and return ``root``."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    _package(
        root, "alpha", "m1", "fam1",
        lines=[("A1", "alpha", "LRT", "קו א", "Alpha line", "active", "d0")],
        nodes=[
            (101, 180000, 660000, "A-101", "", "d0"),
            (102, 181000, 660000, "A-102", "", "d0"),
            (103, 182000, 660000, "A-103", "", "d0"),
            (900, 190000, 670000, HEBREW_STATION, "rail", "d0"),
        ],
        line_nodes=[("A1", 1, 101, 1), ("A1", 2, 102, 1), ("A1", 3, 103, 1)],
        demand=[(101, 1000, 100, "", "", "d0"), (102, 2000, "", "", "", "d0"), (103, 300, "", "", "", "d0"), (900, 5000, 500, "", "", "d0")],
    )
    _package(
        root, "beta", "m1b", "fam1",
        lines=[("B1", "beta", "BRT", "קו ב", "Beta line", "active", "d0")],
        nodes=[(103, 182000, 660000, "B-103", "", "d0"), (201, 183000, 660000, "B-201", "", "d0")],
        line_nodes=[("B1", 1, 103, 1), ("B1", 2, 201, 1)],
        demand=[(103, 700, "", "", "", "d0"), (201, 50, "", "", "", "d0")],
    )
    _package(
        root, "national", "rail", "rail",
        lines=[("R1", "rail", "Suburban Rail", "רכבת", "Rail line", "active", "d0")],
        nodes=[(7001, 190050, 670000, "R-7001", "", "d0"), (7002, 200000, 680000, "R-7002", "", "d0")],
        line_nodes=[("R1", 1, 7001, 1), ("R1", 2, 7002, 1)],
        demand=[(7001, 8000, 800, "", "", "d0"), (7002, 400, "", "", "", "d0")],
    )
    write_csv(
        root / "spaces.csv",
        [{"space": "alpha", "area_label": "Alpha", "name_he": "אלפא"}, {"space": "beta", "area_label": "Beta", "name_he": "ביתא"},
         {"space": "national", "area_label": "National", "name_he": "ארצי"}],
        ["space", "area_label", "name_he"],
    )
    write_csv(
        root / "systems.csv",
        [{"system": "alpha", "name": "Alpha", "network_package": "alpha/m1"}, {"system": "beta", "name": "Beta", "network_package": "beta/m1b"},
         {"system": "rail", "name": "Rail", "network_package": "national/rail"}],
        ["system", "name", "network_package"],
    )
    links = ["station_id", "space", "source", "node", "status", "distance_m", "same_number", "notes"]
    write_csv(
        root / "station_links.csv",
        [dict(zip(links, ("S000001", "national", "rail", 7001, "confirmed", 50, "no", ""))),
         dict(zip(links, ("S000001", "alpha", "m1", 900, "confirmed", 50, "no", "")))],
        links,
    )
    rules = ["system", "station_area", "prefer", "notes"]
    write_csv(
        root / "demand_rules.csv",
        [dict(zip(rules, r)) for r in (
            ("alpha", "*", "alpha/m1", ""), ("beta", "*", "alpha/m1", ""),
            ("rail", "AreaX", "alpha/m1;national/rail", "metropolitan model inside AreaX"), ("rail", "*", "national/rail", ""),
        )],
        rules,
    )
    write_csv(root / "demand_overrides.csv", [], ["space", "source", "node", "use_package", "notes"])
    write_csv(root / "node_aliases.csv", [], ["space", "source", "node", "export_node", "notes"])
    write_csv(root / "line_aliases.csv", [], ["space", "source", "line_id", "export_id", "notes"])
    return root
