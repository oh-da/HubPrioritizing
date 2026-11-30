# Mass-Transit Network Database Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A registry of mass-transit lines, nodes and demand kept per מרחב and מקור, with a build step that decides each station's demand source by written rules and writes the inputs `hubs run` reads plus relational Parquet tables.

**Architecture:** A new package `src/network_registry/` of pure DataFrame functions (pattern of `src/compare/`) reads CSV packages under `data/network/`, forms stations, resolves one demand value per station, checks, and writes a build directory. The scored pipeline changes only in its demand stage: a `demand_source` key selects an exact lookup in the build's resolved table. Deliveries enter through a staged import with a change report.

**Tech Stack:** Python 3.10+, pandas, geopandas, shapely, h3, pyarrow, PyYAML, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-30-mtn-network-database-design.md` (sections are cited as Q1-Q15). Read it before any task.

## Status

- **Part I (Tasks 1-11): done on 2026-11-30**, branch `feature/mtn-network-database`, with one whole-branch review and its fixes. Suite: 529 passed; the one failure (`tests/unit/test_inputs.py::test_real_samples_discover_and_validate`) existed before this work.
- **Task 10, Step 3 is open**: the planner has not reviewed `data/network/bootstrap/line_map_v1_1.csv` or the decisions; `data/network/` was written from the draft map and is re-bootstrapped after the review.
- **Part II (Tasks 12-17): not started.**
- Decisions taken during Part I that differ from this plan or the spec:
  - a line with fewer than 2 nodes is a warning, not an error (V1.1 has `R326-1`, `R326-2`);
  - an override is checked before the single-candidate shortcut, so a mistyped one stops the build;
  - `check_registry` takes `known_areas`; a rule for an area the base layer lacks, or two rules for one system and area, stop the build;
  - a line `status` other than `active` / `retired` stops the build; demand below `-demand_equal_tol` stops it;
  - `write_build` refuses any input file name `hubs run` accepts and cleans only a directory that holds `network_manifest.json`;
  - `TABLE_KEYS` foreign keys are `{child columns: (parent table, parent columns)}`;
  - the acceptance test asserts members, tier, demand, score and rank order, not rank numbers.

## Read this first

A common misreading of this plan is that it rewrites how the network enters the model. It does
not: Part I must leave every score and rank of today's V1.1 run unchanged, and the test of
Task 10 is what proves it. Change comes only afterwards, one recorded delivery at a time.

- **Part I (Tasks 1-11)** needs no delivery from outside. Its one planner input is the review
  of the line map of Task 9.
- **Part II (Tasks 12-17)** is the import. Tasks 12-14 need only CSV files. Tasks 15-16 are
  built against synthetic shapefiles and are **confirmed on the first real delivery** (planner
  decision, 2026-11-30: implementation starts when data is available).
- Out of this plan (spec phase 4): `hubs network diff`, the Emme-export door, the registry
  page in `hubs serve`.

## Global Constraints

- Scoring, grouping, tiers, the 70-column workbook and every existing output of `hubs run` stay unchanged; `pytest` must stay green after every task.
- Two demand candidates of one station are **never summed** and never silently preferred: undecided = build error.
- No automatic renaming: a colliding node number or line ID stops the build until `node_aliases.csv` / `line_aliases.csv` decides.
- Identity: node = `(space, source, node)`; line = `(space, source, line_id)`; package key string = `"<space>/<source>"`.
- All registry and build CSV files: UTF-8 with BOM (`encoding="utf-8-sig"`), read with `src.pipeline.inputs.read_csv_auto`. Coordinates `X`, `Y` in EPSG:2039.
- `node` is an integer everywhere (`400020`, never `400020.0` or `"400020 "`).
- `mode_planned` vocabulary: `BRT`, `LRT`, `Metro`, `Suburban Rail`, `Interurban Rail`, `HighSpeed Rail`, `Cable Line`, `Funicular`.
- Defaults (keys of `RegistryConfig`): `node_position_tolerance_m = 150.0`, `station_link_tolerance_m = 300.0`, `demand_ratio_warn = 3.0`, `demand_equal_tol = 0.5`, `h3_resolution = 10`.
- Pure functions on DataFrames; findings on `src.pipeline.report.RunReport`; no module reads or writes files except `package.py`, `build.py` (writers), `db_export.py` (writer), `import_delivery.py` (readers) and `run.py`.
- Google-style docstrings; no hardcoded paths; Hebrew text must survive a write/read round trip.
- Commit messages carry no model identifier.

## Review Focus

1. **Node numbers arrive as floats or padded text** (`400020.0`, `" 400020"`) in a delivery CSV or a hand-edited table: they must match `400020`. Test in Task 1 and Task 13.
2. **A demand CSV lists a node on several rows** (one row per period): the rows are summed and the node is listed as a warning in the import report, as `process_sheet` does today. Test in Task 13.
3. **A station's cell is outside the base layer** (area `Unknown`): the `*` rule applies; no crash, no silent 0. Test in Task 3.
4. **`hubs network build` into a directory that already holds another build's files**: `hubs run` picks inputs by the date in the file name, so the build must refuse unless `--overwrite` (which deletes the earlier build files first). Test in Task 5.
5. **`hubs network apply` after the package changed since staging**: apply refuses and says to import again. Test in Task 13.

## File Structure

```
src/network_registry/
├── __init__.py
├── settings.py          # RegistryConfig (+ load_registry_config)
├── package.py           # Package, Registry, column constants, read_registry / write_package / write_table
├── stations.py          # network_nodes, form_stations, station_areas, propose_links
├── resolve.py           # demand_candidates, resolve_demand
├── checks.py            # check_registry
├── build.py             # assign_export_ids, build_network, write_build, BuildResult
├── db_export.py         # db_tables, write_db (Parquet, schema.sql, databricks_load.sql)
├── bootstrap.py         # draft_line_map, v11_node_demand, bootstrap_registry
├── changes.py           # package_changes, write_import_report
├── import_delivery.py   # read_demand_csv, read_line_delivery, stage_delivery, apply_staged
└── run.py               # *_from_cli functions behind `hubs network ...`
src/pipeline/demand.py   # + assign_resolved_demand
src/pipeline/settings.py # + demand_source
src/pipeline/inputs.py   # + demand_resolved spec; demand required only on the workbook path
src/pipeline/run.py      # choose the demand stage
src/cli.py               # `hubs network` subcommand group
data/network/            # the registry (created by Task 10)
tests/network_synthetic.py                 # make_registry(): the synthetic registry all unit tests share
tests/unit/test_registry_*.py              # one file per module
tests/golden/test_registry_bootstrap.py    # the acceptance test of Q12
docs/NETWORK_DATABASE.md                   # user guide
```

---

# Part I: the registry reproduces today's results

### Task 1: Settings, package format and the synthetic registry

**Files:**
- Create: `src/network_registry/__init__.py`, `src/network_registry/settings.py`, `src/network_registry/package.py`, `tests/network_synthetic.py`
- Test: `tests/unit/test_registry_package.py`

**Interfaces:**
- Produces (`settings.py`): `RegistryConfig` frozen dataclass with the five defaults of Global Constraints, `to_dict()`, `validate()`; `load_registry_config(path: Path | None, overrides: Mapping[str, str]) -> RegistryConfig` (reuse `ConfigError` and `parse_set_overrides` from `src.pipeline.settings`, as `src/compare/settings.py` does).
- Produces (`package.py`), column tuples copied from spec Q5:
  - `LINES_COLS = ("line_id","system","mode_planned","line_name","line_description","status","delivery")`
  - `NODES_COLS = ("node","X","Y","name","system","delivery")`
  - `LINE_NODES_COLS = ("line_id","seq","node","is_stop")`
  - `NODE_DEMAND_COLS = ("node","total_demand","total_transfers","boardings","alightings","delivery")`
  - `SPACES_COLS = ("space","area_label","name_he")`, `SYSTEMS_COLS = ("system","name","network_package")`
  - `STATION_LINKS_COLS = ("station_id","space","source","node","status","distance_m","same_number","notes")`
  - `DEMAND_RULES_COLS = ("system","station_area","prefer","notes")`
  - `DEMAND_OVERRIDES_COLS = ("space","source","node","use_package","notes")`
  - `NODE_ALIASES_COLS = ("space","source","node","export_node","notes")`, `LINE_ALIASES_COLS = ("space","source","line_id","export_id","notes")`
  - `@dataclass Package(space: str, source: str, meta: dict, lines, nodes, line_nodes, node_demand)` with property `key -> "<space>/<source>"`; `meta` is `package.yaml` (`space, source, model, numbering, columns, deliveries`).
  - `@dataclass Registry(root: Path, packages: dict[str, Package], spaces, systems, station_links, demand_rules, demand_overrides, node_aliases, line_aliases)`.
  - `class RegistryError(ValueError)` carrying `problems: list[str]`.
  - `read_registry(root: Path) -> Registry`: a missing curated table reads as an empty frame with its columns; a table missing a required column raises `RegistryError` naming file and column. `node`, `export_node`, `seq` are coerced to int; text columns stripped; `status` blank -> `active`.
  - `write_package(pkg: Package, root: Path) -> Path` and `write_table(df, path: Path) -> None` (UTF-8 BOM, columns in the constant's order).
- Produces (`tests/network_synthetic.py`): `make_registry(root: Path) -> Path` writing exactly:

| Package (`numbering`) | Lines | Nodes (X, Y) | Demand |
|---|---|---|---|
| `alpha/m1` (`fam1`) | `A1` LRT system `alpha`: 101, 102, 103 | 101 (180000, 660000), 102 (181000, 660000), 103 (182000, 660000); demand-only 900 (190000, 670000) system `rail`, name `תחנת בדיקה` | 101: 1000, 102: 2000, 103: 300, 900: 5000 |
| `beta/m1b` (`fam1`) | `B1` BRT system `beta`: 103, 201 | 103 (182000, 660000), 201 (183000, 660000) | 103: 700, 201: 50 |
| `national/rail` (`rail`) | `R1` Suburban Rail system `rail`: 7001, 7002 | 7001 (190050, 670000), 7002 (200000, 680000) | 7001: 8000, 7002: 400 |

  `spaces`: alpha/Alpha, beta/Beta, national/National. `systems`: alpha -> `alpha/m1`, beta -> `beta/m1b`, rail -> `national/rail`. `station_links`: `S000001` = `national/rail:7001` + `alpha/m1:900`, both `confirmed`. `demand_rules`: (`alpha`, `*`, `alpha/m1`), (`beta`, `*`, `alpha/m1`), (`rail`, `AreaX`, `alpha/m1;national/rail`), (`rail`, `*`, `national/rail`). Other tables empty.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip_keeps_hebrew_and_ints(tmp_path):
    reg = read_registry(make_registry(tmp_path))
    assert set(reg.packages) == {"alpha/m1", "beta/m1b", "national/rail"}
    nodes = reg.packages["alpha/m1"].nodes
    assert nodes.loc[nodes.node == 900, "name"].iloc[0] == "תחנת בדיקה"
    assert nodes.node.dtype.kind == "i"

def test_float_and_padded_node_numbers_are_normalised(tmp_path):
    root = make_registry(tmp_path)
    f = root / "packages/alpha/m1/node_demand.csv"
    f.write_text(f.read_text("utf-8-sig").replace("\n101,", "\n 101.0,"), "utf-8-sig")
    d = read_registry(root).packages["alpha/m1"].node_demand
    assert 101 in set(d.node)

def test_missing_column_names_file_and_column(tmp_path):
    root = make_registry(tmp_path)
    f = root / "systems.csv"
    f.write_text("system,name\nalpha,Alpha\n", "utf-8-sig")
    with pytest.raises(RegistryError, match="systems.csv.*network_package"):
        read_registry(root)

def test_registry_config_rejects_non_positive_tolerance():
    with pytest.raises(ConfigError):
        load_registry_config(None, {"station_link_tolerance_m": "0"})
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_package.py -v`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement** `settings.py`, `package.py`, `tests/network_synthetic.py` to the interfaces above.
- [ ] **Step 4: Run** the same command. Expected: 4 passed.
- [ ] **Step 5: Commit** `git commit -m "network registry: package format, settings, synthetic registry"`

### Task 2: Stations

**Files:**
- Create: `src/network_registry/stations.py`
- Test: `tests/unit/test_registry_stations.py`

**Interfaces:**
- Consumes: `Registry`, `RegistryConfig`.
- Produces:
  - `network_nodes(reg: Registry) -> pd.DataFrame`: one row per node on an **active** line: `package, space, source, numbering, node, x, y, systems` (`;`-joined sorted systems of its lines).
  - `form_stations(reg: Registry, cfg: RegistryConfig, report: RunReport | None = None) -> pd.DataFrame`: one row per node that is a network node or a demand-only node: `station_id, package, space, source, node, x, y, on_line (bool), systems`. Rules (spec Q9):
    1. rows of `station_links` with `status == "confirmed"` and the same `station_id` are one station with that id;
    2. implicit: same `numbering`, same `node`, positions within `cfg.node_position_tolerance_m` -> one station, reported as info;
    3. links are transitive (union-find; reuse `src/spatial/merging.py::UnionFind`);
    4. a station without a confirmed link gets `station_id = "<package>:<node>"` of its first row sorted by `(package, node)`.
  - `station_areas(stations: pd.DataFrame, base: pd.DataFrame, resolution: int) -> pd.Series`: `station_id -> area` of the H3 cell of the station's first `on_line` node (WGS84 via pyproj from EPSG:2039; `base` indexed by `h3_index` as `read_base_layer` returns it); a cell absent from `base` gives `"Unknown"`.

- [ ] **Step 1: Write the failing tests**

```python
def stations(tmp_path):
    return form_stations(read_registry(make_registry(tmp_path)), RegistryConfig())

def test_confirmed_link_forms_one_station(tmp_path):
    s = stations(tmp_path)
    linked = s[s.station_id == "S000001"]
    assert set(zip(linked.package, linked.node)) == {("national/rail", 7001), ("alpha/m1", 900)}
    assert linked.loc[linked.node == 900, "on_line"].item() is False

def test_same_numbering_same_number_same_place_is_one_station(tmp_path):
    s = stations(tmp_path)
    ids = set(s.loc[s.node == 103, "station_id"])
    assert ids == {"alpha/m1:103"}

def test_same_number_far_apart_stays_two_stations(tmp_path):
    root = make_registry(tmp_path)
    # move beta's 103 by 2 km
    ...
    s = form_stations(read_registry(root), RegistryConfig())
    assert s.loc[s.node == 103, "station_id"].nunique() == 2

def test_proposed_and_rejected_links_are_ignored(tmp_path): ...   # status 'proposed' -> 900 is its own station
def test_retired_line_nodes_are_not_network_nodes(tmp_path): ...  # A1 retired -> 101, 102 absent from network_nodes
def test_station_area_unknown_outside_base(tmp_path):
    s = stations(tmp_path)
    empty_base = pd.DataFrame(columns=["area", "location"]).rename_axis("h3_index")
    assert set(station_areas(s, empty_base, 10)) == {"Unknown"}
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_stations.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the three functions.
- [ ] **Step 4: Run.** Expected: 6 passed.
- [ ] **Step 5: Commit** `"network registry: stations from links and shared numbering"`

### Task 3: Demand resolution

**Files:**
- Create: `src/network_registry/resolve.py`
- Test: `tests/unit/test_registry_resolve.py`

**Interfaces:**
- Consumes: `form_stations` output, `Registry`.
- Produces:
  - `demand_candidates(reg: Registry, stations: pd.DataFrame) -> pd.DataFrame`: one row per station x package holding a `node_demand` row for one of the station's nodes: `station_id, package, node, total_demand, total_transfers` (blank transfers -> 0.0).
  - `resolve_demand(candidates, stations, areas: pd.Series, rules: pd.DataFrame, overrides: pd.DataFrame, cfg: RegistryConfig, report: RunReport | None = None) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]` returning `(resolved, candidates_with_chosen, problems)`.
    - `resolved`: one row per station with an `on_line` node: `station_id, package, total_demand, total_transfers, n_candidates, decided_by`.
    - Order (spec Q6): (1) one candidate, or all `total_demand` within `cfg.demand_equal_tol` -> first by package name, `decided_by="single"`; (2) an override row whose `(space, source, node)` is one of the station's `on_line` nodes -> `use_package`, `"override"`; an override naming a package that is not a candidate is a problem; (3) rules: for each system of the station, the row with `station_area == area` else the row with `*`; the first package of `prefer` (split on `;`, stripped) that is a candidate; all systems must give the same package -> `"rule"`; (4) otherwise a problem string naming the station, its nodes and every candidate with its value; (5) no candidate -> package `""`, demand 0.0, `"missing"`.
    - A warning per station whose max/min candidate ratio exceeds `cfg.demand_ratio_warn`, naming the winner.

- [ ] **Step 1: Write the failing tests**

```python
def run(tmp_path, areas=None, mutate=None):
    root = make_registry(tmp_path)
    if mutate: mutate(root)
    reg = read_registry(root); cfg = RegistryConfig()
    st = form_stations(reg, cfg)
    ar = pd.Series(areas or {}, dtype=object).reindex(st.station_id.unique()).fillna("Unknown")
    return resolve_demand(demand_candidates(reg, st), st, ar, reg.demand_rules, reg.demand_overrides, cfg)

def by_station(resolved): return resolved.set_index("station_id")

def test_single_candidate(tmp_path):
    r, _, problems = run(tmp_path)
    assert problems == []
    assert by_station(r).loc["alpha/m1:101", ["total_demand", "decided_by"]].tolist() == [1000.0, "single"]

def test_candidates_are_never_summed(tmp_path):
    r, _, _ = run(tmp_path)
    assert by_station(r).loc["alpha/m1:103", "total_demand"] == 300.0     # not 1000

def test_exact_area_rule_beats_star(tmp_path):
    r, _, _ = run(tmp_path, areas={"S000001": "AreaX"})
    assert by_station(r).loc["S000001", ["package", "total_demand", "decided_by"]].tolist() == ["alpha/m1", 5000.0, "rule"]

def test_unknown_area_uses_star_rule(tmp_path):
    r, _, problems = run(tmp_path)                                        # area Unknown
    assert problems == [] and by_station(r).loc["S000001", "total_demand"] == 8000.0

def test_override_beats_rule(tmp_path): ...        # override (national, rail, 7001) -> national/rail with area AreaX -> 8000, "override"
def test_override_to_non_candidate_is_a_problem(tmp_path): ...
def test_no_rule_is_a_problem_listing_candidates(tmp_path): ...   # delete the alpha and beta rules -> problem mentions 'alpha/m1:103', '300' and '700'
def test_two_systems_disagreeing_is_a_problem(tmp_path): ...      # beta rule -> beta/m1b
def test_equal_values_need_no_rule(tmp_path): ...                 # beta's 103 = 300 and no rules -> "single"
def test_missing_candidate_gives_zero_and_missing(tmp_path): ...  # drop 201's demand row
def test_ratio_warning_names_winner(tmp_path): ...                # report has a warning for S000001 only when cfg.demand_ratio_warn < 1.6
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_resolve.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `demand_candidates` and `resolve_demand`.
- [ ] **Step 4: Run.** Expected: 11 passed.
- [ ] **Step 5: Commit** `"network registry: one demand value per station by overrides and rules"`

### Task 4: Checks

**Files:**
- Create: `src/network_registry/checks.py`
- Test: `tests/unit/test_registry_checks.py`

**Interfaces:**
- Consumes: `Registry`, `form_stations` output.
- Produces: `check_registry(reg: Registry, stations: pd.DataFrame, cfg: RegistryConfig, report: RunReport) -> list[str]` returning the error strings (warnings go to `report.warn("registry", ...)`). It implements every row of the table in spec Q13 except the two that `resolve_demand` and `assign_export_ids` own (undecided station; export collisions). `MODES` is the vocabulary of Global Constraints. Hebrew check: reuse `src/utils/encoding_fix.py` on `line_name`, `line_description`, `name`, `name_he`.

- [ ] **Step 1: Write the failing tests**, one per check, each mutating `make_registry` and asserting a substring of the single resulting error or warning:

| Test | Mutation | Expect |
|---|---|---|
| `test_clean_registry_has_no_errors` | none | `[]` |
| `test_line_outside_network_package` | add rail line `R9` to `alpha/m1` | error contains `R9` and `national/rail` |
| `test_duplicate_line_id_in_package` | repeat `A1` row | error contains `A1` |
| `test_line_without_nodes` | remove `A1` rows of `line_nodes` | error |
| `test_line_node_missing_from_nodes` | add `line_nodes` row node 555 | error contains `555` |
| `test_unknown_mode` | `mode_planned = Tram` | error contains `Tram` |
| `test_unknown_package_in_rule` | prefer `gamma/x` | error contains `gamma/x` |
| `test_duplicate_seq_and_short_line` | two tests | errors |
| `test_lookalike_ids_warn` | add line `a-1` to `beta/m1b` | warning naming `A1` and `a-1`, no error |
| `test_incomplete_direction_pair_warns` | add `C-1` without `C-2` | warning |
| `test_unlinked_demand_only_node_warns` | set link status `proposed` | warning contains `900` |
| `test_garbled_hebrew_is_an_error` | name `×ª×—× ×”` | error |

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_checks.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `check_registry`.
- [ ] **Step 4: Run.** Expected: 13 passed.
- [ ] **Step 5: Commit** `"network registry: build checks"`

### Task 5: Build

**Files:**
- Create: `src/network_registry/build.py`
- Test: `tests/unit/test_registry_build.py`

**Interfaces:**
- Consumes: Tasks 1-4.
- Produces:
  - `assign_export_ids(stations, reg) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]`: adds `export_node` to the `on_line` rows (alias when a `node_aliases` row exists for the node key, else the bare number) and returns `(stations, line_export)` where `line_export` has `package, line_id, export_id`. Problems: one `export_node` on two different stations; one `export_id` on two lines; an alias row for a node or line that does not exist.
  - `@dataclass BuildResult(version, nodeslines, lines_mode, demand_resolved, demand_candidates, demand_missing, stations, manifest, report)`.
  - `build_network(reg, base, cfg, version: str, report: RunReport) -> BuildResult`; raises `RegistryError(problems)` when checks, resolution or export IDs return problems. Frames:
    - `nodeslines`: `node, LINE_ID, X, Y` (export numbers and IDs), ordered by package key, line order of `lines.csv`, `seq`; active lines only.
    - `lines_mode`: `Line_ModelName, Mode_Planned, Line_Name, Line_Description, Area` (`Area` = `spaces.area_label`).
    - `demand_resolved`: `node, total_demand, total_transfers, package, station_id, n_candidates, decided_by`, one row per export node. A station with several export nodes carries its demand once: on the export node of the winning package, else on its first export node; the others get 0 and `decided_by = "counted_at:<export_node>"`.
    - `demand_missing`: the `decided_by == "missing"` rows with `x, y` and their lines.
    - `manifest`: `{"version", "registry_commit", "config", "lines": [{package, line_id, export_id, delivery, n_nodes, sha256}], "packages": [...]}` (`registry_commit` via the helper pattern of `versioning._git_commit`).
  - `write_build(result, out_dir: Path, overwrite: bool = False) -> dict[str, Path]` writing `All_nodeslines_<version>.csv`, `Lines_and_Planned_Mode_<version>.csv`, `Demand_resolved_<version>.csv`, `demand_candidates.csv`, `demand_missing.csv`, `network_manifest.json`, `network_check.md` (the report's markdown). Raises `RegistryError` when `out_dir` already holds an `All_nodeslines*`, `Lines_and_Planned_Mode*` or `Demand_resolved*` file of another version, unless `overwrite`, which deletes those first.

- [ ] **Step 1: Write the failing tests**

```python
def build(tmp_path, mutate=None, areas_base=None):
    root = make_registry(tmp_path / "reg")
    if mutate: mutate(root)
    base = areas_base if areas_base is not None else pd.DataFrame(columns=["area", "location"]).rename_axis("h3_index")
    return build_network(read_registry(root), base, RegistryConfig(), "T1", RunReport())

def test_pipeline_files_have_the_columns_hubs_run_reads(tmp_path):
    r = build(tmp_path)
    assert list(r.nodeslines.columns) == ["node", "LINE_ID", "X", "Y"]
    assert list(r.lines_mode.columns) == ["Line_ModelName", "Mode_Planned", "Line_Name", "Line_Description", "Area"]
    assert set(r.lines_mode.Area) == {"Alpha", "Beta", "National"}

def test_shared_node_is_exported_once_with_one_value(tmp_path):
    r = build(tmp_path)
    d = r.demand_resolved.set_index("node")
    assert d.loc[103, "total_demand"] == 300.0 and (r.demand_resolved.node == 103).sum() == 1
    assert set(r.nodeslines.loc[r.nodeslines.node == 103, "LINE_ID"]) == {"A1", "B1"}

def test_demand_only_node_is_not_exported(tmp_path):
    assert 900 not in set(build(tmp_path).nodeslines.node)

def test_same_number_two_stations_needs_alias(tmp_path):
    # national/rail node 7002 renumbered to 101 (far from alpha's 101, other numbering)
    with pytest.raises(RegistryError, match="101"): build(tmp_path, mutate=renumber_7002_to_101)

def test_alias_resolves_collision(tmp_path):
    r = build(tmp_path, mutate=lambda root: (renumber_7002_to_101(root), add_node_alias(root, "national", "rail", 101, 990101)))
    assert 990101 in set(r.nodeslines.node)

def test_retired_line_is_left_out(tmp_path): ...            # B1 retired -> not in lines_mode, 201 not in nodeslines
def test_build_is_deterministic(tmp_path): ...              # two builds -> identical frames and manifest line hashes
def test_write_refuses_dir_with_another_build(tmp_path):
    out = tmp_path / "out"; write_build(build(tmp_path), out)
    other = dataclasses.replace(build(tmp_path), version="T2")
    with pytest.raises(RegistryError, match="T1"): write_build(other, out)
    write_build(other, out, overwrite=True)
    assert not list(out.glob("*T1*")) and (out / "All_nodeslines_T2.csv").exists()
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_build.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `build.py`.
- [ ] **Step 4: Run.** Expected: 8 passed.
- [ ] **Step 5: Commit** `"network registry: build the pipeline inputs with resolved demand"`

### Task 6: Relational tables for SQL and Databricks

**Files:**
- Create: `src/network_registry/db_export.py`
- Test: `tests/unit/test_registry_db_export.py`

**Interfaces:**
- Consumes: `Registry`, `BuildResult`.
- Produces:
  - `TABLE_KEYS: dict[str, dict]`: for each of the 15 tables of spec Q10 its primary key columns and foreign keys, e.g. `"line_nodes": {"pk": ("build_version","space","source","line_id","seq"), "fk": {("space","source","line_id"): "lines", ("space","source","node"): "nodes"}}`.
  - `db_tables(reg, result) -> dict[str, pd.DataFrame]`: every table has `build_version` first; package tables gain `space, source`; `nodes` and `resolved_nodes` carry `x, y, lon, lat, h3_index, wkt`; `deliveries` is one row per entry of each `package.yaml`; `station_nodes` is `result.stations`; `resolved_nodes` is `demand_resolved` joined to position and area; `resolved_line_nodes` is `nodeslines` with `seq`; `demand_candidates` has `chosen`.
  - `write_db(tables, out_dir: Path, catalog: str = "main", schema: str = "mtn_network", volume: str = "/Volumes/main/mtn_network/builds") -> Path`: writes `<out_dir>/db/<table>.parquet` (pyarrow, zstd), `db/schema.sql` (one `CREATE TABLE` per table with column types and `PRIMARY KEY` / `FOREIGN KEY` clauses from `TABLE_KEYS`) and `db/databricks_load.sql` (per table: `CREATE TABLE IF NOT EXISTS <catalog>.<schema>.<table>;` then `COPY INTO <catalog>.<schema>.<table> FROM '<volume>/<version>/<table>.parquet' FILEFORMAT = PARQUET COPY_OPTIONS ('mergeSchema' = 'true');`). Before writing the script, check the `COPY INTO` form against the current Databricks SQL reference and adjust the two statements if it has changed.

- [ ] **Step 1: Write the failing tests**

```python
def test_fifteen_tables_each_with_build_version(tmp_path):
    t = db_tables(reg, result)
    assert set(t) == set(TABLE_KEYS) and len(t) == 15
    assert all(df.columns[0] == "build_version" and (df.build_version == "T1").all() for df in t.values())

def test_primary_keys_are_unique_and_foreign_keys_resolve(tmp_path):
    t = db_tables(reg, result)
    for name, keys in TABLE_KEYS.items():
        assert not t[name].duplicated(list(keys["pk"])).any(), name
        for cols, parent in keys["fk"].items():
            child = t[name][list(cols)].dropna().drop_duplicates()
            assert len(child.merge(t[parent], on=list(cols))) >= len(child), (name, parent)

def test_nodes_carry_position_four_ways(tmp_path):
    n = db_tables(reg, result)["nodes"]
    assert {"x", "y", "lon", "lat", "h3_index", "wkt"} <= set(n.columns)
    assert n.lon.between(34, 36).all() and n.lat.between(29, 34).all()

def test_written_files_and_load_script(tmp_path):
    db = write_db(db_tables(reg, result), tmp_path)
    assert len(list(db.glob("*.parquet"))) == 15
    sql = (db / "databricks_load.sql").read_text("utf-8")
    assert sql.count("COPY INTO") == 15 and "/T1/lines.parquet" in sql
    assert pd.read_parquet(db / "nodes.parquet").name.str.contains("תחנת בדיקה").any()
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_db_export.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `db_export.py`.
- [ ] **Step 4: Run.** Expected: 4 passed.
- [ ] **Step 5: Commit** `"network registry: Parquet tables, schema and Databricks load script"`

### Task 7: The pipeline reads resolved demand

**Files:**
- Modify: `src/pipeline/settings.py` (`PipelineConfig`, `validate`, `_coerce`), `src/pipeline/inputs.py` (`INPUT_SPECS`, `InputSet.is_required`, `missing_required`, `summary_rows`, `validate_inputs`), `src/pipeline/demand.py`, `src/pipeline/run.py` (Part 2 block, lines ~160-165, and the `validate_inputs` call), `src/cli.py` (`cmd_validate` passes the key)
- Test: `tests/unit/test_demand.py`, `tests/unit/test_inputs.py`, `tests/test_smoke.py`

**Interfaces:**
- Produces:
  - `PipelineConfig.demand_source: str = "auto"`; valid values `auto`, `workbook`, `resolved` (else `ConfigError`).
  - `InputSpec(key="demand_resolved", patterns=("Demand_resolved*.csv",), kind="csv", required=False, required_columns=("node", "total_demand"), description="Resolved demand per node (hubs network build)")`.
  - `effective_demand_source(inputs: InputSet, demand_source: str) -> str` in `inputs.py`: `"resolved"` when `demand_source == "resolved"`, or `"auto"` and `inputs.has("demand_resolved")`; else `"workbook"`.
  - `is_required`, `missing_required`, `summary_rows`, `validate_inputs` take `demand_source: str = "auto"`: key `demand` is required only when the effective source is `workbook`; key `demand_resolved` is required when `demand_source == "resolved"`.
  - `assign_resolved_demand(hexes: pd.DataFrame, table: pd.DataFrame, report: RunReport | None = None) -> pd.DataFrame`: writes `TotalDemand`, `TotalTransfers`, `node_models`, `DemandModels` exactly as `assign_demand` does, with the model name = `package`. A node absent from the table, or with an empty `package`, counts as unmatched: contributes 0, is left out of `node_models`, and is reported per area with the same wording as today. Sets the same metrics (`demand_nodes_checked`, `demand_nodes_matched`, `demand_nodes_by_model`, `hexes_with_demand`); `report.error` when nothing matched.
  - `run_pipeline` records `report.info("demand", "demand source: <effective>")` and keeps calling `apply_manual_demand` afterwards on both paths.

- [ ] **Step 1: Write the failing tests**

```python
def test_resolved_demand_is_summed_per_hexagon():
    hexes = pd.DataFrame({"h3_index": ["a", "b"], "node": [[1, 2], [3]], "area": ["x", "x"]})
    table = pd.DataFrame({"node": [1, 2, 3], "total_demand": [100.0, 50.0, 7.0],
                          "total_transfers": [10.0, 0.0, 1.0], "package": ["p/a", "p/b", ""]})
    out = assign_resolved_demand(hexes, table, RunReport())
    assert out.TotalDemand.tolist() == [150.0, 0.0] and out.TotalTransfers.tolist() == [10.0, 0.0]
    assert out.node_models.tolist() == [{1: "p/a", 2: "p/b"}, {}]
    assert out.DemandModels.tolist() == [["p/a", "p/b"], []]

def test_demand_workbook_not_required_with_resolved_table(tmp_path): ...   # input dir with Demand_resolved_X.csv and no workbook -> missing_required(demand_source="auto") has no 'demand'
def test_demand_workbook_required_on_workbook_path(tmp_path): ...           # same dir, demand_source="workbook" -> 'demand' missing
def test_resolved_required_when_forced(tmp_path): ...                       # demand_source="resolved", no table -> 'demand_resolved' missing
def test_unknown_demand_source_is_a_config_error(): ...
```

  In `tests/test_smoke.py` add `test_smoke_resolved_matches_workbook`: run the synthetic pipeline once on the workbook path; write a `Demand_resolved_S.csv` from that run's per-node demand (`node_models` plus the workbook lookup); run again with `demand_source=resolved`; assert `TotalScore_MC` and `hub_id` are identical.

- [ ] **Step 2: Run** `pytest tests/unit/test_demand.py tests/unit/test_inputs.py tests/test_smoke.py -v`. Expected: the new tests FAIL, the existing ones pass.
- [ ] **Step 3: Implement** the changes above.
- [ ] **Step 4: Run** `pytest`. Expected: all pass (the whole suite, since input validation is shared).
- [ ] **Step 5: Commit** `"pipeline: demand_source selects the resolved demand table"`

### Task 8: `hubs network check` and `hubs network build`

**Files:**
- Create: `src/network_registry/run.py`
- Modify: `src/cli.py` (`build_parser`, `main`)
- Test: `tests/unit/test_registry_run.py`, `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1-6; `src.pipeline.base_layer.read_base_layer`; `REFERENCE_DATA_DIR` from `src/config.py`.
- Produces:
  - CLI group `hubs network <action>` with common options `--registry DIR` (default `data/network`), `--reference-dir DIR`, `--config FILE`, `--set KEY=VALUE` (repeatable).
  - `check`: prints errors and warnings; exit code 1 on errors. `build --out DIR --version NAME [--overwrite] [--db-catalog C --db-schema S --db-volume V]`: runs `build_network`, `write_build`, `write_db`, prints the files and the counts by `decided_by`; exit 1 with the problems listed on `RegistryError`.
  - `check_from_cli(args) -> int`, `build_from_cli(args) -> int`.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_writes_inputs_and_db(tmp_path):
    reg = make_registry(tmp_path / "reg"); out = tmp_path / "out"
    assert main(["network", "build", "--registry", str(reg), "--reference-dir", str(ref),   # ref: a dir holding tests.synthetic.build_synthetic_base_layer(ref)
                 "--out", str(out), "--version", "T1"]) == 0
    assert {p.name for p in out.glob("*.csv")} >= {"All_nodeslines_T1.csv", "Lines_and_Planned_Mode_T1.csv", "Demand_resolved_T1.csv"}
    assert (out / "db" / "resolved_nodes.parquet").exists()

def test_build_fails_with_problems_listed(tmp_path, capsys): ...   # remove the alpha/beta rules -> exit 1, 'alpha/m1:103' in output
def test_check_exit_codes(tmp_path): ...                           # clean -> 0; duplicate line -> 1
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_run.py tests/unit/test_cli.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `run.py` and the parser group.
- [ ] **Step 4: Run.** Expected: pass.
- [ ] **Step 5: Commit** `"hubs network check / build"`

### Task 9: Bootstrap from the V1.1 files

**Files:**
- Create: `src/network_registry/bootstrap.py`
- Modify: `src/network_registry/run.py`, `src/cli.py` (`network bootstrap`, `network draft-line-map`)
- Test: `tests/unit/test_registry_bootstrap.py`

**Interfaces:**
- Consumes: `src.pipeline.network` (`load_nodeslines`, `check_node_positions`, `node_position_table`, `clean_lines_mode`, `attach_modes`, `aggregate_to_hexes`), `tag_area_and_location_from_base`, `load_demand_workbook`, `assign_demand`.
- Produces:
  - `AREA_DEFAULTS: dict[str, tuple[str, str, str]]`, the draft `Area -> (space, source, numbering)`: `Tel Aviv -> (tel_aviv, ta5087, tel_aviv_model)`, `Netanya -> (netanya, ta_netanya_hadera, tel_aviv_model)`, `Hadera -> (hadera, ta_netanya_hadera, tel_aviv_model)`, `Ashdod-ashkelon -> (ashdod_ashkelon, ta5093_ashdod, tel_aviv_model)`, `Haifa -> (haifa, h5040, haifa_model)`, `Jerusalem -> (jerusalem, jerusalem, jerusalem_model)`, `Beer Sheva -> (beer_sheva, beer_sheva, beer_sheva_model)`, `National -> (national, rail_compiled, rail_compiled)`.
  - `draft_line_map(lines_mode: pd.DataFrame) -> pd.DataFrame`: `line_id, space, source, system, numbering` for every line; `system = "israel_rail"` when `Mode_Planned` contains `Rail`, else the space.
  - `v11_node_demand(nodes_df, lines_df, sheets, base, cfg: PipelineConfig) -> pd.DataFrame`: runs the pipeline stages up to `assign_demand` and returns per node `node, model, total_demand, total_transfers` (model from `node_models`, values from the workbook lookup of that model; unmatched nodes absent).
  - `bootstrap_registry(nodes_df, lines_df, sheets, base, line_map, cfg: PipelineConfig, report) -> tuple[Registry, pd.DataFrame]` returning the registry and `decisions` (`kind, line_id, node, detail, needs_planner`), per spec Q12:
    - `spaces.area_label` = the V1.1 `Area` value verbatim (`Haifa`, `Netanya`, `Ashdod-ashkelon`, ...): the pipeline's `drop_line_rules` match on it;
    - package of a line from `line_map`; `systems.network_package` = the package holding the system's lines (two packages for one system is a `RegistryError`);
    - duplicated `Line_ModelName` rows: first kept, `kind="duplicate_line_row"`;
    - line with a mode row and no nodes: `status="retired"`, `kind="line_without_nodes"`;
    - node position: the position `check_node_positions` snaps to; a spread above the tolerance keeps the position of the node's first row and records `kind="two_positions", needs_planner="yes"`;
    - a node on lines of several packages is written to each package's `nodes.csv`;
    - demand: each node's V1.1 value in **each package that holds the node**, `delivery = "bootstrap_v1_1_<model slug>"`;
    - `package.yaml`: one delivery `bootstrap_v1_1` with the three source files and their SHA-256;
    - `demand_rules`, `demand_overrides`, `station_links`, aliases: empty.
  - CLI: `hubs network draft-line-map --input-dir DIR --out FILE`; `hubs network bootstrap --input-dir DIR --line-map FILE --registry DIR` (refuses a non-empty registry) writing the registry and `bootstrap_decisions.csv` at its root.

- [ ] **Step 1: Write the failing tests** on a small hand-made V1.1-shaped input (two areas, one rail line, one duplicated line row, one line without nodes, one node on lines of two areas, one node with two positions 500 m apart):

```python
def test_draft_line_map_puts_rail_in_israel_rail(): ...
def test_every_input_row_is_in_the_registry_or_in_decisions(): ...
def test_shared_node_is_in_both_packages_with_the_same_value(): ...
def test_two_positions_needs_planner(): ...                 # decisions row kind 'two_positions', needs_planner 'yes'
def test_bootstrap_registry_builds_without_problems(): ...  # build_network on the result raises nothing; every decided_by is 'single' or 'missing'
def test_system_split_over_two_packages_is_an_error(): ...
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_bootstrap.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `bootstrap.py` and the two CLI actions.
- [ ] **Step 4: Run.** Expected: 6 passed.
- [ ] **Step 5: Commit** `"network registry: bootstrap from the national flat files"`

### Task 10: The registry of V1.1 and the acceptance test

**Files:**
- Create: `data/network/` (written by the bootstrap), `data/network/bootstrap/line_map_v1_1.csv`, `data/network/README.md`, `tests/golden/test_registry_bootstrap.py`

**Interfaces:**
- Consumes: Task 9 CLI; `run_pipeline`, `write_outputs` (`src/pipeline/run.py`); `compare_runs` (`src/pipeline/versioning.py`), whose `summary` has `added`, `removed`, `tier_changes`, `score_changed`, `rank_changed` and whose `table` has one row per hub.

- [ ] **Step 1: Write the acceptance test** (skipped when `tests/fixtures/real/All_nodes+lines_V1.1.csv` is absent):

```python
def test_registry_reproduces_v1_1(tmp_path, real_dir, reference_dir):
    baseline = run_and_write(real_dir, tmp_path / "A", demand_source="workbook")
    reg, decisions = bootstrap_into(tmp_path / "reg", real_dir, LINE_MAP)          # data/network/bootstrap/line_map_v1_1.csv
    build_dir = build_into(tmp_path / "in", reg, version="V1.1r")
    rebuilt = run_and_write(build_dir, tmp_path / "B", demand_source="resolved")

    # every V1.1 row is in the build or in the decisions table
    assert v11_rows_not_in_build(real_dir, build_dir) <= rows_covered_by(decisions)

    comp = compare_runs(tmp_path / "A", tmp_path / "B")
    s = comp["summary"]
    allowed = hubs_containing(decisions[decisions.kind == "two_positions"].node, tmp_path / "A")
    assert s["tier_changes"] == 0
    assert changed_hub_ids(comp) <= allowed          # added, removed, score or rank changed
```

- [ ] **Step 2: Run** `hubs network draft-line-map --input-dir tests/fixtures/real --out data/network/bootstrap/line_map_v1_1.csv`, then `pytest tests/golden/test_registry_bootstrap.py -v`. Expected: PASS with the draft map. If it fails, the difference is a bootstrap fault: fix Task 9, not the test.
- [ ] **Step 3: Planner review.** Hand `line_map_v1_1.csv` and `bootstrap_decisions.csv` to the planner (spec Q15 open items 1 and 8, and the four `two_positions` nodes). Apply their corrections to the map; a `two_positions` decision becomes a row of `node_aliases.csv` or a corrected position. Re-run Step 2 until it passes.
- [ ] **Step 4: Write the registry**: `hubs network bootstrap --input-dir tests/fixtures/real --line-map data/network/bootstrap/line_map_v1_1.csv --registry data/network`, then `hubs network check`. Expected: no errors. Write `data/network/README.md` (layout, the vocabulary table of spec Q4, "never edit the build outputs").
- [ ] **Step 5: Commit** `"data/network: registry bootstrapped from V1.1; acceptance test"`

### Task 11: Documentation of Part I

**Files:**
- Create: `docs/NETWORK_DATABASE.md`
- Modify: `CLAUDE.md` (sections 9, 10, 19, 20), `README.md` (one paragraph and the commands), `docs/DEVIATIONS.md` (`demand_source` row), `docs/DATA_CONFIGURATION.md` (the build directory as `--input-dir`)

- [ ] **Step 1: Write** `docs/NETWORK_DATABASE.md`: the vocabulary, the registry layout, the order in which a station's demand is decided with the Netanya example of the spec, `check` / `build`, how to read `demand_candidates.csv` and `network_check.md`, the `db/` tables and the three steps to load them into Databricks (upload `db/` to `<volume>/<version>/`, run `databricks_load.sql`, query by `build_version`), with two example queries.
- [ ] **Step 2: Update** `CLAUDE.md`: code layout of `src/network_registry/`, the new outputs, the key commands, version history entry v2.3.
- [ ] **Step 3: Run** `pytest`. Expected: all pass.
- [ ] **Step 4: Commit** `"docs: network database guide; CLAUDE.md v2.3"`

---

# Part II: deliveries

### Task 12: Change report

**Files:**
- Create: `src/network_registry/changes.py`
- Test: `tests/unit/test_registry_changes.py`

**Interfaces:**
- Produces:
  - `package_changes(old: Package | None, new: Package, reg: Registry) -> dict[str, pd.DataFrame]` with frames:
    - `lines`: `line_id, change` (`added` / `changed` / `unchanged` / `not_in_delivery`), `nodes_added, nodes_removed, nodes_moved, max_move_m, mode_before, mode_after, name_changed`;
    - `demand`: `node, before, after, delta, lines_in_package` (`;`-joined lines using the node), `other_packages` (packages whose station contains the node), `shared` (bool: more than one line, or another package);
    - `notes`: `kind, node, line_id, detail` for: node of an updated line without a demand row; demand row not applied; node renumbered at the same position (within `node_position_tolerance_m`) with the proposed alias row.
  - `winner_changes(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame`: stations whose `package` differs between two `resolved` frames.
  - `write_import_report(changes, winners, out_dir: Path) -> tuple[Path, Path]` writing `import_report.md` and `import_report.csv`.

- [ ] **Step 1: Write the failing tests**: `test_added_changed_unchanged_not_in_delivery`, `test_node_moved_reports_metres` (move 102 by 30 m -> `max_move_m == 30`), `test_demand_before_after_and_shared_flag` (new value for 103 -> `shared` True, `other_packages == "beta/m1b"`), `test_renumbered_node_proposes_alias`, `test_winner_change_is_listed`, `test_report_files_are_written_with_hebrew`.
- [ ] **Step 2: Run** `pytest tests/unit/test_registry_changes.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: 6 passed.
- [ ] **Step 5: Commit** `"network registry: change report of a delivery"`

### Task 13: Demand CSV door, staging and apply

**Files:**
- Create: `src/network_registry/import_delivery.py`
- Modify: `src/network_registry/run.py`, `src/cli.py` (`network import`, `network apply`)
- Test: `tests/unit/test_registry_import.py`

**Interfaces:**
- Consumes: Tasks 1-5, 12.
- Produces:
  - `DEFAULT_COLUMNS`: candidate column names per field, taken from `SHEET_COLUMN_CONFIG` / `DEFAULT_COLUMN_CONFIG` of `src/pipeline/demand.py` (`node`, `boardings`, `alightings`, `total_demand`, `total_transfers`) plus `line_id`, `seq`, `is_stop`, `name`, `mode_planned`, `line_name`.
  - `read_demand_csv(path: Path, mapping: Mapping[str, str] | None = None) -> tuple[pd.DataFrame, list[str]]`: `NODE_DEMAND_COLS` without `delivery`, plus warnings. `total_demand` = the mapped total, else boardings + alightings; several rows of one node are summed and warned; a negative value or an unreadable node number is a `RegistryError`.
  - `stage_delivery(reg, space, source, *, delivery_id, demand=None, lines=None, nodes=None, line_nodes=None, only: Sequence[str] = (), system: str | None = None, files: Sequence[Path] = ()) -> Package`: the package as it would be after the delivery (spec Q5 and Q7): rows of named lines replaced; demand rows replaced only for the delivery's nodes; with `only`, demand rows of nodes not on those lines are left out and returned in the change notes; every written row gets `delivery = delivery_id`; `meta["deliveries"]` gains the entry with file names and SHA-256. A new package is created when `(space, source)` does not exist (`numbering` and `model` then required arguments).
  - `write_staged(pkg, reg) -> Path` to `<registry>/.staged/<space>/<source>/` with `staged_from.json` (SHA-256 of the current package files); `apply_staged(reg, space, source) -> Path`: refuses when the current package hashes differ from `staged_from.json`; replaces the package directory; removes the staged copy. `.staged/` is git-ignored.
  - CLI: `hubs network import --space S --source SRC --delivery ID [--demand F] [--lines F --stations F] [--only LINE ...] [--system SYS] [--map cols.yaml] [--numbering N --model M]` writing the staged package and the import report (with `winner_changes` from a before/after resolution); `hubs network apply --space S --source SRC`.

- [ ] **Step 1: Write the failing tests**

```python
def test_demand_only_replaces_listed_nodes(tmp_path):
    pkg = stage(tmp_path, "alpha", "m1", demand=csv("node,Boardings,Alightings\n101,600,650\n"), delivery_id="d1")
    d = pkg.node_demand.set_index("node")
    assert d.loc[101, ["total_demand", "delivery"]].tolist() == [1250.0, "d1"]
    assert d.loc[102, "total_demand"] == 2000.0                       # untouched

def test_other_package_is_never_touched(tmp_path): ...                # beta/m1b files byte-identical after apply
def test_node_numbers_as_floats_and_padded_text(tmp_path): ...        # "101.0" and " 102 " -> 101, 102
def test_duplicate_node_rows_are_summed_and_warned(tmp_path): ...     # two rows for 101 (600+650, 100+100) -> 1450, one warning naming 101
def test_negative_demand_is_an_error(tmp_path): ...
def test_only_limits_demand_to_the_named_lines(tmp_path): ...         # CSV has 101 and 900, --only A1 -> 900 not applied, listed in notes
def test_total_column_is_used_when_mapped(tmp_path): ...              # mapping {'total_demand': 'Daily'}
def test_apply_refuses_when_package_changed_since_staging(tmp_path):
    stage_and_write(...); touch_package_file(...)
    with pytest.raises(RegistryError, match="import again"): apply_staged(reg, "alpha", "m1")
def test_import_cli_writes_report_and_replaces_nothing(tmp_path): ...  # package files unchanged; import_report.md exists
```

- [ ] **Step 2: Run** `pytest tests/unit/test_registry_import.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the demand door, staging, apply and the two CLI actions.
- [ ] **Step 4: Run.** Expected: 9 passed.
- [ ] **Step 5: Commit** `"hubs network import (demand) / apply, with staging"`

### Task 14: The first recorded correction (spec phase 1b)

The 75 nodes of Ashdod-Ashkelon lines inside area `תל אביב` take their own model's values
(confirmed by the planner, 2026-11-30).

**Files:**
- Modify: `data/network/packages/ashdod_ashkelon/ta5093_ashdod/` (through the import), `docs/NETWORK_DATABASE.md` (the correction as a worked example)

- [ ] **Step 1: Prepare the CSV**: from sheet `Daily_5093` of `tests/fixtures/real/Nodes_w_results_V1.1.xlsx`, the rows of the nodes of package `ashdod_ashkelon/ta5093_ashdod` whose `decided_by` is `missing` in a build of the bootstrapped registry. Expected: about 75 nodes with a total of about 1.72 million passengers/day (the inspection of 2026-11-30 found 75 nodes and 1,721,647).
- [ ] **Step 2: Import** with `--delivery 2026_ashdod_own_model`; read `import_report.md`. Expected: 75 demand rows added; the 29 nodes shared with Tel Aviv lines listed as `shared` with `other_packages = tel_aviv/ta5087`.
- [ ] **Step 3: Decide the shared nodes.** For those 29 the Tel Aviv package holds no value (bootstrap: unmatched), so each station has one candidate and no rule is needed. If `hubs network check` reports an undecided station, add the row to `demand_rules.csv` (`ashdod_ashkelon`, `תל אביב`, `ashdod_ashkelon/ta5093_ashdod`) and the matching row for system `tel_aviv`.
- [ ] **Step 4: Apply, build, run, compare**: `hubs network apply ...`; build version `V1.1a`; `hubs run` on it; `hubs compare <V1.1 run> <V1.1a run>`. Hand the comparison to the planner: this is the effect of the correction on tiers and ranks, and node `512105` (385,636 passengers/day) should be looked at.
- [ ] **Step 5: Commit** `"data/network: Ashdod-Ashkelon nodes take their own model's demand"`

### Task 15: Shapefile door for a line with its stations

Built against synthetic shapefiles; its column defaults are confirmed on the first real delivery (Step 6).

**Files:**
- Modify: `src/network_registry/import_delivery.py`, `src/network_registry/run.py`
- Test: `tests/unit/test_registry_import_shp.py`

**Interfaces:**
- Produces:
  - `read_line_delivery(lines_shp: Path, stations_shp: Path, mapping: Mapping[str, str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[str]]` returning `(lines, nodes, line_nodes, warnings)` in the package column sets (without `delivery`). Both layers are reprojected to EPSG:2039; read with `src.pipeline.inputs.read_shapefile` (Hebrew code pages). A stations layer without a line column is assigned to the single line of the lines layer; with several lines and no line column each station goes to every line within 30 m of it. `seq` = the mapped order column, else the rank of `line.project(point)` along the line geometry. A station farther than 100 m from its line is a warning.
  - `node_match_table(nodes: pd.DataFrame, pkg_nodes: pd.DataFrame) -> pd.DataFrame`: `delivered_node, name, x, y, nearest_node, distance_m, use_node` (empty). `stage_delivery` raises `RegistryError` and the CLI writes `node_match.csv` when more than half of the delivered node numbers are unknown to every package of the same `numbering`; `--node-match FILE` applies a filled table.
  - The mapping given with `--map` is stored in `meta["columns"]` and used as the default next time.

- [ ] **Step 1: Write the failing tests** with shapefiles written by geopandas in `tmp_path`: `test_line_and_stations_become_package_rows`, `test_order_from_geometry_when_no_seq_column` (stations written in shuffled order come out in line order), `test_wgs84_layers_are_reprojected`, `test_hebrew_station_names_survive`, `test_only_replaces_one_line_and_keeps_the_other`, `test_unknown_node_numbers_write_node_match` , `test_node_match_file_is_applied`, `test_mapping_is_remembered_in_package_yaml`.
- [ ] **Step 2: Run** `pytest tests/unit/test_registry_import_shp.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest`. Expected: all pass.
- [ ] **Step 5: Commit** `"hubs network import: line and stations shapefiles"`
- [ ] **Step 6 (when the first real delivery arrives): confirm on real files.** Run the import on the delivery without `--map`; add to `DEFAULT_COLUMNS` the column names it needed; record in `docs/NETWORK_DATABASE.md` the layout the sender uses and the answers to spec Q15 items 2 and 3 (station order given or not; boardings and alightings or one total; transfers). Commit.

### Task 16: Demand-only deliveries and station links

**Files:**
- Modify: `src/network_registry/stations.py`, `src/network_registry/import_delivery.py`, `src/network_registry/run.py`, `src/cli.py` (`network link-stations`)
- Test: `tests/unit/test_registry_stations.py`, `tests/unit/test_registry_import.py`

**Interfaces:**
- Produces:
  - `stage_delivery(..., system=SYS)` with `nodes` and `demand` and no `lines`: the nodes are written as demand-only (`nodes.system = SYS`); `SYS` must exist in `systems.csv` and its network package must be another package.
  - `propose_links(reg: Registry, cfg: RegistryConfig, system: str | None = None) -> pd.DataFrame` in `STATION_LINKS_COLS`: for every demand-only node not in a confirmed or rejected link, the nearest network node of the same system within `cfg.station_link_tolerance_m`, `status="proposed"`, `distance_m`, `same_number`; the two rows of a proposal share a new `station_id` (`S` + six digits, continuing after the highest id in the table; ids are never reused). A network node already in a confirmed station contributes that station's id instead of a new one.
  - CLI `hubs network link-stations [--system SYS]`: appends the proposals to `station_links.csv` and prints the count and the rows farther than half the tolerance.

- [ ] **Step 1: Write the failing tests**: `test_demand_only_delivery_writes_system_on_nodes`, `test_demand_only_into_the_network_package_is_refused`, `test_proposal_within_tolerance_has_distance_and_same_number` (make 900 unlinked: proposal to 7001 at 50 m, `same_number` False), `test_no_proposal_beyond_tolerance`, `test_rejected_link_is_not_proposed_again`, `test_ids_continue_and_are_not_reused`, `test_proposed_links_do_not_change_the_build` (build before = build after `link-stations`).
- [ ] **Step 2: Run** the two test files. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest`. Expected: all pass.
- [ ] **Step 5: Commit** `"hubs network link-stations; demand-only deliveries"`

### Task 17: The rail rule in the real registry (data, with the planner)

Needs files that do not exist yet: the metropolitan models' rail station demand and the national
model's (spec Q15 item 4). No code.

- [ ] **Step 1:** Import each metropolitan model's rail station values as a demand-only delivery (`--system israel_rail`) into that model's package, and the national model's into `national/national_model`.
- [ ] **Step 2:** `hubs network link-stations --system israel_rail`; the planner sets every proposal to `confirmed` or `rejected`.
- [ ] **Step 3:** Write `demand_rules.csv` for `israel_rail` as in spec Q6: one row per metropolitan area with a model, and the `*` row for the national model. Move the six rows of `data/reference/manual_demand_updates.csv` into `demand_overrides.csv` (or into the national package's values) and delete them from the manual table.
- [ ] **Step 4:** `hubs network check`: every rail station decided; read `demand_candidates.csv` for the stations where candidates differ by more than 3x.
- [ ] **Step 5:** Build, `hubs run`, `hubs compare` with the previous version; hand the comparison to the planner. Commit `"data/network: rail demand by metropolitan and national rules"`.

---

## Self-review notes

- Spec coverage: Q4-Q5 -> Task 1; Q9 -> Tasks 2, 16; Q6 -> Tasks 3, 17; Q13 -> Tasks 3-5; Q8 -> Tasks 5, 7, 8; Q10 -> Task 6; Q12 -> Tasks 9, 10; Q7 -> Tasks 12, 13, 15; phase 1b -> Task 14. Spec phase 4 is outside this plan.
- The alias proposal for a renumbered node (spec Q8) is produced by Task 12 and exercised by its test.
