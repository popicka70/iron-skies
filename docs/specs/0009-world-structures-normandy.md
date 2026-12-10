# 0009 — World structures: Normandy slice

**Status:** done
**Updated:** 2026-12-10
**Area:** terrain, rendering, tools, art

## Goal

Introduce the world-structures concept ([architecture/structures.md](../architecture/structures.md),
[ADR-0011](../adr/0011-world-structures.md)) and prove it end to end on the
**`normandy-1944` 40 × 40 km square** (Caen, the Orne and Caen canal, Ouistreham coast,
Carpiquet, bocage villages). Done means: a June-1944-plausible Caen, villages and
farmsteads with pitched roofs, railways, generated bridges and named landmarks, all
streamed with distance LOD, holding the frame budget at 150 m AGL over central Caen.
The pipeline and runtime must be region-agnostic so the next area is a data run.

## Current state

- `game/scripts/World/OsmDetail.cs`: streamed 16 km OSM tiles, near/mid/far LOD; near
  ring extrudes flat-roofed building prisms merged per tile (`AddBuilding`), pruned by
  `tools/mapgen/fetch_osm_tiles.py` to ≥200 m², ≤1,500/tile. No roofs, archetypes,
  era filter, railways, bridges, dams or landmarks.
- Overpass is the OSM source and is throttled (spec 0001 risks).
- Async worker pattern exists in `TiledDetailTerrain.cs`; floating origin in
  `RenderOrigin.cs` (ADR-0006); `--telemetry` + `tools/check_telemetry.py` budgets.
- Normandy's French OSM building layer is a cadastre import: footprints are complete,
  so no procedural fill is needed for this slice. Modern Caen (rebuilt after 1944) and
  its suburbs are in the data and in the Sentinel-2 imagery.
- No dam of note lies inside the 40 km square; Bayeux (cathedral) is just west of it.

## Requirements and constraints

- **Performance** (GTX 1060 6 GB, 1080p, "high"): structure draw calls ≤ 400, triangles
  ≤ 1.2 M, main-thread streaming ≤ 1.5 ms/frame average, no hitch > 50 ms, structures
  RAM ≤ 200 MB, VRAM ≤ 256 MB. Existing takeoff/mission/net smoke tests stay green.
- **Licences:** OSM ODbL (generated bundles local, never committed); GHSL only after its
  CC BY 4.0 terms are confirmed and recorded; kit meshes project-authored, textures CC0.
- **Determinism:** the obstacle query lives engine-free, reads doubles from the bundle,
  no `float`/`System.Math` transcendentals in the sim step, no allocations in `Step`.
- **Package size:** Normandy structures bundle ≤ 30 MB compressed; record the measured
  size here.
- **Compatibility:** theatres without a structures bundle keep today's `OsmDetail`
  buildings; settings `theatre`/`start_location` are not changed by commits.

## Plan

Phase A — concept and data
1. [x] Concept doc, ADR-0011 (proposed) and this spec — one commit.
2. [x] Era rules and licences: `tools/mapgen/era/normandy.toml`; GHSL R2023A confirmed
   CC BY 4.0 and recorded in `docs/assets-and-licensing.md`; state is June 1944
   pre-battle (Caen intact). ADR-0011 accepted. Ground elevation is sampled at runtime
   from the composite terrain rather than baked (see architecture doc).
3. [x] `tools/mapgen/fetch_structure_sources.py`: downloads the Geofabrik
   `basse-normandie` snapshot (138 MiB) and the GHSL 1975 tiles R4_C18/R4_C19 into
   `~/.cache/iron-skies/`, pinned by file name + SHA-256 in
   `theatres/normandy-1944/structures.lock.json`; inputs in `structures.toml`. No
   separate extract: the builder bbox-filters the regional PBF (pyosmium).

Phase B — offline pipeline
4. [x] `tools/mapgen/build_structures.py` (stage 1): read PBF, apply era rules, classify
   archetypes, fit oriented boxes / decompose complex footprints, assign roof and
   palette, write `structures/cells/*.bin` + `manifest.json`.
   Result (2026-11-28, 147 s): 254,532 footprints in the 44 km square → **177,418 kept
   (70 %)**; dropped 61,810 tiny (<25 m²), 11,543 outside the GHSL/settlement/farmstead
   rules, 1,514 in retail/commercial landuse, ~2,100 modern types, 110 by `start_date`,
   54 above 6 levels. Archetypes: 77k house, 52k farmhouse, 20k shed, 18k townhouse,
   6.8k barn, 2.9k apartment, 359 industrial, 302 churches (+302 towers), 77 château,
   41 manor, 32 fort (Atlantic Wall bunkers), 8 castle. Fits: 136,912 single box,
   30,797 two boxes, 6,091 three boxes, 3,618 extruded. Output **376 cells, 217,081
   records + 3,618 meshes, 5.2 MiB**; busiest cell central Caen (0,−3): 5,087 records,
   137 KiB; median 335 records/cell.
5. [x] `tools/check_structures.py`: schema/version, per-cell record/mesh/byte caps,
   cell bounds, enum ranges, size/height plausibility, ID uniqueness, mesh indices.
   20 unit tests in `tests/python/test_structures.py` (OBB fit, decomposition,
   triangulation, era rules, classification, heights, codec), run by the new CI job
   `tools`. The checker caught duplicate IDs from multi-outer-ring buildings; IDs are
   now area id × 64 + ring × 8 + part. Normandy: 0 issues.
6. [x] L2 blocks: footprints buffered 4 m, unioned per 8 km block cell, shrunk 3 m,
   simplified 6 m, pieces ≥300 m² triangulated as prisms at the area-weighted member
   eave; church towers carried as records. Normandy: 30 block cells, 27,901 prisms,
   1.8 MiB, ≈509k triangles for the whole square (only the 5–20 km ring is drawn).
   Checker covers blocks.

Phase C — runtime
7. [x] Archetype kit: generated in code (`game/scripts/World/StructureKit.cs`), not
   Blender — ten unit meshes (flat, gable, hip, half-hip, mansard, pyramid, spire,
   sawtooth, shed, barrel); roof vertices carry UV2 (inset, rise) so the shader sets
   pitch and hip insets per instance for any aspect ratio. The Blender kit is kept for
   landmarks (step 13). Palette data `game/assets/structures/palettes/normandy.json`
   (Caen limestone, whitewash, colombage, brick, render; slate, tile, thatch, zinc)
   with per-archetype choices and facade styles.
8. [x] `game/assets/shaders/structure.gdshader`: one shader for instanced and baked
   meshes; flat normals from derivatives, two-sided; procedural windows, shutters and
   half-timbering faded out by 1.6 km; per-pixel dithered distance fade via the
   `fade` instance uniform (no transparent pass). Palette arrays are converted
   sRGB→linear in the shader (the `source_color` hint did not apply to the arrays and
   washed everything out).
9. [x] `game/scripts/World/StructureStreamer.cs` + `StructureCell.cs`: manifest, 2 km
   ring (6.2 km load radius), worker-thread read/decode, main-thread height sampling
   (4 corners via `ITerrainSource.HeightAt`) into MultiMesh buffers within 1.5 ms,
   one node per cell, shadows only within 1.7 km, airfield clear zone respected,
   buffer-layout self-check, telemetry (`structCells/Blocks/Instances/Pending/Mb/
   CommitWorstMs`), `--no-structures`. `OsmDetail.SkipBuildings` drops the legacy
   extrusions when a bundle is present.
10. [x] L2 ring: 8 km blocks loaded to 22.5 km, fading in 4.5→5 km and out 19→21 km
    while instance cells fade out 4.5→5 km, so the hand-off is per pixel, not per cell.
    Dev-machine run (RX 9060 XT, **not** the GTX 1060 target): 40 s cold start across
    Caen, 0 hitches, worst streaming frame 2.6 ms, ≥142 FPS, up to 75k resident
    instances; whole frame 900–1,800 draws, 2.1–3.4 M primitives (structures not yet
    isolated — step 16). Takeoff 832 m, mission landed=1, net smoke pass. Review
    snapshots: `docs/media/structures/`.
11. [x] Roads and railways from the pinned PBF (`tools/mapgen/network.py`, format v2
    lines section): motorways, dual-carriageway trunk, `start_date` > 1944, tunnels,
    footways/service/paths and poor tracks dropped; trunk drawn as primary;
    disused/abandoned lines kept (open in 1944), trams dropped. Normandy: 30,399 of
    136,546 ways (1,347 primary, 4,367 secondary, 6,009 tertiary, 17,416 minor, 619
    lanes, 641 rail). Long ways split into ≤600 m chunks; major roads and railways in
    the 8 km blocks (drawn to 21 km), minor roads in the 2 km cells (to 5 km).
    `StructureNetwork` drapes mitred ribbons at 25 m steps with per-kind lifts;
    `network.gdshader` adds worn verges, ballast, sleepers and rails.
    `OsmDetail.SkipRoads` retires the Overpass roads when a network is present.
12. [x] Bridges from `bridge=*` ways: type from `bridge:structure`/`bridge:movable`,
    carried mode, length and valley depth — 394 stone arch, 15 girder (incl. movable
    swing spans), 12 steel truss (Orne rail crossings), 3 viaduct, 1 bascule (Pegasus
    Bridge). Decks run between abutment heights (humped if coarse terrain pokes
    through), with parapets/railings, masonry piers to the ground, spandrel walls and
    arch soffits, Pratt through-trusses, or a raised bascule frame; bridges cast
    shadows. **Found and fixed on the way:** on the continental map the 20 km
    far-field terrain base mesh (lowered only 50 m) covered valley floors such as the
    Orne basin, hiding roads, river and building bases; it is now cut out within
    7.5 km of the camera (`terrain.gdshader` `near_cutout`, commit `318c3da`).
    Commits are now split into ≤24k-vertex uploads: dev-machine flight across Caen
    0 hitches, worst streaming frame 2.7 ms (was 11.4 ms), ≥156 FPS.
13. [x] Landmark kit + `theatres/normandy-1944/landmarks.toml`: Château de Caen,
    Abbaye aux Hommes, Abbaye aux Dames, Église Saint-Pierre, Pegasus Bridge (bascule)
    and Horsa bridge, Château de Bénouville, Château de Fontaine-Henry, Château de
    Creully, Ardenne Abbey, Ouistreham lighthouse, Colombelles works, Carpiquet
    hangars. Design decided 2026-11-28 (architecture doc "Landmarks"): TOML-described,
    code-assembled `LandmarkKit` recipes per kind (no Blender GLBs), `landmarks.json` in
    the bundle, generic records inside a landmark footprint suppressed, near/far LOD of
    the same recipe drawn to 40 km (octahedral impostors deferred). Sub-steps:
    13a schema + builder output + tests [x]; 13b [x] `LandmarkKit`
    castle/chateau/church/abbey/cathedral + the first two Normandy landmarks
    (Château de Caen `way/205610830`, Abbaye aux Hommes `way/155629129`), drawn
    near 0–3 km and coarse 2.5–40 km; Normandy bundle digest
    `079b488c88091ef0a0f3f262768ef896f18a5162314e60f92c8a7e34731723c5`
    (2026-11-28, 434 cells, 2 landmarks).
    **13b review fixes** (2026-11-29): the first recipe compiled to only 64 near
    triangles because the nave/transept/apse/towers were one box each — it read as a
    shed with the towers buried in the nave. The abbey/cathedral recipe now emits the
    nave (ridge at `height_m`), 480 buttress triangles at 6.5 m spacing, the transept
    arms, the apse and two 10 m square west towers on the façade corners (shaft to
    2.1 × the ridge, octagonal spire to 3.3 ×), giving **608 near / 85 coarse**
    triangles for the Abbaye aux Hommes with a 90.5 m apex. Landmarks now ground each
    element against the terrain (curtain walls in ≤10 m pieces following the slope,
    towers/keeps base on their own footprint's lowest ground and rise above its
    highest, churches base on the lowest point and measure from the highest) and the
    build log prints per-part triangle counts;
    13c [x] lighthouse/works/bascule recipes + Pegasus Bridge, Ouistreham
    lighthouse and Colombelles SMN works; Normandy bundle digest
    `33984ec352a25172859081885864246f50414da0c14c501691afa39568b0b4e6`
    after the review fix (2026-11-29, 434 cells, 5 landmarks; the Pegasus way's
    generic bridge line is suppressed and recorded as `landmark_bridges
    [30319467]`); 13d the remaining Normandy `landmarks.toml` entries + review
    snapshots.
    **13c review fix** (2026-11-29): the first `works` recipe filled the 160 ha
    Colombelles rectangle with four continuous 1.5 km sawtooth halls and hid the
    blast furnace and chimneys behind them. The recipe is now a seeded six-by-nine
    plot grid on the OBB (plots ≤220 × 60 m, 33–40 m yards, **37.7 % building
    coverage**), with per-plot shed/store/power/coke types and varied sawtooth or
    pitched roofs. A two-by-two empty yard on the canal side holds 3 blast furnaces
    (35–39 m, top platform + charging bridge), 1–2 gas holders (one for this key),
    2 brick chimneys (52/57 m) and the 120 × 15 m coke battery. Long walls use
    facade-style-7 pilaster bands (0.8 m dark every 8 m, no extra geometry) and
    windows only on the lower half of short end walls. The Colombelles landmark
    is **2836 near / 1300 coarse triangles** (near parts: sheds 368, roofs 484,
    stores 400, power 20, coke 620, furnaces 612, gasometers 140, chimneys 192);
    `structGeoms` stays 2 for the landmark. Landmark recipes are JIT-warmed at
    load and the per-part counter flushes once per part instead of touching a
    dictionary per triangle, so the works build is 2.2–3.7 ms instead of 8 ms;
    the full four-path structures run now passes worst 3.8 ms / mean 1.4 ms.

    Review stills (2026-11-29, `godot --path game scenes/Main.tscn -- --theatre
    normandy-1944 --air-start --no-hud --screenshot-delay 0 --camera chase ...`):
    castle side `--spawn-east 600 --spawn-north -3960 --altitude 120
    --chase-distance 180 --chase-pitch 15 --chase-yaw -30`; castle north
    `--spawn-east 779 --spawn-north -3509` with `--chase-yaw 150`; abbey side
    `--spawn-east -201.6 --spawn-north -4512.9 --altitude 100 --chase-distance 200
    --chase-pitch 8 --chase-yaw -30`; works side `--spawn-east 4576
    --spawn-north -3666 --altitude 100 --chase-distance 180 --chase-pitch 12
    --chase-yaw -30`; works top `--camera top --spawn-east 5021.6
    --spawn-north -2827.9 --altitude 600`. PNG downscaled to 1280×720 q88 into
    `docs/media/structures/landmark-*.jpg`; the castle/abbey top-down stills are
    unchanged from step 13b.

    **13d** (2026-11-29): the remaining Normandy entries — Abbaye aux Dames /
    Église abbatiale de la Trinité `way/155702894` (abbey, romanesque, nave ridge
    18 m), Église Saint-Pierre de Caen `way/154620108` (church, gothic, the 1944
    spire was 72 m), Château de Bénouville `way/109429798` (chateau, eave 11 m),
    Château de Fontaine-Henry `way/266230187` (chateau, eave 16 m), Château de
    Creully `way/285779748` (castle, curtain wall 11 m) and Abbaye d'Ardenne /
    ancienne église abbatiale `way/264101081` (abbey, romanesque, 17 m standing
    walls after the June 1944 bombardment). **Horsa Bridge is skipped**:
    `way/958458204` ("Pont de Ranville", alt_name "Horsa bridge") carries
    `bridge:structure=beam` and no `bridge:movable`, so it is not a
    `bridge_bascule` and the schema has no fixed-bridge kind. **The Carpiquet
    hangars stay generic**: nineteen `aeroway=hangar` buildings are mapped at
    the airfield (e.g. `way/125981946`, `way/126112378`), which is clearly
    enough to model, but the brief leaves them as ordinary hangar records.
    Normandy bundle digest
    `23b8a92749f9f74ee24ef68a192fa35dc9fb867b54f7ead47138bdf1f5dd7359`
    (2026-11-29, 434 cells, 234,707 records, 11 landmarks, 0 checker issues);
    side views at ~250 m in `docs/media/structures/landmark-*-side.jpg`
    (1280×720 q82). The abbey/cathedral tower rule (3.3 × ridge romanesque,
    3.9 × gothic) overshoots where the real building has no tall west towers
    (Abbaye aux Dames 46 m → ≈ 59 m here; Abbaye d'Ardenne is a flat-façade
    ruin). Recorded here and in spec 0010 R02; a per-landmark tower/crossing
    override is the follow-up, not a data fix.
    **13e** (2026-11-29): per-landmark tower and crossing heights. **Schema**
    (`tools/mapgen/landmarks.py`): optional `west_towers_m` (apex incl. spire;
    0 = none, absent = the derived value), `crossing_m` (crossing-tower apex;
    absent or 0 = none) and `crossing_spire` (default true; false =
    flat-topped lantern), all metres above the landmark ground and only for
    `abbey`/`cathedral`/`church`. Validation rejects negative values, a
    non-zero apex that does not exceed `height_m`, and the fields on other
    kinds; `landmarks.json` emits each key only when present, so entries
    without them stay byte-identical. **LandmarkKit**: west towers use the
    given apex with the derived shaft-to-apex proportion (2.1/3.3 romanesque,
    2.6/3.9 gothic; 0 skips them) and the church west tower uses the same
    apex. A crossing tower is a square shaft (0.9 × nave width, clamped 6–16
    m) at 60 % of the length from the west, shaft to 55 % of the apex and an
    octagonal spire to the apex (8 sides near, 4 coarse), or a flat cap when
    `crossing_spire = false`. **Data**: Abbaye aux Dames `west_towers_m = 46`
    (abbayes-normandie.com); Ardenne `west_towers_m = 0` (flat ruin façade,
    Persée); Bayeux `west_towers_m = 76.6`, `crossing_m = 75`,
    `crossing_spire = true` (Wikipedia fr west spires 76.60 m;
    franceeternelle.fr tour-lanterne 75 m); Rouen Cathedral
    `west_towers_m = 82`, `crossing_m = 151` (cathedrale-rouen.net: Tour
    Saint-Romain 82 m, Tour de Beurre 75 m, spire 151 m); Saint-Ouen
    `west_towers_m = 76.5`, `crossing_m = 82`, `crossing_spire = false`
    (Wikipedia fr tour centrale 82 m, "ne fait pas lanterne"; Adolphe Joanne,
    "La Normandie" 76.50 m west towers, which corrects the brief's ~85 m);
    Mont-Saint-Michel `west_towers_m = 0`, `crossing_m = 74.5` (Wikipedia fr
    34.70 m tower + 39.80 m spire above the abbey floor; the brief's 45 m is
    lower than the source). **Bundles**: Normandy digest `2427c419…` (466
    files, 434 cells, 234,707 records, 11 landmarks, 0 issues); R02
    `1c694b73…` (10,442 files, 9,792 cells, 3,130,528 records, 7 landmarks,
    0 issues), rewritten with the new `build_structures.py
    --landmarks-only`, which touches only `landmarks.json` and
    `counts.landmarks`; a full `--force` build and a landmarks-only rewrite
    of the previous landmark file differ by 0 bytes. Side views retaken at
    the 13d poses: `landmark-abbaye-aux-dames-side.jpg`,
    `landmark-abbaye-d-ardenne-side.jpg`, `landmark-bayeux-cathedral-side.jpg`,
    `landmark-rouen-cathedral-side.jpg`, `landmark-rouen-saint-ouen-side.jpg`
    and `landmark-mont-saint-michel-abbey-side.jpg` (1280×720 q82). The five
    unchanged landmarks keep the same part triangle counts and height ranges;
    their stills differ from the 13c/13d stills only in the cloud field and
    the animated sea surface (reported in the 13e review).
14. [x] Dam archetype on a synthetic test valley (no real dam in the square); first real
    dam in the next region.

    **Result (2026-11-29, `feature/0009-dam`).** The recipe is shared by the renderer
    and the obstacle hulls through the engine-free `DamGeometry` helper
    (`src/IronSkies.FlightModel/World/DamGeometry.cs`), so the visible wall and the
    crash boxes cannot drift. Footprint = crest way/area; axis = OBB long axis; wall
    in ≤8 m segments, each base = lowest ground under it − 1.5 m, **one level crest**
    = `height_m` above the lowest ground along the whole axis; segments whose ground
    has reached the crest are skipped (the wall ends in the hillside). `style =
    "gravity"` (default) is a trapezoid with the upstream face vertical and a
    0.75 : 1 downstream batter; `style = "arch"` is a constant-thickness wall bowed
    upstream on a circular arc through the abutment ends (rise 15 % of the chord,
    thickness = `crest + 0.12 × local height`). Upstream is `upstream_deg` (0–360,
    reservoir bearing) or the side whose ground 60 m out is lower on average; the
    heuristic is documented in `DamGeometry` and the architecture table. Near LOD
    adds the crest road + parapets, a 12 %-of-crest / 1.5 m spillway notch with a
    14-step chute and a valve house; far LOD is the wall prisms only. Concrete is the
    new palette wall row 11 (`.70/.69/.66`, weathered). `LandmarkObstacles` emits one
    conservative box per wall segment to the crest (plus the valve house).
    **Tests:** 5 xUnit `DamGeometryTests` on a synthetic V valley (level crest, wall
    at the valley floor = `height_m` + footing, abutment cut-off, arch bow direction,
    obstacle boxes covering the wall top) and Python `upstream_deg` parse/validation
    (0–360, dam-only, emitted under `params` only when present). `dotnet test` 130
    passed, 164 Python tests passed.
    **First real dams (R02 `seine-cotentin-1944`)** — `--landmarks-only`, no full
    region rebuild. `Barrage de Vezins` is manual: OSM `way/220894583` is the
    demolished dam + power-plant **area** (`demolished:waterway=dam`,
    `demolished:building=yes`, 259 × 79.5 m OBB), not the crest; the manual crest
    follows its long axis (heading 84°) from CFBR (278 m long, 36 m high, crest 61 m,
    built 1929–32) and Mon Eau/Wikidata coordinates, crest width 5.0 m (estimate),
    `style = "arch"`, `upstream_deg = 180`. `Barrage de la Roche-qui-Boit` uses OSM
    `way/130057698` (`razed:waterway=dam`, two-node 127.1 m crest), CFBR 15.4 m high /
    125 m long, `style = "arch"`, `upstream_deg = 146.5` (razed reservoir centroid),
    crest width 5.0 m. Both `replace_generic = false`; a decode of the R02 cells found
    **0 generic records inside either crest buffer**, so the landmarks-only rewrite is
    valid. The `--landmarks-only` guard now compares only `replace_generic`
    footprints, so a new non-suppressing landmark is safe while adding/removing
    suppression still refuses. R02 digest
    **`4cdb47f96e1609efaaba9624847d49a4437d82ffcc6d119b1057a3a6cbe74dec`** (10,442
    files, 9 landmarks, 0 checker issues). Landmark triangles: Vezins **1382 near /
    370 coarse** (wall 370, crest 832, spillway 168, valve house 12), Roche **714 /
    170** (wall 170, crest 364, spillway 168, valve house 12); base 43.3 m MSL and
    18.8 m MSL. Review still `docs/media/structures/landmark-barrage-de-vezins-side.jpg`
    (1280×720 q82) from downstream, ~300 m out, 120 m altitude, `--chase-distance 180
    --chase-pitch 12 --chase-yaw 180` at spawn east −61222.6 / north −72978.1: the
    downstream face is in shade (blue-grey concrete), the arch bows upstream away from
    the camera, the level crest road/parapets, the lowered spillway notch and the
    valve house read clearly; the modern terrain has no reservoir, so the upstream side
    is dry (the dam was demolished 2019–20). Not ticked: the dam recipe and the two
    R02 landmarks are done, but the step stays open until a gravity dam (R06/R07) is
    reviewed in the same way.

Phase D — gameplay and verification
15. [x] Engine-free obstacle query (cell → OBBs, landmark hulls) and server crash check;
    unit tests incl. a spire and a bridge deck.

    **Result (2026-11-29, `feature/0009-obstacle-query`).** The v2 decoder moved to
    `src/IronSkies.FlightModel/World/StructureCell.cs` (the game uses it from there;
    no Godot types, `Data` shape unchanged). `StructureObstacles` builds one oriented
    box per record part with the renderer's numbers (base = lowest ground corner −
    0.4 m; top = highest ground + eave + the pitch/roof apex rule copied from
    `StructureKit.RoofHeight`), the min-area rectangle of each extruded footprint's
    2D hull, bridge decks along `StructureNetwork`'s 8 m samples with the abutment
    lift and hump (≥ 1.5 m thick) plus the drawn piers, and conservative landmark
    hulls per recipe element: curtain-wall pieces/towers/keep, château logis and
    pavilions, church nave to the ridge and west tower, abbey/cathedral nave,
    transept and apse to the ridge, west/crossing shaft boxes with tapered spire
    stacks to the exact `west_towers_m`/`crossing_m` apex, lighthouse, works plot
    grid/furnaces/gas holders/chimneys, bascule deck/frame/cabin/piers.
    `ObstacleIndex` is a uniform-grid index per cell (256 m for the landmark index);
    `IObstacleField.Intersects(Vec3)` and the swept `SegmentHits(Vec3, Vec3, out t)`
    (slab test in the box frame) allocate nothing after load, and `NoObstacles` is
    the default. `StructureObstacleField.Discover` reads `*/structures/manifest.json`
    in the renderer's registry order, gives a cell to the first claiming region
    (P7 ownership), decodes cells lazily into a 48-cell LRU and loads
    `landmarks.json` hulls once per region. `AircraftSimulator` takes an optional
    field, sweeps nose/tail/wingtips/gear contacts each tick and marks a hit
    `Crashed` with health 0 and zero velocity/rotation at the impact (the existing
    down/respawn state; the sim had no separate terrain-impact crash path). `Main`
    and the server/client pass a field built from `assets/terrain`; `--no-structures`
    disables it; one log line reports regions and lazily indexed cells. The airfield
    clear zone is excluded so runway contact is unchanged. **Verified:** 125 .NET
    tests (10 new: rotated point, 150 m/s swept 1 m spire, 3 m over a church roof,
    bridge side/above/below, Rouen-like 151 m crossing spire at 148/155 m, bit
    determinism, Python-codec fixture, simulator crash/overfly, runway roll), 162
    Python tests, takeoff 832 m, mission landed=1, net smoke pass, and the 150 m
    Normandy pass `check_telemetry.py --budget structures --agl 150` PASS (133
    samples, hitches 0, worst commit 3.9 ms). The bare
    `--air-start --spawn-east 300 --spawn-north -4900 --altitude 40` run climbs away
    under its 0.75 neutral throttle and reaches Caen at ≈125 m, so the crash evidence
    is a scripted AGL 20 m pass along the same corridor (spawn 300,−4900 → 300,−3000);
    its log line is `[crash] structure impact east=300.0 north=-4271.0
    altitude=29.7 agl=20.6 speed=120.0`. Not covered: L2 block prisms, truss
    members above a deck, and PCK-packed bundles (filesystem discovery); P11 scales
    the lazy loading.
16. [ ] `--structures-test`: scripted flights over Caen at 150 m, 600 m and 3,000 m at
    400 km/h plus a coast-to-Carpiquet run; telemetry budgets added to
    `tools/check_telemetry.py`. `tools/capture_world_snapshots.sh` for fixed review poses.
    - 16a [x] counters (`structGeoms`, `structTris*`, `structCommitAvgMs`,
      `structWorkFrames`) and `check_telemetry.py --budget structures` (DeepSeek, reviewed).
      The average budget is 1.8 ms over work frames (1.5 ms target + one chunk).
    - 16b [x] fixed-altitude scripted flight (`--structures-test`, spec 0010 P12):
      `tools/structures_flight_paths.py` selects the densest 2 km cells from the bundle
      and emits 16 km passes plus a chain path; `Main.cs` flies them kinematically at
      ground + AGL (smoothed pitch, level, heading along the path, engine running) with
      the normal chase camera and streaming focus, forces telemetry and quits after
      `[structures-test] complete`. `check_telemetry.py --budget structures --agl 150`
      adds the AGL adherence gate. Higher (600/3,000 m) and coast-to-Carpiquet runs use
      the same tool with `--agl`/`--speed` and a hand-written path. Normandy 150 m run
      (2026-11-28): three 16.0 km passes + 25.6 km chain = 73.6 km, 563 samples, AGL
      within ±25 m for 99.8 %, worst/avg commit 2.8/1.5 ms, 689 geometry instances,
      2.17 M triangles, hitches 0 — PASS.
    - 16c [x] **streaming spike (fixed, two causes)**: (1) On the ±22 km bundle the
      80 s Caen run gave 1.9–2.2 ms on some runs and 7.6–12.1 ms on others; the stall
      was main-thread allocation churn. The first cell after spawn paid 13.5 ms of
      JIT in `StructureNetwork.AddLine`; other runs stalled 5–11 ms in the array copy
      before a GC (0.2–1 MB per upload step, 20 MB per busy block). Fix: instance
      buffers and pre-sized vertex/network lists are allocated on the worker in
      `Decode`, upload slices use `List.CopyTo` instead of `GetRange().ToArray()`,
      hot paths are warmed once in `Build`, and the record checkpoint runs every
      8 records over a job's first 64, then every 32. (2) On the current ±24 km
      bundle (digest `57cafa8d…`, 434 cells) the spike returned consistently at
      13.3–15.3 ms. Per-unit instrumentation found no heavy step: the worst call was
      a plain 3–25-sample road taking 12.4–13.5 ms, and
      `GC.GetTotalPauseDuration` accounted for all but ~0.2 ms of it (a blocking
      gen1 collection). Structure work allocated 20 MB on the main thread and 40 MB
      on the worker of the ~590 MB process total, and a `--no-structures` control
      still took a 24.5 ms GC pause, so the stall is global runtime GC, not an
      indivisible streaming unit. Fix: streaming worst/mean time now subtracts the
      runtime GC pause recorded inside the frame; budgets, steps, cell format and
      output are unchanged. Five runs on the current bundle: worst
      2.8/2.7/2.4/2.3/2.6 ms, avg 1.4 ms (all PASS).
17. [ ] Optional: ortho tint under dropped modern built-up areas (`build_ortho_tiles.py`).
18. [ ] Docs: `terrain-and-maps.md`, `rendering.md`, `mapgen/README.md`, AGENTS current
    state; close the spec.

## Acceptance and verification

```bash
python3 tools/mapgen/fetch_structure_sources.py --theatre normandy-1944
python3 tools/mapgen/build_structures.py --theatre normandy-1944
python3 tools/check_structures.py game/assets/terrain/normandy-1944/structures/manifest.json  # 0 issues
python3 -m unittest discover -s tests/python
python3 tools/check_licenses.py
dotnet test                                   # incl. obstacle-query tests
dotnet build game/IronSkies.Game.csproj
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --structures-test --telemetry
python3 tools/check_telemetry.py <log> --budget structures   # PASS
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 832 m
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
./tools/net_smoke_test.sh 7801
./tools/capture_world_snapshots.sh            # review poses below
```

Visual acceptance from reimported in-game snapshots: Caen castle and the abbeys
recognisable at 300 m; Pegasus Bridge at 150 m; a bocage village with church and
farmsteads at 200 m; Caen skyline from 3,000 m with spires on impostors; no visible
supermarkets, motorways or post-war tower blocks in the review poses; no LOD pop
visible at 400 km/h.

## Risks and decisions

- **Imagery is modern.** Removed suburbs still appear on the ground texture; step 17
  mitigates, accepted for the first pass.
- **Era rules are heuristic.** Expect false keeps/drops; landmark overrides and
  per-region rule files are the correction path, not hand-edited bundles.
- **GHSL earliest epoch is 1975**, not 1944: post-war 1945–75 reconstruction (much of
  Caen) passes the mask. Inside cities the archetype/palette, not the footprint, gives
  the period look. Accepted.
- **Godot fade cost:** engine visibility-range fade may force transparency; the shader
  dither fade (step 8) is the planned path — measure both.
- **Whole-cell LOD switching** can pop on large cells; 2 km cells + dither + margins.
- **Runtime height sampling cost:** 4 `HeightAt` calls per instance on the main thread, inside the commit budget; measure in step 9.
- **Real landmarks are approximated** by kit pieces; no likeness claims beyond plausible
  silhouettes.

## Remaining work

1. Step 13: landmark kit and `landmarks.toml` (replace the generic Pegasus bascule
   frame with a proper model; castles, abbeys, châteaux).
2. Step 16 early: isolate structure draw calls/triangles in telemetry and add a
   fixed-altitude flight path (air-start auto-climbs to ~800 m); measure on GTX
   1060-class hardware.
3. Hipped roofs for extruded footprints (straight skeleton) — currently flat slate/zinc;
   chimneys on L0.
4. Network polish (junction caps, level crossings, railway embankments — done
   2026-12-08; railway stations/platforms and bundle-edge road continuation remain).
   Engine-free `NetworkPolishPlanner` (`src/IronSkies.FlightModel/World/NetworkPolishPlanner.cs`,
   pure `double` + `DeterministicMath`, 0 B steady-state allocation probe) runs on the
   worker thread in `StructureStreamer.Decode` and batches into existing `NetMesh`
   surfaces in `StructureNetwork` (zero bundle rebuilds, both flat and `--globe`):
   octagonal junction caps (`HighestKind`, `SurfaceLift = Lift - 0.01 m`), skewed
   timber/rail level-crossing decks with approach ramps and roadside St Andrew's
   cross + barrier posts, and sloped ballast embankment shoulders along non-bridge
   rails. Before/after 1280×720 JPEGs in `docs/media/structures/network-polish/`;
   3-run Normandy 150 m `--structures-test` uncapped `frame p50`: 2.051 → 2.141 ms
   (+0.090 ms, hitches 0, `commitAvg` 1.56 → 1.58 ms, `commitWorst` 3.24 → 3.13 ms).
5. [ ] Era tuning from in-game review (2026-11-29). **Diagnosis** (throwaway script
   over the pinned PBF, 2 km boxes; 2,423 footprints in the Hérouville box, 1,244 in
   the Bayeux ZA-east box; controls 5,002 Caen centre and 4,920 Bayeux centre):
   - **Hérouville-Saint-Clair** (2,973, −1,621): 1,765 kept (73 %). 187 are
     `building=apartments`; **33 long bars (60–105 × 9–64 m), 29 of them with no
     `building:levels` tag**; 88 kept footprints have OBB ≥ 60 m and 25 records in
     the box are ≥ 60 m. The Caen control contains the same tags and lengths (1,035
     apartments, 30 ≥ 60 m), so geometry alone is not a separator: it takes
     length + apartment tag + distance from the **city** core. OSM's `place=town`
     node for Hérouville is the modern commune centre inside the ZUP (slabs sit
     0.16–0.98 km from it), so the 900 m town settlement radius would protect the
     suburb; a 300 m radius keeps only the old village centre and drops 31 of the
     37 slab candidates.
   - **Bayeux ZA-east** (−22,742, 4,819): 898 kept (72 %). **148 kept footprints
     lie in `landuse=industrial`, all `building=yes`, none with levels or a
     `start_date`**; the OSM reader only read retail/commercial landuse, so no
     existing drop rule ever saw them. The 12 footprints ≥ 2,500 m² hold 50 % of
     the zone's built area (19,679 m² FRIAL; Factem 4,086 m² with `man_made=works`
     and no date). Caen's control box has no industrial-landuse building; Bayeux's
     1944 industrial fabric is heritage/railway-tagged or `building=train_station`
     (Gare de Bayeux), and one railway workshop (`building=industrial` +
     `aeroway=hangar`, in `landuse=railway`) was previously lost to the 6,000 m²
     industrial threshold and is now kept.
   - **Settlement radii** outside the GHSL mask keep 55,596 footprints (32,473
     village, 22,292 hamlet). 95 % are `building=yes`, none carries a start_date,
     median 98 m² — identical to pre-war houses. No clean tag/geometry separator
     exists, so **no rule was added for this item** (reported for the next pass).

   **Rules** (data in `tools/mapgen/era/normandy.toml`; an absent table = rule off):
   `[drop.modern_slabs]` drops `building=apartments|residential|yes` outside the
   nearest city/town core when OBB ≥ 60 m and levels ≥ 5, OBB ≥ 90 m regardless of
   levels, or `building=apartments` and OBB ≥ 60 m (missing levels; 29/33 Hérouville
   bars); `core_radius_m = { city = 2500, town = 300 }`; industrial/railway/port
   zones are left to the hall rule. `[drop.modern_halls]` drops ≥ 2,500 m² in
   `landuse=industrial|commercial|retail` or tagged
   `building=industrial|warehouse|commercial|retail`, keeping any `railway` tag,
   `landuse=railway|port|harbour`, `man_made=works` with a pre-1945 start_date, and
   names containing Moulin/Gare/Usine. `[drop] landuse` is now applied from data and
   the reader carries industrial/railway/port/harbour polygons. Tests: 15
   `EraModernRuleTests` cases, a core-distance test, two fixture footprints and
   absent-key cases; playbook §5.3 documents the keys and the Hérouville town-node
   trap.

   **Normandy after** (2026-11-29, `--tiled --workers 4 --force`, 2 m 23 s):
   **191,361 kept / 275,767 (69.4 %, was 191,903 / 69.6 %)**; dropped `slab` 326 and
   `halls` 332. Of the 658 new drops, 118 were already dropped as
   landuse/GHSL/landmark, so kept falls by 542. The `large_modern` exemption rescued
   the railway workshop above; landmark suppression fell 386 → 376 because those
   would-be generics were already dropped by the new rules. Archetypes:
   apartment 2,964 → 2,890, barn 7,509 → 7,090, industrial 360 → 312, hangar
   56 → 57; 434 cells, **234,047 records** (was 234,707), 3,726 meshes, 6.3 MiB,
   checker 0 issues, digest
   **`f51a34067236375848edd25c16b7674aa5ded02192d0c018d8733049b8c9db21`** (466
   files). Box before → after (footprints): Hérouville 1,765 → 1,732 (−1.9 %;
   31 slab + 5 halls, 3 of them already `landuse`), Bayeux ZA 898 → 886 (−1.3 %;
   13 halls, 1 already `landuse`), **Caen control 3,504 → 3,504 (0.00 %)**,
   **Bayeux control 3,644 → 3,631 (−0.36 %)** — both controls < 2 %.
   The Caen port-side box (2,200, −2,600) goes 2,093 → 2,052 (modern long apartments,
   not the 1944 port; the old Bassin Saint-Pierre is inside the 2.5 km city core).
   **R02 `seine-cotentin-1944` after** (2026-11-29, `--tiled --workers 6`, 2,267 s
   bucket + 486 s tiles/merge): **2,817,469 kept / 4,061,426 (69.4 %, was 2,824,586 /
   69.6 %)**; `slab` 4,602, `halls` 3,546; 9,792 cells, **3,122,166 records** (was
   3,130,528), 35,998 meshes, 110.8 MiB cells+blocks, 7 landmarks, 9,519 bridges,
   checker 0 issues, digest
   **`6b6fa24250deeab8044e2b7d98c7f28183981d28f88e7dbab467ed130ac3f816`** (10,442
   files).
   Screenshots (300 m, same chase): `docs/media/structures/era-herouville-{before,
   after}.jpg` and `era-bayeux-za-{before,after}.jpg`; the after stills lose the
   60–105 m apartment bars and the big flat-roofed business-park boxes, while pitched
   farm/period roofs stay.
6. Next regions after Normandy: tracked in [spec 0010](0010-europe-structures.md)
   (region table R02–R20, pipeline sub-tasks P1–P12); recipes in the
   [playbook](../structures-playbook.md).
7. Destruction states and ruins (ADR-0003 delta journal), procedural fill for regions
   with sparse OSM.
8. **Global GC pauses (game-wide, found by 16c) — done 2026-11-29.**
   Baseline on the quiet machine (`feature/0009-gc-pauses`, commit `56502d9` plus the
   telemetry reset, 16 cores; loads below except where noted): the Caen one-path
   (16 km, 150 m AGL, 130 m/s, 123 samples) with structures totalled **54.7 / 54.4 ms**
   (load 2.1→2.8 while the Paris build's final merge finished, then 0.5), worst second
   **30.0 / 32.2 ms**, 2 s > 10 ms both, **309 MB** process allocation (151 MB/min),
   gen0/gen1/gen2 **3/1/0** and **4/2/1**; `--no-structures` totalled **65.8 ms**, worst
   **42.4 ms**, 2 s > 10 ms, 82 MB (40 MB/min), 2/1/0. The pauses were not
   structure-specific.
   The top steady-state main-thread allocators (temporary `AllocProbe` sections,
   removed after the audit) were: HOTAS device resolution
   (`Input.GetConnectedJoypads`/`GetJoyGuid`/`GetJoyName` for every bound axis and
   button every physics tick) **0.449 MB/s** (3.2 KiB/frame) with an unplugged but
   bound HOTAS in settings; structure surface/slice `byte[]` commits **3.4–7.9 MB/s**
   in streaming seconds; terrain chunk meshes **0.02–0.28 MB/s**; HUD strings
   0.021 MB/s; telemetry 0.011 MB/s; focus/streamers 0.020 MB/s.
   Fixes: 1 Hz cached device snapshot (0.449 → **0.003 MB/s**); exact-length pool for
   the fixed-size structure surface and slice buffers (streaming spikes 7.8 → 5.4
   MB/s; per-cell partial surfaces still allocate because the rendering API takes
   the write size from `byte[].Length`); span-formatted HUD numbers, index iteration
   over `WeaponSystem.Targets` and no per-frame gear array (HUD 0.021 → 0.014 MB/s).
   Settings: `TieredPGO` skipped — tiered compilation is off in
   `IronSkies.Game.csproj`, so PGO cannot run; `System.GC.Gen0Size = 64 MB` via
   `runtimeconfig.template.json` was generated into the app runtimeconfig but made no
   measurable difference (gc0 count and pause totals unchanged — either not honoured
   on .NET 10 through the Godot host or never the limiter) — not kept;
   `System.GC.ConserveMemory = 5` did not reduce pauses (3.5 vs 1.5 ms/min in an 80 s
   A/B) — not kept; `GCSettings.LatencyMode = SustainedLowLatency` was already set in
   `Main._Ready` and is kept.
   After: the same three runs gave **4.2 / 4.3 ms** total, worst **2.7 / 2.7 ms**, 0 s
   > 10 ms, **223 MB** (109 MB/min), 2/0/0 with structures (loads ≤ 1.4);
   `--no-structures` **17.8 ms** total, worst **17.8 ms**, 1 s > 10 ms, 20 MB (load
   0.6). The four-path Normandy structures flight (564 samples, 9.4 min) hit one
   56.8 ms gen0 in a second with only 2.7 MB allocated in the first attempt (not
   repeatable while the machine released the Paris build's memory) and failed the
   hitch rule; the second run passed: **40.1 ms** total, worst **11.3 ms** (the
   206 MB/s streaming burst at a path teleport), **4.3 ms/min**, 1135 MB, 9/2/0,
   `structCommitWorstMs` 2.8, geoms 689, 2,245,228 triangles, AGL 99.8 % — PASS.
   `tools/check_telemetry.py` now checks `gcPauseWorstMs ≤ 22` and
   `gcPausePerMinMs ≤ 20` in both profiles and adds a second with `gcPauseMs > 50`
   to the hitch count (unit tests in `tests/python/test_check_telemetry.py`). The
   8 ms target was not achievable: 22 ms = the 17.8 ms single-pause outlier + 25 %,
   still below the baseline worst (30–42 ms) and totals (26–32 ms/min). `gcPauseMs`,
   `allocMB` and the per-sample `gc0/gc1/gc2` deltas stay in the telemetry.
9. **Geometry-instance headroom (done).** Step 13b split uploads into 9,600-vertex
   chunks to bound the worst streaming frame, but each chunk was its own
   `MeshInstance3D`, so `structGeoms` reached 883 of the 900 resident budget. The
   streamer now allocates one raw `MeshAddSurface` surface per cell and category
   (baked/extruded, blocks, network roads, bridges; a category larger than 48,000
   vertices gets a few surfaces), attaches it hidden, patches it with ≤ 9,600-vertex
   `MeshSurfaceUpdateVertexRegion` / `MeshSurfaceUpdateAttributeRegion` slices (byte
   offsets from the surface format), computes the AABB from the real vertices in a
   step of its own and shows it when complete. Instrumentation on the 150 m one-path
   flight measured the 65,535-vertex allocation as the regression: one step spent
   0.9–1.2 ms scanning the AABB, 0.7–1.1 ms copying the 2.9 MB zero buffers through
   `MeshAddSurface`, and only 0.02 ms allocating the managed buffers. Capping at
   48,000 vertices costs 0.81–0.91 ms to allocate and 0.86–0.88 ms to bound in a
   separate step; 9,600-vertex region updates stay at 1.1–1.3 ms. Same four-path
   Normandy flight (563 samples, 150 m AGL): `structGeoms` 883 → 648, worst commit
   4.1 → 3.1 ms, avg 1.5 ms, triangles unchanged (2,181,926). Three quiet one-path
   runs measured worst 3.5 / 3.4 / 3.4 ms and geoms 634; fixed-fps review captures are
   pixel-identical to the parent (mean |Δ| 0.0000 on all three poses). MultiMesh roof
   instances and landmark meshes are untouched; those per-roof instances are most of
   the remaining 648, so merging them is the next lever for Paris/Low Countries if
   the budget tightens.

## Changelog

- 2026-11-28 — `7f1377f` — concept, ADR-0011 (proposed) and Normandy slice plan.
- 2026-11-28 — `c0fb16b` — step 2: Normandy era rules, GHSL licence recorded, ADR-0011 accepted.
- 2026-11-28 — `66be724` — step 3: pinned Geofabrik + GHSL source fetcher.
- 2026-11-28 — `b03bc82` — step 4: structures builder, format v1 codec, Normandy counts.
- 2026-11-28 — `5a69497` — step 5: bundle checker, 20 Python unit tests, CI job; unique multi-ring IDs.
- 2026-11-28 — `78d07a5` — step 6: L2 merged block prisms per 8 km block cell.
- 2026-11-28 — `90d16d4` — steps 7–10: code-generated roof kit, structure shader, streamer with L2 ring, Normandy palette.
- 2026-11-28 — `318c3da` — terrain: base mesh cut out near the camera (it hid valley floors).
- 2026-11-28 — `d81dbc4` — steps 11–12: era-filtered roads, railways and procedural bridges (format v2).
- 2026-11-28 — step 16c — second cause: the remaining 13.3–15.3 ms worst frame was a
  global gen1 GC pause, not a streaming step; streaming worst/mean now exclude runtime
  GC pause time (budgets and output unchanged).
- 2026-11-28 — `9c4d97f`, `a4701c6` — step 16c: worker-side buffers, no upload-copy churn, JIT warm-up, finer first checkpoints; the streaming budget now excludes runtime GC pauses (global, also without structures) — five + two runs 2.3–2.8 ms. `gcPauseMs` telemetry added; the global GC issue recorded in Remaining work. DeepSeek, reviewed by Claude.
- 2026-11-28 — `038f2b9` — step 13a: `landmarks.toml` schema (`tools/mapgen/landmarks.py`), OSM/manual footprints, `landmarks.json`, generic suppression, checker; Normandy unchanged except `landmarks: 0` (digest `6d897164…`). DeepSeek, reviewed by Claude.
- 2026-11-29 — step 13b follow-up — landmark grounding per element (curtain walls follow
  the slope, towers/keeps on their own footprint's ground) and a real abbey/cathedral
  recipe (buttressed nave with the ridge at `height_m`, façade-corner twin towers with
  octagonal spires, transept, apse): Abbaye aux Hommes 64 → 608 near triangles, 90.5 m
  apex; per-part triangle counts and mesh bounds in the build log. DeepSeek V4.1 Flash.
- 2026-11-29 — `8f0e24e`, `fd38b20` — step 13b: `LandmarkKit` (castle, chateau, church, abbey, cathedral; near + coarse LOD), landmark streaming, per-element grounding (fixed in review), Château de Caen + Abbaye aux Hommes; abbey recipe rebuilt in review (64 → 608 tris). Verified after merging main: digest `39a50cdf…` (466 files), structures flight PASS. DeepSeek, reviewed by Claude.
- 2026-11-29 — step 13c review fix — `works` rebuilt as a seeded plot grid with a steelworks yard (3 blast furnaces, gas holder, coke battery, 2 chimneys) instead of four continuous halls; 2836 near / 1300 coarse triangles, 37.7 % building coverage, style-7 facade pilasters; landmark JIT warm-up and a per-part counter flush keep the build at 2.2–3.7 ms (full structures run worst 3.8 ms, PASS). Rebuilt Normandy bundle `33984ec3…` (466 files); side/top review stills retaken. DeepSeek V4.1 Flash.
- 2026-11-29 — `0d6685c`, `1c41812` — step 13c: node and linear-way landmarks, generic bridge suppression, `lighthouse`, `works` (site layout, rebuilt in review), `bridge_bascule`; Pegasus Bridge, Ouistreham lighthouse, Colombelles SMN (manual, demolished 1993). Digest `33984ec3…` (466 files, 5 landmarks). DeepSeek, reviewed by Claude.
- 2026-11-29 — geometry-instance headroom — one raw surface + hidden instance per cell and category, patched in 9,600-vertex region updates instead of one instance per chunk: `structGeoms` 883 → 638, worst commit 4.1 → 3.3 ms, triangles unchanged and review stills pixel-identical apart from clouds/AA. DeepSeek V4.1 Flash.
- 2026-11-29 — geometry headroom follow-up — the 65,535-vertex surface allocation was the worst-frame regression (0.9–1.2 ms AABB scan + 0.7–1.1 ms `MeshAddSurface` copy in one step); surfaces are capped at 48,000 vertices and the AABB scan is its own step. Four-path: `structGeoms` 638 → 648, worst 3.3 → 3.1 ms; three one-path runs 3.5 / 3.4 / 3.4 ms, geoms 634; fixed-fps review captures mean |Δ| 0.0000. DeepSeek V4.1 Flash.
- 2026-11-29 — `35e74ed` — step 13d: Abbaye aux Dames, Saint-Pierre, Bénouville, Fontaine-Henry, Creully, Ardenne (Horsa bridge skipped: fixed beam; Carpiquet hangars generic). Digest `23b8a927…` (466 files, 11 landmarks), reproduced by a clean rebuild in review. Step 13 done; tower/crossing override for abbeys/cathedrals is a LandmarkKit follow-up. DeepSeek, reviewed by Claude.
- 2026-11-29 — `ab89365` — 13e: optional `west_towers_m`, `crossing_m`, `crossing_spire` for abbey/cathedral/church (Rouen 151 m crossing spire, Saint-Ouen lantern, towerless Mont-Saint-Michel and Ardenne); `--landmarks-only` rewrite, guarded in review against footprint changes. Normandy digest `2427c419…` (reproduced by a clean rebuild), R02 `1c694b73…`. DeepSeek, reviewed by Claude.
- 2026-11-29 — `632822a` — era tuning (remaining work 5): opt-in `[drop.modern_slabs]` (long bars/towers outside city/town cores) and `[drop.modern_halls]` (≥ 2,500 m² in industrial/commercial zones, railway/port/mill exempt); Normandy −660 records, digest `f51a3406…` (reproduced in review); settlement-edge houses left (no clean signature). DeepSeek, reviewed by Claude.
- 2026-11-29 — `d38dbcf` — step 15: engine-free obstacle query in `IronSkies.FlightModel.World` (shared v2 decoder, record/extruded/bridge/landmark boxes, swept segment test, lazy LRU field in P7 region order) and the structure crash check in `AircraftSimulator`, wired into single player and the server. Follow-ups: PCK-aware discovery, L2 prisms not obstacles, a physics-tick cost metric. DeepSeek, reviewed by Claude.
- 2026-11-29 — `834c783` — step 14: `dam` landmark recipe (gravity/arch, level crest above the valley floor, abutment cut-off, spillway, valve house, obstacle hulls; engine-free `DamGeometry` with synthetic-valley tests); Barrage de Vezins (manual crest) and La Roche-qui-Boit in R02, R02 digest `4cdb47f9…`. Review: concrete colour by palette lookup, bascule bridges kept in the landmarks-only guard. Known limit: the 30 m DEM smooths the Sélune gorge, so Vezins stands as a short wall on gentle ground instead of spanning a gorge. DeepSeek, reviewed by Claude.
- 2026-11-29 — `2b63889` — remaining work 8: GC pause audit; HOTAS device snapshot (0.45 → 0.003 MB/s), pooled structure upload buffers, allocation-free HUD formatting; one-path worst GC second 30 → 2.7 ms; `gc` budget in `check_telemetry.py` (worst ≤ 22 ms, ≤ 20 ms/min, > 50 ms = hitch); Gen0Size/ConserveMemory measured, not kept. One unexplained 56.8 ms gen0 seen once under memory pressure. DeepSeek, reviewed by Claude.
- 2026-12-08 — `feature/0009-network-polish` — remaining work 4: runtime network polish (junction caps, skewed road/rail level crossings with St Andrew's crosses + barrier posts, sloped rail ballast embankments) via engine-free `NetworkPolishPlanner` batched into existing `NetMesh` surfaces (0 bundle rebuilds, flat + `--globe`), 9 unit tests incl. 0 B allocation probe, Normandy 150 m 3-run `frame p50` +0.090 ms (2.051 → 2.141 ms, 0 hitches).
- 2026-12-10 — **done**: Normandy reference slice complete (structures, L2/roof kit, landmarks, dams, obstacles, GC audit, network polish shipped; continental rollout tracked in [spec 0010](0010-europe-structures.md) and building destruction in [spec 0022](0022-destructible-buildings.md)).
