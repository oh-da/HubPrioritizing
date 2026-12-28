"""Map of every network node with its line names and planned mode, from the run inputs.

    python scripts/build_nodes_map.py --input-dir DIR --out-dir OUT [--run-dir RUN]

Reads the node x line file and ``Lines_and_Planned_Mode_*.csv`` of ``--input-dir`` (plus the
Hebrew line names and name corrections when present); no pipeline run is needed. Writes to
``--out-dir``:

* ``nodes_map.html``: one Leaflet page, a point per node, mode filter and search; the page
  loads Leaflet and the OpenStreetMap tiles from the internet;
* ``nodes_lines_modes.csv``: one row per node x line with mode, names and position (UTF-8 BOM).

A node whose rows are more than ``--tolerance-m`` apart is drawn at each of its positions
with a black ring. The page has a straight-line measuring tool: click to add points (a click on
a node snaps to it), with the length of each segment and the total.

``--run-dir`` (the output folder of ``hubs run``) adds an overlay of the H3 hexagons that hold
nodes, with the group and hub id of each as tooltip. It reads ``network_nodes.csv`` and
``hub_groups_all.csv``, so the numbers are those of that run.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

import geopandas as gpd
import h3
import pandas as pd
from pyproj import Transformer

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.compare.map_assets import LEAFLET_CSS, LEAFLET_JS  # noqa: E402
from src.config import H3_RESOLUTION  # noqa: E402
from src.pipeline.inputs import discover_inputs, read_csv_auto  # noqa: E402

HTML_NAME = "nodes_map.html"
CSV_NAME = "nodes_lines_modes.csv"
TOLERANCE_M = 150.0
# legend groups, heaviest first: (label, colour, planned modes)
MODE_GROUPS = (
    ("Rail", "#ec4647", ("HighSpeed Rail", "Interurban Rail", "Suburban Rail")),
    ("Metro", "#008a17", ("Metro",)),
    ("LRT", "#f2a600", ("LRT",)),
    ("BRT", "#257de0", ("BRT",)),
    ("Cable / Funicular", "#52514e", ("Cable Line", "Funicular")),
)
TEXT_COLUMNS = ("Mode_Planned", "Line_Name", "Line_Description", "Area")
TABLE_COLUMNS = ["node", "LINE_ID", "Line_Name", "display_name", "Line_Description",
                 "Mode_Planned", "Area", "X", "Y", "lat", "lon"]

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<link rel="stylesheet" href="__CSS__"><script src="__JS__"></script>
<style>
html,body,#map{height:100%;margin:0;font:13px system-ui,sans-serif;color:#1a1a19}
#panel{position:absolute;z-index:1000;top:10px;right:10px;width:250px;background:#fcfcfb;border:1px solid #ddd;border-radius:8px;padding:10px 12px;box-shadow:0 2px 8px #0002}
#panel label[hidden]{display:none}#tools{display:flex;gap:6px;margin:8px 0}#tools button{padding:4px 8px;cursor:pointer}
#measure[aria-pressed=true]{background:#0b0b0b;color:#fff}#dist{margin-bottom:6px}
.seg{background:#fff;border:1px solid #0b0b0b;border-radius:4px;padding:1px 5px;font-weight:600;white-space:nowrap}
#panel h1{font-size:14px;margin:0 0 6px}label{display:flex;gap:6px;align-items:center;margin:3px 0}
i{width:10px;height:10px;border-radius:50%;display:inline-block}input[type=search]{width:100%;box-sizing:border-box;margin-top:8px;padding:5px}
.muted{color:#6b6a66;font-size:12px}.pop{max-height:240px;overflow:auto;min-width:220px}.pop div{margin-top:6px}
</style></head><body><div id="map"></div>
<div id="panel"><h1>__TITLE__</h1><div id="modes"></div><label id="hexrow"><input type="checkbox" id="hex" checked>H3 hexagons (group, hub id)</label>
<input type="search" id="q" placeholder="node number, line ID or name"><div class="muted" id="count"></div>
<div id="tools"><button id="measure" aria-pressed="false">Measure distance</button><button id="undo" hidden>Undo</button><button id="clear" hidden>Clear</button></div>
<div id="dist" hidden></div>
<div class="muted">Larger dot: 2 or more lines. Black ring: node has conflicting coordinates. Colour: heaviest selected mode at the node.</div></div>
<script>
const P=__DATA__;
const H=__HEXES__;
const G=__GROUPS__;
const gi=m=>G.findIndex(g=>g[2].includes(m));
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const map=L.map("map",{preferCanvas:true,zoomControl:false}).setView([32.0,34.9],9);
L.control.zoom({position:"bottomright"}).addTo(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,attribution:"&copy; OpenStreetMap contributors"}).addTo(map);
const layer=L.layerGroup().addTo(map);
let measuring=false,path;
const box=document.getElementById("modes"),q=document.getElementById("q");
G.forEach((g,i)=>box.insertAdjacentHTML("beforeend",`<label><input type="checkbox" checked value="${i}"><i style="background:${g[1]}"></i>${g[0]}</label>`));
function draw(zoom){
 layer.clearLayers();
 const on=new Set([...box.querySelectorAll("input:checked")].map(e=>+e.value)),s=q.value.trim().toLowerCase();
 const shown=[],seen=new Set();
 const hexLayer=L.layerGroup().addTo(layer);
 for(const [node,lat,lon,lines,bad] of P){
  const ls=lines.filter(l=>on.has(gi(l[4])));
  if(!ls.length||(s&&!(String(node)===s||ls.some(l=>(l[0]+" "+l[1]+" "+l[2]+" "+l[3]).toLowerCase().includes(s)))))continue;
  const top=Math.min(...ls.map(l=>gi(l[4])));
  const tip=`<b>Node ${node}</b><br>`+ls.slice(0,6).map(l=>`${esc(l[1]||l[2]||l[0])} · ${esc(l[4])}`).join("<br>")+(ls.length>6?`<br>+${ls.length-6} more`:"");
  const pop=`<div class="pop"><b>Node ${node}</b>`+(bad?"<br>⚠ conflicting coordinates in the input":"")+lines.map(l=>
   `<div><b>${esc(l[1]||l[0])}</b> · ${esc(l[4])}<br><span class="muted">${esc(l[0])}</span><br><span dir="auto">${esc(l[2]||l[3])}</span></div>`).join("")+"</div>";
  const m=L.circleMarker([lat,lon],{radius:ls.length>1?6:4,weight:bad?3:1,color:bad?"#000":"#fff",fillColor:G[top][1],fillOpacity:.95})
   .bindTooltip(tip).addTo(layer);
  if(measuring)m.on("click",e=>{L.DomEvent.stopPropagation(e);addPoint(m.getLatLng())});
  else m.bindPopup(pop);
  shown.push([lat,lon]);seen.add(node);
 }
 if(document.getElementById("hex").checked)for(const [ring,group,hub,name,type,ok,nodes] of H){
  if(!nodes.some(n=>seen.has(n)))continue;
  const tip=`<b>Group ${group}</b><br>Hub ID ${esc(hub)}`+(name?`<br><span dir="auto">${esc(name)}</span>`:"");
  const pop=`<div class="pop">${tip}<br>${ok?esc(type):"not eligible"}<br><span class="muted">Nodes: ${nodes.join(", ")}</span></div>`;
  const h=L.polygon(ring,{color:ok?"#0b0b0b":"#6b6a66",weight:ok?2:1,fillColor:ok?"#0b0b0b":"#6b6a66",fillOpacity:ok?.18:.08})
   .bindTooltip(tip,{sticky:true}).addTo(hexLayer);
  if(!measuring)h.bindPopup(pop);
  h.bringToBack();  // under the nodes, so they stay hoverable and clickable
 }
 document.getElementById("count").textContent=`${shown.length} points shown`;
 if(zoom&&shown.length)map.fitBounds(shown,{maxZoom:15,padding:[30,30]});
}
// measuring tool: its own pane above the nodes, not interactive so hover and clicks pass through
map.createPane("measure").style.zIndex=450;map.getPane("measure").style.pointerEvents="none";
const ruler=L.layerGroup().addTo(map),svg=L.svg({pane:"measure"});
path=[];
const $=id=>document.getElementById(id);
const len=m=>m<1000?`${Math.round(m)} m`:`${(m/1000).toFixed(m<10000?2:1)} km`;
function drawRuler(){
 ruler.clearLayers();
 let total=0;
 if(path.length>1)L.polyline(path,{renderer:svg,color:"#0b0b0b",weight:3,dashArray:"6 5",interactive:false}).addTo(ruler);
 path.forEach((p,i)=>{
  L.circleMarker(p,{renderer:svg,radius:4,color:"#0b0b0b",weight:2,fillColor:"#fff",fillOpacity:1,interactive:false}).addTo(ruler);
  if(!i)return;
  const d=map.distance(path[i-1],p);total+=d;
  L.marker([(p.lat+path[i-1].lat)/2,(p.lng+path[i-1].lng)/2],{pane:"measure",interactive:false,
   icon:L.divIcon({className:"",iconSize:[0,0],html:`<span class="seg">${len(d)}</span>`})}).addTo(ruler);
 });
 $("dist").hidden=!measuring;
 $("dist").innerHTML=path.length>1?`Total: <b>${len(total)}</b> (straight lines)`:"Click the map or a node to set points. Esc to finish.";
 $("undo").hidden=$("clear").hidden=!path.length;
}
function addPoint(p){path.push(p);drawRuler()}
function setMeasuring(on){
 measuring=on;$("measure").setAttribute("aria-pressed",on);
 map.getContainer().style.cursor=on?"crosshair":"";
 map.closePopup();on?map.doubleClickZoom.disable():map.doubleClickZoom.enable();
 draw(false);drawRuler();
}
$("measure").onclick=()=>setMeasuring(!measuring);
$("undo").onclick=()=>{path.pop();drawRuler()};
$("clear").onclick=()=>{path=[];drawRuler()};
map.on("click",e=>{if(measuring)addPoint(e.latlng)});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&measuring)setMeasuring(false)});
box.onchange=()=>draw(false);document.getElementById("hex").onchange=()=>draw(false);
if(!H.length)document.getElementById("hexrow").hidden=true;q.oninput=()=>draw(q.value.trim().length>1);
draw(true);
</script></body></html>"""


def load_table(input_dir: Path) -> pd.DataFrame:
    """One row per node x line (and position), with mode, names and WGS84 coordinates."""
    inputs = discover_inputs(input_dir)
    for key in ("nodeslines", "lines_mode"):
        if not inputs.has(key):
            raise ValueError(f"no '{key}' file in {input_dir}")

    def read(key: str, **kwargs) -> pd.DataFrame:
        return read_csv_auto(inputs.path(key), **kwargs)[0]

    nodes = read("nodeslines")
    missing = [c for c in ("node", "LINE_ID", "X", "Y") if c not in nodes.columns]
    if missing:
        raise ValueError(f"{inputs.path('nodeslines').name} is missing columns {missing}")
    nodes = nodes[["node", "LINE_ID", "X", "Y"]].copy()
    nodes["LINE_ID"] = nodes.LINE_ID.astype(str).str.strip()
    nodes = nodes.drop_duplicates()

    modes = read("lines_mode", hebrew_columns=("Line_Name", "Line_Description"))
    modes = modes.reindex(columns=["Line_ModelName", *TEXT_COLUMNS]).fillna("")
    modes = modes.apply(lambda c: c.astype(str).str.strip())
    # a line listed twice (two Hebrew names) keeps both
    modes = modes.groupby("Line_ModelName", as_index=False).agg(
        {c: lambda s: " / ".join(dict.fromkeys(v for v in s if v)) for c in TEXT_COLUMNS})

    names: dict[str, str] = {}
    if inputs.has("line_names"):
        frame = read("line_names", header=None).iloc[:, :2].dropna().astype(str)
        names = dict(zip(frame.iloc[:, 0].str.strip(), frame.iloc[:, 1].str.strip()))
    if inputs.has("line_corrections"):
        fix = read("line_corrections")
        for old, new in zip(fix.LineName.astype(str), fix.LineName_Correct.astype(str)):
            old, new = old.strip().strip("\\"), new.strip()
            if old in names:
                names.setdefault(new, names[old])

    table = nodes.merge(modes, left_on="LINE_ID", right_on="Line_ModelName", how="left",
                        validate="many_to_one")
    unmatched = sorted(table.loc[table.Mode_Planned.fillna("") == "", "LINE_ID"].unique())
    if unmatched:
        raise ValueError(f"lines without a planned mode: {', '.join(unmatched)}")
    known = {m for _, _, group in MODE_GROUPS for m in group}
    unknown = sorted(set(table.Mode_Planned) - known)
    if unknown:
        raise ValueError(f"unknown planned modes: {', '.join(unknown)}")

    points = gpd.GeoSeries(gpd.points_from_xy(table.X, table.Y), crs=2039).to_crs(4326)
    table["lat"], table["lon"] = points.y.round(6).values, points.x.round(6).values
    table["display_name"] = table.LINE_ID.map(names).fillna("")
    return table.sort_values(["node", "LINE_ID", "X", "Y"], ignore_index=True)


def conflicting_nodes(table: pd.DataFrame, tolerance_m: float) -> dict[int, float]:
    """node -> largest X or Y spread of its rows, for the nodes above the tolerance."""
    xy = table.groupby("node")[["X", "Y"]]
    spread = (xy.max() - xy.min()).max(axis=1)
    return {int(n): float(v) for n, v in spread[spread > tolerance_m].items()}


def map_points(table: pd.DataFrame, conflicting: dict[int, float]) -> list:
    """[node, lat, lon, [[line, name, display name, description, mode]], conflicting] per point."""
    out = []
    for node, rows in table.groupby("node"):
        bad = int(node) in conflicting
        parts = [p for _, p in rows.groupby(["X", "Y"])] if bad else [rows]
        for part in parts:
            lines = [[r.LINE_ID, r.Line_Name, r.display_name, r.Line_Description, r.Mode_Planned]
                     for r in part.drop_duplicates("LINE_ID").itertuples()]
            out.append([int(node), round(float(part.lat.mean()), 6), round(float(part.lon.mean()), 6),
                        lines, int(bad)])
    return out


def load_hexes(run_dir: Path) -> list:
    """[ring, group, hub_id, name, type, eligible, nodes] for every hexagon holding a node."""
    frames = {}
    for name, columns in (("network_nodes.csv", ("node", "x_itm", "y_itm", "group", "hub_id")),
                          ("hub_groups_all.csv", ("group", "HubNameHE", "HubType", "eligible"))):
        path = run_dir / name
        if not path.exists():
            raise ValueError(f"no {name} in {run_dir}; give the output folder of `hubs run`")
        frame = read_csv_auto(path)[0]
        missing = [c for c in columns if c not in frame.columns]
        if missing:
            raise ValueError(f"{name} is missing columns {missing}")
        frames[name] = frame
    nodes, groups = frames["network_nodes.csv"], frames["hub_groups_all.csv"]
    # the run's node positions give the run's own cells back
    to_wgs = Transformer.from_crs(2039, 4326, always_xy=True)
    lon, lat = to_wgs.transform(nodes.x_itm.to_numpy(), nodes.y_itm.to_numpy())
    nodes["cell"] = [h3.latlng_to_cell(a, o, H3_RESOLUTION) for a, o in zip(lat, lon)]
    info = groups.set_index("group")
    out = []
    for (group, cell), rows in nodes.groupby(["group", "cell"]):
        row = info.loc[group]
        ring = [[round(a, 6), round(o, 6)] for a, o in h3.cell_to_boundary(cell)]
        out.append([ring, int(group), str(rows.hub_id.iloc[0]),
                    "" if pd.isna(row.HubNameHE) else str(row.HubNameHE),
                    "" if pd.isna(row.HubType) else str(row.HubType),
                    int(str(row.eligible).lower() == "true"),
                    sorted(int(n) for n in rows.node.unique())])
    return out


def render(points: list, title: str, hexes: list) -> str:
    def js(value) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    page = PAGE
    for key, value in {"__TITLE__": html.escape(title), "__CSS__": LEAFLET_CSS,
                       "__JS__": LEAFLET_JS, "__GROUPS__": js(MODE_GROUPS),
                       "__HEXES__": js(hexes)}.items():
        page = page.replace(key, value)
    return page.replace("__DATA__", js(points))  # last: data text is never substituted


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_nodes_map.py", description="Map of the network nodes with line names and modes.")
    parser.add_argument("--input-dir", required=True, help="folder with the run inputs")
    parser.add_argument("--out-dir", required=True, help="folder for the map and the table")
    parser.add_argument("--run-dir", help="output folder of `hubs run`: adds the H3 hexagon overlay")
    parser.add_argument("--title", help="map title (default: the input folder name)")
    parser.add_argument("--tolerance-m", type=float, default=TOLERANCE_M,
                        help=f"position spread above which a node is flagged (default {TOLERANCE_M:g})")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    input_dir, out_dir = Path(args.input_dir), Path(args.out_dir)
    try:
        table = load_table(input_dir)
        hexes = load_hexes(Path(args.run_dir)) if args.run_dir else []
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    conflicting = conflicting_nodes(table, args.tolerance_m)
    out_dir.mkdir(parents=True, exist_ok=True)
    table.drop_duplicates(["node", "LINE_ID", "X", "Y"])[TABLE_COLUMNS].to_csv(
        out_dir / CSV_NAME, index=False, encoding="utf-8-sig")
    title = args.title or f"Network nodes, {input_dir.resolve().name}"
    (out_dir / HTML_NAME).write_text(render(map_points(table, conflicting), title, hexes), encoding="utf-8")
    print(f"{table.node.nunique()} nodes, {table.LINE_ID.nunique()} lines -> {out_dir}")
    for node, spread in conflicting.items():
        print(f"warning: node {node} has positions {spread:.0f} m apart")
    return 0


if __name__ == "__main__":
    sys.exit(main())
