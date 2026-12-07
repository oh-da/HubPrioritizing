"""Writes colab/hubs_run.ipynb, colab/hubs_line_status.ipynb, colab/hubs_missing_map.ipynb and colab/hubs_hatzav_layer.ipynb. Run `python colab/build_notebook.py` after editing the cells."""

import json
from pathlib import Path

CELLS = [
    (
        'markdown',
        """# Hub prioritization — run on Google Colab

Runs the `hubs` pipeline on one folder of model exports in your Google Drive and writes
`hub_prioritization_results.xlsx` (the display workbook) and `h3_layer.gpkg` next to it.

**Before you start** (see `docs/RUN_ON_COLAB.md` in the repository):
1. A Google Drive folder with the run's exports: `All_nodeslines_*.csv`,
   `Lines_and_Planned_Mode_*.csv`, `Nodes_w_results_*.xlsx`, and optionally
   `linesNames*.csv`, `lines_exploded*.csv`, `BS_lines*.csv`.
2. Access to the GitHub repository (a personal access token if it is private).
3. Optional: the network of מנהל התכנון (`MT_Network.gpkg`, and `MT_Network_MetaData.xlsx`) in a Drive folder.
   Then step 7 also compares the results with it (`hubs compare-network`).

Then **Runtime → Run all** and answer the prompts. Every cell prints what it did.""",
    ),
    (
        'code',
        """#@title 1. Settings { display-mode: "form" }
#@markdown Drive folder that holds this run's model exports: either relative to My Drive (`HubRuns/2026_06`) or a full path (`/content/drive/MyDrive/HubRuns/2026_06`):
INPUT_FOLDER = "HubRuns/2026_06"  #@param {type:"string"}
#@markdown Where to write the results (blank = a folder named `out` inside the input folder):
OUTPUT_FOLDER = ""  #@param {type:"string"}
#@markdown Reference folder (H3 base layer `h3_base.parquet` + its manifest, curated tables). Blank = the `data/reference` folder shipped with the code:
REFERENCE_FOLDER = ""  #@param {type:"string"}
#@markdown Repository and branch to run:
REPO = "oh-da/HubPrioritizing"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}
#@markdown Name of this run version (blank = the newest date among the exports, e.g. `2026-06-18`):
VERSION = ""  #@param {type:"string"}
#@markdown Extra settings for `hubs run`, e.g. `--set mc_iterations=20000` (normally blank):
EXTRA_ARGS = ""  #@param {type:"string"}
#@markdown Optional: compare the results with the network of מנהל התכנון. Drive folder that holds its `MT_Network.gpkg` (blank = skip the comparison), and the two file names in it (leave the metadata name blank if there is none):
AGENCY_FOLDER = ""  #@param {type:"string"}
AGENCY_GPKG = "MT_Network.gpkg"  #@param {type:"string"}
AGENCY_META = "MT_Network_MetaData.xlsx"  #@param {type:"string"}
#@markdown Where to write the comparison (blank = a folder named `compare` inside the output folder):
COMPARE_FOLDER = ""  #@param {type:"string"}
#@markdown Extra settings for `hubs compare-network`, e.g. `--set containment=false` or `--set full_cov=0.75` (normally blank):
COMPARE_ARGS = ""  #@param {type:"string"}

import os
DRIVE_ROOT = "/content/drive/MyDrive"

def drive_path(folder: str) -> str:
    \"\"\"Accept a path relative to My Drive or a full /content/... path.\"\"\"
    f = folder.strip().rstrip("/")
    if f.startswith("/content/"):
        return f
    return f"{DRIVE_ROOT}/{f.lstrip('/')}"

INPUT_DIR = drive_path(INPUT_FOLDER)
OUTPUT_DIR = drive_path(OUTPUT_FOLDER) if OUTPUT_FOLDER.strip() else f"{INPUT_DIR}/out"
REFERENCE_DIR = drive_path(REFERENCE_FOLDER) if REFERENCE_FOLDER.strip() else ""
REF_ARGS = ["--reference-dir", REFERENCE_DIR] if REFERENCE_DIR else []
AGENCY_DIR = drive_path(AGENCY_FOLDER) if AGENCY_FOLDER.strip() else ""
COMPARE_DIR = drive_path(COMPARE_FOLDER) if COMPARE_FOLDER.strip() else f"{OUTPUT_DIR}/compare"
print("input    :", INPUT_DIR)
print("output   :", OUTPUT_DIR)
print("reference:", REFERENCE_DIR or "(default: data/reference in the repository)")
print("מנהל התכנון:", AGENCY_DIR or "(none: the comparison with the network of מנהל התכנון is skipped)")""",
    ),
    (
        'code',
        """#@title 2. Connect Google Drive
from google.colab import drive
drive.mount("/content/drive")
import os
assert os.path.isdir(INPUT_DIR), f"Input folder not found: {INPUT_DIR}\\nCheck INPUT_FOLDER in step 1 (relative to My Drive, or a full /content/drive/MyDrive/... path)."
if REFERENCE_DIR:
    assert os.path.isdir(REFERENCE_DIR), f"Reference folder not found: {REFERENCE_DIR}\\nCheck REFERENCE_FOLDER in step 1, or leave it blank for the default."
    print("Files in the reference folder:")
    for name in sorted(os.listdir(REFERENCE_DIR)):
        print("  ", name)
print("Files in the input folder:")
for name in sorted(os.listdir(INPUT_DIR)):
    print("  ", name)""",
    ),
    (
        'code',
        """#@title 3. Get the code and install it (about 2 minutes)
import os, subprocess, sys, shutil
from getpass import getpass

token = ""
probe = subprocess.run(["git", "ls-remote", f"https://github.com/{REPO}.git"], capture_output=True, text=True)
if probe.returncode != 0:
    print("The repository is private (or the name is wrong). Paste a GitHub personal access token with read access to it:")
    token = getpass("token: ").strip()
url = f"https://{token}@github.com/{REPO}.git" if token else f"https://github.com/{REPO}.git"

if os.path.isdir("/content/HubPrioritizing"):
    shutil.rmtree("/content/HubPrioritizing")
r = subprocess.run(["git", "clone", "--depth", "1", "--branch", BRANCH, url, "/content/HubPrioritizing"], capture_output=True, text=True)
if r.returncode != 0:
    raise SystemExit("git clone failed:\\n" + r.stderr.replace(token, "***") + "\\nCheck REPO, BRANCH and the token.")
os.chdir("/content/HubPrioritizing")
print("cloned", REPO, "branch", BRANCH, "-", subprocess.run(["git", "log", "-1", "--format=%h %s"], capture_output=True, text=True).stdout.strip())

r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", "."], capture_output=True, text=True)
if r.returncode != 0:
    raise SystemExit("pip install failed:\\n" + r.stderr[-3000:])
print("installed. hubs version check:")
print(subprocess.run(["hubs", "--help"], capture_output=True, text=True).stdout.splitlines()[0])""",
    ),
    (
        'code',
        """#@title 4. Check the inputs (hubs validate)
import subprocess
r = subprocess.run(["hubs", "validate", "--input-dir", INPUT_DIR] + REF_ARGS, capture_output=True, text=True)
print(r.stdout)
if r.returncode != 0:
    print(r.stderr)
    raise SystemExit("\\nSTOP: the inputs are not complete. Fix the problems listed above in the Drive folder, then run this cell again.")
print("OK - inputs are valid. Continue with step 5.")""",
    ),
    (
        'code',
        """#@title 5. Run the pipeline (about 1 minute)
import subprocess, shlex, os
os.makedirs(OUTPUT_DIR, exist_ok=True)
cmd = ["hubs", "run", "--input-dir", INPUT_DIR, "--output-dir", OUTPUT_DIR] + REF_ARGS + (["--version", VERSION.strip()] if VERSION.strip() else []) + shlex.split(EXTRA_ARGS)
print(" ".join(shlex.quote(c) for c in cmd))
r = subprocess.run(cmd, capture_output=True, text=True)
print(r.stdout)
if r.returncode != 0:
    print(r.stderr[-4000:])
    raise SystemExit("STOP: the run failed. Read the message above; the log is in " + OUTPUT_DIR + "/run.log")""",
    ),
    (
        'code',
        """#@title 6. Results
import os, pandas as pd
from IPython.display import display
print("Files written to", OUTPUT_DIR)
for name in sorted(os.listdir(OUTPUT_DIR)):
    size = os.path.getsize(os.path.join(OUTPUT_DIR, name)) / 1e6
    print(f"  {name:40s} {size:6.1f} MB")

res = pd.read_csv(os.path.join(OUTPUT_DIR, "hub_prioritization_results.csv"))
print(f"\\n{len(res)} hubs. Hub types:", res["HubType"].value_counts().to_dict())
print("\\nTop 10 by TotalScore_MC:")
display(res.nsmallest(10, "Rank_TS_MC")[["group", "HubNameHE", "HubType", "Metro", "TotalScore_MC", "RankByHubTypeMetro"]])

report = open(os.path.join(OUTPUT_DIR, "run_report.md"), encoding="utf-8").read()
n_warn = report.count("⚠")
print(f"\\nThe run report has {n_warn} warning line(s): open run_report.md in the output folder and read them before publishing.")
print("\\nThe display workbook is hub_prioritization_results.xlsx in that folder. To download it now, run step 8.\\nNext (optional): step 7 compares with the network of מנהל התכנון; hubs_line_status.ipynb adds the line-status counts from a status table; hubs_missing_map.ipynb draws the map of the lines and hubs missing from either network.")""",
    ),
    (
        'code',
        """#@title 7. (Optional) Compare with the network of מנהל התכנון (hubs compare-network, about 10 seconds)
import os, shlex, subprocess

if not AGENCY_DIR:
    print("AGENCY_FOLDER is blank in step 1: no comparison with the network of מנהל התכנון.\\nFill it in (and AGENCY_GPKG / AGENCY_META) and run this cell to add it.")
else:
    gpkg = f"{AGENCY_DIR}/{AGENCY_GPKG.strip()}"
    meta = f"{AGENCY_DIR}/{AGENCY_META.strip()}" if AGENCY_META.strip() else ""
    missing = [p for p in (gpkg, meta) if p and not os.path.isfile(p)]
    if missing:
        raise SystemExit("STOP: not found in Drive:\\n  " + "\\n  ".join(missing) + "\\nCheck AGENCY_FOLDER, AGENCY_GPKG and AGENCY_META in step 1.")
    os.makedirs(COMPARE_DIR, exist_ok=True)
    cmd = ["hubs", "compare-network", "--run", OUTPUT_DIR, "--agency-gpkg", gpkg] + (["--agency-meta", meta] if meta else []) + ["--out", COMPARE_DIR] + shlex.split(COMPARE_ARGS)
    print(" ".join(shlex.quote(c) for c in cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit("STOP: the comparison failed. Read the message above.")
    print("The comparison is in", COMPARE_DIR, "- open network_comparison.xlsx there.\\nFor a map of the lines and hubs missing from either network, run hubs_missing_map.ipynb.")""",
    ),
    (
        'code',
        """#@title 8. (Optional) Download the workbook to this computer
from google.colab import files
import os
files.download(os.path.join(OUTPUT_DIR, "hub_prioritization_results.xlsx"))""",
    ),
]


# ----------------------------------------------------------------------------------------
# Second notebook: line-status columns, run after hubs_run.ipynb
# ----------------------------------------------------------------------------------------

# Steps 2 (Drive) and 3 (clone + install) are the same as in the first notebook.
assert CELLS[3][1].startswith("#@title 3. Get the code")
INSTALL_CELL = CELLS[3]
# hubs_line_status.ipynb keeps its own (older, relative-path) connect cell: its settings take no full paths.
CONNECT_CELL = (
    "code",
    """#@title 2. Connect Google Drive
from google.colab import drive
drive.mount("/content/drive")
import os
assert os.path.isdir(INPUT_DIR), f"Input folder not found: {INPUT_DIR}\\nCheck INPUT_FOLDER in step 1 (it is relative to MyDrive)."
print("Files in the input folder:")
for name in sorted(os.listdir(INPUT_DIR)):
    print("  ", name)""",
)

STATUS_CELLS = [
    (
        "markdown",
        """# Hub prioritization — line-status columns (second step)

Run this **after** `hubs_run.ipynb`. It reads that run's `hub_prioritization_results.csv`, looks up the
planning status (0-7) of every line that serves each hub in a line-status table, and writes:

| File (in the output folder) | What it is |
|---|---|
| `hub_prioritization_results_line_status.csv` / `.xlsx` | the results with `NumLinesStatus_0` ... `NumLinesStatus_7` and `TotalLinesAllStatuses` recomputed from this status table |
| `hub_line_status_detail.csv` | one row per hub and line: line ID, corrected ID, status code, status text, year |
| `line_status_summary.csv` | per status code: lines, hubs, largest count in one hub |

The status table only fills these display columns. It does not change eligibility, tiers, scores or ranks.

**Before you start:** run `hubs_run.ipynb` on the same folders, and put the line-status table in the input
folder: `line_status*.csv` (or `lines_exploded*.csv`) with columns `LineName` and `StatusID` / `Status Id`;
optional `Status` (text) and `Year`. A `BS_lines*.csv` with `LineName, LineName_Correct` fixes misspelled line IDs first.

Then **Runtime → Run all**.""",
    ),
    (
        "code",
        """#@title 1. Settings { display-mode: "form" }
#@markdown The same Drive folders as in step 1 of `hubs_run.ipynb`:
INPUT_FOLDER = "HubRuns/2026_06"  #@param {type:"string"}
OUTPUT_FOLDER = ""  #@param {type:"string"}
#@markdown File name of the line-status table inside the input folder (blank = the newest `line_status*.csv`, else `lines_exploded*.csv`):
STATUS_FILE = ""  #@param {type:"string"}
#@markdown File name of the line-name corrections inside the input folder (blank = `BS_lines*.csv` / `line_name_corrections*.csv` if present):
CORRECTIONS_FILE = ""  #@param {type:"string"}
#@markdown Also write the workbook (.xlsx), not only the CSV:
WRITE_XLSX = True  #@param {type:"boolean"}
#@markdown Repository and branch to take the code from (use the same as in the first notebook):
REPO = "oh-da/HubPrioritizing"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}

import os
INPUT_DIR = f"/content/drive/MyDrive/{INPUT_FOLDER.strip('/')}"
OUTPUT_DIR = f"/content/drive/MyDrive/{OUTPUT_FOLDER.strip('/')}" if OUTPUT_FOLDER.strip() else f"{INPUT_DIR}/out"
print("input :", INPUT_DIR)
print("output:", OUTPUT_DIR)""",
    ),
    CONNECT_CELL,
    INSTALL_CELL,
    (
        "code",
        """#@title 4. Find the results and the status table
import os, glob

RESULTS_CSV = os.path.join(OUTPUT_DIR, "hub_prioritization_results.csv")
if not os.path.isfile(RESULTS_CSV):
    raise SystemExit(f"STOP: {RESULTS_CSV} not found.\\nRun hubs_run.ipynb first, with the same INPUT_FOLDER / OUTPUT_FOLDER: this notebook adds to its results.")

def find(explicit, patterns, what):
    if explicit.strip():
        path = os.path.join(INPUT_DIR, explicit.strip())
        if not os.path.isfile(path):
            raise SystemExit(f"STOP: {what} file not found: {path}")
        return path
    for pattern in patterns:
        hits = sorted(glob.glob(os.path.join(INPUT_DIR, pattern)))
        if hits:
            return hits[-1]
    return None

STATUS_PATH = find(STATUS_FILE, ("line_status*.csv", "lines_exploded*.csv"), "line status")
if STATUS_PATH is None:
    raise SystemExit(f"STOP: no line-status table in {INPUT_DIR}.\\nPut line_status.csv (or lines_exploded.csv) there: columns LineName and StatusID / Status Id, optional Status and Year.")
CORRECTIONS_PATH = find(CORRECTIONS_FILE, ("BS_lines*.csv", "line_name_corrections*.csv"), "line corrections")

print("results    :", RESULTS_CSV)
print("line status:", STATUS_PATH)
print("corrections:", CORRECTIONS_PATH or "(none)")""",
    ),
    (
        "code",
        """#@title 5. Read the status table, the corrections and the results
import sys
import pandas as pd
from IPython.display import display

sys.path.insert(0, "/content/HubPrioritizing")
from src.pipeline.inputs import read_csv_auto
from src.pipeline.postprocess import STATUS_IDS, load_line_corrections, load_line_status, parse_line_unique
from src.pipeline.report import RunReport

report = RunReport()

raw, encoding = read_csv_auto(STATUS_PATH)
try:
    status = load_line_status(raw, report)  # LineName -> StatusID; the last row wins when a line repeats
except ValueError as exc:
    raise SystemExit(f"STOP: {exc}")
print(f"{os.path.basename(STATUS_PATH)} ({encoding}): {len(status)} lines with a status")

# Optional text and year columns of the status table.
def clean(value):
    return str(value).replace("\\r", "").replace("\\n", "").strip().strip("\\\\").strip()

columns = {str(c).strip().lower().replace(" ", "").replace("_", ""): c for c in raw.columns}
text_col, year_col, id_col, name_col = columns.get("status"), columns.get("year"), columns["statusid"], columns["linename"]
status_text, line_year = {}, {}
for _, row in raw.iterrows():
    sid = pd.to_numeric(row[id_col], errors="coerce")
    if pd.isna(sid):
        continue
    if text_col is not None and pd.notna(row[text_col]):
        status_text.setdefault(int(sid), str(row[text_col]).strip())
    if year_col is not None and pd.notna(row[year_col]):
        line_year[clean(row[name_col])] = row[year_col]

used = pd.Series(list(status.values())).value_counts().sort_index()
print("lines per status code:", used.to_dict())
outside = sorted(set(used.index) - set(STATUS_IDS))
if outside:
    print(f"WARNING: status codes {outside} are outside 0-7; their lines are listed in the detail table but not counted in NumLinesStatus_*.")
if status_text:
    display(pd.DataFrame({"StatusID": list(status_text), "Status": list(status_text.values())}).sort_values("StatusID"))

corrections = {}
if CORRECTIONS_PATH:
    corrections_df, _ = read_csv_auto(CORRECTIONS_PATH)
    corrections = load_line_corrections(corrections_df)
    print(f"{os.path.basename(CORRECTIONS_PATH)}: {len(corrections)} corrections")

res = pd.read_csv(RESULTS_CSV, float_precision="round_trip")  # scores come back bit-for-bit
for needed in ("group", "Line_Unique"):
    if needed not in res.columns:
        raise SystemExit(f"STOP: the results file has no {needed} column; is it hub_prioritization_results.csv from hubs run?")
print(f"results: {len(res)} hubs")

for entry in report.warnings:
    print("WARNING:", entry.message)
    if entry.data.get("lines"):
        print("   ", ", ".join(entry.data["lines"][:10]))""",
    ),
    (
        "code",
        """#@title 6. Match every line of every hub to its status
rows = []
for _, hub in res.iterrows():
    for line_id in parse_line_unique(hub["Line_Unique"]):
        fixed = corrections.get(line_id, line_id)  # spelling fix first, as in hubs run
        sid = status.get(fixed, status.get(line_id))
        rows.append({
            "group": hub["group"],
            "HubNameHE": hub.get("HubNameHE"),
            "HubType": hub.get("HubType"),
            "LineID": line_id,
            "LineID_Corrected": fixed,
            "StatusID": sid,
            "Status": status_text.get(sid) if sid is not None else None,
            "Year": line_year.get(fixed, line_year.get(line_id)),
        })
detail = pd.DataFrame(rows)
detail["StatusID"] = detail["StatusID"].astype("Int64")

def year_text(y):  # 2040.0 -> "2040"; text years stay as they are
    if pd.isna(y):
        return ""
    return str(int(y)) if isinstance(y, (int, float)) and float(y).is_integer() else str(y)

detail["Year"] = detail["Year"].map(year_text)

unmatched = detail[detail["StatusID"].isna()]
print(f"{len(detail)} hub-line pairs, {detail['LineID'].nunique()} distinct lines")
if len(unmatched):
    print(f"WARNING: {len(unmatched)} pairs ({len(unmatched) / len(detail):.1%}) have no status; {unmatched['LineID'].nunique()} distinct lines. Add them to the status table or to the corrections file:")
    print("  ", ", ".join(sorted(unmatched["LineID"].unique())[:40]))
else:
    print("every line has a status")""",
    ),
    (
        "code",
        """#@title 7. Count lines per status and compare with the run
counted = detail.dropna(subset=["StatusID"])
per_hub = counted.groupby(["group", "StatusID"]).size().unstack(fill_value=0)
status_cols = [f"NumLinesStatus_{sid}" for sid in STATUS_IDS]

previous = res[status_cols + ["TotalLinesAllStatuses"]].copy() if set(status_cols) <= set(res.columns) else None
for sid, col in zip(STATUS_IDS, status_cols):
    res[col] = res["group"].map(per_hub[sid] if sid in per_hub.columns else pd.Series(dtype=int)).fillna(0).astype(int)
res["TotalLinesAllStatuses"] = res[status_cols].sum(axis=1)

if previous is not None:
    changed = (previous.fillna(0).astype(int).values != res[status_cols + ["TotalLinesAllStatuses"]].values).any(axis=1)
    print(f"{int(changed.sum())} of {len(res)} hubs differ from the status columns written by hubs run")
    if changed.any():
        display(res.loc[changed, ["group", "HubNameHE"] + status_cols + ["TotalLinesAllStatuses"]].head(20))

summary = []
for sid, col in zip(STATUS_IDS, status_cols):
    n = res[col]
    summary.append({
        "StatusID": sid,
        "Status": status_text.get(sid, ""),
        "Lines": int(counted.loc[counted["StatusID"] == sid, "LineID"].nunique()),
        "LinesInHubs": int(n.sum()),
        "Hubs": int((n > 0).sum()),
        "MaxPerHub": int(n.max()),
        "MeanPerHub": round(float(n[n > 0].mean()), 2) if (n > 0).any() else 0.0,
    })
summary = pd.DataFrame(summary)
display(summary)""",
    ),
    (
        "code",
        """#@title 8. Write the results
from src.pipeline.export import FINAL_COLUMNS, LIST_COLUMNS, write_results_xlsx

base = os.path.join(OUTPUT_DIR, "hub_prioritization_results_line_status")
res.to_csv(base + ".csv", index=False, encoding="utf-8-sig")
written = [base + ".csv"]
if WRITE_XLSX:
    res[list(LIST_COLUMNS)] = res[list(LIST_COLUMNS)].fillna("")  # empty lists come back from the CSV as NaN
    extras = [c for c in res.columns if c not in FINAL_COLUMNS]
    write_results_xlsx(res, base + ".xlsx", extra_columns=extras)
    written.append(base + ".xlsx")
detail.to_csv(os.path.join(OUTPUT_DIR, "hub_line_status_detail.csv"), index=False, encoding="utf-8-sig")
summary.to_csv(os.path.join(OUTPUT_DIR, "line_status_summary.csv"), index=False, encoding="utf-8-sig")
written += [os.path.join(OUTPUT_DIR, "hub_line_status_detail.csv"), os.path.join(OUTPUT_DIR, "line_status_summary.csv")]

print("Written to", OUTPUT_DIR)
for path in written:
    print(f"  {os.path.basename(path):50s} {os.path.getsize(path) / 1e6:6.2f} MB")""",
    ),
    (
        "code",
        """#@title 9. (Optional) Download the workbook to this computer
from google.colab import files
files.download(base + (".xlsx" if WRITE_XLSX else ".csv"))""",
    ),
]


# ----------------------------------------------------------------------------------------
# Third notebook: map of the missing lines and hubs, run after hubs_run.ipynb
# ----------------------------------------------------------------------------------------

MAP_CELLS = [
    (
        "markdown",
        """# Hub prioritization — map of the missing lines and hubs

Draws **one map page** (`missing_lines_hubs_map.html`) of the lines and hubs that exist in only one of two
networks: the one of the hub prioritization pipeline and the one of מנהל התכנון (`MT_Network.gpkg`). Every item has a
verdict (Missing, Covered by another line, Defined differently, Needs a look). It also writes
`missing_map_summary.md` with the counts and the most important findings.

**Before you start** (see `docs/NETWORK_COMPARISON.md`, "Map of the missing lines and hubs"):
1. Run `hubs_run.ipynb` first. Its output folder (the one that holds `hub_groups_all.csv` and
   `network_nodes.csv`) is `RUN_FOLDER` below. A run made before 2026-11-04 does not have those two files:
   run it again.
2. Put the `MT_Network.gpkg` of מנהל התכנון (and, optionally, `MT_Network_MetaData.xlsx`) in one Drive folder.
3. The comparison itself (`hubs compare-network`) is run by this notebook, every time unless you untick `REDO_COMPARISON`.

Then **Runtime → Run all**. Every cell prints what it did.""",
    ),
    (
        "code",
        """#@title 1. Settings { display-mode: "form" }
#@markdown Drive folder with the output of `hubs_run.ipynb` (the `out` folder): either relative to My Drive (`HubRuns/2026_06/out`) or a full path (`/content/drive/MyDrive/HubRuns/2026_06/out`):
RUN_FOLDER = "HubRuns/2026_06/out"  #@param {type:"string"}
#@markdown Drive folder with the network of מנהל התכנון (same two path forms), and the two file names in it (leave the metadata name blank if there is none):
AGENCY_FOLDER = "HubRuns/agency"  #@param {type:"string"}
AGENCY_GPKG = "MT_Network.gpkg"  #@param {type:"string"}
AGENCY_META = "MT_Network_MetaData.xlsx"  #@param {type:"string"}
#@markdown Where the comparison (the output of `hubs compare-network`) is, or will be written (blank = a folder named `compare` inside the run folder):
COMPARE_FOLDER = ""  #@param {type:"string"}
#@markdown Run `hubs compare-network` every time, so the map always matches the run folder (untick it to reuse a comparison that is already in the compare folder):
REDO_COMPARISON = True  #@param {type:"boolean"}
#@markdown Extra settings for `hubs compare-network`, e.g. `--set containment=false` or `--set full_cov=0.75` (normally blank):
COMPARE_ARGS = ""  #@param {type:"string"}
#@markdown Where to write the map and its summary (blank = the comparison folder):
OUTPUT_FOLDER = ""  #@param {type:"string"}
#@markdown The note about the data shown on the map page (blank = built from the run's manifest):
RUN_NOTE = ""  #@param {type:"string"}
#@markdown Store Leaflet inside the page, so the page does not depend on a CDN (the map tiles still need internet):
INLINE_LEAFLET = True  #@param {type:"boolean"}
#@markdown Repository and branch to take the code from (use the same as in `hubs_run.ipynb`):
REPO = "oh-da/HubPrioritizing"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}

import os
DRIVE_ROOT = "/content/drive/MyDrive"

def drive_path(folder: str) -> str:
    # accept a path relative to My Drive or a full /content/... path
    f = folder.strip().rstrip("/")
    if f.startswith("/content/"):
        return f
    return f"{DRIVE_ROOT}/{f.lstrip('/')}"

RUN_DIR = drive_path(RUN_FOLDER)
AGENCY_GPKG_PATH = f"{drive_path(AGENCY_FOLDER)}/{AGENCY_GPKG.strip()}"
AGENCY_META_PATH = f"{drive_path(AGENCY_FOLDER)}/{AGENCY_META.strip()}" if AGENCY_META.strip() else ""
COMPARE_DIR = drive_path(COMPARE_FOLDER) if COMPARE_FOLDER.strip() else f"{RUN_DIR}/compare"
OUTPUT_DIR = drive_path(OUTPUT_FOLDER) if OUTPUT_FOLDER.strip() else COMPARE_DIR
print("hubs run output :", RUN_DIR)
print("מנהל התכנון network :", AGENCY_GPKG_PATH)
print("מנהל התכנון metadata:", AGENCY_META_PATH or "(none)")
print("comparison      :", COMPARE_DIR)
print("map written to  :", OUTPUT_DIR)""",
    ),
    (
        "code",
        """#@title 2. Connect Google Drive
from google.colab import drive
drive.mount("/content/drive")
import os
assert os.path.isdir(RUN_DIR), f"Run folder not found: {RUN_DIR}\\nCheck RUN_FOLDER in step 1 (relative to My Drive, or a full path)."
print("Files in the run folder:")
for name in sorted(os.listdir(RUN_DIR)):
    print("  ", name)""",
    ),
    INSTALL_CELL,
    (
        "code",
        """#@title 4. Check the inputs
import os, json

problems = []
for name in ("hub_groups_all.csv", "network_nodes.csv"):
    if not os.path.isfile(f"{RUN_DIR}/{name}"):
        problems.append(f"{RUN_DIR}/{name} is missing: run hubs_run.ipynb (again) on the same exports; this version of the code writes it.")
if not os.path.isfile(AGENCY_GPKG_PATH):
    problems.append(f"{AGENCY_GPKG_PATH} is missing: check AGENCY_FOLDER and AGENCY_GPKG in step 1.")
if AGENCY_META_PATH and not os.path.isfile(AGENCY_META_PATH):
    problems.append(f"{AGENCY_META_PATH} is missing: fix AGENCY_META in step 1, or leave it blank.")
if problems:
    raise SystemExit("STOP:\\n  " + "\\n  ".join(problems))

manifest = f"{RUN_DIR}/run_manifest.json"
if os.path.isfile(manifest):
    info = json.load(open(manifest, encoding="utf-8"))
    print("run version:", info.get("version"), "| created:", info.get("created"))
print("OK - the inputs are there. Continue with step 5.")""",
    ),
    (
        "code",
        """#@title 5. Compare the two networks (hubs compare-network, about 10 seconds)
import os, shlex, subprocess

xlsx, gpkg = f"{COMPARE_DIR}/network_comparison.xlsx", f"{COMPARE_DIR}/network_comparison.gpkg"
if REDO_COMPARISON or not (os.path.isfile(xlsx) and os.path.isfile(gpkg)):
    os.makedirs(COMPARE_DIR, exist_ok=True)
    cmd = ["hubs", "compare-network", "--run", RUN_DIR, "--agency-gpkg", AGENCY_GPKG_PATH]
    if AGENCY_META_PATH:
        cmd += ["--agency-meta", AGENCY_META_PATH]
    cmd += ["--out", COMPARE_DIR] + shlex.split(COMPARE_ARGS)
    print(" ".join(shlex.quote(c) for c in cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit("STOP: the comparison failed. Read the message above.")
else:
    print("REDO_COMPARISON is off: using the comparison that is already in", COMPARE_DIR, "(tick it in step 1 to run the comparison again).")""",
    ),
    (
        "code",
        """#@title 6. Leaflet for the page
import os, urllib.request

LEAFLET_DIR = ""
if INLINE_LEAFLET:
    target = "/content/leaflet"
    os.makedirs(target, exist_ok=True)
    sources = [
        "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/",
        "https://unpkg.com/leaflet@1.9.4/dist/",
        "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/",
    ]
    for base in sources:
        try:
            for name in ("leaflet.js", "leaflet.css"):
                urllib.request.urlretrieve(base + name, f"{target}/{name}")
            assert os.path.getsize(f"{target}/leaflet.js") > 100_000 and os.path.getsize(f"{target}/leaflet.css") > 10_000
            LEAFLET_DIR = target
            print("Leaflet 1.9.4 downloaded from", base, "- it will be stored inside the page.")
            break
        except Exception as exc:
            print("could not use", base, "-", exc)
    if not LEAFLET_DIR:
        print("Leaflet could not be downloaded; the page will load it from the CDN instead (that needs internet when you open it).")
else:
    print("The page will load Leaflet from the CDN (cdnjs) when you open it.")""",
    ),
    (
        "code",
        """#@title 7. Build the map (about 20 seconds)
import os, shlex, subprocess, sys

os.makedirs(OUTPUT_DIR, exist_ok=True)
cmd = [sys.executable, "scripts/build_missing_map.py", "--compare-dir", COMPARE_DIR, "--run-dir", RUN_DIR,
       "--agency-gpkg", AGENCY_GPKG_PATH, "--out-dir", OUTPUT_DIR]
if AGENCY_META_PATH:
    cmd += ["--agency-meta", AGENCY_META_PATH]
if LEAFLET_DIR:
    cmd += ["--leaflet-dir", LEAFLET_DIR]
if RUN_NOTE.strip():
    cmd += ["--run-note", RUN_NOTE.strip()]
print(" ".join(shlex.quote(c) for c in cmd))
r = subprocess.run(cmd, capture_output=True, text=True)
print(r.stdout)
if r.returncode != 0:
    print(r.stderr[-4000:])
    raise SystemExit("STOP: the map could not be built. Read the message above.")""",
    ),
    (
        "code",
        """#@title 8. Results
import os
from IPython.display import Markdown, display

html_path = f"{OUTPUT_DIR}/missing_lines_hubs_map.html"
summary_path = f"{OUTPUT_DIR}/missing_map_summary.md"
for path in (html_path, summary_path):
    print(f"{os.path.basename(path):34s} {os.path.getsize(path) / 1e6:6.2f} MB   {path}")
print("\\nTo look at the map: run step 9 to download the page and open it in your browser (Drive only shows the HTML source).")
display(Markdown(open(summary_path, encoding="utf-8").read()))""",
    ),
    (
        "code",
        """#@title 9. (Optional) Download the map page and the summary to this computer
from google.colab import files
files.download(html_path)
files.download(summary_path)""",
    ),
]


# ----------------------------------------------------------------------------------------
# Fourth notebook: the hub layer in the field structure of the חצב GIS platform
# ----------------------------------------------------------------------------------------
# Self-contained: it reads the results workbook and writes the shapefile; it does not clone the
# repository. The cells are plain Python (no magics), so tests/unit/test_hatzav_notebook.py runs
# them one after the other. Step 1 only assigns settings; every path is resolved in step 2.

HATZAV_CELLS = [
    (
        "markdown",
        r"""# Hub layer for the חצב GIS platform (מפרט שכבת מתח"מים)

Turns `hub_prioritization_results.xlsx` into the shapefile that the חצב project asks for
(מפרט שכבת מרכזי תחבורה משולבים, גירסה 1, נובמבר 2026): one **point** per hub in ITM (EPSG:2039),
UTF-8, field names of at most 10 characters, no empty field.

Each step fills a few fields, prints what it did and shows a table, so you can stop and look.
Nothing is recomputed: the fields are copied or derived from the workbook, from a municipal
boundaries layer (`Authority`, `AuthorityC`), from the districts layer of the repository (`District`)
and from a reverse geocoder (`Address`).

| Step | Fields |
|---|---|
| 3 | reads the workbook |
| 4 | geometry, `X`, `Y` |
| 5 | `OBJECTID` (a key made of the hub's H3 cells), `ID`, `Name`, `District`, `Metropolin` |
| 6 | `Authority`, `AuthorityC` |
| 7 | `Address` |
| 8 | `Train`, `LRT`, `BRT`, `Bus_Termin`, `Cable_car`, `Metro`, `Mix_using` |
| 9 | `Comments` (the hub type), fields with no source in the project, `Source`, `UpdateN`, `D_Update` |
| 10 | checks against the spec |
| 11 | writes the shapefile, reads it back, zips it |
| 12 | optional: the same table on schematic polygons (H3 cells) |

What the layer is and is not, field by field: `docs/HATZAV_LAYER.md` in the repository.

**Runtime → Run all**, or run the cells one at a time.""",
    ),
    (
        "code",
        r"""#@title 1. Settings { display-mode: "form" }
#@markdown **Files.** On Colab a path is relative to My Drive (`HubRuns/2026_06/out/hub_prioritization_results.xlsx`) or a full `/content/...` path. On your own computer it is an ordinary path.
#@markdown
#@markdown The results workbook of the run:
RESULTS_XLSX = "HubRuns/2026_06/out/hub_prioritization_results.xlsx"  #@param {type:"string"}
#@markdown The municipal boundaries layer (`is_muni`): a `.shp`, `.gpkg` or `.geojson`, or a `.zip` of the shapefile. Blank = skip; `Authority` and `AuthorityC` then get the "not available" value:
MUNI_LAYER = ""  #@param {type:"string"}
#@markdown Its name and code fields (blank = pick automatically; step 6 prints the layer's fields so you can check the choice):
MUNI_NAME_FIELD = ""  #@param {type:"string"}
MUNI_CODE_FIELD = ""  #@param {type:"string"}
#@markdown A hub outside every polygon of that layer takes the nearest one within this distance (metres):
MUNI_NEAREST_MAX_M = 250  #@param {type:"number"}
#@markdown The districts layer for `District` and its name field. The default is the layer of the repository (six districts); when it is not on this computer or in Drive, step 2 takes it from GitHub. A path of your own works like the paths above. Blank = `District` is the workbook column `area`:
DISTRICTS_LAYER = "data/reference/Districts.shp"  #@param {type:"string"}
DISTRICTS_NAME_FIELD = "MACHOZ"  #@param {type:"string"}
#@markdown Repository and branch to take that layer from:
REPO = "oh-da/HubPrioritizing"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}
#@markdown Where to write (blank = a folder named `hatzav` next to the workbook) and the file name of the layer:
OUTPUT_FOLDER = ""  #@param {type:"string"}
LAYER_NAME = "hubs_hatzav"  #@param {type:"string"}

#@markdown ---
#@markdown **Rows.** Keep the rows whose type is `Not Hub` (they passed the eligibility filter but have fewer than 3 lines)?
INCLUDE_NOT_HUB = True  #@param {type:"boolean"}

#@markdown **Identity.** `OBJECTID`: `h3` = a text key made of the hub's H3 cells: the number of cells, then the cells in sorted order, with nothing between them (one cell: `18a2db04d6017fff`). It stays the same from run to run as long as the hub's cells do. `group` = the group number of the workbook, which can change between runs; `sequence` = 1..N in group order:
OBJECTID_FROM = "h3"  #@param ["h3", "group", "sequence"]
#@markdown `ID` is a whole number: `sequence` = 1..N in group order, or `group`:
ID_FROM = "sequence"  #@param ["sequence", "group"]

#@markdown **Address.** Reverse-geocode the hub points (one request per hub, about 1 second each; answers are kept in `geocode_cache.csv` so a second run asks only for new points). Off = `Address` is "hub name, authority":
GEOCODE = True  #@param {type:"boolean"}
GEOCODER_URL = "https://nominatim.openstreetmap.org/reverse"  #@param {type:"string"}
GEOCODER_USER_AGENT = "hubs-hatzav-layer-notebook"  #@param {type:"string"}
GEOCODER_PAUSE_S = 1.1  #@param {type:"number"}

#@markdown **Mode flags.** `Bus_Termin` = 1 when the terminal class within 200 m is at least this (1 = night parking lot, 2 = small or medium terminal, 3 = large terminal or integrated facility):
BUS_TERMINAL_MIN_CLASS = 1  #@param [1, 2, 3] {type:"raw"}
#@markdown `Mix_using`: `num_modes` = the workbook column `Num_Modes` is 2 or more; `flags` = at least two of the flags of this layer (`Train`, `LRT`, `BRT`, `Cable_car`, `Metro`, `Bus_Termin`) are 1:
MIX_RULE = "num_modes"  #@param ["num_modes", "flags"]

#@markdown **Constants.** `Source` and `UpdateN` (גורם מעדכן), the same text in every row:
SOURCE_TEXT = "נתיבי איילון, חטיבת תוכנית אב"  #@param {type:"string"}
UPDATER_TEXT = "נתיבי איילון, חטיבת תוכנית אב"  #@param {type:"string"}
#@markdown `D_Update`: blank = the creation date stored inside the workbook; or type the month as `YYYY-MM`:
DATA_MONTH = ""  #@param {type:"string"}
D_UPDATE_FORMAT = "MMYYYY"  #@param ["MMYYYY", "MM.YYYY"]
#@markdown `Comments`: the workbook column to copy. The default is the hub type (ארצי / מטרופוליני / עירוני / Not Hub), which the spec has no field for. Blank = not in use:
COMMENTS_COLUMN = "HubTypeHE"  #@param {type:"string"}
#@markdown Value of a field the project has no data for (the spec asks for -1 where another party will fill the field):
INT_NOT_AVAILABLE = -1  #@param {type:"integer"}
TEXT_NOT_AVAILABLE = "-1"  #@param {type:"string"}

#@markdown **Optional.** Also write the same table on schematic polygons built from the H3 cells of each hub (step 12):
WRITE_H3_POLYGONS = False  #@param {type:"boolean"}

GITHUB_API = "https://api.github.com"  # where step 2 asks for the districts layer of the repository""",
    ),
    (
        "code",
        r"""#@title 2. Connect Google Drive (on Colab only) and check the files
import importlib, os, subprocess, sys

IN_COLAB = "google.colab" in sys.modules
if IN_COLAB:
    from google.colab import drive
    drive.mount("/content/drive")

for pkg in ("geopandas", "pyogrio", "openpyxl"):
    try:
        importlib.import_module(pkg)
    except ImportError:
        print("installing", pkg)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", pkg], check=True)

import geopandas as gpd
import pandas as pd


def resolve(path):
    # On Colab: relative to My Drive, or a full /content/... path. Elsewhere: the path as typed.
    p = str(path).strip()
    if not p:
        return ""
    if IN_COLAB and not p.startswith("/content/"):
        return "/content/drive/MyDrive/" + p.strip("/")
    return os.path.expanduser(p)


def show(table, title=None):
    # A table in the notebook; plain text when the cells run outside Jupyter.
    if title:
        print(title)
    try:
        get_ipython  # noqa: B018 - defined only inside IPython / Jupyter
        from IPython.display import display
        display(table)
    except NameError:
        print(table.to_string())


def code_page(name):
    # the code page a .cpg file names ("UTF-8", "CP1255", "1255", "ANSI 1255") as Python calls it; "" when unknown
    import codecs
    s = str(name).strip().lower()
    compact = "".join(ch for ch in s.replace("windows", "cp").replace("ansi", "cp") if ch.isalnum())
    for candidate in (s, compact, "cp" + compact):
        try:
            return codecs.lookup(candidate).name
        except LookupError:
            pass
    return ""


def read_layer(path):
    # A shapefile keeps its text as bytes and names their code page in a .cpg file. When that file is missing or
    # wrong, the bytes are read as Latin-1 and Hebrew comes out as "×□×□" (UTF-8 bytes) or "àáâ" (Windows-1255
    # bytes). So the bytes are taken as they are and decoded here: as UTF-8 when they are valid UTF-8, else with
    # the code page of the .cpg, else as Windows-1255. The other formats (.gpkg, .geojson) are UTF-8 by definition.
    import zipfile
    import pyogrio
    if pyogrio.read_info(path)["driver"] != "ESRI Shapefile":
        return gpd.read_file(path, engine="pyogrio")
    layer = gpd.read_file(path, engine="pyogrio", encoding="latin1")
    text = [c for c in layer.columns if c != layer.geometry.name
            and (pd.api.types.is_string_dtype(layer[c]) or pd.api.types.is_object_dtype(layer[c]))]

    cpg, sidecar = "", os.path.splitext(path)[0] + ".cpg"
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                if member.lower().endswith(".cpg"):
                    cpg = z.read(member).decode("ascii", "ignore").strip()
    elif os.path.exists(sidecar):
        cpg = open(sidecar, encoding="ascii", errors="ignore").read().strip()

    def decode(value, page):
        return value.encode("latin1").decode(page) if isinstance(value, str) else value

    name, said = os.path.basename(path), f"the .cpg says {cpg}" if cpg else "no .cpg file"
    for page in dict.fromkeys(["utf-8", code_page(cpg), "cp1255"]):
        if not page:
            continue
        try:
            decoded = {c: layer[c].map(lambda v: decode(v, page)) for c in text}
        except (UnicodeDecodeError, UnicodeEncodeError):
            continue
        for c in text:
            layer[c] = decoded[c]
        names = {}
        for c in layer.columns:
            try:
                names[c] = decode(c, page)
            except (UnicodeDecodeError, UnicodeEncodeError):
                names[c] = c
        print(f"{name}: text read as {page} ({said})")
        return layer.rename(columns=names)
    print(f"WARNING: {name}: the text is neither UTF-8 nor Windows-1255 ({said}); it is left as read and may be unreadable.")
    return layer


def github_file(path, token=""):
    # one file of the repository, as bytes (GitHub contents API; a token is needed only for a private repository)
    import urllib.parse, urllib.request
    url = f"{GITHUB_API}/repos/{REPO}/contents/{urllib.parse.quote(path)}?ref={urllib.parse.quote(BRANCH)}"
    headers = {"Accept": "application/vnd.github.raw", "User-Agent": "hubs-hatzav-layer-notebook"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as reply:
        return reply.read()


def districts_layer(typed, cache_dir):
    # The layer where it was typed (Drive on Colab), else on this computer (a checkout of the repository),
    # else the copy of the repository on GitHub, saved in the output folder.
    import urllib.error
    typed = str(typed).strip()
    if not typed:
        return "", ""
    for path in (resolve(typed), os.path.expanduser(typed), os.path.join(cache_dir, os.path.basename(typed))):
        if os.path.exists(path):
            return path, "found"
    if not (typed.startswith("data/reference/") and typed.lower().endswith(".shp")):  # only the repository's own layer is fetched
        raise SystemExit(f"STOP: districts layer not found: {resolve(typed)}\nCheck DISTRICTS_LAYER in step 1.")
    stem, token = typed[:-4], ""
    os.makedirs(cache_dir, exist_ok=True)
    for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        try:
            try:
                data = github_file(stem + ext, token)
            except urllib.error.HTTPError as e:
                if token or e.code not in (401, 403, 404) or ext != ".shp":
                    raise
                from getpass import getpass
                print(f"{typed} is not on this computer and {REPO} did not give it. If the repository is private, paste a GitHub token with read access (or press Enter to stop):")
                token = getpass("token: ").strip()
                if not token:
                    raise
                data = github_file(stem + ext, token)
        except Exception as e:
            if ext == ".cpg":
                continue  # optional part
            raise SystemExit(f"STOP: districts layer not found at {resolve(typed)}, and {REPO} (branch {BRANCH}) did not give {stem + ext}: {type(e).__name__}: {e}\n"
                             "Copy Districts.shp, .shx, .dbf, .prj and .cpg from data/reference of the repository next to the workbook and type that path in DISTRICTS_LAYER, "
                             "or leave DISTRICTS_LAYER blank to fill District from the workbook column 'area'.")
        with open(os.path.join(cache_dir, os.path.basename(stem + ext)), "wb") as f:
            f.write(data)
    return os.path.join(cache_dir, os.path.basename(typed)), f"downloaded from {REPO}, branch {BRANCH}"


RESULTS_PATH = resolve(RESULTS_XLSX)
MUNI_PATH = resolve(MUNI_LAYER)
OUTPUT_DIR = resolve(OUTPUT_FOLDER) or os.path.join(os.path.dirname(os.path.abspath(RESULTS_PATH)), "hatzav")

for label, path in (("results workbook", RESULTS_PATH), ("municipal layer", MUNI_PATH)):
    if path and not os.path.exists(path):
        raise SystemExit(f"STOP: {label} not found: {path}\nCheck the path in step 1.")
os.makedirs(OUTPUT_DIR, exist_ok=True)
DISTRICTS_PATH, districts_from = districts_layer(DISTRICTS_LAYER, os.path.join(OUTPUT_DIR, "reference"))

RULES = {}  # field name -> how it was filled; written to the field report in step 11
print("results workbook:", RESULTS_PATH)
print("municipal layer :", MUNI_PATH or "(none: Authority and AuthorityC will not be filled)")
print("districts layer :", f"{DISTRICTS_PATH} ({districts_from})" if DISTRICTS_PATH else "(none: District = the workbook column 'area')")
print("output folder   :", OUTPUT_DIR)""",
    ),
    (
        "code",
        r"""#@title 3. Read the results workbook
NAME_COLUMN = next((c for c in ("HubNameHE", "HubName") if c in pd.read_excel(RESULTS_PATH, nrows=0).columns), None)
RAIL_COLUMNS = ["Suburban Rail Lines", "HighSpeed Rail Lines", "Interurban Rail Lines"]
REQUIRED = ["group", "x", "y", "area", "Metro", "HubType", "Num_Modes", "bus_terminal",
            "LRT Lines", "BRT Lines", "Cable Line Lines", "Metro Lines"] + RAIL_COLUMNS

hubs = pd.read_excel(RESULTS_PATH)  # the first sheet, hubs_final_results
missing = [c for c in REQUIRED if c not in hubs.columns]
if NAME_COLUMN is None:
    missing.append("HubNameHE")
if missing:
    raise SystemExit(f"STOP: the workbook has no column(s) {missing}.\nIs this hub_prioritization_results.xlsx of a hubs run?")
if hubs["group"].duplicated().any():
    raise SystemExit(f"STOP: group is not unique: {sorted(hubs.loc[hubs['group'].duplicated(), 'group'])}")
if OBJECTID_FROM == "h3" and "h3_index" not in hubs.columns:
    raise SystemExit("STOP: OBJECTID_FROM is 'h3' but the workbook has no h3_index column. Choose 'group' or 'sequence' in step 1.")
if hubs[["x", "y"]].isna().any().any():
    raise SystemExit(f"STOP: rows without x / y: groups {sorted(hubs.loc[hubs[['x', 'y']].isna().any(axis=1), 'group'])}")

print(f"{len(hubs)} rows, {hubs.shape[1]} columns. Rows by hub type:")
print(hubs["HubType"].value_counts().to_string())
if not INCLUDE_NOT_HUB:
    dropped = int((hubs["HubType"] == "Not Hub").sum())
    hubs = hubs[hubs["HubType"] != "Not Hub"]
    print(f"\nINCLUDE_NOT_HUB is off: dropped {dropped} 'Not Hub' rows.")
hubs = hubs.sort_values("group").reset_index(drop=True)
out = pd.DataFrame(index=hubs.index)  # the attribute table of the layer, filled step by step
print(f"\n{len(hubs)} hubs go into the layer. The first rows, in group order:")
show(hubs[["group", NAME_COLUMN, "area", "HubType", "x", "y", "Num_Modes", "bus_terminal"]].head(8))""",
    ),
    (
        "code",
        r"""#@title 4. Geometry: one point per hub, WGS84 -> ITM (fields X, Y)
if not (hubs["x"].between(33.5, 36.5).all() and hubs["y"].between(29.0, 34.0).all()):
    raise SystemExit("STOP: x / y of the workbook are not longitude / latitude in degrees (WGS84) as expected.")

points = gpd.GeoSeries(gpd.points_from_xy(hubs["x"], hubs["y"]), index=hubs.index, crs="EPSG:4326").to_crs("EPSG:2039")
out["X"] = points.x.round(2)  # ITM easting, metres
out["Y"] = points.y.round(2)  # ITM northing, metres
RULES["X"] = "ITM easting (m) of the hub centre: workbook x, y (WGS84) projected to EPSG:2039"
RULES["Y"] = "ITM northing (m) of the hub centre"

if not (out["X"].between(100_000, 300_000).all() and out["Y"].between(350_000, 820_000).all()):
    raise SystemExit("STOP: projected coordinates fall outside Israel; check x / y in the workbook.")
print(f"{len(points)} points in EPSG:2039. X {out['X'].min():,.0f} to {out['X'].max():,.0f}, Y {out['Y'].min():,.0f} to {out['Y'].max():,.0f}")
print("The point is the centre of the hub's H3 cells (the cells that hold its model nodes), not a surveyed location.")
show(pd.concat([hubs[["group", NAME_COLUMN, "x", "y"]], out[["X", "Y"]]], axis=1).head(8))""",
    ),
    (
        "code",
        r"""#@title 5. Identity and area: OBJECTID, ID, Name, District, Metropolin
import ast

H3_CELL_LENGTH = 15  # characters of one H3 index


def h3_cells(value):
    # the workbook stores the list as text: "['8a2db04d6017fff', '8a2db04d6087fff']"
    cells = ast.literal_eval(value) if isinstance(value, str) else list(value)
    return sorted(set(str(c) for c in cells))


def h3_key(cells):
    # number of cells, then the cells in sorted order: ['8a2db04d6017fff'] -> '18a2db04d6017fff'
    return f"{len(cells)}{''.join(cells)}"


def h3_key_cells(key):
    # the way back: the cells are the last 15 x n characters, the count is what stands before them
    n = len(key) // H3_CELL_LENGTH
    count, body = key[: len(key) - n * H3_CELL_LENGTH], key[len(key) - n * H3_CELL_LENGTH:]
    if not count.isdigit() or int(count) != n:
        raise ValueError(f"not an H3 key: {key}")
    return [body[i * H3_CELL_LENGTH: (i + 1) * H3_CELL_LENGTH] for i in range(n)]


sequence = pd.Series(range(1, len(hubs) + 1), index=hubs.index)
if OBJECTID_FROM == "h3":
    cells = hubs["h3_index"].map(h3_cells)
    odd = hubs.loc[cells.map(lambda cs: not cs or any(len(c) != H3_CELL_LENGTH for c in cs)), "group"]
    if len(odd):
        raise SystemExit(f"STOP: h3_index is empty or not made of {H3_CELL_LENGTH}-character cells in groups {sorted(odd)}.")
    out["OBJECTID"] = cells.map(h3_key)
    if not (out["OBJECTID"].map(h3_key_cells) == cells).all():
        raise SystemExit("STOP: an H3 key does not decode back to its cells.")
    longest = int(out["OBJECTID"].str.len().max())
    if longest > 254:
        raise SystemExit(f"STOP: an H3 key is {longest} characters; a shapefile text field holds 254 (16 cells). Choose another OBJECTID_FROM in step 1.")
    RULES["OBJECTID"] = "text key of the hub's H3 cells: number of cells, then the 15-character cells in sorted order (workbook 'h3_index')"
    print(f"OBJECTID = H3 key. Cells per hub: {cells.map(len).value_counts().sort_index().to_dict()}; longest key {longest} characters; every key decodes back to its cells.")
else:
    out["OBJECTID"] = hubs["group"] if OBJECTID_FROM == "group" else sequence
    RULES["OBJECTID"] = "workbook 'group'" if OBJECTID_FROM == "group" else "running number 1..N in group order"
out["ID"] = hubs["group"] if ID_FROM == "group" else sequence
RULES["ID"] = "workbook 'group'" if ID_FROM == "group" else "running number 1..N in group order"

out["Name"] = hubs[NAME_COLUMN].astype(str).str.strip()
RULES["Name"] = f"workbook '{NAME_COLUMN}'"

out["Metropolin"] = hubs["Metro"].astype(str).str.strip()
RULES["Metropolin"] = "workbook 'Metro' (the metropolitan area; outside the metropolitan areas it is a district name)"

if DISTRICTS_PATH:
    districts = read_layer(DISTRICTS_PATH).to_crs("EPSG:2039")
    if DISTRICTS_NAME_FIELD not in districts.columns:
        raise SystemExit(f"STOP: the districts layer has no field '{DISTRICTS_NAME_FIELD}'. Its fields: {list(districts.columns)}")
    pts = gpd.GeoDataFrame({"row": hubs.index}, geometry=points.values, crs="EPSG:2039")
    hit = gpd.sjoin_nearest(pts, districts[[DISTRICTS_NAME_FIELD, "geometry"]], how="left", distance_col="dist_m")
    hit = hit.drop_duplicates("row").set_index("row")
    out["District"] = hit[DISTRICTS_NAME_FIELD].astype(str).str.strip().reindex(hubs.index)
    RULES["District"] = f"district polygon that holds the point: field '{DISTRICTS_NAME_FIELD}' of {os.path.basename(DISTRICTS_PATH)}"
    print(f"District from {os.path.basename(DISTRICTS_PATH)}; {int((hit['dist_m'] > 0).sum())} hub(s) outside every polygon took the nearest district.")
else:
    out["District"] = hubs["area"].astype(str).str.strip()
    RULES["District"] = "workbook 'area' (same values as Metropolin: a metropolitan area or a district)"
    print("DISTRICTS_LAYER is blank: District = the workbook column 'area'. It holds the same values as Metropolin (see the table).")

print("OBJECTID:", RULES["OBJECTID"])
print("ID      :", RULES["ID"])
show(pd.concat([hubs[["group"]], out[["OBJECTID", "ID", "Name"]]], axis=1).head(6))
show(pd.crosstab(out["District"], out["Metropolin"], margins=True, margins_name="total"), "\nHubs by District (rows) and Metropolin (columns):")""",
    ),
    (
        "code",
        r"""#@title 6. Authority and AuthorityC: the municipal polygon that holds each point
NAME_GUESSES = ["muni_heb", "mun_heb", "muni_name", "shem_rashut", "rashut", "shem_yishuv", "shem_yis", "name_heb", "heb_name", "authority", "name", "shem"]
CODE_GUESSES = ["cr_lamas", "lamas", "code_lamas", "cbs_code", "semel_yishuv", "semel_yish", "semel", "muni_code", "mun_code", "auth_code", "code", "cr_pnim"]


def pick(columns, wanted, guesses, what):
    if wanted:
        if wanted not in columns:
            raise SystemExit(f"STOP: the municipal layer has no field '{wanted}'. Its fields: {list(columns)}")
        return wanted
    lower = {c.lower(): c for c in columns}
    for g in guesses:
        if g in lower:
            return lower[g]
    raise SystemExit(f"STOP: could not tell which field of the municipal layer is the {what}.\nIts fields: {list(columns)}\nType the field name in step 1 and run again from step 1.")


def code_text(v):
    # 5000.0 -> "5000"; text codes stay as they are
    if pd.isna(v):
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


if not MUNI_PATH:
    out["Authority"] = TEXT_NOT_AVAILABLE
    out["AuthorityC"] = TEXT_NOT_AVAILABLE
    RULES["Authority"] = RULES["AuthorityC"] = "not filled: no municipal layer was given"
    print("No municipal layer: Authority and AuthorityC =", repr(TEXT_NOT_AVAILABLE))
else:
    muni = read_layer(MUNI_PATH)
    if muni.crs is None:
        raise SystemExit("STOP: the municipal layer has no coordinate system (.prj). Define it in GIS and run again.")
    attrs = [c for c in muni.columns if c != "geometry"]
    print(f"{os.path.basename(MUNI_PATH)}: {len(muni)} polygons, CRS {muni.crs.to_string()}. Fields: {attrs}")
    name_f = pick(attrs, MUNI_NAME_FIELD.strip(), NAME_GUESSES, "authority name")
    code_f = pick(attrs, MUNI_CODE_FIELD.strip(), CODE_GUESSES, "authority code")
    print(f"name field: {name_f}   code field: {code_f}")
    show(muni[[name_f, code_f]].head(5), "First rows of the layer:")

    muni = muni[[name_f, code_f, "geometry"]].to_crs("EPSG:2039")
    pts = gpd.GeoDataFrame({"row": hubs.index}, geometry=points.values, crs="EPSG:2039")
    hit = gpd.sjoin_nearest(pts, muni, how="left", max_distance=float(MUNI_NEAREST_MAX_M), distance_col="dist_m")
    several = hit[hit["row"].duplicated(keep=False)]
    hit = hit.drop_duplicates("row").set_index("row").reindex(hubs.index)

    found = hit[name_f].notna()
    out["Authority"] = hit[name_f].astype(object).where(found, TEXT_NOT_AVAILABLE).astype(str).str.strip()
    out["AuthorityC"] = hit[code_f].map(code_text).where(found, TEXT_NOT_AVAILABLE)
    out.loc[out["AuthorityC"] == "", "AuthorityC"] = TEXT_NOT_AVAILABLE
    RULES["Authority"] = f"municipal polygon that holds the point: field '{name_f}' of {os.path.basename(MUNI_PATH)}"
    RULES["AuthorityC"] = f"same polygon, field '{code_f}'"

    inside = int((hit["dist_m"] == 0).sum())
    near = hit[found & (hit["dist_m"] > 0)]
    print(f"\n{inside} hubs inside a polygon, {len(near)} took the nearest polygon within {MUNI_NEAREST_MAX_M} m, {int((~found).sum())} without an authority.")
    if len(near):
        show(pd.concat([hubs.loc[near.index, ["group", NAME_COLUMN]], out.loc[near.index, ["Authority"]], near["dist_m"].round(0)], axis=1), "Nearest polygon (check these):")
    if (~found).any():
        show(hubs.loc[~found, ["group", NAME_COLUMN, "x", "y"]], f"No polygon within {MUNI_NEAREST_MAX_M} m (value {TEXT_NOT_AVAILABLE!r}):")
    if len(several):
        print(f"Note: {several['row'].nunique()} hub(s) lie in overlapping polygons (or at equal distance from two); the first one was taken:")
        show(hubs.loc[sorted(several["row"].unique()), ["group", NAME_COLUMN]])
    show(out["Authority"].value_counts().rename("hubs").to_frame().head(15), "\nHubs per authority (top 15):")""",
    ),
    (
        "code",
        r"""#@title 7. Address: reverse geocoding of the hub points (with a cache file)
import json
import time
import urllib.parse
import urllib.request

CACHE_PATH = os.path.join(OUTPUT_DIR, "geocode_cache.csv")


def compose_address(answer):
    # "street number, town" from a Nominatim-style answer; the start of display_name when there is no street
    a = answer.get("address") or {}
    street = a.get("road") or a.get("pedestrian") or a.get("square") or ""
    town = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or a.get("suburb") or ""
    first = f"{street} {a.get('house_number', '')}".strip()
    parts = [p for p in (first, town) if p]
    if street and parts:
        return ", ".join(parts)
    return ", ".join(str(answer.get("display_name", "")).split(", ")[:3])


def fallback_address(i):
    # the spec accepts a verbal description of the place: hub name, and the authority when it is known
    authority = out.at[i, "Authority"]
    return out.at[i, "Name"] if authority == TEXT_NOT_AVAILABLE else f"{out.at[i, 'Name']}, {authority}"


key = hubs["y"].round(6).astype(str) + "," + hubs["x"].round(6).astype(str)  # "lat,lon"
cache = {}
if os.path.exists(CACHE_PATH):
    old = pd.read_csv(CACHE_PATH, dtype=str).dropna(subset=["address"])
    cache = dict(zip(old["latlon"], old["address"]))

errors = []
if GEOCODE:
    todo = [i for i in hubs.index if key[i] not in cache]
    print(f"{len(hubs) - len(todo)} addresses from the cache, {len(todo)} to ask for (about {len(todo) * GEOCODER_PAUSE_S / 60:.1f} minutes).")
    for n, i in enumerate(todo, 1):
        try:
            query = urllib.parse.urlencode({"format": "jsonv2", "lat": hubs.at[i, "y"], "lon": hubs.at[i, "x"], "zoom": 18, "addressdetails": 1})
            request = urllib.request.Request(f"{GEOCODER_URL}?{query}", headers={"User-Agent": GEOCODER_USER_AGENT, "Accept-Language": "he"})
            with urllib.request.urlopen(request, timeout=30) as reply:
                text = compose_address(json.loads(reply.read().decode("utf-8")))
            if text:
                cache[key[i]] = text
            else:
                errors.append((hubs.at[i, "group"], "empty answer"))
        except Exception as e:  # one failed request must not stop the run; the hub gets the fallback text
            errors.append((hubs.at[i, "group"], f"{type(e).__name__}: {e}"[:120]))
            if len(errors) == 5 and len(errors) == n:
                print("The first 5 requests all failed; stopping the geocoding. First error:", errors[0][1])
                break
        if n % 20 == 0:
            print(f"  {n} / {len(todo)}")
        time.sleep(GEOCODER_PAUSE_S)
    pd.DataFrame({"latlon": list(cache), "address": list(cache.values())}).to_csv(CACHE_PATH, index=False, encoding="utf-8-sig")
    print("cache written:", CACHE_PATH)
else:
    print("GEOCODE is off.", f"{sum(k in cache for k in key)} addresses found in an earlier cache." if cache else "")

geocoded = key.map(lambda k: k in cache)
out["Address"] = [cache[key[i]] if geocoded[i] else fallback_address(i) for i in hubs.index]
RULES["Address"] = (f"reverse geocoding of the point ({GEOCODER_URL}); " if GEOCODE or geocoded.any() else "") + "'hub name, authority' where there is no geocoded address"
print(f"\nAddress: {int(geocoded.sum())} geocoded, {int((~geocoded).sum())} 'hub name, authority'.")
if errors:
    print(f"{len(errors)} request(s) failed, for example group {errors[0][0]}: {errors[0][1]}")
show(pd.concat([hubs[["group"]], out[["Name", "Address"]], geocoded.rename("geocoded")], axis=1).head(12))""",
    ),
    (
        "code",
        r"""#@title 8. Mode flags: Train, LRT, BRT, Bus_Termin, Cable_car, Metro, Mix_using
def present(columns):
    # 1 when the hub has at least one line in any of the columns
    return (hubs[columns].fillna(0).sum(axis=1) > 0).astype("int32")


out["Train"] = present(RAIL_COLUMNS)
out["LRT"] = present(["LRT Lines"])
out["BRT"] = present(["BRT Lines"])
out["Cable_car"] = present(["Cable Line Lines"])
out["Metro"] = present(["Metro Lines"])
out["Bus_Termin"] = (hubs["bus_terminal"].fillna(0) >= BUS_TERMINAL_MIN_CLASS).astype("int32")
RULES["Train"] = "1 when Suburban Rail Lines + HighSpeed Rail Lines + Interurban Rail Lines > 0 (2050 network)"
RULES["LRT"] = "1 when LRT Lines > 0 (2050 network)"
RULES["BRT"] = "1 when BRT Lines > 0 (2050 network)"
RULES["Cable_car"] = "1 when Cable Line Lines > 0 (2050 network)"
RULES["Metro"] = "1 when Metro Lines > 0 (2050 network)"
RULES["Bus_Termin"] = f"1 when bus_terminal >= {BUS_TERMINAL_MIN_CLASS}: a terminal of the 2050 terminal strategy within 200 m of the hub"

FLAGS = ["Train", "LRT", "BRT", "Cable_car", "Metro", "Bus_Termin"]
n_flags = out[FLAGS].sum(axis=1)
mix_num_modes = (hubs["Num_Modes"] >= 2).astype("int32")
mix_flags = (n_flags >= 2).astype("int32")
out["Mix_using"] = mix_num_modes if MIX_RULE == "num_modes" else mix_flags
RULES["Mix_using"] = ("1 when Num_Modes >= 2 (each rail type and the funicular count as a mode)" if MIX_RULE == "num_modes"
                      else "1 when at least two of Train, LRT, BRT, Cable_car, Metro, Bus_Termin are 1")

show(out[FLAGS + ["Mix_using"]].sum().rename("hubs with 1").to_frame().T, f"Of {len(out)} hubs:")
print("\nTerminal class (workbook bus_terminal) against Bus_Termin:")
print(pd.crosstab(hubs["bus_terminal"], out["Bus_Termin"]).to_string())

differ = mix_num_modes != mix_flags
print(f"\nMix_using follows the rule '{MIX_RULE}'. The two rules disagree on {int(differ.sum())} hub(s):")
if differ.any():
    show(pd.concat([hubs.loc[differ, ["group", NAME_COLUMN, "Mode_Planned" if "Mode_Planned" in hubs.columns else "Num_Modes", "Num_Modes"]],
                    n_flags[differ].rename("flags_set"), out.loc[differ, ["Bus_Termin", "Mix_using"]]], axis=1))
if "Funicular Lines" in hubs.columns and (hubs["Funicular Lines"].fillna(0) > 0).any():
    f = hubs["Funicular Lines"].fillna(0) > 0
    print(f"\n{int(f.sum())} hub(s) have a funicular line, a mode the spec has no field for:", ", ".join(hubs.loc[f, NAME_COLUMN]))""",
    ),
    (
        "code",
        r"""#@title 9. Comments, the fields with no source in the project, and the constants Source, UpdateN, D_Update
import datetime

import openpyxl

for field in ("Bus_statio", "Park&Ride", "Bike_acsse", "Status"):
    out[field] = INT_NOT_AVAILABLE
    RULES[field] = f"not in the project: {INT_NOT_AVAILABLE} in every row"
for field in ("Planner", "Plan"):
    out[field] = TEXT_NOT_AVAILABLE
    RULES[field] = f"not in the project: {TEXT_NOT_AVAILABLE!r} in every row"

if COMMENTS_COLUMN.strip():
    if COMMENTS_COLUMN.strip() not in hubs.columns:
        raise SystemExit(f"STOP: COMMENTS_COLUMN '{COMMENTS_COLUMN}' is not a column of the workbook.")
    out["Comments"] = hubs[COMMENTS_COLUMN.strip()].astype(str).str.strip()
    RULES["Comments"] = f"workbook '{COMMENTS_COLUMN.strip()}'"
else:
    out["Comments"] = TEXT_NOT_AVAILABLE
    RULES["Comments"] = f"not in use: {TEXT_NOT_AVAILABLE!r} in every row"

out["Source"] = SOURCE_TEXT
out["UpdateN"] = UPDATER_TEXT
RULES["Source"] = RULES["UpdateN"] = "constant text"

if DATA_MONTH.strip():
    month = datetime.datetime.strptime(DATA_MONTH.strip(), "%Y-%m")
    month_from = "DATA_MONTH of step 1"
else:
    book = openpyxl.load_workbook(RESULTS_PATH, read_only=True)
    month = book.properties.created
    book.close()
    month_from = "creation date stored inside the workbook"
    if month is None:
        month = datetime.datetime.fromtimestamp(os.path.getmtime(RESULTS_PATH))
        month_from = "modification time of the workbook file (it stores no creation date)"
out["D_Update"] = month.strftime("%m%Y" if D_UPDATE_FORMAT == "MMYYYY" else "%m.%Y")
RULES["D_Update"] = f"{D_UPDATE_FORMAT}, from the {month_from} ({month:%Y-%m-%d})"

print(f"D_Update = {out['D_Update'].iloc[0]}  ({month_from}: {month:%Y-%m-%d})")
print(f"Source   = {SOURCE_TEXT}")
print(f"UpdateN  = {UPDATER_TEXT}")
print("Comments =", f"workbook column '{COMMENTS_COLUMN.strip()}': {out['Comments'].value_counts().to_dict()}" if COMMENTS_COLUMN.strip() else "not in use")
print(f"Not in the project ({INT_NOT_AVAILABLE} / {TEXT_NOT_AVAILABLE!r}): Bus_statio, Park&Ride, Bike_acsse, Status, Planner, Plan" + ("" if COMMENTS_COLUMN.strip() else ", Comments"))""",
    ),
    (
        "code",
        r"""#@title 10. Put the fields in the order of the spec and check them
# (field name, Hebrew alias in the spec, type). The names are those of the field list in the spec (section 1.3.2 א),
# except two: "Planner" (the list says "Palnner", the field sheet "Planner") and "UpdateN" (the list gives the
# Hebrew "גורם מעדכן", which does not fit a shapefile field name; the field sheet says "UpdateN").
FIELDS = [
    ("OBJECTID", 'מס"ד פנימי', "str" if OBJECTID_FROM == "h3" else "int"), ("ID", 'מס"ד', "int"), ("Name", "שם", "str"),
    ("District", "מחוז", "str"), ("Metropolin", "מטרופולין", "str"),
    ("Authority", "שם רשות מקומית", "str"), ("AuthorityC", "קוד רשות מקומית", "str"),
    ("X", "קואורדינטה X", "float"), ("Y", "קואורדינטה Y", "float"), ("Address", "כתובת", "str"),
    ("Train", "רכבת כבדה", "int"), ("LRT", "רכבת קלה", "int"), ("BRT", "מערכת אוטובוסים מהירה - BRT", "int"),
    ("Bus_Termin", "מסוף תחבורה ציבורית", "int"), ("Bus_statio", "תחנות לתחבורה ציבורית", "int"),
    ("Cable_car", "רכבל", "int"), ("Metro", "מטרו", "int"), ("Mix_using", "עירוב שימושים", "int"),
    ("Park&Ride", "חנה וסע", "int"), ("Bike_acsse", "מתקני אופניים", "int"), ("Status", "סטטוס", "int"),
    ("Planner", "גוף מתכנן", "str"), ("Plan", 'תכנית המתח"מ', "str"), ("Comments", "הערות", "str"),
    ("Source", "מקור נתונים", "str"), ("UpdateN", "שם גורם מעדכן", "str"), ("D_Update", "חודש ושנה", "str"),
]
# To write a field under another name (for example ArcGIS does not accept "&"): {"Park&Ride": "Park_Ride"}
FIELD_RENAMES = {}

names = [f[0] for f in FIELDS]
missing = [n for n in names if n not in out.columns]
if missing:
    raise SystemExit(f"STOP: field(s) {missing} were not filled. Run steps 3 to 9 in order, without skipping one.")


def fit(text, limit=254):
    # a shapefile text field holds 254 bytes; cut on a whole character
    raw = str(text).encode("utf-8")
    return raw[:limit].decode("utf-8", errors="ignore") if len(raw) > limit else str(text)


table = pd.DataFrame(index=out.index)
cut = {}
for name, _, kind in FIELDS:
    if kind == "int":
        table[name] = out[name].astype("int32")
    elif kind == "float":
        table[name] = out[name].astype("float64")
    else:
        text = out[name].astype(str)
        table[name] = text.map(fit)
        if (table[name] != text).any():
            cut[name] = int((table[name] != text).sum())
table = table.rename(columns=FIELD_RENAMES)
written = list(table.columns)

problems = []
if table.isna().any().any():
    problems.append(f"empty values in {list(table.columns[table.isna().any()])}")
blank = [c for c in table.columns if table[c].dtype == object and (table[c].astype(str).str.strip() == "").any()]
if blank:
    problems.append(f"blank text in {blank}")
too_long = [c for c in written if len(c.encode("utf-8")) > 10]
if too_long:
    problems.append(f"field names longer than 10 bytes: {too_long}")
for c in ("OBJECTID", "ID"):
    if table[c].duplicated().any():
        problems.append(f"{c} is not unique")
for c in ("Train", "LRT", "BRT", "Bus_Termin", "Cable_car", "Metro", "Mix_using"):
    if not table[c].isin([0, 1]).all():
        problems.append(f"{c} has values other than 0 / 1")
if problems:
    raise SystemExit("STOP: the table does not meet the spec:\n  - " + "\n  - ".join(problems))

report = pd.DataFrame({
    "field": written,
    "alias_he": [f[1] for f in FIELDS],
    "type": [{"int": "Integer", "float": "Double", "str": "Text"}[f[2]] for f in FIELDS],
    "filled_from": [RULES[n] for n in names],
    "rows_not_available": [int((out[n] == (INT_NOT_AVAILABLE if k == "int" else TEXT_NOT_AVAILABLE)).sum()) if k != "float" else 0 for n, _, k in FIELDS],
    "example": [str(table[c].iloc[0]) for c in written],
})
print(f"OK: {len(table)} rows x {len(written)} fields, none empty, names within 10 bytes, OBJECTID and ID unique, flags are 0 / 1.")
if cut:
    print("Text cut to 254 bytes:", cut)
odd = [c for c in written if not c.replace("_", "").isalnum() or not c.isascii()]
if odd:
    print(f"Note: {odd} holds a character that some GIS software replaces on import (ArcGIS turns '&' into '_'). Use FIELD_RENAMES above to choose the name yourself.")
show(report)""",
    ),
    (
        "code",
        r"""#@title 11. Write the shapefile, read it back and zip it
import glob
import zipfile

layer = gpd.GeoDataFrame(table, geometry=points.values, crs="EPSG:2039")
base = os.path.join(OUTPUT_DIR, LAYER_NAME)
for stale in glob.glob(base + ".*"):
    if os.path.splitext(stale)[1].lower() in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        os.remove(stale)
layer.to_file(base + ".shp", driver="ESRI Shapefile", encoding="UTF-8", engine="pyogrio")
report.to_csv(base + "_fields.csv", index=False, encoding="utf-8-sig")

# Read the file back and compare it with the table: this is the check that nothing was lost in the DBF.
back = gpd.read_file(base + ".shp", engine="pyogrio")
problems = []
if len(back) != len(layer):
    problems.append(f"{len(back)} rows on disk, {len(layer)} in the table")
if [c for c in back.columns if c != "geometry"] != written:
    problems.append(f"fields on disk: {[c for c in back.columns if c != 'geometry']}")
else:
    for c in written:
        same = (back[c] - layer[c]).abs().max() < 0.005 if layer[c].dtype == "float64" else (back[c].astype(str).values == layer[c].astype(str).values).all()
        if not same:
            problems.append(f"values of {c} changed on disk")
if back.crs is None or back.crs.to_epsg() != 2039:
    problems.append(f"CRS on disk: {back.crs}")
if not (back.geom_type == "Point").all() or back.geometry.distance(layer.geometry).max() > 0.001:
    problems.append("geometry changed on disk")
if open(base + ".cpg").read().strip().upper() not in ("UTF-8", "UTF8"):
    problems.append("the .cpg file does not say UTF-8")
if problems:
    raise SystemExit("STOP: the shapefile on disk differs from the table:\n  - " + "\n  - ".join(problems))

zip_path = base + "_shp.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        z.write(base + ext, os.path.basename(base + ext))
    z.write(base + "_fields.csv", os.path.basename(base + "_fields.csv"))

print(f"OK: {len(back)} points, {len(written)} fields, EPSG:2039, UTF-8; the file on disk equals the table.")
print("field types on disk:", {c: str(back[c].dtype) for c in written})
for path in sorted(glob.glob(base + "*")):
    print(f"  {os.path.getsize(path) / 1024:8.1f} KB  {path}")
show(back.drop(columns="geometry").head(5).T, "\nThe first 5 hubs as read from the shapefile:")""",
    ),
    (
        "code",
        r"""#@title 12. (Optional) The same table on schematic polygons built from the H3 cells
# The spec asks for the boundary of the hub compound. The project has no such boundary. These polygons are
# the H3 cells (resolution 10, about 150 m across) that hold the hub's model nodes: a schematic footprint,
# not a surveyed boundary. A hub whose cells do not touch becomes a multi-part polygon.
if not WRITE_H3_POLYGONS:
    print("WRITE_H3_POLYGONS is off: skipped.")
elif "h3_index" not in hubs.columns:
    print("The workbook has no h3_index column: skipped.")
else:
    import ast
    try:
        import h3
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "h3>=4.1,<5"], check=True)
        import h3
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    def hub_polygon(cells_text):
        cells = ast.literal_eval(cells_text) if isinstance(cells_text, str) else list(cells_text)
        return unary_union([Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)]) for c in cells])

    shapes = gpd.GeoSeries(hubs["h3_index"].map(hub_polygon).values, crs="EPSG:4326").to_crs("EPSG:2039")
    polygons = gpd.GeoDataFrame(table, geometry=shapes.values, crs="EPSG:2039")
    poly_base = os.path.join(OUTPUT_DIR, LAYER_NAME + "_h3poly")
    for stale in glob.glob(poly_base + ".*"):
        os.remove(stale)
    polygons.to_file(poly_base + ".shp", driver="ESRI Shapefile", encoding="UTF-8", engine="pyogrio")
    with zipfile.ZipFile(poly_base + "_shp.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
            z.write(poly_base + ext, os.path.basename(poly_base + ext))
    back_poly = gpd.read_file(poly_base + ".shp", engine="pyogrio")
    print(f"OK: {len(back_poly)} polygons ({int((shapes.geom_type == 'MultiPolygon').sum())} multi-part), area {shapes.area.min():,.0f} to {shapes.area.max():,.0f} m2.")
    print("written:", poly_base + "_shp.zip")""",
    ),
    (
        "code",
        r"""#@title 13. (Optional, Colab) Download the zip to this computer
if IN_COLAB:
    from google.colab import files
    files.download(zip_path)
else:
    print("Not on Colab. The layer is here:", zip_path)""",
    ),
]


def build(cells=CELLS, name="hubs_run.ipynb") -> dict:
    out = []
    for kind, source in cells:
        cell = {"cell_type": kind, "metadata": {}, "source": source}
        if kind == "code":
            cell.update({"execution_count": None, "outputs": []})
        out.append(cell)
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "colab": {"name": name, "provenance": []},
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
            "language_info": {"name": "python"},
        },
        "cells": out,
    }


if __name__ == "__main__":
    notebooks = (
        (CELLS, "hubs_run.ipynb"),
        (STATUS_CELLS, "hubs_line_status.ipynb"),
        (MAP_CELLS, "hubs_missing_map.ipynb"),
        (HATZAV_CELLS, "hubs_hatzav_layer.ipynb"),
    )
    for cells, name in notebooks:
        out = Path(__file__).with_name(name)
        out.write_text(json.dumps(build(cells, name), ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote", out)
