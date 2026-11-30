# data/network: the mass-transit network registry

Lines, nodes and 2050 demand of the mass-transit network, kept per מרחב (space) and מקור
(source). `hubs network build` assembles it into the inputs `hubs run` reads. Guide:
`docs/NETWORK_DATABASE.md`; design: `docs/superpowers/specs/2026-11-30-mtn-network-database-design.md`.

**Status: draft.** The registry was bootstrapped from the V1.1 files with the *drafted* line
map (`bootstrap/line_map_v1_1.csv`), which the planner has not reviewed yet. Until it is
reviewed and the four `two_positions` decisions are made, re-run the bootstrap after any
correction rather than editing the packages by hand.

## Layout

```
spaces.csv              space, area_label (the Area written to the lines file), name_he
systems.csv             system, name, network_package (the one package that holds its lines)
station_links.csv       which nodes of different packages are one station
demand_rules.csv        system + area -> preferred packages
demand_overrides.csv    one station -> one package, with a reason
node_aliases.csv        export number for a node whose number collides
line_aliases.csv        export ID for a line whose ID collides
bootstrap_decisions.csv what the bootstrap did with rows it could not carry over as they were
bootstrap/              the line -> space, source, system table the bootstrap was made from
packages/<space>/<source>/
    package.yaml        space, source, model, numbering, deliveries
    lines.csv           line_id, system, mode_planned, line_name, line_description, status, delivery
    nodes.csv           node, X, Y (EPSG:2039), name, system, delivery   (one row = one position per node)
    line_nodes.csv      line_id, seq, node, is_stop
    node_demand.csv     node, total_demand, total_transfers, boardings, alightings, delivery
```

## Vocabulary

| Term | Meaning | Example |
|---|---|---|
| מרחב `space` | the planning area whose plan a line belongs to | `netanya`, `tel_aviv`, `national` |
| מקור `source` | the model version or project the data came from | `ta5087`, `ta5093_ashdod`, `rail_compiled` |
| חבילה `package` | everything one source delivered for one space | `netanya/ta_netanya_hadera` |
| משלוח `delivery` | one dated batch of files that changed a package | `bootstrap_v1_1` |
| מערכת `system` | a set of lines whose network comes from one package | `israel_rail`, `netanya` |
| תחנה `station` | one physical stop; one or more nodes of different packages | `S000412` |

A node is identified by `(space, source, node)`, never by its number alone.

## Rules

- All files are UTF-8 with BOM; coordinates are EPSG:2039.
- The files a build writes (`All_nodeslines_*.csv`, `Lines_and_Planned_Mode_*.csv`,
  `Demand_resolved_*.csv`) are outputs. Never edit them; change the registry and build again.
- Two demand values for one station are never added. When they differ, `demand_overrides.csv`
  or `demand_rules.csv` decides; when neither does, the build stops and lists the station.
- A node number or line ID that collides between packages is settled by a row in
  `node_aliases.csv` / `line_aliases.csv`. Nothing is renamed automatically.

## Open after the bootstrap

`bootstrap_decisions.csv` lists 84 decisions; 41 need the planner:

- 4 nodes at two positions more than 150 m apart (`two_positions`): 521039 (2.4 km, line
  `East-S` against the `M1` lines), 51216, 51218, 51221 (about 160-180 m, `LRT10` against
  `LRT101` / `LRT102`). The first row's position was kept. Each needs: one position, or two
  stations with a row in `node_aliases.csv`.
- 37 lines with a mode row and no nodes (`line_without_nodes`): kept as `retired`.
