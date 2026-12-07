# The hub layer for the חצב GIS platform

What the חצב project asks for in its spec (מפרט שכבת מרכזי תחבורה משולבים, גירסה 1, נובמבר 2026),
what `hub_prioritization_results.xlsx` can supply, and how `colab/hubs_hatzav_layer.ipynb`
builds the shapefile. The numbers below come from a run on the V1.1 exports of the repository
(165 hubs, the same rows as the metadata workbook of 29 November 2026).

`docs/HATZAV_SPEC_FIT_HE.md` explains in Hebrew why the spec does not fit the goal and the
outputs of the project, for readers outside the team.

## It looks like a renaming job. It is not.

The spec lists 27 fields and the results workbook has 70 columns, so the request reads as a
mapping table: rename, reproject, export. The mapping does work for the fields: 21 of the 27
can be filled, 13 of them from the workbook alone. What does not map is the object. A row of
the spec is the surveyed boundary of a facility that משרד התחבורה recognises as a מתח"מ, with
what exists on the ground. A row of ours is a point where the 2050 network of the transport
model brings two or more mass-transit modes together. The file can be delivered in their
structure; the reply has to say that it holds a different thing.

The sections alternate between the two sides of that statement: the fields, and the object.

## Which of the 27 fields can we fill today?

| How the field is filled | Fields | Count |
|---|---|---|
| Copied from the workbook | `Name`, `Metropolin`, `Comments` (the hub type) | 3 |
| Derived from the workbook | `OBJECTID`, `X`, `Y`, `Train`, `LRT`, `BRT`, `Bus_Termin`, `Cable_car`, `Metro`, `Mix_using` | 10 |
| From another layer or service | `District` (districts layer), `Authority`, `AuthorityC` (municipal layer), `Address` (reverse geocoding) | 4 |
| Constant or generated | `ID`, `Source`, `UpdateN`, `D_Update` | 4 |
| No source in the project | `Bus_statio`, `Park&Ride`, `Bike_acsse`, `Status`, `Planner`, `Plan` | 6 |

`Shape` is the geometry itself, not a field of the table. The six fields without a source
are delivered as -1, the value the spec reserves for a field that another party will fill
(section 1.2 ז). The full field-by-field table is at the end of this document.

## Is a row of ours the same thing as a row of theirs?

No, in three ways.

**Definition.** The spec (section 1.1) defines a מתח"מ as a facility that serves at least two
of: rail, light rail or underground, regular bus lines, taxis, private cars, two-wheelers. The
project requires at least two *mass-transit* modes and at least 1,000 passengers a day in 2050.
A railway station with a bus terminal and a car park is a מתח"מ for them and is absent from
our results; a junction of two planned BRT lines is a hub for us and may be nothing on their
list.

**Authority.** The spec says the location of the hubs is set by משרד התחבורה and the boundary is
approved by המפקח הארצי על התעבורה. Our list is the output of an analysis by נתיבי איילון. No row
of it has been approved by anyone as a מתח"מ.

**Time.** The spec records what exists and what is planned, with a status per hub. Our rows
describe the 2050 network: every line the model holds, built or not, counts the same.

The layer is therefore a list of *candidate* hubs from the 2050 network, not an inventory of
מתח"מים. The completeness check of the spec (section 4 א, against the plans of משרד התחבורה and
of the operators) is not one we can pass or should claim to pass.

## How good are the seven mode flags?

They are exact with respect to the workbook and they describe 2050.

| Field | Rule | Hubs with 1 (of 165) |
|---|---|---|
| `Train` | Suburban + HighSpeed + Interurban rail lines > 0 | 44 |
| `LRT` | `LRT Lines` > 0 | 126 |
| `BRT` | `BRT Lines` > 0 | 113 |
| `Metro` | `Metro Lines` > 0 | 74 |
| `Cable_car` | `Cable Line Lines` > 0 | 2 |
| `Bus_Termin` | `bus_terminal` > 0 | 58 |
| `Mix_using` | `Num_Modes` ≥ 2 | 165 |

Four things to say about them:

1. **1 means "in the 2050 network", not "exists".** A hub with `Metro` = 1 has no metro station
   today. The quality check of the spec compares each flag with the station layers, existing
   and planned, so the flags should agree with the planned layers and will not agree with the
   existing ones.
2. **`Bus_Termin` is proximity to a site of the terminal strategy.** It is 1 when a terminal of
   the 2050 strategy layer lies within 200 m of the hub's cells. Of the 58 hubs, the nearby
   terminal exists today at 15, is a site based on an existing facility at 23 and is a planned
   site only at 20. Two of the 58 are class 1, a night parking lot (חניון לילה), which serves no
   passengers; `BUS_TERMINAL_MIN_CLASS = 2` leaves them out.
3. **`Mix_using` is 1 in every row by construction.** A group with fewer than two modes is not
   in the results. Your mapping said `Num_Modes` > 0; the notebook uses ≥ 2, which gives the
   same values on this file and is what "mix" means. The spec asks for consistency with the
   flags above it, and `Num_Modes` counts each rail type as a mode: תחנת רכבת קרית מוצקין has two
   rail types, `Num_Modes` = 2, and only `Train` = 1. `MIX_RULE = "flags"` sets `Mix_using` from
   the flags instead and gives 0 for that one hub.
4. **The funicular has no field.** קרית הממשלה, חיפה is a funicular and BRT hub; only `BRT` is 1.
   `Bus_statio` (bus stops) is not modelled at all, although in practice every hub has them.

## Why points and not polygons, and how accurate are the points?

The spec asks for a polygon layer: the boundary of the compound with its platforms,
buildings and parking, mapped at 1:5,000 with an accuracy of 1 m, without gaps or overlaps
with neighbouring layers. The project has no such boundary for any hub, existing or planned.

What it has is a centre point. The point is the centroid of the hub's H3 cells, the hexagons
(about 150 m across) that hold the hub's nodes of the transport model; cells up to 120 m apart
are joined into one hub. Its accuracy is that of the model network: the comparison with the
network of מנהל התכנון found a systematic shift of 40 to 60 m between our nodes and their stops
(`docs/NETWORK_COMPARISON.md`). The point is good for "which station area is this"; it is not a
surveyed position, and `X`, `Y` are that point in ITM, not the centroid of a mapped polygon as
the spec defines them.

Step 12 of the notebook can write the same table on polygons built from the H3 cells. They
are a schematic footprint: 50 of the 165 are in several parts, because cells within 120 m need
not touch, and none follows a kerb or a fence. Deliver them only if חצב prefers a placeholder
polygon to a point, and say what they are.

## What do District, Metropolin, Authority and Address hold?

**`District`** is the district polygon that holds the point, from `data/reference/Districts.shp`
(six districts: דרום, חיפה, ירושלים, מרכז, צפון, ת"א). It is not taken from the workbook, because
there `area` and `Metro` are one column twice: a metropolitan area where the hub is inside
one and a district name where it is not. As a district that is wrong for 93 of the 165 hubs:
of the 114 whose `area` is תל אביב, 84 lie in מחוז המרכז, 28 in מחוז ת"א and 2 in מחוז הדרום; 4 of
the 19 of חיפה lie in מחוז הצפון; the 3 of באר שבע lie in מחוז הדרום. The spec asks for the
districts of משרד התחבורה. If their division differs from these six, the field needs their
layer: type its path in `DISTRICTS_LAYER`.

**`Metropolin`** is the workbook column `Metro`. For 13 hubs outside the four metropolitan
areas it holds a district name (מחוז דרום, צפון); the spec lists only the four and gives no
value for a hub outside them.

**`Authority` and `AuthorityC`** come from the municipal polygon that holds the point, which is
what the spec itself suggests. The notebook prints the fields of the layer and the two it
picked, lists every hub that took the nearest polygon (within 250 m) and every hub with none.
A hub on a municipal boundary gets one authority; a compound that spans two is not
represented.

**`Address`** is the reverse geocoding of the point, in Hebrew, from OpenStreetMap (Nominatim).
For a station inside a rail corridor or an interchange the nearest street is a rough
description, and for a planned hub there may be no street yet. Where the service gives no
answer the field holds "hub name, authority", which the spec accepts (כתובת או תיאור מיקום
מילולי).

## How does a hub keep its identity from one delivery to the next?

`group` cannot do it: the number is assigned per run and changes when the inputs change.
`OBJECTID` is therefore a key made of the hub's H3 cells: the number of cells, then the
15-character cells in sorted order, with nothing between them.

```
['8a2db04d6017fff']                      ->  18a2db04d6017fff
['8a2db04d6087fff', '8a2db04d6017fff']   ->  28a2db04d6017fff8a2db04d6087fff
```

It reads back without a table: the cells are the last 15 × n characters and the count stands
before them. The key is the same in every run in which the hub occupies the same cells, and
it changes when a node moves to another cell or two hubs merge, which is when the hub has in
fact changed. Keys are 16 to 121 characters on this file; a shapefile text field holds 254,
that is 16 cells, and the notebook stops if a hub has more.

Two things to tell חצב about it:

- The spec defines `OBJECTID` as an integer that the GIS software assigns. A text key in that
  field departs from the spec, and software that imports the shapefile into a geodatabase
  creates its own `OBJECTID` and renames ours. Ask them which field should carry the
  provider's key; a text field of its own would be the clean answer.
- `ID` is a running number 1..N in group order, as the spec asks when משרד התחבורה has given
  no number. It is not stable between deliveries and should not be used as a key.

The pipeline already has a stable `hub_id` (`hub_identity.csv`), a hash of the hub's node
numbers. It is shorter, but it is not in the workbook, it cannot be read back, and it changes
when the model renumbers a node.

## What goes into a field we cannot fill?

-1, in all six. The spec gives two values for a missing datum: 0 for a quantity without
data, and -1 for a field that will be filled automatically or by someone else. For a 0 / 1
field, 0 would state "no bus stops", "no park and ride", which is false or unknown; -1 says
"not surveyed by us". The text fields (`Planner`, `Plan`) get the text "-1" for the same
reason; the spec has no rule for text, so this is a question for them.

`Status` deserves a sentence. The workbook counts the lines of each hub by planning status,
but the status of a line is not the status of the hub compound (קיים, תכנון ראשוני, אסטרטגי,
בביצוע), so it is not translated.

`Comments` is the one free field, and it carries the hub type (`HubTypeHE`: ארצי, מטרופוליני,
עירוני, or `Not Hub`), the main result of the project that the spec has no field for.

## Which rows do we deliver, and how often?

**The 27 "Not Hub" rows.** The workbook has 165 rows: 15 ארצי, 84 מטרופוליני, 39 עירוני and 27
that passed the eligibility filter but have fewer than 3 lines and are typed `Not Hub`. The
notebook keeps all 165 by default, because the request was to base the layer on the workbook.
The recipient can tell those 27 apart only by reading `Comments`, where they say `Not Hub`;
`INCLUDE_NOT_HUB = False` delivers 138.

**Scores and ranks are not in the layer.** The tier travels in `Comments`; the spec has no
field for the score or the rank, so the prioritisation itself is not delivered. If that is
the intent, nothing to do; if not, it needs fields of its own.

**Updates.** The spec expects a new version every six months, with the changes described. Our
layer changes when the model network or the forecasts change. `D_Update` is the month in
which the workbook was created, which is the date of the run, not the date of the model
exports or of the 2050 forecast.

## Where is the spec itself unclear?

These are questions to send back, each with what the notebook does meanwhile.

| In the spec | The notebook |
|---|---|
| Geometry is a polygon (1.2 ב); the sheet of `Shape` gives its type as String | writes points |
| The field list says `AuthorityC`, Text; the field sheet says `AuthCode`, Integer | `AuthorityC`, Text |
| The list says `Palnner`; the sheet says `Planner` | `Planner` |
| The list names the updating body in Hebrew, `גורם מעדכן`; the sheet says `UpdateN`. Field names are to be English, up to 10 characters, and the Hebrew name does not fit a DBF field name | `UpdateN` |
| `Source` and `UpdateN` are Text in the list and Integer in the sheets | Text |
| `D_Update` is `MMYYYY` in the list and `MM.YYYY` in the sheet | `MMYYYY` as text (as a number, January to September lose the leading zero); `D_UPDATE_FORMAT` switches |
| `Park&Ride` contains `&`, which ArcGIS replaces on import | written as in the spec; `FIELD_RENAMES` in step 10 changes it |
| `Mix_using` is "עירוב שימושים" (land uses) in the list and "עירוב אמצעים" (modes) in the sheet | modes |
| `X` is described as קו רוחב and `Y` as קו אורך, and both as the centre of "החניון" | `X` = ITM easting, `Y` = ITM northing of the hub centre |
| `Status` is "קיים או מתוכנן" in its title and has four values | -1 |
| `Bus_Termin` and `Bus_statio` have no field sheet | flag as above; -1 |
| No rule for an empty text field | the text "-1" |
| `Metropolin` lists four metropolitan areas and no value for a hub outside them | the workbook value (a district name) |
| `District` is by the districts of משרד התחבורה; no layer or list of them is given | the six districts of `Districts.shp` |

## Decisions that are yours

The notebook follows your mapping, with `OBJECTID` as the H3 key, `District` from the districts
layer and the hub type in `Comments`. Each of these is one setting in step 1:

| Decision | Default | Alternative, and when |
|---|---|---|
| "Not Hub" rows | kept (165 rows) | `INCLUDE_NOT_HUB = False` if the layer should hold only typed hubs |
| `District` | the six districts of `data/reference/Districts.shp` | `DISTRICTS_LAYER` = a layer of the districts of משרד התחבורה, if חצב supplies one; blank = workbook `area` (not the district of 93 of the 165 hubs) |
| `Mix_using` | `Num_Modes` ≥ 2 | `MIX_RULE = "flags"` for consistency with the flags of the layer |
| `Bus_Termin` | class ≥ 1 | `BUS_TERMINAL_MIN_CLASS = 2` to leave out night parking lots |
| `Comments` | the hub type (`HubTypeHE`) | `COMMENTS_COLUMN` = another workbook column; blank = not in use (-1) |
| `ID` | running number | `ID_FROM = "group"` if a join back to the workbook of the same run is wanted |
| Polygons | not written | `WRITE_H3_POLYGONS = True` only if חצב asks for a placeholder polygon |

## Running the notebook

Open `colab/hubs_hatzav_layer.ipynb` in Colab (or in Jupyter on your computer; then the paths
are ordinary paths and step 2 skips Google Drive). It needs no clone of the repository.

1. Step 1: the path of `hub_prioritization_results.xlsx`, the path of the municipal layer
   (`is_muni`; blank leaves `Authority` and `AuthorityC` as -1), and the choices above. The
   districts layer needs nothing from you: step 2 uses `data/reference/Districts.shp` when the
   notebook runs inside a checkout of the repository and otherwise downloads it from GitHub
   (`REPO`, `BRANCH`) into `reference/` of the output folder, once.
2. Run the steps in order. Each prints what it filled and shows a table. A step that cannot
   continue stops with a line that starts with `STOP:` and says what to fix.
3. Step 6 prints the fields of the municipal layer and the two it chose. If the choice is
   wrong, type the field names in step 1 and run again from step 1.
   Steps 5 and 6 also print the code page each shapefile's text was read with, for example
   `is_mun.shp: text read as cp1255 (no .cpg file)`. A shapefile names its code page in a
   `.cpg` file; when that file is missing or wrong, Hebrew used to come out as `×□×□` (UTF-8
   text, as in `Districts.shp`) or `àáâ` (Windows-1255 text, as in `is_mun.shp`). The notebook
   now decodes the text itself: UTF-8 when the bytes are valid UTF-8, else the code page of
   the `.cpg`, else Windows-1255.
4. Step 7 sends one request per hub to the geocoder, about 1.1 seconds apart (3 minutes for
   165 hubs). Answers are kept in `geocode_cache.csv` in the output folder, so a second run
   asks only for what is missing. `GEOCODE = False` skips it.
5. Step 10 checks the table against the spec (no empty value, names within 10 bytes, unique
   `OBJECTID` and `ID`, flags 0 / 1). Step 11 writes the shapefile, reads it back and compares
   it with the table, then zips it.

Output, in a folder named `hatzav` next to the workbook:

| File | Content |
|---|---|
| `hubs_hatzav.shp` + `.shx`, `.dbf`, `.prj`, `.cpg` | the layer: points, EPSG:2039, UTF-8 |
| `hubs_hatzav_fields.csv` | per field: Hebrew alias, type, how it was filled, rows with -1, an example |
| `hubs_hatzav_shp.zip` | the five shapefile parts and the field table |
| `geocode_cache.csv` | the geocoded addresses by "lat,lon" |
| `reference/Districts.*` | the districts layer, when it was downloaded |
| `hubs_hatzav_h3poly.shp`, `_shp.zip` | only with `WRITE_H3_POLYGONS` |

The cells are generated from `HATZAV_CELLS` in `colab/build_notebook.py`; edit them there and
run `python colab/build_notebook.py`. `tests/unit/test_hatzav_notebook.py` runs the cells on a
small workbook with a local stand-in for the geocoder.

Not checked from the development environment: the real `is_muni` layer (the step was run on a
stand-in polygon layer; its field names are found by a list of common names, or typed in
step 1) and the live geocoding service (the step was run against a local server that answers
in the same format).

## Field by field

| Field | Spec type | Delivered | Source and rule | Caveat |
|---|---|---|---|---|
| `OBJECTID` | Integer, set by the GIS | Text | H3 key: number of cells + sorted cells | departs from the spec's type; stable while the cells are |
| `Shape` | Polygon | Point | hub centre | no compound boundary exists in the project |
| `ID` | Integer | Integer | 1..N in group order | not stable between deliveries |
| `Name` | Text | Text | `HubNameHE` | our name, not one given by משרד התחבורה |
| `District` | Text | Text | district polygon that holds the point (`Districts.shp`) | six districts; may differ from the districts of משרד התחבורה |
| `Metropolin` | Text | Text | `Metro` | a district name for 13 hubs outside the four metropolitan areas |
| `Authority` | Text | Text | municipal polygon that holds the point | one authority per hub |
| `AuthorityC` | Text / Integer | Text | same polygon, code field | which code (למ"ס or משרד הפנים) depends on the layer |
| `X`, `Y` | Double | Double | `x`, `y` projected to ITM, 2 decimals | centre of H3 cells; model accuracy, tens of metres |
| `Address` | Text | Text | reverse geocoding, else "name, authority" | nearest street to a schematic point |
| `Train` | Integer 0/1 | 0 / 1 | three rail columns > 0 | 2050 network |
| `LRT` | Integer 0/1 | 0 / 1 | `LRT Lines` > 0 | 2050 network |
| `BRT` | Integer 0/1 | 0 / 1 | `BRT Lines` > 0 | 2050 network |
| `Bus_Termin` | Integer 0/1 | 0 / 1 | `bus_terminal` > 0 | strategy site within 200 m; planned-only at 20 of 58 |
| `Bus_statio` | Integer 0/1 | -1 | none | not modelled |
| `Cable_car` | Integer 0/1 | 0 / 1 | `Cable Line Lines` > 0 | 2050 network; funicular not included |
| `Metro` | Integer 0/1 | 0 / 1 | `Metro Lines` > 0 | 2050 network |
| `Mix_using` | Integer 0/1 | 0 / 1 | `Num_Modes` ≥ 2 | 1 in every row |
| `Park&Ride` | Integer 0/1 | -1 | none | `&` in the name |
| `Bike_acsse` | Integer 0/1 | -1 | none | |
| `Status` | Integer 1-4 | -1 | none | line status is not hub status |
| `Planner` | Text, not null | "-1" | none | |
| `Plan` | Text, not null | "-1" | none | |
| `Comments` | Text | Text | `HubTypeHE` | the hub type, including `Not Hub` |
| `Source` | Text | Text | "נתיבי איילון, חטיבת תוכנית אב" | |
| `UpdateN` | Text | Text | "נתיבי איילון, חטיבת תוכנית אב" | the list of the spec names it in Hebrew |
| `D_Update` | MMYYYY | Text `MMYYYY` | creation date stored in the workbook | date of the run, not of the data |

## Draft reply (Hebrew)

A starting point for the reply; the facts are those of the sections above.

> שלום,
>
> קיבלנו את מפרט שכבת המתח"מים (גירסה 1, נובמבר 2026) ובחנו אותו מול תוצרי פרויקט תיעדוף המתח"מים
> של נתיבי איילון, חטיבת תוכנית אב. הכנו שכבה במבנה השדות של המפרט, והיא מצורפת. לפני הקליטה חשוב
> לנו להבהיר מה השכבה מכילה ומה אינה מכילה.
>
> **מה השכבה מייצגת.** השכבה היא תוצר של ניתוח רשת הסעת ההמונים המתוכננת לשנת 2050 במודל התחבורה:
> כל רשומה היא מוקד שבו נפגשים לפחות שני אמצעי הסעת המונים ושהביקוש החזוי בו הוא לפחות 1,000 נוסעים
> ביום. זו רשימת מוקדים מועמדים, ולא מלאי של מתח"מים שהוגדרו או אושרו על ידי משרד התחבורה. מתח"מ קיים
> שיש בו אמצעי הסעת המונים אחד בלבד (למשל תחנת רכבת עם מסוף אוטובוסים) אינו נכלל בה.
>
> **גיאומטריה.** המפרט מבקש פוליגון של גבול המתחם ברמת דיוק של מטר. בפרויקט לא מופו גבולות מתחמים,
> ולכן השכבה היא שכבת נקודות ברשת ישראל החדשה (EPSG:2039). הנקודה היא מרכז תאי H3 שבהם נמצאים צומתי
> המודל של המוקד, ודיוקה הוא דיוק רשת המודל (עשרות מטרים). השדות X ו-Y הם קואורדינטות הנקודה הזו.
>
> **שדות שמולאו.** Name, District, Metropolin, Authority, AuthorityC, X, Y, Address, Train, LRT, BRT,
> Bus_Termin, Cable_car, Metro, Mix_using, Comments, Source, UpdateN, D_Update. שדות קיום האמצעים מתארים את
> רשת 2050 ולא את המצב הקיים: ערך 1 פירושו שהאמצעי מתוכנן במוקד. Bus_Termin מציין מסוף מתוך
> אסטרטגיית המסופים במרחק של עד 200 מ' מהמוקד. District נקבע לפי שכבת ששת המחוזות (דרום, חיפה,
> ירושלים, מרכז, צפון, תל אביב), Authority ו-AuthorityC לפי שכבת הגבולות המוניציפליים, ו-Address
> בקידוד גיאוגרפי הפוך של הנקודה. מאחר שבמפרט אין שדה לסוג המתח"מ, רשמנו בשדה Comments את הסיווג
> שנקבע בפרויקט: ארצי, מטרופוליני, עירוני, או Not Hub למוקד שלא סווג כמתח"מ.
>
> **שדות שלא מולאו.** Bus_statio, Park&Ride, Bike_acsse, Status, Planner ו-Plan אינם חלק
> מהפרויקט. בהתאם לסעיף 1.2 ז' במפרט הם סומנו בערך 1- כדי שימולאו על ידי גורם אחר.
>
> **מזהה.** מספרי המוקדים בפרויקט משתנים בין הרצה להרצה, ולכן השדה OBJECTID מכיל מפתח טקסטואלי
> שנגזר מתאי H3 של המוקד (מספר התאים ואחריו התאים עצמם) ונשאר קבוע כל עוד מיקום המוקד לא השתנה.
> השדה ID הוא מספר רץ בלבד. נשמח לדעת באיזה שדה תעדיפו לקבל את המפתח הקבוע.
>
> **שאלות להבהרה במפרט.**
> 1. שמות וסוגי שדות שונים בין רשימת השדות לפירוט השדות: AuthorityC / AuthCode, Palnner / Planner,
>    "גורם מעדכן" / UpdateN, וסוג Text / Integer בשדות Source ו-UpdateN. השתמשנו ב-AuthorityC,
>    Planner ו-UpdateN, כולם כטקסט.
> 2. תבנית D_Update: MMYYYY או MM.YYYY. מסרנו MMYYYY כטקסט.
> 3. Mix_using: עירוב שימושים או עירוב אמצעים. מילאנו לפי עירוב אמצעים.
> 4. איזה ערך יש לתת בשדה טקסט שאין לו נתון, ובשדה Metropolin למוקד שמחוץ לארבעת המטרופולינים.
> 5. האם חלוקת המחוזות של משרד התחבורה שונה מששת המחוזות שלפיהם מילאנו את District. אם כן, נבקש את
>    שכבת המחוזות.
> 6. השם Park&Ride כולל את התו &, שתוכנות GIS מחליפות בעת ייבוא.
>
> **עדכונים.** השכבה תתעדכן כאשר רשת המודל או התחזיות יתעדכנו. עם כל גרסה נעביר את קובץ השכבה ואת
> טבלת השדות המתארת כיצד מולא כל שדה.
>
> בברכה,
