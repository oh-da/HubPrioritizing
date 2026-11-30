# The network database (מסד נתוני קווי מתע"ן)

`hubs network` keeps the mass-transit lines, their nodes and their 2050 demand in a registry
under `data/network/`, and builds from it the files `hubs run` reads.

Design: `docs/superpowers/specs/2026-11-30-mtn-network-database-design.md`.
Plan and what is built so far: `docs/superpowers/plans/2026-11-30-mtn-network-database.md`.

Tenses in this guide: present = what the code does today, past = what was found or done,
future = what is planned and not built yet.

## The misconception this replaces

> "A node number identifies a station, and a station has one demand value."

In the V1.1 files one rail station (node `400020`, Netanya) had three demand values in three
sources, and one node number (`521039`) sat at two places 2.4 km apart. The registry therefore
identifies a node by **(מרחב, מקור, node)** and decides each station's demand by a written rule.

Two examples run through the guide:

- **A, one station with two sources**: Netanya rail station.
- **B, one version of the network**: from the registry to a scored run.

## Q1 (B). What is in the registry?

```
data/network/
├── spaces.csv, systems.csv                 the spaces and the systems
├── station_links.csv                       nodes of different packages that are one station
├── demand_rules.csv, demand_overrides.csv  who supplies a station's demand
├── node_aliases.csv, line_aliases.csv      export number / ID for a collision
└── packages/<space>/<source>/              package.yaml, lines.csv, nodes.csv, line_nodes.csv, node_demand.csv
```

| Term | Meaning | Example |
|---|---|---|
| מרחב `space` | the planning area whose plan a line belongs to | `netanya`, `tel_aviv`, `national` |
| מקור `source` | the model version or project the data came from | `ta5087`, `ta5093_ashdod`, `rail_compiled` |
| חבילה `package` | everything one source delivered for one space | `netanya/ta_netanya_hadera` |
| משלוח `delivery` | one dated batch of files that changed a package | `bootstrap_v1_1` |
| מערכת `system` | a set of lines whose network comes from one package | `israel_rail` |
| תחנה `station` | one physical stop; one or more nodes of different packages | `S000412` |

- Every line belongs to one package, and every system's lines live in one package
  (`systems.csv`). Israel Railways is `israel_rail` in `national/rail_compiled`: line names
  from the national model, lines and nodes from the metropolitan models.
- `nodes.csv` holds one row per node, so a node has one position inside a package.
- `package.yaml` names the package's `numbering`. Packages with the same numbering use the
  same number for the same node (the Tel Aviv model and its Ashdod-Ashkelon and
  Netanya-Hadera project versions).
- Column lists and file rules: `data/network/README.md`.

## Q2 (A). How is a station's demand decided?

A station is formed from the nodes that are the same stop:

1. rows of `station_links.csv` with `status = confirmed` and the same `station_id`;
2. automatically, the same node number in two packages of one `numbering`, within
   `node_position_tolerance_m` (150 m).

Every demand row of one of the station's nodes is a *candidate*. The build decides in this
order and never adds candidates together:

| Order | Condition | `decided_by` |
|---|---|---|
| 1 | a row of `demand_overrides.csv` for one of the station's network nodes; it must name a package that holds a value for the station | `override` |
| 2 | one candidate, or all candidates equal (within `demand_equal_tol`) | `single` |
| 3 | `demand_rules.csv`: the row of the station's system and area names the preferred packages; an exact area wins over `*`; every system of the station must name the same package | `rule` |
| 4 | none of the above | the build stops and lists the station |
| 5 | no candidate at all | `missing`, demand 0 |

The planner's rule for rail (inside a metropolitan area that has a model, take the
metropolitan value; otherwise the national one) is written as rows:

| system | station_area | prefer |
|---|---|---|
| `israel_rail` | `תל אביב` | `tel_aviv/ta5087; national/national_model` |
| `israel_rail` | `*` | `national/national_model` |

For Netanya station (area `תל אביב`) the rule gives the Tel Aviv model's value. Preferring
the national value there is one row of `demand_overrides.csv` with the reason in `notes`.
The area is the `area` of the station's cell in the H3 base layer.

## Q3 (B). How do I build a version and run it?

```bash
hubs network check                                   # every check and every decision; writes nothing
hubs network build --out runs/V1.2/in --version V1.2
hubs run --input-dir runs/V1.2/in --output-dir runs/V1.2/out
hubs compare runs/V1.1/out runs/V1.2/out             # what changed in hubs, scores and ranks
```

- `check` and `build` exit with code 1 and list every problem when the registry cannot be
  built.
- `build` refuses a directory that holds other input files `hubs run` would read, under any
  name it accepts (`hubs run` picks its inputs by file name). `--overwrite` replaces the files
  of an earlier build; a directory that is not a build directory is never cleaned.
- The build writes `Demand_resolved_<version>.csv`. `hubs run` uses it instead of the demand
  workbook when it is in the input directory (`demand_source = auto`), by an exact lookup of
  the node number. `demand_source = workbook` forces the workbook, `resolved` the table.
- Other options: `--registry DIR` (default `data/network`), `--reference-dir DIR` (holds
  `h3_base.parquet`), `--config registry.yaml`, `--set key=value`.

## Q4 (A). How do I see which source won?

| File in the build directory | Content |
|---|---|
| `Demand_resolved_<version>.csv` | one row per exported node: value, winning `package`, `station_id`, `n_candidates`, `decided_by` |
| `demand_candidates.csv` | one row per station and candidate, with its value and `chosen` |
| `demand_missing.csv` | exported nodes with no demand in any package, with position and lines |
| `network_check.md` | every warning, including stations whose candidates differ by more than `demand_ratio_warn` (3x) |
| `network_manifest.json` | per line: package, delivery, node count, hash; the registry's git commit |

A station with two exported nodes carries its demand once; the other node shows
`decided_by = counted_at:<node>` and 0.

## Q5 (B). How do I query it with SQL, and load it into Databricks?

`<build>/db/` holds 15 Parquet tables, each starting with `build_version`:

`spaces, systems, packages, deliveries, lines, nodes, line_nodes, node_demand, stations,
station_nodes, demand_rules, demand_overrides, resolved_nodes, resolved_line_nodes,
demand_candidates`

- `db/schema.sql` lists column types, primary keys and foreign keys.
- `nodes` and `resolved_nodes` carry `x`, `y` (EPSG:2039), `lon`, `lat`, `h3_index`
  (resolution 10) and `wkt`.
- The files open directly in DuckDB or pandas.

To load a build into Databricks:

1. Upload the `db/` folder to `<volume>/<version>/` (default volume
   `/Volumes/main/mtn_network/builds`).
2. Run `db/databricks_load.sql`. It creates each table if needed and runs `COPY INTO`, which
   skips files it has already loaded.
3. Query by `build_version`; builds accumulate in the same tables.

`--db-catalog`, `--db-schema` and `--db-volume` of `hubs network build` set the names in the
script. Databricks is a published copy: edits happen in the registry.

```sql
-- stations whose sources disagree by more than 3x, with the winner
SELECT c.station_id, MAX(c.total_demand) / NULLIF(MIN(c.total_demand), 0) AS ratio,
       MAX(CASE WHEN c.chosen THEN c.package END) AS winner
FROM demand_candidates c
WHERE c.build_version = 'V1.2'
GROUP BY c.station_id
HAVING COUNT(*) > 1 AND MAX(c.total_demand) > 3 * MIN(c.total_demand);

-- nodes whose winning source changed between two builds
SELECT a.node, a.package AS was, b.package AS now, a.total_demand AS demand_was, b.total_demand AS demand_now
FROM resolved_nodes a JOIN resolved_nodes b USING (node)
WHERE a.build_version = 'V1.1' AND b.build_version = 'V1.2' AND a.package <> b.package;
```

## Q6 (A). What stops a build, and what only warns?

| Stops the build | Listed as a warning |
|---|---|
| a station whose candidates differ and no override or rule decides | candidates of one station differing by more than 3x |
| an active line of a system outside the system's package | a line with fewer than 2 nodes |
| the same exported number for two stations, or the same exported ID for two lines, with no alias | lookalike line IDs (`BRT1-1`, `BRT11`, `brt011`) |
| a duplicated line or node in a package; a line without nodes; a line node missing from `nodes.csv` | a direction without its opposite (`-1` / `-2`, `_N` / `_S`) |
| an unknown mode, system, space or package name; a `status` other than `active` / `retired` | a demand-only node in no confirmed station |
| a repeated `seq` in a line; a negative demand value | the same number of one numbering more than 150 m apart in two packages |
| two rules for one system and area; a rule for an area the base layer does not have | a demand row for a node that is not in `nodes.csv` |
| an override naming a package that holds no value for the station | exported nodes without demand |
| Hebrew text read with the wrong encoding | |

## Q7 (B). How was the registry started?

The registry was bootstrapped from the V1.1 files on 2026-11-30:

```bash
hubs network draft-line-map --input-dir tests/fixtures/real --out data/network/bootstrap/line_map_v1_1.csv
hubs network bootstrap --input-dir tests/fixtures/real --line-map data/network/bootstrap/line_map_v1_1.csv
```

- Every line went to the package its row of the line map names (8 packages, 266 lines).
- Every node received, in each package that holds it, the one value the V1.1 run gave it, so
  every station has a single candidate.
- 84 rows could not be carried over as they were and are listed in
  `data/network/bootstrap_decisions.csv`: 4 duplicated line rows, 37 lines without nodes
  (kept as `retired`), 39 nodes snapped as the pipeline snaps them, 4 nodes at two positions
  more than 150 m apart.
- `tests/golden/test_registry_bootstrap.py` proves the result: of the 165 hubs of the V1.1
  run, 163 keep their members, tier, demand and score after the registry build. The other two
  both contain node `521039`, which keeps one of its two positions: the hub התדהר/התעשייה,
  רעננה (מטרופוליני, 131,657 passengers/day, rank 6 in its tier and area) is not formed, and
  the hub ויצמן/טשרניחובסקי, כפר סבא gains the two `M1` lines (score 4.33 to 4.47).
- Rank numbers therefore move for many of the 163 (the hubs ranked below the missing one
  shift up); their order among themselves is unchanged, and the test asserts it. The
  registry in `data/network/` gives these ranks until the planner decides node `521039`.
- Outside the exported hubs, the groups of nodes `51216` and `51221` show half their V1.1
  demand: the V1.1 run counted a node at two positions twice.
- The bootstrap kept today's faults on purpose. The 75 Ashdod-Ashkelon nodes inside the Tel
  Aviv area still have no demand; correcting them is a recorded change of its own.

The line map is a draft. After the planner corrects it, the bootstrap is run again into an
empty `data/network/`.

## Q8. What is not built yet?

Part II of the plan will add, once a real delivery is available:

- `hubs network import` for a delivery (line shapefile, stations shapefile, demand CSV),
  limited to named lines, with a change report before anything is replaced, and
  `hubs network apply`;
- the Ashdod-Ashkelon correction as the first recorded delivery;
- demand-only deliveries (a metropolitan or the national model's rail station values) and
  `hubs network link-stations`, which will propose station links for the planner to confirm;
- the rail rows of `demand_rules.csv` in the real registry.

Until then a package is changed by editing its CSV files and running `hubs network check`.

## Settings

| Key | Default | Meaning |
|---|---|---|
| `node_position_tolerance_m` | 150 | the same number of one numbering within this distance is one node |
| `station_link_tolerance_m` | 300 | reach of the station link proposals (Part II) |
| `demand_ratio_warn` | 3 | candidates differing by more than this are listed |
| `demand_equal_tol` | 0.5 | candidates within this many passengers are equal |
| `h3_resolution` | 10 | resolution of the base layer and of `h3_index` |

Pipeline key: `demand_source` (`auto` / `workbook` / `resolved`), see `docs/DEVIATIONS.md`.
