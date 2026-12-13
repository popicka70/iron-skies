# WW2 Airfield Typology, Surfaces, Layouts & Architecture (1940–1945)

This document defines the **12 historical airfield profiles**, runway geometries, procedural shader surface types, and ADR-0015 3D architectural kits required to represent 1940–1945 military aviation across Europe, the Mediterranean, the Atlantic/Arctic fringes, and North Africa.

---

## 1. Historical Construction Standards (1940–1945)

### 1.1 RAF & Commonwealth (UK, Mediterranean, North Africa)
- **RAF Air Ministry Class A Heavy Bomber Standard (August 1942):**
  - **Runways:** Triangular "A"-frame layout with **3 concrete runways** at ~60° intersections: **main runway 2,000 yd (1,829 m)** into prevailing SW wind and **two subsidiary runways 1,400 yd (1,280 m)**, all **50 yd (45.7 m) wide**, constructed of poured concrete slabs (~15×15 ft / 4.5×4.5 m expansion joints) with bituminous seam seals. Later Very Heavy Bomber / Emergency FIDO strips (e.g., **RAF Woodbridge**, **RAF Manston**, **RAF Carnaby**) stretched main runways to **2,700–3,000 yd (2,470–2,740 m)** × **250 yd** cleared grass/paved emergency width with parallel petrol burner lines.
  - **Perimeter & Dispersals:** 50 ft (15.2 m) concrete perimeter track linking **36 circular "frying-pan" or "spectacle" hardstands** (later loop dispersals for 4-engine Lancasters/Halifaxes).
  - **Buildings:** Air Ministry **Watch Office Drawing 12779/41** (2-storey brick with cantilevered observation room & external balcony), **Type T2** (113×240 ft / 34.5×73.2 m steel-framed corrugated) and **Type B1** hangars, Nissen huts, Romney sheds, bomb/fuel dumps, and **Drem** night approach circle lighting.
- **RAF Fighter Command Sector Stations (1940–1945):**
  - **1940 Battle of Britain:** Initially **rolled turf/grass ovals** (`900–1,200 m` unobstructed grass landing area) with chalk perimeter circle/name markers, **E-shaped brick/earth fighter blast pens**, **Bellman / Blister** hangars, pillboxes, and dispersal huts.
  - **1941–1944 Upgrade:** Most Sector Stations (Biggin Hill, Kenley, Hornchurch, Tangmere, Northolt, Duxford) received **2–3 tarmac or concrete runways** (`1,100–1,600 m × 45 m`) plus Sommerfeld Track satellite fields.
- **RAF 2nd TAF & USAAF IX Engineer Command ALGs (1944–1945):**
  - Designated **B-series** (British/Canadian, e.g., B.1 Asnelles, B.3 Sainte-Croix), **A-series** (USAAF Normandy/France, e.g., A-1 Saint-Pierre-du-Mont), **Y-series** (Northeastern France/Belgium/Netherlands/Dragoon), **R-series** (Occupied Germany 1945, e.g., R-1 Wenigenlupnitz).
  - Standard single strip `1,100–1,500 m × 36–44 m` (fighters) or `1,500–1,800 m` (medium bombers) surfaced in **Sommerfeld Track / Square-Mesh Track (SMT)** wire matting, **Prefabricated Bituminous Surfacing (PBS)** ("hessian mat" bitumen-impregnated burlap over graded earth), or **Pierced Steel Planking (PSP / Marston Mat)** (`10 ft × 15 in` interlocking perforated steel planks). Minimal tented camps, mobile **Control Caravan**, windsock, signals square, and earth/sod E-pens.

### 1.2 USAAF (8th, 9th, 12th, 15th Air Forces)
- **8th AF UK Heavy Bomber Stations (East Anglia / Midlands):** Built largely to RAF Class A concrete layout (3 intersecting runways, 2,000/1,400/1,400 yd × 50 yd) with expanded **50-hardstand loop dispersals**, T2 hangars, Quonset/Nissen huts, and often dual-tower/concrete-apron expansion.
- **12th & 15th AF Mediterranean Complexes (Foggia, Sicily, Corsica, Tunisia):** Rapidly graded PSP or rolled-earth/tarmac strips (`1,500–1,900 m` for B-17/B-24 at Foggia; `1,200–1,500 m` PSP fighter/medium-bomber strips across **17 "USS Corsica" airfields** and Tunisia).

### 1.3 Luftwaffe (Reich, Occupied Europe, Eastern Front, Mediterranean)
- ***Fliegerhorst* (Permanent Base):** Often combined a **large circular or oval mown grass landing field** (*Rollfeld*, ~1,000×1,000 m) for multi-directional fighter takeoffs alongside **1–2 paved concrete or tarred-macadam runways** (`1,200–1,800 m × 45–60 m`, extending to `1,800–2,200 m` for He 177 and late-war **Me 262** jet bases like Lechfeld, Neuburg, Rechlin-Lärz, Prague-Ruzyně). Distinct sloped-roof brick/rendered ***Flugleitung*** (operations HQ with glazed balcony), large steel ***Flugzeughallen*** (40×32 m+ cantilever doors), camouflaged ***Splitterboxen*** (U-shaped earth/timber/concrete blast revetments), and concrete 20 mm / 37 mm Flak towers/pits.
- ***Einsatzhafen* (Type I / Type II) & *Feldflugplatz*:** Camouflaged dispersal grass/turf fields (`900–1,300 m`) near forest edges, minimal wooden barracks, tents, and camouflaged earthen revetments. On wet Eastern Front / Baltic / Belarussian ground during *rasputitsa*, Luftwaffe engineers laid ***Knüppeldamm*** (corduroy timber-log runways/taxiways).
- **1945 *Autobahn-Notlandeplätze*:** Straight 1,500–2,000 m paved dual-carriageway *Reichsautobahn* stretches (widened/bridged across median up to ~350 m cleared corridor) with dispersal *Splitterboxen* hidden under adjacent pine woods.

### 1.4 Soviet VVS (Western USSR, Baltics, Belarus, Ukraine, Karelia)
- **Permanent Pre-War Airbases (*Statsionarnyy Aerodrom*):** Concrete/asphalt or compacted gravel runways (`1,200–1,600 m`), brick control/command block, steel/brick arched hangars; ~200 concrete-runway fields existed in June 1941, expanding heavily 1943–1945 (e.g., Kubinka, Leningrad/Gorelovo, Kyiv-Zhuliany, Poltava).
- **Field Airdromes (*Polevoy Aerodrom*):** By far the majority of VVS wartime airfields (over 2,200 constructed in 1941 alone, thousands more 1942–45): **compacted earth, rolled grass, or timber-planked strips** (`900–1,300 m × 50–80 m`), **winter packed-snow strips and frozen-lake ice strips** (Lake Ladoga / Svir / Baltic bays), **earthen/log *kaponiry*** (U-shaped blast revetments), subterranean log-and-earth ***zemlyankas*** (dugout command posts & crew quarters), fuel barrels, and—from 1943–44 onward (e.g. Poltava/Mirgorod/Piryatin for *Operation Frantic*)—**Lend-Lease PSP Marston Matting** overlays.

### 1.5 Regia Aeronautica & Mediterranean Islands (Italy, Sicily, Sardinia, Malta, Crete, Greece)
- **Mainland Italian *Aeroporti*:** Pre-war monumental permanent bases (Guidonia, Ciampino, Turin-Caselle, Milan-Linate, Venice-Tessera, Bari, Foggia) with tarmac/concrete strips or rolled tufa-gravel *campi di volo*, distinctive **Nervi reinforced-concrete lamellar hangars** (or arched steel hangars), stuccoed *palazzina comando* towers, and earthen/stone revetments.
- **Island & Limestone Fortress Strips (Malta, Pantelleria, Sicily, Sardinia, Crete, Rhodes):** Graded **crushed coral/limestone or caliche strips** (`1,100–1,700 m`) with **dry-stone / rubble blast pens** (famous at Ta' Qali, Luqa, Hal Far, Maleme, Heraklion, Gerbini), PSP/tarmac upgrades by 1942–43, and rock-cut underground shelters (Pantelleria, Malta).

### 1.6 North Africa Desert LGs & French North Africa (1940–1944)
- **Western Desert LGs (`LG-01`..`LG-251`):** Graded flat desert hardpan / compacted sand (`1,200–1,600 m`), **minimal stone/empty-drum/whitewashed-tin perimeter markers**, **PSP Marston Mat / Sommerfeld Track** on heavy coastal hubs (Gambut, El Adem, Benina, Castel Benito, Cairo West), low sandbag/jerrycan blast walls, canvas bell/ridge tents, slit trenches, and zero green sod or European Nissen/rain foliage.
- **French North Africa (`Torch` Hubs — Casablanca, Oran, Algiers, Tunis, Bizerte):** Pre-war French *Armée de l'Air* / civil stone-and-stucco terminal/hangar cores expanded with long PSP/tarmac USAAF/RAF runways (`1,500–1,900 m`).

### 1.7 Nordic, Finnish & Arctic Strips (1940–1945)
- **Norway / Denmark:** Luftwaffe coastal concrete/asphalt *Fliegerhorste* (Stavanger-Sola, Aalborg West, Karup/Grove, Værnes, Bardufoss, Banak) plus **timber-plank / gravel valley strips** carved into fjords or birch/pine clearings.
- **Finland & Karelia:** Dispersed **forest-edge gravel/turf or paved strips** (Malmi, Utti, Immola, Lappeenranta, Suulajärvi, Rovaniemi) using pine-tree natural camouflage, timber revetments, wooden control towers, and winter snow/ice lake strips.

---

## 2. Proposed 12 Iron Skies Airfield Profiles

Upgrades the existing 5 profiles in `game/assets/airfields/airfields.json` (`AirfieldSurfaceProfile.cs`) and adds 7 new profiles so every region on the map has authentic visuals and props:

| # | Profile ID | Status | Primary Runway Surface | Apron / Dispersal Surface | Typical Layout | Representative Regions |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `normandy-alg` | Existing | `SommerfeldTrack` (SMT/PSP/PBS) | `SommerfeldTrack` | Single strip (`1,100–1,500 m`) | Normandy, France, Low Countries, Rhine 1944–45 ALGs |
| 2 | `raf-bomber-class-a` | Existing (upgrade multi-rwy) | `Concrete` (4.5 m slabs) | `Concrete` | 3-rwy triangle (`1,830 / 1,280 / 1,280 m`) + loop | UK Bomber Command, Coastal Command |
| 3 | `raf-fighter-sector` | **New** | `Grass` (1940) or `Tarmac` (1941+) | `Concrete` / `SommerfeldTrack` | Oval grass or 2-rwy cross (`1,100–1,500 m`) | UK 11/10/12/13 Group, Biggin Hill, Tangmere, Kenley |
| 4 | `usaaf-heavy-bomber` | **New** | `Concrete` | `Concrete` | 3-rwy triangle (`1,830–2,100 m`) or dual-parallel | UK 8th AF, Italy 15th AF (Foggia), Iceland (Keflavík) |
| 5 | `luftwaffe-fliegerhorst` | Existing (upgrade multi-rwy) | `Tarmac` / `Concrete` | `Concrete` | 1–2 paved (`1,300–2,200 m`) + optional grass *Rollfeld* | Germany, Austria, France, Low Countries, Denmark, Norway |
| 6 | `luftwaffe-feldflugplatz` | Existing | `Grass` | `Grass` | Single grass strip (`900–1,300 m`), forest edge | Forward Luftwaffe strips (West & East), Austria, Balkans |
| 7 | `vvs-airbase` | **New** | `Concrete` / `Tarmac` | `Concrete` | 1–2 paved runways (`1,200–1,700 m`) | USSR rear/permanent (Moscow-south, Leningrad, Kyiv, Poltava) |
| 8 | `vvs-polevoy` | **New** | `CompactedEarth` (or `WinterSnow`) | `CompactedEarth` | Single dirt/turf strip (`900–1,300 m`) + *kaponiry* | USSR tactical front (Belarus, Ukraine, Russia West/NW) |
| 9 | `regia-aeroporto` | **New** | `Tarmac` / `CompactedEarth` | `Concrete` / `Tarmac` | 1–2 paved or graded tufa strips (`1,200–1,800 m`) | Italy mainland, Sicily, Sardinia, Corsica, France-Med |
| 10 | `med-island-strip` | **New** | `CrushedLimestone` / `Tarmac` | `CrushedLimestone` / `SommerfeldTrack` | 1–2 stone-pen strips (`1,100–1,600 m`) | Malta, Crete, Greece, Rhodes, Pantelleria, Aegean |
| 11 | `nordic-forest-strip` | **New** | `CompactedEarth` / `Tarmac` (snow-reactive) | `CompactedEarth` / `Grass` | Forest-dispersed strip (`1,000–1,500 m`) | Finland, Karelia, N. Norway, Sweden, Arctic |
| 12 | `desert-alg` | Existing (**overhaul layout + shader**) | `DesertSand` / `SommerfeldTrack` | `DesertSand` | Single or cross graded desert strip (`1,200–1,600 m`) | Egypt, Libya, Tunisia, Algeria, Morocco |

---

## 3. Shader Surface Extensions (`airfield.gdshader`)

Currently `AirfieldSurfaceType` supports `0 = Concrete`, `1 = Tarmac`, `2 = Grass`, `3 = SommerfeldTrack`. Spec 0035 adds 4 procedural surface modes in `airfield.gdshader` (zero extra texture samplers — pure procedural noise + weather wetness/snow/cloud-shadow integration, preserving Early-Z and 0 B/frame CPU cost):

| Uniform `surface_type` | Material Name | Visual Characteristics | Seasonal / Weather Behaviour |
| --- | --- | --- | --- |
| `0` | `Concrete` | 4.5 m poured concrete slabs, dark bituminous joint seams, tire rubber & oil stains | Darkens wet + specular puddles; light frost/snow dusting |
| `1` | `Tarmac` | Weathered tarred macadam lanes, patched aggregate, faint dashed centreline | Strong wet specular sheen; puddles in wheel ruts |
| `2` | `Grass` | Mown European turf with worn brownish-green wheel tracks & chalk boundary markers | Muddy rut darkening in rain; snow cover via `weather_snow` |
| `3` | `SommerfeldTrack` | Interlocking PSP perforated steel planking / SMT wire mesh over mud/earth | Metallic specular glint on raised plank ribs; mud in holes |
| `4` *(new)* | `DesertSand` | Sun-baked ochre desert hardpan / graded caliche with wind-rippled dust & faint PSP/oil apron tracks (plus empty-drum / whitewashed stone markers) | Minimal puddle pooling (`0.2×`), dust-matched shoulder feathering (`no green grass verge!`) |
| `5` *(new)* | `CrushedLimestone` | Pale Mediterranean caliche / crushed limestone & coral-gravel strip with dusty chalk wheel tracks | High dry albedo; crisp tyre marks; blends into dry scrub |
| `6` *(new)* | `CompactedEarth` | Dark loam / chernozem or sandy-gravel compacted dirt strip (*Polevoy* / Nordic forest) with heavy rutting | Turns dark slick mud when `weather_wetness > 0`; deep wheel puddles |
| `7` *(new)* | `WinterSnow` | Packed snow & scraped ice runway surface with dark compacted ski/wheel lanes & pine-bough/drum markers | High albedo; specular ice ruts; active automatically when `weather_snow >= 0.45` on `vvs-polevoy` / `nordic-forest-strip` |

---

## 4. Multi-Runway Geometry & Graded Physics Contract

To preserve determinism and zero allocation (`0 B` in `AircraftSimulator.Step`):
- Each `AirfieldSpec` supports an optional `runways[]` array (1 to 3 runways). Each runway has `{ id, lat, lon, headingDeg, lengthMeters, widthMeters, surfaceOverride? }`.
- Backward compatibility: if `runways` is omitted, `AirfieldCatalog.Load` synthesizes a 1-element runway from the top-level `lat`, `lon`, `headingDeg`, `lengthMeters`, `widthMeters` (keeping Normandy Carpiquet bit-identical).
- **Clear Zone & Surface Blending:** `IsInAnyClearZone` and `StripBlendAt` test the bounding box of the airfield first, then loop over its `1–3` runways. Where two runways intersect (Class A triangle or L/X crossing), `StripBlendAt` picks the runway with the higher `blend` (tie-breaking deterministically by lowest runway index) and `RunwayGradeProfile` matches elevation seamlessly at intersection points via shared terrain sampling + smooth grade spline (or common intersection elevation constraint).
- **Obstacle Clearance (`AirfieldStructureLayout`):** `PlanProps` checks AABB clearance against **all** runways of the airfield (plus `MinRunwayEdgeClearanceMeters = 10.0 m`) and routes perimeter tracks outside the multi-runway envelope, preventing buildings or revetments from spawning inside secondary runways.

---

## 5. Architectural GLB Kits & Performance Budgets (ADR-0015 & Spec 0029–0033)

Every new GLB is generated reproducibly via Python Blender scripts (`tools/blender/airfields/build_*.py`) under **ADR-0015** (`LICENSE-ASSETS.md`, colour-only vertex/material PBR or shared procedural palettes, **zero external textures**, `<= 2` surfaces, `cull_back` CW winding, `<= 1,800` tris/building, deep foundation footings for `PlumbWithFootings`, `FollowTerrainSlope` for revetments/pens/tents):

### 5.1 Existing Kit (19 GLBs — retained & reused)
- **RAF ALG / General (14):** `raf-blister-hangar`, `raf-nissen-hut`, `raf-bell-tent`, `raf-ridge-tent`, `raf-control-caravan`, `raf-signals-square`, `raf-fuel-bowser`, `raf-service-truck`, `raf-tractor`, `raf-blast-pen`, `raf-blast-pen-camo`, `raf-windsock`, `raf-dispersal-hut`, `raf-supply-stack`.
- **RAF Class A (2):** `raf-t2-hangar`, `raf-watch-office-12779`.
- **Luftwaffe (3):** `lw-hangar`, `lw-flak-position`, `lw-control-building` *(zero political insignia)*.

### 5.2 Proposed New Regional Kit Additions (~16 GLBs)
1. **UK Fighter / Bomber Additions (3):**
   - `raf-e-pen-brick.glb` (1940 Fighter Command brick-and-earth E-shaped fighter blast pen, ~420 tris).
   - `raf-bellman-hangar.glb` (1940–44 transportable steel Bellman hangar, ~680 tris).
   - `raf-pillbox-fw3.glb` (Type FW3/22 octagonal concrete airfield defence pillbox, ~240 tris).
2. **Luftwaffe Additions (2):**
   - `lw-splitterbox.glb` (German concrete/earth U-shaped fighter/jet blast revetment, ~380 tris).
   - `lw-barrack-wood.glb` (Wooden dispersal barrack / crew quarters for *Feldflugplatz*, ~320 tris).
3. **Soviet VVS Kit (4):**
   - `vvs-kaponir.glb` (Horseshoe earth-and-timber-log *kaponir* blast revetment, ~360 tris).
   - `vvs-zemlyanka.glb` (Half-buried turf-roofed timber dugout bunker / command post, ~280 tris).
   - `vvs-hangar-arch.glb` (Pre-war Soviet arched steel/brick hangar for `vvs-airbase`, ~620 tris).
   - `vvs-control-tower.glb` (Wooden/brick two-tier VVS *KP* command & observation post, ~340 tris).
4. **Italian / Mediterranean Kit (3):**
   - `ita-hangar-nervi.glb` (Distinctive lattice/arched concrete hangar inspired by Pier Luigi Nervi wartime hangars, ~820 tris).
   - `ita-palazzina-comando.glb` (Stucco/ochre *Regia Aeronautica* operations & control building, ~420 tris).
   - `med-stone-blast-pen.glb` (Dry-stone / rubble-wall Mediterranean fighter pen for Malta, Sicily, Crete, Greece, ~380 tris).
5. **North Africa Desert Kit (3):**
   - `desert-sandbag-pen.glb` (Low arid sandbag-and-oil-drum desert dispersal revetment, ~340 tris).
   - `desert-tent-camp.glb` (Sun-bleached canvas desert operations/mess tent cluster, ~260 tris).
   - `desert-stone-watchhouse.glb` (Whitewashed mudbrick/stone desert control & radio hut, ~290 tris).
6. **Nordic / Finnish Kit (2):**
   - `nordic-timber-tower.glb` (Camouflaged Nordic pine-timber control tower, ~360 tris).
   - `nordic-camo-shelter.glb` (Timber-and-bough camouflaged forest aircraft shelter, ~380 tris).

### 5.3 Per-Airfield Budget Caps (with Spec 0031–0033 Frame Pacing)
- **Active streamed airfields:** `<= 8` concurrently in scene (`28 km` load / `34 km` unload hysteresis).
- **Per-airfield triangle budget:** `<= 35,000` tris for Tier 1 Hero Class A / Fliegerhorst (buildings + `MultiMesh` procedural props + graded multi-runway mesh); `<= 16,000` tris for Tier 2/3 forward strips.
- **Draw calls per active airfield:** `<= 28` draw calls total via `MultiMeshInstance3D` instancing of identical buildings and procedural props (`HardstandPad`, `FuelDrumStack`, `SandbagAaPit`, `EpenRevetment`, `PerimeterMarker`).
- **GIMode:** `GIMode.Disabled` on all airfield structures and strips (consistent with Spec 0031).
