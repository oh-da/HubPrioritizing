# Hub prioritization run report

Started: 2026-12-30T14:30:30+00:00

## Inputs

| Key | File | Details |
|---|---|---|
| `nodeslines` | `data/DataPack_V1.1/All_nodes+lines_V1.1.csv` | encoding=cp1255, rows=5048 |
| `lines_mode` | `data/DataPack_V1.1/Lines_and_Planned_Mode_V1.1.csv` | encoding=cp1255, rows=270 |
| `demand` | `data/DataPack_V1.1/Nodes_w_results_V1.1.xlsx` | sheets=['Params', '15040', '25040', '35040', '45040', '5040_Daily', '15087', '25087', '35087', 'Daily_5087', 'Daily_BS', 'Daily_Hadera', 'HaifaNewMetronit', 'Daily_Jerusalem', 'National', '15093', '25093', '35093', 'Daily_5093'] |
| `line_names` | `data/DataPack_V1.1/linesNames_noDuplicates_V1.1.csv` | encoding=cp1255, source=input, date=None |
| `line_status` | `data/DataPack_V1.1/lines_exploded.csv` | encoding=utf-8-sig, source=input, date=None |
| `line_corrections` | `data/DataPack_V1.1/BS_lines_V1.1.csv` | encoding=utf-8-sig, source=input, date=None |
| `routes` | `data/DataPack_V1.1/Routes_and_Nodes_V1.1.xlsx` | source=input, date=None |
| `metro` | `/home/user/HubPrioritizing/data/reference/metro_2008.shp` | source=reference, date=None |
| `districts` | `/home/user/HubPrioritizing/data/reference/Districts.shp` | source=reference, date=None |
| `bus_terminals` | `/home/user/HubPrioritizing/data/reference/BUS_TERMINAL_STRAT.shp` | source=reference, date=None |
| `taz` | `/home/user/HubPrioritizing/data/reference/TAZ_1270.shp` | source=reference, date=None |
| `h3_base` | `/home/user/HubPrioritizing/data/reference/h3_base.parquet` | source=reference, rows=1568080, built=2026-09-17T08:48:47+00:00, resolution=10, sources={'metro': 'a599489deaf6', 'districts': '77b55d710578', 'bus_terminals': 'c90691e596b0', 'taz': '230bb31f5bc2'} |
| `hub_names` | `data/DataPack_V1.1/Hubs_Names_H3_exploded_V1.1.csv` | encoding=cp1255, source=input, date=None |
| `line_names_extra` | `/home/user/HubPrioritizing/data/reference/line_names_extra.csv` | encoding=utf-8-sig, source=reference, date=None |
| `is_same_group` | `data/DataPack_V1.1/is_same_group.csv` | encoding=utf-8-sig, source=input, date=None |
| `manual_demand` | `data/DataPack_V1.1/manual_demand_updates.csv` | encoding=utf-8-sig, source=input, date=None |
| `node_positions` | `/home/user/HubPrioritizing/data/reference/node_position_overrides.csv` | encoding=utf-8-sig, source=reference, date=None |

## Metrics

- **nodes_with_inconsistent_position**: 43
- **nodes_snapped**: 39
- **node_position_conflicts**: 4
- **nodes**: 1312
- **hexagons**: 1258
- **hexes_without_area**: 6
- **manual_group_rows_applied**: 2
- **groups_merged_manually**: 2
- **groups**: 1038
- **demand_nodes_checked**: 1315
- **demand_nodes_matched**: 1224
- **demand_nodes_by_model**: {'Ashdod-Ashkelon': 98, 'Beer Sheva': 69, 'Hadera': 4, 'Haifa': 242, 'Jerusalem': 143, 'Tel Aviv': 668}
- **hexes_with_demand**: 1099
- **demand_node_id_collisions**: 0
- **manual_demand_rows_applied**: 8
- **demand_by_mode_rail**: all
- **demand_by_mode_rail_nodes_merged**: 48
- **demand_by_mode_split**: lines
- **demand_by_mode_shared_node_demand**: 633111.3
- **demand_by_mode_hexes_overridden**: 8
- **hubs_near_terminal**: 217
- **hubs_without_taz_coverage**: 0
- **groups_before_eligibility**: 1038
- **hubs_after_eligibility**: 145
- **mc_iterations**: 10000
- **mc_seed**: 42
- **hub_type_counts**: {'מטרופוליני': 61, 'עירוני': 40, 'Not Hub': 28, 'ארצי': 16}
- **hubs_scored**: 145
- **hubs_without_name**: 0
- **hub_type_counts_final**: {'מטרופוליני': 61, 'עירוני': 40, 'Not Hub': 28, 'ארצי': 16}
- **demand_by_mode_modes**: ['Rail', 'Metro', 'LRT', 'BRT', 'Cable Line', 'Funicular']
- **h3_layer_cells**: 37222
- **version**: V1.1_2026-12-30

## Findings (0 errors, 57 warnings)

### config

- · effective configuration `{"h3_resolution": 10, "merge_threshold_m": 120, "merge_tolerance_m": 0.1, "drop_line_rules": [{"pattern": "^m", "area": "Haifa", "mode": null}, {"pattern": "^LRT15[12]$", "area": "Netanya", "mode": null}, {"pattern": "", "area": "Jerusalem", "mode": "Metro"}, {"pattern": "^East-[NS]$", "area": null, "mode": null}], "per_mode_lines_method": "even", "geocode": false, "node_position_tolerance_m": 150.0, "on_node_position_conflict": "warn", "overlay_regions": ["Hadera", "Haifa Metronit"], "spatial_source": "h3_base", "influence_cell_rule": "fraction", "on_stale_base_layer": "error", "terminal_buffer_m": 200, "influence_rings": [500, 1000, 1500], "pop_emp_decay_midpoints": [], "apply_eligibility_filter": true, "require_non_rail_mode": true, "mode_diversity_alpha": 0.1, "mode_lines_transform": "sqrt", "mode_weight_overrides": [], "national_demand_tolerance": 0.01, "distance_decay_beta": 1.5, "mc_iterations": 10000, "mc_seed": 42, "mc_scope": "per_hubtype", "renormalize_globally": false, "output_basename": "hub_prioritization_results", "output_sheet_name": "hubs_final_results", "output_table_name": "טבלה1", "extra_columns": [], "calc_workbook_basename": "hub_scoring_calculation", "all_groups_basename": "hub_groups_all", "network_nodes_basename": "network_nodes", "demand_by_mode_basename": "hub_demand_by_mode", "demand_by_mode_split": "lines", "demand_by_mode_rail": "all", "keep_intermediates": false, "h3_layer_format": "gpkg", "h3_layer_extent": "influence"}`

### network

- ⚠ node 31634: 2 positions 104 m apart; snapped to (227921.5, 725239.5) `{"positions": "(227921.5, 725239.5) 2 rows: rail_10_1, rail_10_2; (227962.2, 725335.4) 2 rows: rail_7_1, rail_7_2"}`
- ⚠ node 36135: 2 positions 0 m apart; snapped to (208902.6, 750120.8) `{"positions": "(208902.6, 750120.8) 3 rows: m0110a, m0120a, m0410a; (208902.6, 750120.8) 2 rows: m0810a, m0820a"}`
- ⚠ node 51006: 2 positions 70 m apart; snapped to (221922.6, 635750.5) `{"positions": "(221854.4, 635734.2) 1 rows: LRT10; (221922.6, 635750.5) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT51, LRT52"}`
- ⚠ node 51007: 2 positions 71 m apart; snapped to (222201.4, 635409.6) `{"positions": "(222136.8, 635379.7) 1 rows: LRT10; (222201.4, 635409.6) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT51, LRT52"}`
- ⚠ node 51009: 2 positions 79 m apart; snapped to (222343.7, 634793.1) `{"positions": "(222277.6, 634749.5) 1 rows: LRT10; (222343.7, 634793.1) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT51, LRT52"}`
- ⚠ node 51010: 2 positions 110 m apart; snapped to (222156.4, 634108.5) `{"positions": "(222068.3, 634041.9) 1 rows: LRT10; (222156.4, 634108.5) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT51, LRT52"}`
- ⚠ node 51012: 2 positions 85 m apart; snapped to (221595.6, 633419.3) `{"positions": "(221528.2, 633366.9) 1 rows: LRT10; (221595.6, 633419.3) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT31, LRT32"}`
- ⚠ node 51013: 2 positions 85 m apart; snapped to (221661.9, 632683.8) `{"positions": "(221605.2, 632621.0) 1 rows: LRT10; (221661.9, 632683.8) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT31, LRT32"}`
- ⚠ node 51014: 2 positions 82 m apart; snapped to (221739.5, 632241.3) `{"positions": "(221673.4, 632192.3) 1 rows: LRT10; (221739.5, 632241.3) 6 rows: LRT101, LRT102, LRT11, LRT12, LRT31, LRT32"}`
- ⚠ node 51211: 2 positions 79 m apart; snapped to (221791.6, 637473.7) `{"positions": "(221729.6, 637424.3) 1 rows: LRT10; (221791.6, 637473.7) 2 rows: LRT101, LRT102"}`
- ⚠ node 51212: 2 positions 108 m apart; snapped to (221780.0, 637797.0) `{"positions": "(221678.0, 637831.1) 1 rows: LRT10; (221780.0, 637797.0) 2 rows: LRT101, LRT102"}`
- ⚠ node 51213: 2 positions 71 m apart; snapped to (221884.1, 638318.7) `{"positions": "(221839.2, 638373.6) 1 rows: LRT10; (221884.1, 638318.7) 2 rows: LRT101, LRT102"}`
- ⚠ node 51216: 2 positions 157 m apart (more than 150 m); the rows stay in different cells until node_position_overrides.csv fixes it `{"positions": "(221568.1, 638801.8) 1 rows: LRT10; (221704.0, 638880.1) 2 rows: LRT101, LRT102"}`
- ⚠ node 51218: 2 positions 181 m apart (more than 150 m); the rows stay in different cells until node_position_overrides.csv fixes it `{"positions": "(221120.5, 639613.6) 1 rows: LRT10; (221289.1, 639679.4) 2 rows: LRT101, LRT102"}`
- ⚠ node 51220: 2 positions 117 m apart; snapped to (221325.1, 639374.2) `{"positions": "(221246.8, 639286.7) 1 rows: LRT10; (221325.1, 639374.2) 2 rows: LRT101, LRT102"}`
- ⚠ node 51221: 2 positions 156 m apart (more than 150 m); the rows stay in different cells until node_position_overrides.csv fixes it `{"positions": "(220579.7, 640329.2) 1 rows: LRT10; (220717.5, 640256.7) 2 rows: LRT101, LRT102"}`
- ⚠ node 51224: 2 positions 129 m apart; snapped to (221591.5, 640987.6) `{"positions": "(221462.6, 640997.2) 1 rows: LRT10; (221591.5, 640987.6) 2 rows: LRT101, LRT102"}`
- ⚠ node 51225: 2 positions 21 m apart; snapped to (220602.3, 640823.7) `{"positions": "(220581.1, 640820.7) 1 rows: LRT10; (220602.3, 640823.7) 2 rows: LRT101, LRT102"}`
- ⚠ node 51272: 2 positions 21 m apart; snapped to (222294.3, 632322.4) `{"positions": "(222310.6, 632308.8) 1 rows: LRT10; (222294.3, 632322.4) 2 rows: LRT101, LRT102"}`
- ⚠ node 51276: 2 positions 81 m apart; snapped to (221708.6, 636679.6) `{"positions": "(221663.3, 636613.0) 1 rows: LRT10; (221708.6, 636679.6) 2 rows: LRT101, LRT102"}`
- ⚠ node 512073: 2 positions 10 m apart; snapped to (176157.1, 640995.0) `{"positions": "(176166.0, 640990.7) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (176157.1, 640995.0) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512081: 2 positions 95 m apart; snapped to (175259.7, 639864.8) `{"positions": "(175259.7, 639864.8) 2 rows: Turquoise_N, Turquoise_S; (175182.8, 639809.7) 2 rows: GreenN2, GreenS2"}`
- ⚠ node 512108: 2 positions 3 m apart; snapped to (175799.8, 641814.4) `{"positions": "(175802.1, 641812.4) 1 rows: Light-Blue_S; (175799.8, 641814.4) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512110: 2 positions 21 m apart; snapped to (179020.4, 644049.1) `{"positions": "(179023.0, 644069.8) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (179020.4, 644049.1) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512111: 2 positions 1 m apart; snapped to (181513.9, 646367.9) `{"positions": "(181513.9, 646368.5) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (181513.9, 646367.9) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512118: 2 positions 59 m apart; snapped to (177851.8, 642889.5) `{"positions": "(177810.0, 642848.3) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (177851.8, 642889.5) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512160: 2 positions 9 m apart; snapped to (181165.0, 645710.5) `{"positions": "(181161.4, 645718.4) 1 rows: Light-Blue_S; (181165.0, 645710.5) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512161: 2 positions 7 m apart; snapped to (181667.9, 646420.2) `{"positions": "(181664.3, 646425.8) 2 rows: Light-Blue_S, Turquoise_S; (181667.9, 646420.2) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512162: 2 positions 10 m apart; snapped to (178276.0, 643310.4) `{"positions": "(178266.8, 643307.7) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (178276.0, 643310.4) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512230: 2 positions 9 m apart; snapped to (175685.0, 641442.8) `{"positions": "(175694.3, 641443.8) 1 rows: Light-Blue_S; (175685.0, 641442.8) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512231: 2 positions 15 m apart; snapped to (175865.6, 641007.0) `{"positions": "(175879.4, 641011.9) 1 rows: Light-Blue_S; (175865.6, 641007.0) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512232: 2 positions 96 m apart; snapped to (179325.3, 644097.2) `{"positions": "(179410.8, 644140.3) 3 rows: Light-Blue_S, Turquoise_N, Turquoise_S; (179325.3, 644097.2) 4 rows: GreenN2, GreenS2, Yellow_N, Yellow_S"}`
- ⚠ node 512235: 2 positions 61 m apart; snapped to (180478.0, 645700.8) `{"positions": "(180478.0, 645700.8) 2 rows: Turquoise_N, Turquoise_S; (180512.5, 645751.6) 2 rows: GreenN2, GreenS2"}`
- ⚠ node 512236: 2 positions 29 m apart; snapped to (180910.7, 646157.3) `{"positions": "(180910.7, 646157.3) 2 rows: Turquoise_N, Turquoise_S; (180938.0, 646167.2) 2 rows: GreenN2, GreenS2"}`
- ⚠ node 512240: 2 positions 14 m apart; snapped to (175097.5, 642619.4) `{"positions": "(175107.2, 642630.1) 1 rows: Light-Blue_S; (175097.5, 642619.4) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512241: 2 positions 16 m apart; snapped to (174985.5, 643581.1) `{"positions": "(174987.2, 643596.7) 1 rows: Light-Blue_S; (174985.5, 643581.1) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512242: 2 positions 51 m apart; snapped to (175027.0, 644055.7) `{"positions": "(174982.8, 644080.8) 1 rows: Light-Blue_S; (175027.0, 644055.7) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512249: 2 positions 35 m apart; snapped to (174870.3, 643080.8) `{"positions": "(174862.3, 643046.4) 1 rows: Light-Blue_S; (174870.3, 643080.8) 2 rows: Yellow_N, Yellow_S"}`
- ⚠ node 512267: 2 positions 2 m apart; snapped to (174937.1, 639596.6) `{"positions": "(174937.1, 639596.6) 2 rows: Turquoise_N, Turquoise_S; (174935.5, 639595.3) 2 rows: GreenN2, GreenS2"}`
- ⚠ node 512268: 2 positions 26 m apart; snapped to (175420.1, 640217.7) `{"positions": "(175420.1, 640217.7) 2 rows: Turquoise_N, Turquoise_S; (175419.4, 640192.1) 2 rows: GreenN2, GreenS2"}`
- ⚠ node 521035: 2 positions 4 m apart; snapped to (189379.3, 649588.6) `{"positions": "(189377.4, 649585.2) 1 rows: Yelw-S; (189379.3, 649588.6) 2 rows: M1-KS-LOD, M1-LOD-KS"}`
- ⚠ node 521039: 2 positions 2453 m apart (more than 150 m); the rows stay in different cells until node_position_overrides.csv fixes it `{"positions": "(190180.4, 676055.7) 1 rows: East-S; (189268.7, 678332.5) 2 rows: M1-RA-RE, M1-RE-RA"}`
- ⚠ node 525203: 2 positions 9 m apart; snapped to (190205.1, 672448.5) `{"positions": "(190205.1, 672448.5) 3 rows: East-N, East-S, Yelw-S; (190197.0, 672445.8) 2 rows: M1-KS-LOD, M1-LOD-KS"}`
- ⚠ 4 duplicated Line_ModelName rows in the lines/mode file; keeping the first of each `{"lines": ["m0610a", "m0620a", "m0810a", "m0820a"]}`
- · dropped 817 node x line rows for 38 lines matching drop rules `{"lines": ["East-N", "East-S", "LRT151", "LRT152", "MTR11", "MTR12", "MTR21", "MTR22", "MTR31", "MTR32", "m0110a", "m0120a", "m0210a", "m0220a", "m0310a", "m0320a", "m0410a", "m0430a", "m0510a", "m0520a", "m0610a", "m0620a", "m0630a", "m0640a", "m0710a", "m0720a", "m081#a", "m0810a", "m082#a", "m0820a", "m0910a", "m0920a", "m1010a", "m1020a", "m1410a", "m1420a", "m2010a", "m2020a"]}`

### grouping

- · manual merge of groups [638, 641] -> 638 `{"nodes": [400018, 521063, 523019]}`
- · manual merge of groups [25, 28] -> 25 `{"nodes": [400020, 511128]}`
- ⚠ manual group row 2: nodes not found in network `{"nodes": [52032]}`
- ⚠ manual group row 2: fewer than 2 hexagons matched; skipped `{"nodes": [52032, 51179]}`
- ⚠ manual group row 3: nodes not found in network `{"nodes": [517023]}`
- · manual group row 3: nodes already in one group `{"nodes": [400350, 512111, 512161, 521006, 525043, 517023]}`

### demand

- · sheet 'Params' is not a known demand model; ignored
- · sheet '15040' is not a known demand model; ignored
- · sheet '25040' is not a known demand model; ignored
- · sheet '35040' is not a known demand model; ignored
- · sheet '45040' is not a known demand model; ignored
- · sheet '5040_Daily' -> Haifa: 13128 nodes, total demand 3,696,901
- · sheet '15087' is not a known demand model; ignored
- · sheet '25087' is not a known demand model; ignored
- · sheet '35087' is not a known demand model; ignored
- · sheet 'Daily_5087' -> Tel Aviv: 13452 nodes, total demand 16,326,579
- · sheet 'Daily_BS' -> Beer Sheva: 69 nodes, total demand 467,306
- · sheet 'Daily_Hadera' -> Hadera: 6 nodes, total demand 405,425
- · sheet 'HaifaNewMetronit' -> Haifa Metronit: 28 nodes, total demand 81,097
- · sheet 'Daily_Jerusalem' -> Jerusalem: 180 nodes, total demand 3,336,166
- ⚠ sheet 'National' (Rail) has no usable node/demand columns `{"columns": []}`
- · sheet '15093' is not a known demand model; ignored
- · sheet '25093' is not a known demand model; ignored
- · sheet '35093' is not a known demand model; ignored
- · sheet 'Daily_5093' -> Ashdod-Ashkelon: 13675 nodes, total demand 8,080,472
- ⚠ 6 nodes in area 'Unknown' have no demand in models [] `{"nodes": [70110, 70111, 70112, 70113, 70114, 195251]}`
- ⚠ 1 nodes in area 'באר שבע' have no demand in models ['Beer Sheva'] `{"nodes": [988494]}`
- ⚠ 1 nodes in area 'חיפה' have no demand in models ['Haifa'] `{"nodes": [987294]}`
- ⚠ 1 nodes in area 'ירושלים' have no demand in models ['Jerusalem'] `{"nodes": [988399]}`
- ⚠ 4 nodes in area 'מחוז דרום' have no demand in models ['Beer Sheva', 'Ashdod-Ashkelon'] `{"nodes": [988306, 988307, 988318, 988331]}`
- ⚠ 78 nodes in area 'תל אביב' have no demand in models ['Tel Aviv'] `{"nodes": [512004, 512073, 512081, 512082, 512097, 512098, 512104, 512105, 512108, 512110, 512111, 512113, 512114, 512115, 512117, 512118, 512121, 512122, 512123, 512124, 512125, 512126, 512127, 512128, 512129, 512130, 512131, 512132, 512134, 512146, 512147, 512150, 512151, 512154, 512160, 512161, 512162, 512185, 512188, 512189, 512190, 512191, 512192, 512193, 512194, 512195, 512197, 512227, 512228, 512230]}`
- · manual demand applied to node 400424 (Moshe Dayan (Rishon)): 64,985.0 `{"hexes": 1}`
- · manual demand applied to node 400021 (Netanya Sapir): 23,083.0 `{"hexes": 1}`
- · manual demand applied to node 400030 (Beit Yehoshua Rail): 14,518.0 `{"hexes": 1}`
- · manual demand applied to node 511246 (Beit Yehoshua LRT): 13,601.0 `{"hexes": 1}`
- · manual demand applied to node 511248 (Shefaim LRT): 255.3 `{"hexes": 1}`
- · manual demand applied to node 400020 (Netanya): 108,409.0 `{"hexes": 1}`
- · manual demand applied to node 400470 (nan): 40,628.0 `{"hexes": 1}`
- · manual demand applied to node 400460 (nan): 41,000.0 `{"hexes": 1}`

### scoring

- · eligibility filter kept 145 of 1038 groups (>= 1000 passengers, >= 2 modes, non-rail mode)

### postprocess

- ⚠ line status: 14 lines carry more than one status in the file; the last value is used `{"lines": ["4.2_LRT_BRS-Shoket", "4.2_LRT_Shoket-BRS", "ART1-1", "ART1-2", "ART2-1", "ART2-2", "LRT_BRS-Shoket_2", "LRT_Shoket-BRS_2", "Me02-E", "Me02-W", "lrt07", "lrt08", "m0810a", "m0820a"]}`
- ⚠ 3 lines have no Hebrew name (line ID used instead) `{"lines": ["LRT10", "Light-Blue_S", "s0110a"]}`
- ⚠ 94 lines have no status code `{"lines": ["BRT11", "BRT12", "CC_1", "CC_2", "GreenN2", "GreenS2", "LRT10", "LRT101", "LRT102", "LRT32", "M1-KS-LOD", "M1-LOD-KS", "M1-RA-RE", "M1-RE-RA", "R1003-1", "R1003-2", "R321-1", "R321-2", "R322-1", "R322-2", "R323-1", "R323-2", "R324-1", "R324-2", "R325-1", "R325-2", "R327-1", "R327-2", "R328-1", "R328-2", "R329-1", "R329-2", "R330-1", "R330-2", "R331-1", "R331-2", "RG-RH1", "RG-RH2", "RH-GY1", "RH-RG1", "RH-RG2", "Yellow_N", "Yellow_S", "brt051", "brt052", "brt061", "brt062", "rail_10_1", "rail_10_2", "rail_11_1", "rail_11_2", "rail_12_1", "rail_12_2", "rail_13_1", "rail_13_2", "rail_14_1", "rail_14_2", "rail_15_1", "rail_15_2", "rail_16_1", "rail_16_2", "rail_17_1", "rail_17_2", "rail_18_1", "rail_18_2", "rail_19_1", "rail_19_2", "rail_1_1", "rail_1_2", "rail_20_1", "rail_20_2", "rail_21_1", "rail_21_2", "rail_22_1", "rail_22_2", "rail_23_1", "rail_23_2", "rail_2_1", "rail_2_2", "rail_3_1", "rail_3_2", "rail_4_1", "rail_4_2", "rail_5_1", "rail_5_2", "rail_6_1", "rail_6_2", "rail_7_1", "rail_7_2", "rail_8_1", "rail_8_2", "rail_9_1", "rail_9_2", "s0110a"]}`

### results

- · top 10 hubs by TotalScore_MC `{"top": [{"group": 292, "HubNameHE": "תחנת רכבת ירושלים-יצחק נבון", "HubType": "ארצי", "TotalScore_MC": 7.541613869819795}, {"group": 496, "HubNameHE": "מרכזית המפרץ", "HubType": "ארצי", "TotalScore_MC": 7.468977221697671}, {"group": 645, "HubNameHE": "תחנת רכבת סבידור מרכז", "HubType": "ארצי", "TotalScore_MC": 7.349725439676421}, {"group": 287, "HubNameHE": "גבעת התחמושת, י-ם", "HubType": "עירוני", "TotalScore_MC": 7.301716525046073}, {"group": 350, "HubNameHE": "צומת בילו/בית חולים קפלן", "HubType": "Not Hub", "TotalScore_MC": 7.002824142810862}, {"group": 1027, "HubNameHE": "תחנת רכבת באר שבע מרכז", "HubType": "מטרופוליני", "TotalScore_MC": 6.990909669221553}, {"group": 522, "HubNameHE": "תחנת רכבת בת גלים", "HubType": "מטרופוליני", "TotalScore_MC": 6.932509703221658}, {"group": 495, "HubNameHE": "מרכזית חוף הכרמל", "HubType": "ארצי", "TotalScore_MC": 6.773477328011499}, {"group": 153, "HubNameHE": "רייך/לנטוס, נתניה", "HubType": "Not Hub", "TotalScore_MC": 5.74674675948985}, {"group": 43, "HubNameHE": "צומת השרון", "HubType": "Not Hub", "TotalScore_MC": 5.639341320492685}]}`

### outputs

- · calculation workbook written (every scoring step as Excel formulas) `{"path": "/home/user/HubPrioritizing/outputs/run_V1.1_2026-12-30/hub_scoring_calculation.xlsx"}`
- · all hub groups written (1038 groups, 145 eligible) `{"path": "/home/user/HubPrioritizing/outputs/run_V1.1_2026-12-30/hub_groups_all.csv"}`
- · demand by mode written (145 hubs) `{"path": "/home/user/HubPrioritizing/outputs/run_V1.1_2026-12-30/hub_demand_by_mode.xlsx"}`
- · H3 cell layer written (influence extent, 37222 cells) `{"path": "/home/user/HubPrioritizing/outputs/run_V1.1_2026-12-30/h3_layer.gpkg"}`
