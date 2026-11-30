# Mass-transit network database (מסד נתוני קווי מתע"ן): design

Status: **design**, written 2026-11-30 and updated the same day with the planner's answers.
Part I of the plan (registry, build, the pipeline's `demand_source`, bootstrap of V1.1) was
implemented on 2026-11-30; part II (deliveries) will start when a real delivery (line shp,
stations shp, demand CSV) is available.
It extends and replaces `2026-11-13-network-registry-design.md`: that draft kept demand out of
the registry; here demand is part of it.

Tenses carry meaning in this document: past = what was done or found, present = how things are
today, future = what is proposed.

## The misconception

> "A node number identifies a station, and a station has one demand value."

Both halves are false in the data the model runs on today (V1.1 files, inspected):

- **One station, three values.** Rail node `400020` (Netanya) has 19,127 passengers/day in the
  Tel Aviv model sheet, 3,187 in the Ashdod-Ashkelon sheet, and 108,409 in a hand-written
  "National Model" row of `manual_demand_updates.csv`.
- **One number, two places.** Node `521039` sits at two positions 2.4 km apart, on line `East-S`
  and on the `M1` metro lines. Four node numbers are more than 150 m apart from themselves.
- **343 of 1,568 network nodes** carry demand in more than one model sheet; for rail it is 49 of
  92 stations.

Two examples run through the document and meet in one hub (`is_same_group.csv` already merges
nodes `400020` and `511128`):

- **Thread A, the station with two sources**: Netanya rail station, node `400020`, system
  Israel Railways (רכבת ישראל).
- **Thread B, the single-line update**: `LRT131` / `LRT132` (קו כחול 2), מרחב Netanya, planned
  on the Tel Aviv metropolitan model and using its node numbers; node `511128` is one of its
  stops.

---

## Q1 (A). Why did one station have three values, and which one did the model use?

Today the source of a node's demand is chosen by **where the hexagon is**, not by which system
or delivery the node belongs to:

- `assign_demand` (`src/pipeline/demand.py`) turns the hexagon's `area` into an ordered list of
  model sheets and takes the first sheet that contains the node number.
- The `National` sheet of the workbook is empty and is not a candidate for any area. The
  national rail model enters only through six hand-written rows of `manual_demand_updates.csv`,
  which replace the total of the whole hexagon.
- For `400020` the run therefore took 19,127 from the Tel Aviv sheet and then replaced it with
  108,409. Nothing records that a choice between sources was made, or why.

The rail network itself is already a compilation (planner, 2026-11-30): the **line names** came
from the national model, the **lines and their nodes** came from the metropolitan models, and a
few stations were corrected by hand. That is why 83 of the 92 rail nodes carry metropolitan
node numbers and 9 carry numbers no demand sheet knows.

Choosing by location also loses demand. **75 nodes on lines of מרחב Ashdod-Ashkelon lie inside
area `תל אביב`.** The run looks for them only in the Tel Aviv sheet, where they do not exist, so
they receive no demand (the V1.1 run reports 78 unmatched nodes in that area), while the
Ashdod-Ashkelon sheet holds 1.72 million passengers/day for them. The planner confirmed that
their own model's values are the right ones.

The rule the planner actually applies was stated in conversation: *it depends on the מרחב, but
mostly: when a metropolitan model exists and the station is inside that metropolitan area, take
the metropolitan value; otherwise take the national one.* Of the 92 rail stations, 75 are inside
a metropolitan polygon of the H3 base layer and 17 are outside.

## Q2 (B). What happens today when one line is updated?

- The network is two national flat files edited by hand: `All_nodes+lines*.csv` (5,048 node x
  line rows) and `Lines_and_Planned_Mode*.csv` (270 lines). The only key is the bare line ID.
- Demand lives in a separate workbook, one sheet per regional model, keyed by the bare node
  number. A new line's demand is pasted into a sheet or added as a manual row.
- An update of a single line arrives as **a shapefile of the line, a shapefile of its stations
  and a CSV of demand per station (node)**. The demand value is the node's total, and most
  nodes serve one line only. Not all, though: in V1.1, 19 of the 30 nodes of `LRT131` / `LRT132`
  also serve another line (`LRT121`-`LRT152` of Netanya and `Grn2-S` of Tel Aviv), and 108 nodes
  of the network are shared between two modes.
- Nothing records which delivery a line or a value came from, and nothing shows what an update
  changed before it replaces the old rows.

The 13.11 draft documented the resulting faults (duplicated line IDs, lookalike IDs, spelling
drift between the two files, 37 lines without nodes). They remain valid and are not repeated.

## Q3. What will the database do, and what will it not do?

**Intent.** Every line, station and demand value will have an owner (מרחב + מקור) and a
history; a choice between two sources for the same station will be a written rule, visible
before a run; one line will be replaceable, with its demand, without touching anything else.

Goals

- Identity of a node = **(מרחב, מקור, node)**; identity of a line = (מרחב, מקור, line).
- A **station** (תחנה) entity above nodes, so the same physical station can be recognised under
  different node numbers in the national and metropolitan models.
- **One network source per system** (מערכת): a system's lines and stations will come from one
  package; only the demand value will be chosen per station.
- Demand source rules as data: a default per system and area, exceptions per station.
- An import for the real delivery format (line shp + stations shp + demand CSV), limited to
  named lines, with a change report before anything is replaced.
- A build step that writes the inputs `hubs run` reads, plus the same content as relational
  tables for SQL and for upload to Databricks.

Non-goals

- No change to grouping, tiers, the five criteria, Monte Carlo or the 70-column workbook.
- No route alignments: line geometry in a delivery orders the nodes and feeds checks.
- No direct reading of an Emme databank and no live connection to Databricks.

Anti-goals (a failure even if the code works)

- Two sources of one station **summed**, or one silently preferred.
- A line, node or value renamed, merged or dropped by the build without a written decision.
- A second place where the same line or value can be edited: the assembled files become build
  outputs and will never be hand-edited again.
- A build whose result depends on file dates or on the order files were copied.

## Q4 (A). What identifies a node, and what is a station?

Vocabulary (used the same way in files, commands and reports):

| Term | Meaning | Example |
|---|---|---|
| מרחב `space` | the planning area whose plan a line belongs to | `netanya`, `tel_aviv`, `national` |
| מקור `source` | the model version or project the data came from | `ta5087`, `ta5093_ashdod`, `national_model`, `rail_compiled` |
| חבילה `package` | everything one source delivered for one space; the unit of ownership | `netanya/ta_netanya_hadera` |
| משלוח `delivery` | one dated batch of files that changed a package | `2026-12-03_blue2` |
| מערכת `system` | a set of lines whose network comes from one package | `israel_rail`, `netanya` |
| תחנה `station` | one physical stop; one or more nodes from different packages | `S000412` |

- The Tel Aviv model has dedicated projects (Ashdod-Ashkelon, Netanya-Hadera) made on **other
  versions of the same model, with the same nodes**. The same node number therefore appears in
  several packages with different values. The package key keeps them apart; the package's
  `numbering` field says they share a numbering.
- A national-model node and a metropolitan-model node of the same rail station do not
  necessarily have the same number. They will be tied by a row in `station_links.csv`, never by
  number alone.
- For thread A the station will hold three nodes: `national/rail_compiled : 400020` (the
  network node, on the rail lines; a metropolitan number, because that is where the line came
  from), `tel_aviv/ta5087 : 400020` (demand-only, the Tel Aviv model's value) and
  `national/national_model : <its national number>` (demand-only, the national model's
  value).

## Q5 (B). Where will a line live, and what will a delivery replace?

The registry will be a folder of small CSV files in this repository, so every change has a
readable diff and a commit.

```
data/network/
├── spaces.csv              # space, area_label (the Area written to the lines file), name_he
├── systems.csv             # system, name, network_package
├── station_links.csv       # which nodes of different packages are one station
├── demand_rules.csv        # system + area -> preferred packages
├── demand_overrides.csv    # one station -> one package, with a reason
├── node_aliases.csv        # export number for a node whose number collides
├── line_aliases.csv        # export ID for a line whose ID collides
└── packages/<space>/<source>/
    ├── package.yaml        # space, source, model, column mapping, list of deliveries
    ├── lines.csv           # line_id, system, mode_planned, line_name, line_description, status, delivery
    ├── nodes.csv           # node, X, Y, name, system, delivery
    ├── line_nodes.csv      # line_id, seq, node, is_stop
    └── node_demand.csv     # node, total_demand, total_transfers, boardings, alightings, delivery
```

- `package.yaml` carries `model` (free text) and `numbering`: the name of the node-numbering
  family the package uses. Two packages with the same `numbering` use the same number for the
  same node: the Tel Aviv model and its Ashdod-Ashkelon and Netanya-Hadera project versions
  share one. Other models keep a numbering of their own until the planner says otherwise.
- `nodes.csv` holds one row, and so **one position, per node**: the "one number, two places"
  fault cannot be written inside a package. `X`, `Y` are EPSG:2039.
- `nodes.csv.system` will be blank for a node on one of the package's lines (the system comes
  from the lines) and filled for a **demand-only node**: a station of a system whose lines live
  in another package (thread A's `400020`).
- `node_demand.csv`: `total_demand` = boardings + alightings, as today; `boardings`,
  `alightings` and `total_transfers` are kept when the delivery has them.
- `status` is `active` or `retired`; a retired line stays in the file and is left out of the
  build.
- `package.yaml.deliveries` records per delivery: id, date, sender, the file names with
  SHA-256, the lines touched, notes. Every row of the four tables carries the id of the
  delivery that last wrote it.
- All files UTF-8 with BOM (Hebrew opens correctly in Excel).

**A delivery replaces only what it contains, inside its own package:** the rows of the lines it
names, the nodes those lines use, and the demand rows of those nodes. When the import is limited
to named lines (`--only`), demand rows of the CSV for nodes that are not on those lines are not
applied and are listed. A node or value of another package is never touched, whatever its
number.

## Q6 (A). Who will define a system's lines, and who will supply a station's demand?

**The network.** `systems.csv` names one package per system. `israel_rail` will point at
`national/rail_compiled`: the compilation described in Q1, kept as one package. Line names
follow the national model, the nodes of each line come from the metropolitan models, and each
hand correction is a delivery of its own with its reason. Every row carries the delivery it
came from, so the origin of each stretch of a line stays visible. One package is needed because
a rail line crosses metropolitan boundaries, so a source cannot be chosen per line, and a line
entered from two sources would be counted twice in the service score. The build will stop when
an active line of a system sits in another package.

**The demand.** For each station the build will collect the *candidates*: every `node_demand`
row of a node that belongs to the station. Then, in this order:

1. a row in `demand_overrides.csv` (`space, source, node, use_package, notes`, keyed by one of
   the station's network nodes) → the package it names; a row naming a package that holds
   no value for the station stops the build;
2. one candidate, or several with the same value → it is used;
3. `demand_rules.csv`: the row for the station's system and area (`area` of the station's cell
   in the H3 base layer; an exact area wins over `*`) → the first package in `prefer` that is a
   candidate;
4. nothing decided → **the build stops** and lists the station with its candidates;
5. no candidate at all → demand 0, listed in `demand_missing.csv` as work for the next model
   run.

A station whose lines belong to two systems (in V1.1, 8 nodes shared by Netanya and Tel Aviv
lines and 29 by Ashdod-Ashkelon and Tel Aviv lines) is looked up once per system; when the
systems name different packages the build stops and asks for an override row.

Candidates are never added together. The planner's rule becomes rows:

| system | station_area | prefer | notes |
|---|---|---|---|
| `israel_rail` | `תל אביב` | `tel_aviv/ta5087; national/national_model` | metropolitan model inside the metropolitan area |
| `israel_rail` | `חיפה` | `haifa/h5040; national/national_model` | |
| `israel_rail` | `*` | `national/national_model` | everywhere else |

"Not a fixed rule" becomes one row of `demand_overrides.csv` per exception, with the reason in
`notes`. For thread A: Netanya station lies in area `תל אביב`, so the rule gives the Tel Aviv
model's 19,127; if the planner wants the national 108,409 there (as the manual row did), that is
one override row saying so. The 3,187 of the Ashdod-Ashkelon version is a third candidate that
no rule prefers, so it never wins; it stays visible in `demand_candidates.csv`.

The value a node received at bootstrap (Q12) sits in the node's own package. When a proper
demand-only delivery arrives it becomes one more candidate; the rules name the model packages,
so the bootstrap value is used only where it is the only one.

## Q7 (B). How will one line be updated, with its demand?

```
hubs network import --space netanya --source ta_netanya_hadera \
     --lines blue2.shp --stations blue2_stations.shp --demand blue2_demand.csv \
     --only LRT131 LRT132 [--map cols.yaml]
# reads, checks, writes a staged package and import_report.md / .csv; replaces nothing
hubs network apply --space netanya --source ta_netanya_hadera
git commit            # one commit per delivery; a wrong delivery is undone by reverting it
```

- `--only` limits the import to the named lines. Without it the delivery replaces every line
  it contains; lines of the package that it does not contain are left alone and listed as "not
  in this delivery".
- Column names differ between senders: `--map` (remembered in `package.yaml`) says which
  column is the line ID, node ID, order, stop flag, boardings, alightings, transfers.
- When the stations layer has no order column, the order will come from the position of each
  station along the line geometry.
- `--stations` + `--demand` without `--lines`, plus `--system`, is a **demand-only delivery**:
  how a metropolitan model's and the national model's rail station values enter (thread A).
- Node numbers are checked against the package: a delivery whose numbers mostly do not exist
  in the package's model is stopped and a `node_match.csv` (delivered station, nearest known
  node, distance, empty `use_node`) is written for review. Matching is never automatic.

The change report will list, per line: added / changed / unchanged; nodes added, removed and
moved (metres); mode or name changed; and per node the demand before and after. It will also
list what makes a single-line update risky:

- **nodes of the line that other lines use** (for `LRT131` / `LRT132`, 19 of 30 stops, one of
  them shared with `Grn2-S` of another space): the node total is one number, so the new value
  replaces the total that the other lines of the package also count on, and a line of another
  package at the same node becomes a second candidate that the rules must decide;
- nodes of the line with no demand row in the delivery, and demand rows for nodes not on it;
- stations whose **winning source changes** because of the delivery.

## Q8. What will the build write, and what will change in `hubs run`?

```
hubs network check                          # every check, no outputs
hubs network build --out DIR --version NAME
hubs network diff DIR_A DIR_B               # two builds: lines, nodes, values, winners that differ
```

Build outputs in `DIR` (used as the run's `--input-dir`):

- `All_nodeslines_<version>.csv` and `Lines_and_Planned_Mode_<version>.csv`, in the columns
  `hubs run` reads today.
- `Demand_resolved_<version>.csv`: one row per exported node with `node, total_demand,
  total_transfers, package, station_id, n_candidates, decided_by` (`single` / `override` /
  `rule` / `missing`).
- `demand_candidates.csv`: one row per station x candidate with its value and a `chosen` flag;
  the audit trail of every choice.
- `network_manifest.json` (per line and node: package, delivery, row hash; the registry's git
  commit), `network_check.md`, `demand_missing.csv`.
- `db/`: the relational tables (Q10).

**Exported IDs.** Hub IDs are a hash of the hub's node numbers, and the curated tables
(`is_same_group.csv`, `manual_demand_updates.csv`, `node_position_overrides.csv`, the line name
and status tables) use bare numbers and bare line IDs. The build will therefore keep the bare number / ID wherever it is unique in the
export. Two different stations with one number (or two lines with one ID) stop the build until
`node_aliases.csv` / `line_aliases.csv` gives one of them an export number. No automatic
prefixing: a rename is a decision someone wrote down.

The alias table also keeps numbers stable through a renumbering. When a delivery replaces a
line's nodes with new numbers at the same positions (rail arriving with national-model numbers
where V1.1 used others), the change report will propose alias rows that keep the old export
number, so `is_same_group.csv`, the manual rows and the hub IDs keep working. Dropping an alias
is then a separate, visible decision.

**The pipeline** changes in three small places: the settings key, input validation (the demand
workbook is required today; it will be required only when the workbook path is used), and the
demand stage. A new key `demand_source` (`auto` | `workbook` |
`resolved`; `auto` uses the resolved table when the input directory holds one) selects a new
stage `assign_resolved_demand`: an exact lookup of the node number in `Demand_resolved`, summed
per hexagon, writing the same columns `assign_demand` writes (`TotalDemand`, `TotalTransfers`,
`node_models`, `DemandModels`; the model name becomes the package). The area-based choice and
the overlay models are not used on this path. `apply_manual_demand` keeps running after it, so
the six manual rows keep working until they are moved into the registry.

## Q9 (A). How will two nodes become one station?

```
hubs network link-stations [--system israel_rail]    # writes proposals; changes nothing
```

- For every network node of a system, the command will look in the **other** packages for
  demand-only nodes of the same system within `station_link_tolerance_m` (default 300 m, a
  `--set` key) and write a proposal row to `station_links.csv` with `status = proposed`, the
  distance, both names and a `same_number` flag (an equal number is a strong hint for rail
  inside the metropolitan models, and no hint at all against the national model).
- The planner sets `confirmed` or `rejected`. Only confirmed links form stations. A demand-only
  node with no confirmed link is listed by `check` as unused.
- One link is implicit and listed in the build report: two packages with the same `numbering`,
  the same node number and positions within `node_position_tolerance_m` (150 m) are the same
  node (thread B: `511163` on Netanya and Tel Aviv lines).
- `station_id`: a linked station takes the `station_id` column of its rows in
  `station_links.csv` (`S` + a running number written by `link-stations`, never reused). A
  station with no link needs no row anywhere; its id in the outputs is its network node,
  `<space>/<source>:<node>`. No file edited by hand is keyed by `station_id`.
- A station with network nodes from two packages gets its demand once: on the node of the
  winning package when that node is on a line, otherwise on the station's first network node;
  the other nodes get 0 with a note. (Author's call; it prevents the double count the anti-goal
  forbids.)

## Q10 (B). How will the registry be queried with SQL and uploaded to Databricks?

The request was to examine a real database that can later be uploaded to Databricks. Two
readings were examined.

**Chosen: the build publishes the database.** `db/` will hold one Parquet file per table, the
registry tables and the resolved ones, each with a `build_version` column:

`spaces, systems, packages, deliveries, lines, nodes, line_nodes, node_demand, stations,
station_nodes, demand_rules, demand_overrides, resolved_nodes, resolved_line_nodes,
demand_candidates`

- Keys are explicit columns (`space`, `source`, `node`, `line_id`, `station_id`), so every
  join is on names, never on position in a file.
- Position is carried four ways for SQL use: `x`, `y` (EPSG:2039), `lon`, `lat`, `h3_index`
  (resolution 10, the same index as `h3_layer.gpkg`) and `wkt`.
- `db/schema.sql` documents the tables with primary and foreign keys; `db/databricks_load.sql`
  creates the Delta tables from the Parquet files, with the catalog, schema and volume as
  parameters. Uploading = copy `db/` to a volume and run that script. The same files open
  locally in DuckDB or pandas with no server.
- Because every table carries `build_version`, several builds can sit in the same Databricks
  tables and be compared by query. Thread B as SQL: *which stations changed their winning
  source between version X and Y*:

```sql
SELECT a.station_id, a.package AS was, b.package AS now, a.total_demand, b.total_demand
FROM resolved_nodes a JOIN resolved_nodes b USING (node)
WHERE a.build_version = 'X' AND b.build_version = 'Y' AND a.package <> b.package;
```

**Examined and deferred: Databricks (Delta tables) as the source of truth.** Delta keeps
history, so the objection "no readable diff" is weaker than for a SQLite file. It is deferred
because a delivery could no longer be reviewed as a diff before it enters, every run and every
test would need a workspace connection and credentials, and the golden tests could not run
offline. The table design is the same in both readings, so moving the source of truth later
will be a change of storage, not of model. The direction for now is one-way: edits happen in
the CSV packages; Databricks is a published, read-only copy.

## Q11. Which ways of building this were considered?

**A. Packages per space and source; sources resolved in a build step (chosen in conversation,
2026-11-30).** The choice of every station's source is visible and reviewable before anything
is scored; history and diffs come from git; the scored pipeline changes in one stage. Cost: one
more step before a run.

**B. Resolution inside `hubs run`.** One command, but a deep change to code the golden tests
guard, and the choice of source would be visible only afterwards, in the run report.

**C. A database (PostGIS / SQLite) as the source of truth.** Natural for queries; no readable
diff, no review of a delivery before it enters, and an edit is hard to check and undo. Its
benefit (SQL, Databricks) is delivered by A through `db/` (Q10).

**Patch files over the national flat files** (from the 13.11 draft) was dropped again: a line
would still have no owner and two sources of one station would stay invisible.

Within A, **one network source per system** was chosen over choosing a source per line, for the
two reasons given in Q6.

## Q12. How will the registry start from V1.1?

1. A mapping `line -> space, source, system` for the 229 lines will be drafted from the `Area`
   column and the ID patterns, and corrected by the planner. It cannot be guessed (node `521039`
   shows that lines of one area already come from different sources).
2. The two V1.1 files will be split into packages by that mapping. The one value each node
   received in the V1.1 run will be written to `node_demand.csv` of **the node's own package**,
   with the sheet it came from recorded in the delivery id (`bootstrap_v1_1_<sheet>`). Every
   station then has a single candidate, so phase 1 needs no station links and no rules. Values
   of other sheets (the "three values" of Netanya) are not loaded at bootstrap; they enter
   later as demand-only deliveries (phase 3).
3. Every V1.1 row that the registry cannot hold as it is will be written to
   `bootstrap_decisions.csv` with what was done and why: the 37 lines without nodes (`retired`),
   the duplicated Metronit rows (first kept, as the pipeline does today), nodes whose rows
   disagree by up to 150 m (the position the pipeline snaps to today), and the four nodes with
   positions more than 150 m apart (a planner decision each: which position, or two stations
   with an alias).
4. **Acceptance.** The baseline is today's `hubs run` on the V1.1 fixture files (there is no
   V1.1 golden workbook, and the existing golden tests do not pick these file names up).
   - Every V1.1 node x line row and line row is either in the build or in
     `bootstrap_decisions.csv`.
   - `hubs compare` between the baseline run and `hubs run` on the build shows no change in
     hubs, scores or ranks, except in hubs that contain one of the four two-position nodes,
     which are listed.
   - The bootstrap reproduces today's results **including their faults**: the 75
     Ashdod-Ashkelon nodes of Q1 stay without demand. Giving them their own model's values is
     the first recorded correction after the bootstrap, so its effect on the ranking is seen
     in a `hubs compare` of its own and is not mixed into the migration.

   Only then do the national files stop being hand-edited.

## Q13. Which checks will stop a build?

| Check | Level |
|---|---|
| Active line of a system outside the system's network package | error |
| Station with differing candidates and no override or rule that decides | error |
| Same export number for two stations, or same export ID for two lines, with no alias | error |
| Duplicate `line_id` or `node` inside a package; line without nodes; `line_nodes` node missing from `nodes.csv` | error |
| Unknown `mode_planned`, `system` or package name in any curated table | error |
| Duplicated `seq` in a line | error |
| Line with fewer than 2 nodes (V1.1 has two, `R326-1` and `R326-2`, and the bootstrap must reproduce today's results) | warning |
| Hebrew text garbled | error |
| Same `numbering` and node number in two packages, more than 150 m apart, at most one of them on an exported line | warning |
| Lookalike IDs (equal after lowercasing and removing `-`, `_`, spaces, leading zeros) | warning |
| Direction pair incomplete (`-1` without `-2`, `_N` without `_S`) | warning |
| Network node with no demand candidate; demand-only node in no confirmed station | warning, listed |
| Candidates of one station differing by more than `demand_ratio_warn` (default 3x) | warning, listed with the winner |

## Q14. How will the code be laid out, and in what order will it be built?

New package `src/network_registry/`, in the pattern of `src/compare/`: pure functions on
DataFrames, one module per concern, findings on a `RunReport`, settings in a dataclass with
`--config` / `--set`.

| Module | Content |
|---|---|
| `package.py` | read / write / validate one package and the curated tables |
| `stations.py` | station formation from links; `link-stations` proposals |
| `resolve.py` | candidates, overrides, rules -> one value per station |
| `checks.py` | the checks of Q13 |
| `build.py` | export IDs and aliases, the pipeline input files, manifest |
| `db_export.py` | the Parquet tables, `schema.sql`, `databricks_load.sql` |
| `import_delivery.py` | the shapefile + CSV door, column mapping, node order from geometry |
| `changes.py` | change report between two states of a package; `diff` of two builds |
| `bootstrap.py` | V1.1 -> packages |
| `run.py` | orchestration behind `hubs network ...` |

In the pipeline: `assign_resolved_demand` in `src/pipeline/demand.py`, the `demand_source` key
in `settings.py`, one new optional input in `inputs.py`.

| Phase | Content | Proves |
|---|---|---|
| 1 | Package format, curated tables, bootstrap of V1.1 (single candidate per node), `check`, `build`, `db/`, `demand_source`, acceptance test of Q12 | the registry reproduces today's results |
| 1b | The Ashdod-Ashkelon correction (confirmed by the planner) as the first recorded change, with its `hubs compare` | a correction is visible on its own |
| 2 | `import` with `--only`, demand CSV, change report, `apply` | thread B: one line with its demand |
| 3 | Demand-only deliveries, `link-stations`, rail rules | thread A: one station, two sources |
| 4 | `diff` of two builds; Emme-export door; registry page in `hubs serve` | convenience |

Unit tests on synthetic packages per module; the acceptance test of Q12 (skipped when the V1.1
fixture files are absent, like the golden tests); a test that two candidates of one station are
never summed.

## Q15. What is left to the builder, and what is still open?

Left to the builder: internal function boundaries, the exact wording of reports, the layout of
`import_report.md`, the Parquet column types, how the staged package is stored before `apply`.

Answered by the planner on 2026-11-30 (now part of the design above):

- The Tel Aviv model, its Ashdod-Ashkelon project and its Netanya-Hadera project are versions
  of one model with the same nodes: one `numbering` (Q4, Q5).
- Rail: line names from the national model, lines and nodes from the metropolitan models, a few
  hand corrections (Q1, Q6).
- The 75 Ashdod-Ashkelon nodes take their own model's values (Q1, phase 1b).
- No real delivery is available yet: planning is finished first, implementation starts when
  data arrives.

Still open, for the planner:

1. **The line -> space, source table** for the 229 lines (Q12 step 1): a draft will be
   generated, the planner corrects it.
2. **One real delivery** (line shp, stations shp, demand CSV) fixes the column mapping of the
   import and shows whether station order is given. Phases 2 and 3 cannot be finished before
   it; phase 1 does not depend on it.
3. **The demand CSV**: boardings and alightings separately or one total; are transfers
   included?
4. **National-model demand as a file.** Today it exists as six hand-written rows. The rule
   "outside a metropolitan area, take the national value" needs a demand-only delivery of the
   national model for the 17 rail stations outside the metropolitan polygons.
5. **Numbering of the other models** (Haifa 5040, Jerusalem, Beer Sheva): each is assumed to
   have its own. Rail numbers such as `400020` also appear in the Haifa sheet; is that the same
   station numbering?
6. **System granularity.** The design starts with `israel_rail` plus one system per space. Is
   a finer split wanted (for example metro separate from light rail in Tel Aviv)?
7. **A delivery and the lines it does not mention**: left untouched here. Is a full delivery
   sometimes meant as "these are now all the lines of the package"?
8. **The orphan lines** (mode row, no nodes): waiting for nodes, or to retire?

Calls made by the author, to confirm while reading: one system per מרחב plus `israel_rail`;
bootstrap with a single candidate per node; acceptance = reproduce today's results including
faults, corrections afterwards; aliases keep old export numbers through a renumbering; a
station on two systems needs an override when the systems disagree; `demand_source = auto`;
station demand written once when a station has two network nodes; Parquet files with
`schema.sql` and no database engine as a dependency.
