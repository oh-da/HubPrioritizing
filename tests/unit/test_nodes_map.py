"""``scripts/build_nodes_map.py`` on a small hand-written input folder (loaded by path)."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build_nodes_map.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("build_nodes_map", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(folder: Path, modes=("Metro", "BRT")) -> Path:
    folder.mkdir()
    pd.DataFrame(
        [  # node 1: two lines and a repeated row; node 2: positions 1 km apart
            (1, "L1 ", 180000.0, 650000.0), (1, "L1", 180000.0, 650000.0), (1, "L2", 180000.0, 650000.0),
            (2, "L1", 181000.0, 650000.0), (2, "L2", 182000.0, 650000.0),
        ],
        columns=["node", "LINE_ID", "X", "Y"],
    ).to_csv(folder / "All_nodes+lines.csv", index=False)
    pd.DataFrame(
        {"Line_ModelName": ["L1", "L2", "L2"], "Mode_Planned": [modes[0], modes[1], modes[1]],
         "Line_Name": ["קו 1", "קו 2", "קו 2א"]}
    ).to_csv(folder / "Lines_and_Planned_Mode.csv", index=False, encoding="cp1255")
    return folder


def _points(html: str) -> list:
    return json.loads(re.search(r"^const P=(.*);$", html, re.M).group(1))


def test_table_and_map(script, tmp_path):
    out = tmp_path / "out"
    assert script.main(["--input-dir", str(_write(tmp_path / "in")), "--out-dir", str(out)]) == 0

    table = pd.read_csv(out / script.CSV_NAME, encoding="utf-8-sig")
    assert list(zip(table.node, table.LINE_ID)) == [(1, "L1"), (1, "L2"), (2, "L1"), (2, "L2")]
    assert table.Line_Name.tolist()[:2] == ["קו 1", "קו 2 / קו 2א"]
    assert table.lat.between(29, 34).all() and table.lon.between(34, 36).all()

    points = _points((out / script.HTML_NAME).read_text(encoding="utf-8"))
    # node 1 is one point with two lines, node 2 keeps both positions and is flagged
    assert [(p[0], len(p[3]), p[4]) for p in points] == [(1, 2, 0), (2, 1, 1), (2, 1, 1)]


def test_line_without_a_mode_stops(script, tmp_path, capsys):
    folder = _write(tmp_path / "in")
    pd.DataFrame({"Line_ModelName": ["L1"], "Mode_Planned": ["Metro"]}).to_csv(
        folder / "Lines_and_Planned_Mode.csv", index=False)
    assert script.main(["--input-dir", str(folder), "--out-dir", str(tmp_path / "out")]) == 1
    assert "L2" in capsys.readouterr().err


def test_unknown_mode_stops(script, tmp_path, capsys):
    folder = _write(tmp_path / "in", modes=("Metro", "Hyperloop"))
    assert script.main(["--input-dir", str(folder), "--out-dir", str(tmp_path / "out")]) == 1
    assert "Hyperloop" in capsys.readouterr().err


def _write_run(folder: Path) -> Path:
    folder.mkdir()
    pd.DataFrame(  # two nodes in one cell (group 7), one far away (group 8)
        {"node": [1, 1, 2, 3], "x_itm": [180000.0, 180000.0, 180001.0, 182000.0],
         "y_itm": [650000.0] * 4, "group": [7, 7, 7, 8], "hub_id": ["Ha", "Ha", "Ha", "Hb"]}
    ).to_csv(folder / "network_nodes.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(
        {"group": [7, 8], "HubNameHE": ["מרכז", None], "HubType": ["ארצי", "Not Hub"],
         "eligible": [True, False]}
    ).to_csv(folder / "hub_groups_all.csv", index=False, encoding="utf-8-sig")
    return folder


def test_hexagon_overlay(script, tmp_path):
    out = tmp_path / "out"
    args = ["--input-dir", str(_write(tmp_path / "in")), "--out-dir", str(out)]
    assert script.main(args + ["--run-dir", str(_write_run(tmp_path / "run"))]) == 0

    html = (out / script.HTML_NAME).read_text(encoding="utf-8")
    cells = json.loads(re.search(r"^const H=(.*);$", html, re.M).group(1))
    # [ring, group, hub_id, name, type, eligible, nodes]
    assert [c[1:] for c in cells] == [[7, "Ha", "מרכז", "ארצי", 1, [1, 2]], [8, "Hb", "", "Not Hub", 0, [3]]]
    ring = cells[0][0]
    assert len(ring) == 6 and all(29 < lat < 34 and 34 < lon < 36 for lat, lon in ring)


def test_no_run_dir_no_overlay(script, tmp_path):
    out = tmp_path / "out"
    assert script.main(["--input-dir", str(_write(tmp_path / "in")), "--out-dir", str(out)]) == 0
    assert "\nconst H=[];\n" in (out / script.HTML_NAME).read_text(encoding="utf-8")


def test_run_dir_without_outputs_stops(script, tmp_path, capsys):
    args = ["--input-dir", str(_write(tmp_path / "in")), "--out-dir", str(tmp_path / "out")]
    assert script.main(args + ["--run-dir", str(tmp_path)]) == 1
    assert "network_nodes.csv" in capsys.readouterr().err
