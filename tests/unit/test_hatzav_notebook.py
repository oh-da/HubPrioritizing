"""The cells of ``colab/hubs_hatzav_layer.ipynb`` on a small hand-written results workbook.

The notebook is generated from ``HATZAV_CELLS`` in ``colab/build_notebook.py``. Its code cells are
plain Python, so the test runs them one after the other in one namespace, the way Jupyter does,
and overrides the settings right after step 1. The geocoder is a local HTTP server that answers
in the format of Nominatim.
"""

from __future__ import annotations

import importlib.util
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

REPO = Path(__file__).resolve().parents[2]
BUILDER = REPO / "colab" / "build_notebook.py"
DISTRICTS = REPO / "data" / "reference" / "Districts.shp"  # the default districts layer of the notebook

CELL_A, CELL_B, CELL_C = "8a2db04d6017fff", "8a2db04d6087fff", "8a2db04d60cffff"
SPEC_FIELDS = [
    "OBJECTID", "ID", "Name", "District", "Metropolin", "Authority", "AuthorityC", "X", "Y", "Address",
    "Train", "LRT", "BRT", "Bus_Termin", "Bus_statio", "Cable_car", "Metro", "Mix_using", "Park&Ride",
    "Bike_acsse", "Status", "Planner", "Plan", "Comments", "Source", "UpdateN", "D_Update",
]

# group, name, x, y, area, type, h3 cells, modes (column -> lines), bus_terminal
HUBS = [
    (30, "תחנת רכבת מרכז", 34.7973, 32.0834, "תל אביב", "ארצי", [CELL_B, CELL_A],
     {"Suburban Rail Lines": 3.5, "LRT Lines": 4, "Metro Lines": 2}, 3),
    (7, "צומת הדרום", 34.8200, 32.0500, "תל אביב", "עירוני", [CELL_C],
     {"LRT Lines": 2, "BRT Lines": 2}, 0),
    (12, "תחנת רכבת צפון", 35.0800, 32.9300, "חיפה", "מטרופוליני", ["8a2da8d5a007fff"],
     {"HighSpeed Rail Lines": 2, "Interurban Rail Lines": 2}, 0),  # two rail types: one flag only
    (19, "קרית הממשלה", 35.0000, 32.8100, "חיפה", "Not Hub", ["8a2da8d5a017fff"],
     {"Funicular Lines": 1, "BRT Lines": 1}, 1),
]
MODE_COLUMNS = ["BRT Lines", "Cable Line Lines", "Funicular Lines", "HighSpeed Rail Lines",
                "Interurban Rail Lines", "LRT Lines", "Metro Lines", "Suburban Rail Lines"]


@pytest.fixture(scope="module")
def cells():
    spec = importlib.util.spec_from_file_location("build_notebook", BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [source for kind, source in module.HATZAV_CELLS if kind == "code"]


@pytest.fixture
def workbook(tmp_path) -> Path:
    rows = []
    for group, name, x, y, area, hub_type, h3_cells, modes, terminal in HUBS:
        row = {"group": group, "x": x, "y": y, "h3_index": str(h3_cells), "area": area, "Metro": area,
               "HubType": hub_type, "HubTypeHE": hub_type, "HubNameHE": name, "bus_terminal": terminal,
               "Mode_Planned": str(sorted(m.replace(" Lines", "") for m in modes)), "Num_Modes": len(modes)}
        row.update({c: modes.get(c, 0) for c in MODE_COLUMNS})
        rows.append(row)
    path = tmp_path / "run" / "hub_prioritization_results.xlsx"
    path.parent.mkdir()
    pd.DataFrame(rows).to_excel(path, index=False, sheet_name="hubs_final_results")
    return path


@pytest.fixture
def muni_layer(tmp_path) -> Path:
    """Two authorities around the Tel Aviv hubs (WGS84, numeric codes); nothing in the north."""
    layer = gpd.GeoDataFrame(
        {"Muni_Heb": ["תל אביב-יפו", "רמת גן"], "CR_LAMAS": [5000.0, 8600.0]},
        geometry=[box(34.75, 32.07, 34.81, 32.12), box(34.81, 32.03, 34.85, 32.12)], crs="EPSG:4326")
    path = tmp_path / "is_muni.shp"
    layer.to_file(path, encoding="UTF-8")
    return path


@pytest.fixture
def geocoder(monkeypatch):
    """A local stand-in for the reverse geocoder: a street for the south, an error for the north."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = parse_qs(urlparse(self.path).query)
            calls.append((float(query["lat"][0]), self.headers["Accept-Language"], self.headers["User-Agent"]))
            if float(query["lat"][0]) > 32.5:
                self.send_response(503)
                self.end_headers()
                return
            body = json.dumps({"display_name": "x", "address": {"road": "דרך מנחם בגין", "house_number": "132", "city": "תל אביב-יפו"}})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield f"http://127.0.0.1:{server.server_port}/reverse", calls
    server.shutdown()


def run_notebook(cells, **settings) -> dict:
    namespace: dict = {}
    for number, source in enumerate(cells, 1):
        exec(compile(source, f"<hubs_hatzav_layer step {number}>", "exec"), namespace)
        if number == 1:
            unknown = set(settings) - set(namespace)
            assert not unknown, f"not a setting of step 1: {unknown}"
            namespace.update(settings)
    return namespace


def test_default_layer_follows_the_spec(cells, workbook, muni_layer, geocoder, tmp_path):
    url, calls = geocoder
    out_dir = tmp_path / "out"
    namespace = run_notebook(cells, RESULTS_XLSX=str(workbook), MUNI_LAYER=str(muni_layer), OUTPUT_FOLDER=str(out_dir),
                             DISTRICTS_LAYER=str(DISTRICTS), GEOCODER_URL=url, GEOCODER_PAUSE_S=0, DATA_MONTH="2026-11")
    assert namespace["districts_from"] == "found"

    layer = gpd.read_file(out_dir / "hubs_hatzav.shp")
    assert [c for c in layer.columns if c != "geometry"] == SPEC_FIELDS
    assert layer.crs.to_epsg() == 2039 and (layer.geom_type == "Point").all()
    assert (out_dir / "hubs_hatzav.cpg").read_text().strip() == "UTF-8"
    assert not layer.drop(columns="geometry").isna().any().any()

    by_name = layer.set_index("Name")
    # rows are in group order; ID is the running number, OBJECTID the key of the sorted H3 cells
    assert list(layer["Name"]) == ["צומת הדרום", "תחנת רכבת צפון", "קרית הממשלה", "תחנת רכבת מרכז"]
    assert list(layer["ID"]) == [1, 2, 3, 4]
    assert by_name.at["תחנת רכבת מרכז", "OBJECTID"] == f"2{CELL_A}{CELL_B}"
    assert by_name.at["צומת הדרום", "OBJECTID"] == f"1{CELL_C}"

    centre = by_name.loc["תחנת רכבת מרכז"]
    assert centre["X"] == pytest.approx(centre.geometry.x, abs=0.01) and 170_000 < centre["X"] < 190_000
    assert centre["Y"] == pytest.approx(centre.geometry.y, abs=0.01) and 650_000 < centre["Y"] < 680_000
    assert (centre["District"], centre["Metropolin"]) == ('מחוז ת"א', "תל אביב")
    assert (by_name.at["קרית הממשלה", "District"], by_name.at["קרית הממשלה", "Metropolin"]) == ("מחוז חיפה", "חיפה")
    assert by_name.at["תחנת רכבת צפון", "District"] == "מחוז צפון"  # Metropolin says חיפה
    assert (centre["Authority"], centre["AuthorityC"]) == ("תל אביב-יפו", "5000")
    assert by_name.at["צומת הדרום", "Authority"] == "רמת גן"
    assert by_name.at["תחנת רכבת צפון", "Authority"] == "-1"  # no polygon within 250 m

    flags = ["Train", "LRT", "BRT", "Bus_Termin", "Cable_car", "Metro", "Mix_using"]
    assert list(centre[flags]) == [1, 1, 0, 1, 0, 1, 1]
    assert list(by_name.loc["צומת הדרום", flags]) == [0, 1, 1, 0, 0, 0, 1]
    assert list(by_name.loc["תחנת רכבת צפון", flags]) == [1, 0, 0, 0, 0, 0, 1]  # Num_Modes = 2
    assert list(by_name.loc["קרית הממשלה", flags]) == [0, 0, 1, 1, 0, 0, 1]  # funicular has no field

    for field in ("Bus_statio", "Park&Ride", "Bike_acsse", "Status"):
        assert (layer[field] == -1).all()
    for field in ("Planner", "Plan"):
        assert (layer[field] == "-1").all()
    assert list(layer["Comments"]) == ["עירוני", "מטרופוליני", "Not Hub", "ארצי"]  # the hub type
    assert (layer["Source"] == "נתיבי איילון, חטיבת תוכנית אב").all() and (layer["UpdateN"] == layer["Source"]).all()
    assert (layer["D_Update"] == "112026").all()

    # geocoded where the service answered, "name, authority" (or the name alone) where it did not
    assert centre["Address"] == "דרך מנחם בגין 132, תל אביב-יפו"
    assert by_name.at["תחנת רכבת צפון", "Address"] == "תחנת רכבת צפון"
    assert len(calls) == 4 and all(lang == "he" and agent for _, lang, agent in calls)
    cache = pd.read_csv(out_dir / "geocode_cache.csv")
    assert len(cache) == 2

    with zipfile.ZipFile(out_dir / "hubs_hatzav_shp.zip") as z:
        assert sorted(z.namelist()) == sorted(f"hubs_hatzav{e}" for e in (".shp", ".shx", ".dbf", ".prj", ".cpg", "_fields.csv"))
    fields = pd.read_csv(out_dir / "hubs_hatzav_fields.csv")
    assert list(fields["field"]) == SPEC_FIELDS
    assert fields.set_index("field").at["Status", "rows_not_available"] == 4


def test_second_run_asks_only_for_missing_addresses(cells, workbook, geocoder, tmp_path):
    url, calls = geocoder
    settings = dict(RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), DISTRICTS_LAYER=str(DISTRICTS),
                    GEOCODER_URL=url, GEOCODER_PAUSE_S=0)
    run_notebook(cells, **settings)
    assert len(calls) == 4
    run_notebook(cells, **settings)
    assert len(calls) == 6  # the two southern hubs came from the cache


def test_alternative_settings(cells, workbook, tmp_path):
    out_dir = tmp_path / "alt"
    districts = gpd.GeoDataFrame({"MACHOZ": ["מחוז מרכז", "מחוז חיפה"]},
                                 geometry=[box(34.6, 31.9, 34.9, 32.2), box(34.9, 32.6, 35.2, 33.0)], crs="EPSG:4326")
    districts.to_file(tmp_path / "Districts.shp", encoding="UTF-8")
    run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(out_dir), GEOCODE=False,
                 DISTRICTS_LAYER=str(tmp_path / "Districts.shp"), INCLUDE_NOT_HUB=False, OBJECTID_FROM="sequence",
                 ID_FROM="group", MIX_RULE="flags", BUS_TERMINAL_MIN_CLASS=2, D_UPDATE_FORMAT="MM.YYYY",
                 DATA_MONTH="2026-03", COMMENTS_COLUMN="", LAYER_NAME="hubs_alt", WRITE_H3_POLYGONS=True)

    layer = gpd.read_file(out_dir / "hubs_alt.shp").set_index("Name")
    assert len(layer) == 3 and "קרית הממשלה" not in layer.index  # the Not Hub row is dropped
    assert list(layer["OBJECTID"]) == [1, 2, 3] and list(layer["ID"]) == [7, 12, 30]
    assert layer.at["תחנת רכבת מרכז", "District"] == "מחוז מרכז" and layer.at["תחנת רכבת צפון", "District"] == "מחוז חיפה"
    assert layer.at["תחנת רכבת מרכז", "Metropolin"] == "תל אביב"
    assert layer.at["תחנת רכבת צפון", "Mix_using"] == 0  # one flag only (Train)
    assert layer.at["תחנת רכבת מרכז", "Mix_using"] == 1
    assert (layer["D_Update"] == "03.2026").all()
    assert (layer["Comments"] == "-1").all()  # Comments not in use
    assert (layer["Authority"] == "-1").all()
    assert layer.at["צומת הדרום", "Address"] == "צומת הדרום"

    polygons = gpd.read_file(out_dir / "hubs_alt_h3poly.shp")
    assert len(polygons) == 3 and polygons.crs.to_epsg() == 2039
    assert set(polygons.geom_type) <= {"Polygon", "MultiPolygon"}
    assert 10_000 < polygons.area.min() and polygons.area.max() < 50_000


def test_blank_districts_layer_falls_back_to_the_area_column(cells, workbook, tmp_path):
    run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False, DISTRICTS_LAYER="")
    layer = gpd.read_file(tmp_path / "out" / "hubs_hatzav.shp")
    assert (layer["District"] == layer["Metropolin"]).all() and set(layer["District"]) == {"תל אביב", "חיפה"}


@pytest.mark.parametrize("code_page, cpg, zipped", [
    ("UTF-8", False, False),   # the user's Districts.shp: UTF-8 text, the .cpg did not come along
    ("cp1255", False, False),  # the user's is_mun.shp: Windows-1255 text and no .cpg
    ("cp1255", True, False),
    ("cp1255", False, True),
    ("UTF-8", "CP1255", False),  # a .cpg that names the wrong code page
])
def test_hebrew_of_the_input_layers_is_read_whatever_their_code_page(cells, workbook, tmp_path, capsys, code_page, cpg, zipped):
    """Without a .cpg GDAL reads shapefile text as Latin-1: 'מחוז' came out as '×\x9e×...' or 'îçåæ'."""
    src = tmp_path / "layers"
    src.mkdir()
    districts = gpd.GeoDataFrame({"MACHOZ": ["מחוז מרכז", "מחוז חיפה"]},
                                 geometry=[box(34.6, 31.9, 34.9, 32.2), box(34.9, 32.6, 35.2, 33.0)], crs="EPSG:4326")
    muni = gpd.GeoDataFrame({"municipaln": ["תל אביב-יפו", "רמת גן"], "municipalc": ["5000", "8600"]},
                            geometry=[box(34.75, 32.07, 34.81, 32.12), box(34.81, 32.03, 34.85, 32.12)], crs="EPSG:4326")
    for layer, name in ((districts, "Districts"), (muni, "is_mun")):
        layer.to_file(src / f"{name}.shp", encoding=code_page)
        if cpg is False:
            (src / f"{name}.cpg").unlink()
        elif cpg is not True:
            (src / f"{name}.cpg").write_text(cpg)
    muni_path = src / "is_mun.shp"
    if zipped:
        muni_path = tmp_path / "is_mun.zip"
        with zipfile.ZipFile(muni_path, "w") as z:
            for part in src.glob("is_mun.*"):
                z.write(part, part.name)

    run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False,
                 DISTRICTS_LAYER=str(src / "Districts.shp"), MUNI_LAYER=str(muni_path),
                 MUNI_NAME_FIELD="municipaln", MUNI_CODE_FIELD="municipalc")

    layer = gpd.read_file(tmp_path / "out" / "hubs_hatzav.shp").set_index("Name")
    assert layer.at["תחנת רכבת מרכז", "District"] == "מחוז מרכז" and layer.at["תחנת רכבת צפון", "District"] == "מחוז חיפה"
    assert (layer.at["תחנת רכבת מרכז", "Authority"], layer.at["תחנת רכבת מרכז", "AuthorityC"]) == ("תל אביב-יפו", "5000")
    assert layer.at["צומת הדרום", "Authority"] == "רמת גן"
    printed = capsys.readouterr().out
    wanted = "utf-8" if code_page == "UTF-8" else "cp1255"
    assert f"Districts.shp: text read as {wanted}" in printed and f"{muni_path.name}: text read as {wanted}" in printed


@pytest.fixture
def github(monkeypatch):
    """A local stand-in for the GitHub contents API that serves the files of this checkout."""
    state = {"requests": [], "private": False}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            prefix = "/repos/oh-da/HubPrioritizing/contents/"
            token = self.headers.get("Authorization")
            state["requests"].append((url.path, parse_qs(url.query).get("ref"), self.headers.get("Accept"), token))
            path = REPO / url.path[len(prefix):] if url.path.startswith(prefix) else None
            if path is None or not path.is_file() or (state["private"] and token != "Bearer secret"):
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(path.read_bytes())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    state["url"] = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()


@pytest.mark.parametrize("private", [False, True])
def test_default_districts_layer_is_taken_from_github_when_not_on_disk(cells, workbook, github, tmp_path, monkeypatch, private):
    github["private"] = private
    monkeypatch.chdir(tmp_path)  # not a checkout: data/reference/Districts.shp is not here
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "secret")
    out_dir = tmp_path / "out"
    settings = dict(RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(out_dir), GEOCODE=False, GITHUB_API=github["url"])
    namespace = run_notebook(cells, **settings)

    assert namespace["districts_from"] == "downloaded from oh-da/HubPrioritizing, branch main"
    assert (out_dir / "reference" / "Districts.shp").read_bytes() == DISTRICTS.read_bytes()
    assert all(ref == ["main"] and accept == "application/vnd.github.raw" for _, ref, accept, _ in github["requests"])
    layer = gpd.read_file(out_dir / "hubs_hatzav.shp").set_index("Name")
    assert layer.at["תחנת רכבת מרכז", "District"] == 'מחוז ת"א'

    asked = len(github["requests"])
    assert run_notebook(cells, **settings)["districts_from"] == "found"  # the saved copy is used
    assert len(github["requests"]) == asked


def test_stops_when_the_districts_layer_cannot_be_had(cells, workbook, github, tmp_path, monkeypatch):
    github["private"] = True
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "")  # no token given
    with pytest.raises(SystemExit, match="leave DISTRICTS_LAYER blank"):
        run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False, GITHUB_API=github["url"])
    with pytest.raises(SystemExit, match="districts layer not found"):
        run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False, DISTRICTS_LAYER="my/Districts.shp")


def test_h3_key_decodes_back_to_the_cells(cells, workbook, tmp_path):
    namespace = run_notebook(cells, RESULTS_XLSX=str(workbook), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False, DISTRICTS_LAYER="")
    key, decode = namespace["h3_key"], namespace["h3_key_cells"]
    twelve = [f"8a2db04d6{n:03x}fff" for n in range(12)]
    assert key(twelve).startswith("128a2db04d6000fff") and decode(key(twelve)) == twelve
    assert decode(f"1{CELL_A}") == [CELL_A]
    with pytest.raises(ValueError):
        decode(f"3{CELL_A}{CELL_B}")


def test_stops_on_a_workbook_that_is_not_a_results_file(cells, tmp_path):
    path = tmp_path / "other.xlsx"
    pd.DataFrame({"group": [1], "x": [34.8], "y": [32.0]}).to_excel(path, index=False)
    with pytest.raises(SystemExit, match="no column"):
        run_notebook(cells, RESULTS_XLSX=str(path), OUTPUT_FOLDER=str(tmp_path / "out"), GEOCODE=False, DISTRICTS_LAYER="")


def test_notebook_file_is_in_step_with_the_builder(cells):
    notebook = json.loads((REPO / "colab" / "hubs_hatzav_layer.ipynb").read_text(encoding="utf-8"))
    on_disk = [c["source"] if isinstance(c["source"], str) else "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
    assert on_disk == cells, "run `python colab/build_notebook.py` after editing HATZAV_CELLS"
