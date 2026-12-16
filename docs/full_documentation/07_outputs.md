# 7. Outputs

`hubs run --output-dir OUT` writes:

| File | Content |
|------|---------|
| `hub_prioritization_results.xlsx` | The display workbook: one sheet (`hubs_final_results`), one Excel Table (`טבלה1`), values only, the 70 columns below in this order. Sorted by `Rank_TS_MC`. |
| `hub_prioritization_results.csv` | Same table, `utf-8-sig` |
| `hub_demand_by_mode.xlsx` | Each hub's `TotalDemand` split by mode, with the hub's group, name, type and rank (section 7.2; `demand_by_mode_basename`, `""` = off) |
| `hub_identity.csv` | `group, hub_id, n_hexes, nodes, demand_models, HubNameHE, HubType` — the stable identity of each hub and the demand model(s) its nodes were read from |
| `h3_layer.gpkg` | Shareable H3 cell layer (GeoPackage, layer `h3_cells`, EPSG:2039): every hub cell and every cell within the outer catchment ring of a scored hub, with the base attributes (area, ring, terminal, 2050 population and jobs), the hub identity, network, demand model and scores, and the nearest hub. `h3_layer_format` (gpkg / geojson / parquet / csv / none) and `h3_layer_extent` (hubs / influence / all); see `docs/H3_BASE_LAYER.md`. |
| `run_report.md`, `run_report.json` | Inputs and encodings, metrics (nodes, hexagons, groups, matched demand nodes, hub type counts…), and every finding: lines without a mode, duplicated keys, nodes without demand, manual rows applied or unmatched, unnamed lines, status conflicts, hubs without a name, top 10 hubs |
| `run_manifest.json` | The run's version: input files with SHA-256, base-layer vintage, configuration, code commit, result summary; read by `hubs runs` and `hubs compare` (`docs/VERSIONS.md`) |
| `run_config.json` | The effective configuration |
| `run.log` | Log of the run |
| `intermediate/` (with `keep_intermediates=true`) | `hexes.geojson`, `groups.geojson`, `scored.csv` for auditing |
| `compare_<A>_vs_<B>.md` / `.csv` / `.json` (from `hubs compare A B`) | Inputs and settings that differ, hubs added / removed / changed tier, every score and rank with its delta |

Sheet and table names, the file stem and extra columns (e.g. `hub_id`, `eligible`) are
configurable (`output_sheet_name`, `output_table_name`, `output_basename`, `extra_columns`).

## 7.1 Columns of `hub_prioritization_results.xlsx`

Defined once in `src/pipeline/export.py::FINAL_COLUMNS`; the writer refuses to emit a table
whose columns differ.

| # | Column | Meaning |
|---|--------|---------|
| 1 | `group` | Hub ID (sequential after manual merges; reproducible for unchanged inputs) |
| 2–3 | `x`, `y` | Longitude, latitude of the hub centroid (WGS84) |
| 4 | `h3_index` | List of the hub's resolution-10 H3 cells |
| 5 | `node` | List of model node IDs |
| 6–7 | `Mode_Planned`, `Modes_ForPlot` | Planned modes (list) and their Hebrew comma-joined form |
| 8–9 | `Line_Unique`, `Line_Names` | Line IDs (list) and their Hebrew names (list) |
| 10 | `address` | `Not geocoded` (geocoding is off) |
| 11–14 | `area`, `Metro`, `location`, `LocationForChart` | Metropolitan area / district, its copy, ring list, ring in Hebrew (גלעין / טבעת / חוץ) |
| 15–17 | `TotalDemand`, `TotalTransfers`, `TransferRate` | 2050 daily passengers, transfers, transfers ÷ demand |
| 18–25 | `BRT Lines` … `Suburban Rail Lines` | Lines per mode |
| 26–33 | `pop_0_500` … `emp_1000_1500`, `TotalPop_2050`, `TotalEmp_2050` | Population / jobs per ring and totals |
| 34–39 | `Region_category`, `Location_category`, `RegionLocation`, `Num_Modes`, `score`, `bus_terminal` | Raw criterion inputs |
| 40–43 | `HubType`, `HubType_Filtered`, `HubTypeHE`, `BusTERMINAL_Clone` | Tier, TLV low-transfer flag, tier (Hebrew), copy of `bus_terminal` |
| 44–48 | `RegionLocation_Norm`, `score_Norm`, `bus_terminal_Norm`, `TotalDemand_Norm`, `PopEmp_Score_Norm` | The five 1–10 criteria (per tier) |
| 49–51 | `TotalScore_MC`, `Rank_TS_MC`, `Rank_By_TS_MC_By_Metro` | Monte Carlo score, overall rank, rank within tier |
| 52 | `TotalNumLines` | Sum of the per-mode line columns |
| 53–61 | `NumLinesStatus_0` … `NumLinesStatus_7`, `TotalLinesAllStatuses` | Lines per planning-status code |
| 62–67 | `Line_Nunique`, `Average_Simulated_Score`, `Overall_Rank`, `Rank_within_HubType`, `LogDemand`, `PopEmp_Score` | Notebook-era columns kept for compatibility (`Average_Simulated_Score` = `TotalScore_MC`) |
| 68 | `HubNameHE` | Hebrew display name (from `hub_names.csv`, keyed by H3 index) |
| 69 | `Line_Names_forPlot` | `Line_Names` comma-joined (formerly an Excel formula) |
| 70 | `RankByHubTypeMetro` | National hubs ranked nationwide, others within (tier, metro); competition rank (formerly an Excel formula) |

List-valued columns are written as their Python representation (`[400080, 513001]`,
`['Metro', 'LRT']`) to match the previous workbook.

## 7.2 `hub_demand_by_mode.xlsx`

`TotalDemand` of a hub is the sum of the 2050 model demand (boardings + alightings) of its
nodes. Each node carries the planned modes of the lines that stop at it, so the total can be
split by mode. One row per hub of the results workbook, in the same order. Code:
`src/pipeline/demand_by_mode.py`.

| Sheet | Content |
|-------|---------|
| `ByMode` | `hub_id`, `group`, `HubNameHE`, `HubTypeHE`, `Metro`, `Overall_Rank`, `TotalDemand`, then one `Demand_<mode>` column per mode (rail first, buses last), `Demand_ModesSum`, `Check_Diff` (`Demand_ModesSum - TotalDemand`, 0 up to rounding), `Demand_SharedNodes`, `ManualOverride` |
| `ByMode_Long` | One row per hub x mode: the hub columns, `Mode`, `ModeHE`, `Demand`, `Share` (of the hub's `TotalDemand`), `n_nodes`, `n_lines` (node x line pairs of the mode) |
| `Nodes` | One row per hexagon x node x mode: the model that supplied the node's demand, `node_demand`, `modes_at_node`, `n_lines`, `split_share`, `manual_override` and the `demand` allotted to the mode |
| `About` | The rules below |

Rules:

- **Single-mode node**: all its demand goes to its mode.
- **Rail**: high-speed, interurban and suburban rail are reported as one mode, `Rail` (רכבת),
  with all of their demand. Line counts say nothing about how a station's riders divide
  between rail services (one high-speed line can carry most of them), so they are not split.
  `merged_modes` on the `Nodes` sheet lists the modes behind each `Rail` row.
  `demand_by_mode_rail`: `all` (default), `station` (only at a node served by several rail
  modes; a node with one rail mode keeps its name) or `split` (rail modes kept apart and split
  like other modes).
- **Node served by several modes** (a stop shared by bus and LRT, say): the model gives one
  number for the node, so it is split between the modes by the number of lines of each mode
  at the node (`demand_by_mode_split=lines`, the default) or equally (`even`).
  `Demand_SharedNodes` shows how much of a hub's demand depends on this rule.
- **Manual demand override** (`manual_demand_updates.csv`, section 6.2): the value replaces the
  total of the hexagon that holds the node. It goes to the modes of that node; the other
  nodes of the hexagon get 0, exactly as they contribute nothing to `TotalDemand`.
  `ManualOverride` marks the hubs concerned.

The per-mode values of every hub add up to its `TotalDemand`; a hub where they do not is
listed in the run report.

To apply the current rules to a workbook written by an earlier run (no new run needed: the
`Nodes` sheet holds every node's demand):

```bash
python scripts/rebuild_demand_by_mode.py OUT/hub_demand_by_mode.xlsx            # rewrite in place
python scripts/rebuild_demand_by_mode.py OUT/hub_demand_by_mode.xlsx --out NEW.xlsx
```
