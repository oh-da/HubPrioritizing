# The East-N / East-S line in the hub data: source and effect on hub types, scores and urgency

**Date:** 2026-12-28 · **Data:** `data/DataPack_V1.1` · **Code:** `a42d363` · **Runs:** `hubs run` with the line and without it, same code, same settings, same seed

---

## The misconception

> "One wrong line touches only the hubs on its route. Take it out and those few hubs lose a line."

It is not so. `East-N` / `East-S` has 26 stops, but taking it out changes **123 of the 165 hubs**:

| | With the line | Without the line |
|---|---|---|
| Hubs exported | 165 | 157 |
| ארצי (National) | 16 | 15 |
| מטרופוליני (Metropolitan) | 83 | 75 |
| עירוני (Local) | 39 | 39 |
| Not Hub (eligible, fewer than 3 lines) | 27 | 28 |
| Hubs that disappear | | 8 |
| Hubs that change tier | | 2 |
| Hubs whose score changes | | 115 of the 157 that remain |
| Hubs whose tier-aware rank changes | | 70 of the 157 that remain |

Two reasons. The line gave a second mode to stops that otherwise have only Metro, so it *created* hubs.
And every score is normalised within its tier, so when hubs enter or leave a tier, every other hub of
that tier is rescaled.

The report follows two threads and switches between them: **A**, where the line came from, and
**B**, what it did.

---

## A1. What is this line?

It is the **רק"ל מזרחי** (Eastern LRT), **צומת רעננה ↔ צומת בילו**, coded in the Tel Aviv model.

| Clue | Where it is | What it says |
|---|---|---|
| Name and mode | `Lines_and_Planned_Mode_V1.1.csv`, rows `East-N`, `East-S` | `Mode_Planned = LRT`, `Line_Name = רק"ל מזרחי`, `Line_Description = צומת רעננה-צומת בילו` / `צומת בילו-צומת רעננה`, `Area = Tel Aviv` |
| Display name | `linesNames_noDuplicates_V1.1.csv` | `צומת רעננה-צומת בילו (רק"ל)` and the reverse |
| Route | `Routes_and_Nodes_V1.1.xlsx`, sheets `TelAviv` and `All` | `East-N` 22 stops, `East-S` 24 stops, model mode code `n`, all `IsStop = 1` |
| Network rows | `All_nodes+lines_V1.1.csv` | 46 rows, 26 different nodes, about 38 km (north end near Kfar Saba, south end at צומת בילו) |
| Demand | `Nodes_w_results_V1.1.xlsx`, sheet `Daily_5087` | all 26 nodes carry 2050 demand in **Tel Aviv model scenario 5087**; 13 of them also appear in `Daily_5093` (Ashdod-Ashkelon model) |

The route, north to south: Kfar Saba (ויצמן) → Hod HaSharon (רמתיים) → Kiryat Arye rail station →
Petah Tikva (גיסין, בילינסון, יפה נוף) → Kiryat Ono → תל השומר → נווה סביון → נמל התעופה בן גוריון →
Lod (אבא הלל סילבר, קניון לוד) → Ramla (rail station, רמלה-דרום) → צומת בילו / קפלן.

![Stops of the line and the outcome of each hub group](east_line_map.png)

The input files themselves do not name a plan for this line (no תת"ל or תמ"א number, no source field);
they give only the model: Tel Aviv model, scenario 5087. The plan was identified later: it is
**alternative E1.2 of the Tel Aviv strategic public transport plan** (see A5).

---

## B1. Which hubs does the line touch?

The 26 stops fall in **26 hub groups**. The stop numbers are those of the map.

| Outcome when the line is removed | Groups | Stops |
|---|---|---|
| Hub lost (no longer eligible) | 8 | 2, 8, 9, 10, 11, 12, 13, 23 |
| Hub changes tier | 2 | 16 (airport), 26 (Bilu) |
| Hub stays, score and rank change | 9 | 1, 3, 6, 7, 17, 18, 19, 20, 21 |
| Was never a hub (the line was its only mode) | 7 | 4, 5, 14, 15, 22, 24, 25 |

Full detail per stop (node, other lines at the node, demand, lines, modes, type, score, rank, before
and after) is in [`east_line_stops_and_hubs.csv`](east_line_stops_and_hubs.csv).

---

## A2. Was the line meant to be in the data?

**No, and the data pack says so itself.** In `Routes_and_Nodes_V1.1.xlsx` every row of `East-N` and
`East-S` has **`Include = 0`**, in the `TelAviv` sheet and in the `All` sheet.

The flag was not applied when `All_nodes+lines_V1.1.csv` was built from the routes (the file is built
in GIS), and nothing after that reads it:

- `hubs run` reads `All_nodes+lines` and `Lines_and_Planned_Mode` only. `Routes_and_Nodes` is listed as
  an optional input but the `Include` column is not used anywhere in `src/pipeline/`.
- The line is not new. It is already in `grouped_hubs_ready_for_scoring_21082025.csv` on the legacy
  notebook branch, so it has been in every result since at least **August 2025**, including the
  June 2026 results.

Two more signs that the coding of the line is a draft:

- The two directions are not mirror images. `East-S` has 4 stops that `East-N` does not have
  (521039, 523012, 515087, 525088) and `East-N` has 2 that `East-S` does not (521072, 525212).
- The first stop of `East-S` uses node number **521039**, which is the Ra'anana Metro M1 station
  2.4 km to the north-west. The run report already flags it ("2 positions 2453 m apart"). See B3.

---

## B2. Which hubs disappear, and why?

All eight are in the Tel Aviv area and all were מטרופוליני. Seven are Metro stops (M1 or M3) where the
East line was the only second mode. Without it they have one mode and fail the "at least 2 modes" rule.
The eighth, רמלה-דרום, is left with suburban rail only.

| Stop | Hub | Demand | Lines with → without | Modes left | Score with | Rank with (of 58) | Reason |
|---|---|---|---|---|---|---|---|
| 9 | כיכר יפה נוף, פתח תקווה | 304,236 | 5 → 4 | Metro | 3.20 | 20 | single mode |
| 23 | תחנת רכבת רמלה-דרום | 13,857 | 6 → 4 | Suburban Rail | 2.91 | 25 | single mode, rail only |
| 8 | בית חולים בילינסון | 66,308 | 4 → 2 | Metro | 2.84 | 27 | single mode |
| 10 | לוי אשכול/וולך, קרית אונו | 55,506 | 4 → 2 | Metro | 2.48 | 33 | single mode |
| 2 | מגדיאל/רמתיים, הוד השרון | 55,885 | 4 → 2 | Metro | 2.39 | 35 | single mode |
| 12 | תל השומר, אונקולוגיה | 43,262 | 4 → 2 | Metro | 2.37 | 37 | single mode |
| 13 | צומת נווה סביון | 44,050 | 4 → 2 | Metro | 2.30 | 39 | single mode |
| 11 | שלמה המלך/נחל גמלא, קרית אונו | 11,866 | 4 → 2 | Metro | 1.72 | 54 | single mode |

Note the first row: כיכר יפה נוף has the **highest demand of the whole Metropolitan tier**. Its exit
matters for everybody else in the tier (B4).

---

## A3. Is the line in the demand numbers too?

Yes, and removing it from the network does not remove it from the demand.

- `Daily_5087` is a result of a model scenario that *includes* the line. Nodes shared with Metro, BRT
  or rail keep their full demand in the run without the line, including whatever part was East
  boardings, alightings and transfers. Only a new model run without the line can correct that.
- 10 of the 26 nodes are served by the East line alone. When the line goes, these nodes leave the
  network and their demand leaves with them: **180,375 passengers/day**, of which 127,654 are transfers.

Two of those ten nodes sit inside real hubs, and carry most of the hub's demand:

| Node | Hub | Node demand | of which transfers | Hub demand with → without |
|---|---|---|---|---|
| 524002 | נמל התעופה בן גוריון | 87,472 | 83,650 | 137,308 → 49,836 |
| 525212 | צומת בילו/בית חולים קפלן | 46,706 | 41,892 | 115,932 → 69,227 |

A node where 96% of the demand is transfers is an interchange with *other* services in the model, not
only an East line stop. So part of what is lost here is probably real airport and Bilu demand that was
simply recorded on the East node.

---

## B3. Which hubs change tier or change a lot?

**נמל התעופה בן גוריון: ארצי → מטרופוליני.** Without node 524002 the hub has only the rail node 400415
with 49,836 passengers/day, **164 below the 50,000 national threshold**. It also loses its only
non-rail mode. It moves from last of 16 National hubs (score 1.97) to rank 24 of 50 Metropolitan hubs in
the Tel Aviv area (score 2.96). This is a threshold result built on the demand problem of A3, so it
should be decided by a person, not left to the run (see "Manual demand overrides").

**צומת בילו/בית חולים קפלן: מטרופוליני → Not Hub.** Its three nodes carry one line each: `M1-RE-RA`,
`East-N` and `RH-GY1`. Without `East-N` it has 2 lines, below the 3-line minimum. It was rank 4 of 58
Metropolitan hubs in the Tel Aviv area (score 4.39); it becomes rank 1 of the 28 "Not Hub" rows. Its
third line, `RH-GY1`, is also marked `Include = 0` (see Open points).

**ויצמן/טשרניחובסקי, כפר סבא: demand 137,618 → 16,811, rank 5 → 17.** This hub stays, but it was
inflated by the node-number error of A2. `East-S` placed node 521039 next to this hub, and the node's
demand in the model (about 119,000, the Ra'anana Metro station) was counted here as well as at the
real station. With the line gone the hub shows its own demand, loses its LRT bridge to one small node
(511162, now a separate group) and gets a new `hub_id` because its node set changed.

**The other eight hubs that stay** lose 2 line-directions each (1 where only `East-S` stops) and with
them part of the service score:

| Stop | Hub | Tier | Lines with → without | Service norm with → without | Score with → without | Rank with → without |
|---|---|---|---|---|---|---|
| 6 | תחנת רכבת קרית אריה | מטרופוליני | 8 → 6 | 2.87 → 2.27 | 4.12 → 4.08 | 8 → 6 |
| 7 | גיסין/משה דיין, פתח תקווה | מטרופוליני | 8 → 6 | 2.51 → 1.77 | 3.40 → 3.33 | 15 → 15 |
| 21 | תחנת רכבת רמלה | ארצי | 14 → 12 | 2.56 → 1.97 | 2.64 → 2.51 | 15 → 15 |
| 20 | שדרות ירושלים/הרמ"א, רמלה | מטרופוליני | 10 → 8 | 4.55 → 3.64 | 2.56 → 2.41 | 31 → 29 |
| 18 | אבא הלל סילבר/מבצע יונתן | מטרופוליני | 10 → 8 | 2.99 → 2.21 | 2.52 → 2.41 | 32 → 30 |
| 19 | קניון לוד | מטרופוליני | 6 → 4 | 2.03 → 1.33 | 2.37 → 2.28 | 36 → 33 |
| 3 | ירקונה/רמתיים, הוד השרון | מטרופוליני | 5 → 3 | 1.73 → 1.05 | 1.94 → 1.83 | 44 → 41 |
| 17 | אבא הלל סילבר/נדא, לוד | מטרופוליני | 7 → 6 | 3.14 → 2.65 | 1.83 → 1.74 | 47 → 46 |

Their scores go down but their ranks go up or stay, because eight hubs above or around them left.
ירקונה/רמתיים is left with exactly 3 lines, the minimum for a tier.

---

## A4. What about the manual demand overrides?

Checked, in both runs.

- The run reads overrides from a file named exactly `manual_demand_updates.csv`. The data pack's file is
  called `manual_demand_updates_V1.1.csv`, so it is **not picked up**; the run falls back to
  `data/reference/manual_demand_updates.csv` (6 rows: Moshe Dayan, Netanya Sapir, Beit Yehoshua rail and
  LRT, Shefaim, Netanya).
- The pack's file adds two rows that the reference file does not have: Modiin Merkaz 400470 (40,628 / 0)
  and Modiin West 400460 (41,000 / 12,133). Both runs in this report were made **with all 8 rows**.
- Adding the two Modiin rows changes the demand of two groups, but both are rail-only and not eligible,
  so the exported workbook is identical with and without them, in both scenarios.
- No override node is on the East line and none is in a hub group the line touches. The overrides
  therefore neither hide nor add to the East effect.
- There is no override for the airport (rail node 400415) or for Bilu. If the 87,472 passengers of the
  airport's East node are real airport demand, an override row for 400415 is the existing tool to keep
  the hub ארצי after the line is removed.

---

## B4. How does the line reach hubs it never touches?

146 hubs have no East stop. Of these, **104 change score and 61 change rank**.

| Tier | Hubs not on the line | Score changed | Score change (min / median / max) | Rank changed | Why |
|---|---|---|---|---|---|
| מטרופוליני | 66 | 65 | 0.00 / +0.04 / +0.09 | 37 | כיכר יפה נוף (304,236) was the tier's maximum demand; when it leaves, the demand scale is re-anchored on 247,940 and everybody's demand score rises. The airport joins the tier |
| ארצי | 14 | 13 | −0.02 / −0.01 / 0.00 | 0 | the airport was the tier's minimum for population and jobs; when it leaves, that scale shifts slightly |
| Not Hub | 27 | 26 | −0.28 / −0.10 / 0.00 | 24 | Bilu joins with 69,227 passengers, almost double the previous maximum (37,030); everybody's demand score falls |
| עירוני | 39 | 0 | 0 | 0 | no hub entered or left the tier |

For the ranks (`RankByHubTypeMetro`):

- **Metropolitan, Tel Aviv area (41 hubs not on the line):** 35 move up, by 4.5 places on average over the 41
  and up to 10, mostly because eight hubs left the list; the 6 others keep their rank. The order among them also changes in 8 positions;
  for example אבא אבן/נעמי שמר, הרצליה goes from 18 to 13 and passes תחנת רכבת משה דיין (17 → 14).
- **Metropolitan, Jerusalem area:** one swap, קרית מנחם 9 → 8 and כיכר דניה 8 → 9. A line in the Tel
  Aviv area reorders two hubs in Jerusalem, because the tier is normalised nationally.
- **National:** no rank changes among the 15 that remain.
- **Not Hub:** צומת השרון loses first place to Bilu.

The score changes of untouched hubs are small (under 0.1 for the three scored tiers). The larger effect
is on the list itself: who is on it and in which tier.

Every hub, with every score and rank before and after, is in
[`all_hubs_with_vs_without.csv`](all_hubs_with_vs_without.csv) (written by `hubs compare`).

---

## A5. Which plan does the line come from?

The source was found after the comparison: the **strategic public transport plan for the Tel Aviv
metropolis, target year 2050** (נתיבי איילון), final report. The line is part of **alternative E1.2,
"גריד מטרו פרוורי"** (suburban metro grid), map 14 of the report.

![Alternative E1.2, map 14 of the final report](strategic_plan_map14_E1.2.png)

*Alternative E1.2 (map 14). The line is the light-blue "Raanana-Rehovot Metro". Source: נתיבי איילון,
strategic public transport plan for the Tel Aviv metropolis 2050.*

The report lists it as line (3) of the alternative: "קו מטרו אורכי מזרחי בין רעננה, הוד השרון, החלק
המזרחי של M3 דרך נתב"ג, לוד ועד רחובות". This matches the line in our data stop by stop: 8 of its 26
stops are stations of the eastern part of Metro M3 (nodes 523010 to 523025), it passes the airport, Lod
and Ramla, ends at צומת בילו at the entrance to Rehovot, and in the north runs through Hod HaSharon to
צומת רעננה.

**The dates.** Our network data was received on **12 March 2024**. The final report is dated
**12 May 2025** (the PDF file was created on 11 May 2025), 14 months later. It is therefore plausible
that the data we received was a working network of one alternative, taken while the plan was still
comparing alternatives, and not the plan's final result. This also explains `Include = 0`.

![Timeline](timeline.png)

**What the final report says about the alternative.**

- E1.2 is an alternative that was tested, not the recommended plan. It adds about 64 km of metro; the
  recommended plan keeps only the segments of the E alternatives with the highest potential, about
  32 km of added metro.
- The report asks to treat even the recommended lines as options for future expansion, not as a plan
  for implementation.
- The map of the recommended network (map 16) is schematic; from it I could not confirm whether any
  part of this line is in the recommended plan.

**Metro or LRT?** The report describes the line as a **metro**. Our data codes it as **LRT**
(`Mode_Planned = LRT`, "רק"ל מזרחי"). This matters: the seven Metro stations that became hubs (B2) did
so because the line gave them a second mode. A metro line on metro stations adds no second mode, so
those seven hubs would not exist even if the line were kept with its correct mode. A possible reason
for the label: other alternatives in the same report (H, CL, CS, D1.3) include an LRT along Road 40
between Kfar Saba, Petah Tikva, Lod, Ramla and Rehovot, in almost the same corridor; the stops in our
data, however, follow the E1.2 metro (the M3 stations and the airport), not Road 40.

---

## B5. Can a merge bring the Bilu hub back?

צומת בילו/קפלן (group 360 in the run with the line) loses its tier without the line (B3). Next to it
sits group 361, a single stop of the Blue BRT line.

![The two groups at Bilu junction](bilu_groups_map.png)

**Why are they separate?**

- The rule is 120 m (`merge_threshold_m`): hexagons become one hub when their edges are up to 120 m
  apart. The closest hexagons here (`8a2db0515ca7fff` of group 360, `8a2db0515cf7fff` of group 361)
  are about 140 m apart (139.9 m measured in EPSG:2039; 137 m by the user's measure).
- The stops themselves are farther: about 320 m from node 525015 to node 525494, about 390 m to the
  Metro node 521002.
- `is_same_group.csv` has four rows, none with these nodes.

Group 361 is one node (525015) of `BluRT1`, the Blue BRT line צומת בילו-צומת חולון, with 1,426
passengers a day; with one mode it is never a hub on its own.

**What happens if they are merged?** Runs without the East line; the merge is one new row in
`is_same_group.csv`: `521002, 525494, 525015`.

| Version | Lines at the hub | Demand | Hub type | Score / rank in the Tel Aviv area |
|---|---|---:|---|---|
| With the East line (today) | East-N, M1-RE-RA, RH-GY1 (3) | 115,932 | מטרופוליני | 4.39 / 4 of 58 |
| Without the line | M1-RE-RA, RH-GY1 (2) | 69,227 | Not Hub | - |
| **Without the line, merged with 361** | **M1-RE-RA, RH-GY1, BluRT1 (3)** | **70,653** | **מטרופוליני** | **4.21 / 6 of 51** |
| Merged, and RH-GY1/RH-GY2 also removed | M1-RE-RA, BluRT1 (2) | 66,675 | Not Hub | - |
| Not merged, RH-GY1/RH-GY2 removed | M1-RE-RA (1) | 65,249 | not exported (single mode) | - |

The merge brings Bilu back as a Metropolitan hub. **The condition is RH-GY1:** the merged hub has
exactly three lines, and RH-GY1 is itself marked `Include = 0`. If it is removed, the merged hub is
"Not Hub" again; without the merge it would be single-mode and leave the list. One sign that RH-GY1 may
be a real plan: the project inventory used by the urgency model holds a BRT project "אשדוד לגן יבנה
לגדרה" (uid 50013, preliminary design) that is linked to this hub.

**Impact on the other hubs** (merged vs not merged, both without the East line):

- The list stays at 157 hubs: 15 ארצי, 76 מטרופוליני (75 before), 39 עירוני, 27 Not Hub (28 before).
- No score changes in the three tiers. 45 Metropolitan hubs of the Tel Aviv area move down one place.
- Not Hub: 26 of 27 scores rise (up to +0.28), 24 ranks change; this undoes the distortion of B4.
- Urgency (HubUrgency model) is unchanged for the hub: 77.78 %, with the same three projects.

**The row is now in the data pack** (`data/DataPack_V1.1/is_same_group.csv` and
`IsSameGroup_V1.1.csv`). Run as a scenario on both versions of the data (`bilu_merge_scenario.xlsx`,
every hub before and after):

| | With the East line | Without the East line |
|---|---|---|
| Bilu hub type | מטרופוליני → מטרופוליני | Not Hub → מטרופוליני |
| Bilu lines | 3 → 4 | 2 → 3 |
| Bilu demand | 115,932 → 117,359 | 69,227 → 70,653 |
| Bilu score | 4.39 → 4.45 | 4.21 as מטרופוליני |
| Bilu rank among מטרופוליני, Tel Aviv area | 4 → 4 (of 58) | 6 of 51 |
| Bilu rank among all מטרופוליני | 18 → 15 (of 83) | 23 of 76 |
| Other hubs: score changed | 0 | 26, all Not Hub |
| Other hubs: rank in tier and area changed | 0 | 69 (45 מטרופוליני + 24 Not Hub, Tel Aviv area) |
| Other hubs: overall rank changed | 3 (one place each) | 95 |
| Hub list | 165, unchanged | 157, unchanged (76 מטרופוליני, 27 Not Hub) |

**Why not raise the 120 m rule?** With `merge_threshold_m=145` for the whole country the groups fall
from 1,053 to 983, the exported hubs grow from 157 to 168, 20 hubs change membership, 15 are added and
4 removed. One row in the manual merge table changes only Bilu.

---

## B6. Does the line change the urgency of the hubs?

The hub list feeds the urgency model (repository `oh-da/HubUrgency`): it links planned projects to each
hub by H3 cell and scores the hub from the status of its projects (`status_progress_pct`); 50 % or more
is urgent (דחוף). It was run on four versions of the hub list with the `Input` folder of that repository
(`map_layer_v0.60.2.geojson`, `status_weights.csv`, `status_overrides.csv`, `hub_link_overrides.csv`).

| Version of the hub list | Hubs | Urgent | Not urgent | Hubs with no project | Mean progress % |
|---|---:|---:|---:|---:|---:|
| With the East line | 165 | 135 | 30 | 16 | 64.22 |
| With the East line, Bilu merged | 165 | 135 | 30 | 16 | 64.22 |
| Without the East line | 157 | 128 | 29 | 17 | 64.06 |
| Without the East line, Bilu merged | 157 | 128 | 29 | 17 | 64.06 |

No hub changes its urgency mark. Of the 157 hubs present in all versions, 155 are identical (same
projects, same score). The differences:

- **Eight hubs leave the list** (B2); seven were urgent. Their urgency came from real Metro projects
  (mainly `m3 - מטרו - גזע מרכזי`), not from the East line.
- **נמל התעופה בן גוריון** loses its only linked project (`מתע"ן נתב"ג`, uid 7032): 33.33 % to 0 %,
  not urgent in both. The project was linked through the hexagon of the East stop (node 524002).
- **צומת בילו/בית חולים קפלן** keeps 77.78 % (urgent, three projects) in all four versions.

| Hub that leaves the list | Projects | Progress % | Urgency |
|---|---:|---:|---|
| כיכר יפה נוף, פתח תקווה | 3 | 60.00 | דחוף |
| בית חולים בילינסון | 1 | 66.67 | דחוף |
| לוי אשכול/וולך, קרית אונו | 1 | 66.67 | דחוף |
| שלמה המלך/נחל גמלא, קרית אונו | 1 | 66.67 | דחוף |
| תל השומר, אונקולוגיה | 1 | 66.67 | דחוף |
| צומת נווה סביון | 1 | 66.67 | דחוף |
| מגדיאל/רמתיים, הוד השרון | 1 | 66.67 | דחוף |
| תחנת רכבת רמלה-דרום | 1 | 46.67 | לא דחוף |

Two notes for the urgency inputs: the airport needs a row in `hub_link_overrides.csv` for uid 7032, and
the `group` numbers in `hub_link_overrides.csv` and `hub_selection.csv` change when the network changes
(the existing link 51007 → 262 is הר חוצבים/הארזים, group 261 without the line; it was re-pointed by hub
in each run). All hubs side by side: `hub_urgency_comparison.xlsx`.

---

## What the result does not tell

1. **Demand was not re-modelled.** The "without" run removes the line from the network only. Demand at
   shared nodes still comes from a scenario that has the line (A3).
2. **The airport's change of tier rests on 164 passengers** and on the loss of a node that is 96%
   transfers. Treat it as an open decision.
3. **Not checked against the network of מנהל התכנון.** `MT_Network.gpkg` is not in the repository, so
   `hubs compare-network` was not run for this line.
4. **The link to alternative E1.2 rests on the route and the description** (A5). The input files
   themselves do not name the plan or the alternative.

## Open points for a decision

1. **Remove the line at the source.** Delete the 46 rows from `All_nodes+lines`, the 2 rows from
   `Lines_and_Planned_Mode` and the 2 rows from `linesNames_noDuplicates`, or better, apply `Include`
   when `All_nodes+lines` is built so the flag cannot be missed again.
2. **Other lines with `Include = 0` are also in the network.** `LRT-L1` / `LRT-L2` (25 rows each, touch
   4 exported hubs), `RH-GY1` / `RH-GY2` (25 and 4 rows, touch 2 exported hubs, one of them Bilu), and
   the Haifa lines `m0610a`, `m0620a`, `m0810a`, `m0820a`, `m0910a`, `m0920a`. I did not test these;
   `Include = 0` may mean something else for them (the Haifa lines have their own demand sheet).
3. **The airport.** Decide whether its demand should be overridden on node 400415.
4. **Node 521039.** Even if the line stays out, the wrong node number in the `East-S` route should be
   corrected in `Routes_and_Nodes`.
5. **Ask for the final network of the strategic plan.** Our data predates the final report by
   14 months; other lines may also differ from the final result.
6. **Decide on RH-GY1** (B5). The row `521002, 525494, 525015` is now in the pack's
   `is_same_group.csv`; the merge restores the Metropolitan tier only if RH-GY1 stays in the network.
7. **`manual_demand_updates_V1.1.csv`.** Rename it to `manual_demand_updates.csv` (and merge it with the
   reference rows) if the two Modiin rows are meant to apply; today the file is ignored.

## How the comparison was made

```bash
# input copy without the line (byte-wise filter, the files stay Windows-1255)
cp -r data/DataPack_V1.1 in_noeast
for f in All_nodes+lines_V1.1.csv Lines_and_Planned_Mode_V1.1.csv linesNames_noDuplicates_V1.1.csv; do
  LC_ALL=C grep -v -E '(^|,)East-[NS],' "data/DataPack_V1.1/$f" > "in_noeast/$f"
done
# manual_demand_updates.csv = the 6 reference rows + the 2 Modiin rows, placed in both input folders

hubs run --input-dir data/DataPack_V1.1 --output-dir run_base   --version base
hubs run --input-dir in_noeast          --output-dir run_noeast --version no_east
hubs compare run_base run_noeast
```

Rows removed: 46 of 5,048 in `All_nodes+lines`, 2 of 270 in `Lines_and_Planned_Mode`, 2 of 207 in
`linesNames_noDuplicates`. Hexagons 1,297 → 1,287; groups 1,059 → 1,053; eligible groups 165 → 157.

## Files

| File | Content |
|---|---|
| `REPORT.md` | this report |
| `east_line_stops_and_hubs.csv` | the 26 stops: node, position, other lines, model demand, and the hub group before and after |
| `all_hubs_with_vs_without.csv` | every hub: criteria, scores and ranks with and without the line |
| `east_line_map.png` | the stops and the outcome of each hub group |
| `strategic_plan_map14_E1.2.png`, `timeline.png` | the source alternative and the dates (A5) |
| `hub_urgency_comparison.xlsx` | urgency of every hub in the four versions (B6) |
| `bilu_groups_map.png`, `bilu_merge_scenario.xlsx` | the two Bilu groups, and every hub before and after the merge, with and without the East line (B5) |
| `East_Line_Impact_Report.docx`, `East_Line_Impact_Report_HE.docx` | the management report, English and Hebrew |
