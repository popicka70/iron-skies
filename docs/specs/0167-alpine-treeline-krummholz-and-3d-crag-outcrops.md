# 0167 — Alpine treeline, krummholz transition & 3D faceted crag/boulder outcrops

**Status:** done
**Updated:** 2026-12-30
**Area:** vegetation, terrain, rendering, shaders, world

> **Related:** [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md) Pillar 4,
> [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md),
> [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md),
> [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md),
> [Spec 0079](0079-vegetation-and-canopy.md), [Spec 0135](0135-vegetation-foliage-and-ground-clutter.md),
> [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md),
> [Spec 0166](0166-mountain-dem-sharpness-lod-normals-and-shadows.md),
> [rendering & performance wiki](../wiki/rendering-and-performance.md).

## Goal

Replace unrealistic alpine tree placement (tall spruce growing out of `60°` bare cliffs and treeless Scottish summits) with a range- and latitude-calibrated timberline, slope cull, and *krummholz* dwarf-pine transition belt, and break smooth `25 m` heightfield silhouettes on steep bare cliffs, jagged arêtes, and cliff-base scree fans with a zero-allocation, Early-Z 3D faceted rock outcrop and talus-boulder streamer (`AlpineOutcropStreamer`) shaded seamlessly to match [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md)'s regional lithology.

## Current state

Code and baseline visual review of `main` confirmed two major alpine realism gaps:

- **Unfiltered steep-cliff and above-treeline trees (`ForestStreamer*.cs`, `ForestSpeciesCatalog.cs`):** `ForestStreamer` spawns trees directly from OSM/WorldCover forest masks without checking local terrain slope (`sin_slope`) or regional alpine treeline. Tall `20–33 m` conifers therefore sprout sideways out of sheer `55–70°` Dolomites, Lysefjord, and High Tatras cliffs and scatter across treeless `> 450 m` Scottish Highland moorland, while the iconic dark-olive alpine *krummholz* belt (*kosodrevina* / *Latschen* / *Pinus mugo*, `2–4 m` shrub pine) is absent.
- **Smooth heightfield silhouettes without 3D crags or boulders (`GroundClutterRing.cs`, `ground_clutter_rock.gdshader`):** Even with `25 m` `LOD 0` triangles and triplanar normal maps, a continuous single-valued heightfield cannot cast jagged overhanging cliff ribs, sharp sawtooth ridge teeth, stepped limestone ledges, or chunky angular talus boulder aprons. `ground_clutter_rock.gdshader` exists in `game/assets/shaders/` but is unused for alpine cliff/scree formations.

## Requirements and constraints

- **Engine-free, deterministic & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** `AlpineTreelineModel` and `AlpineOutcropModel` live in `src/IronSkies.FlightModel/World/`, use `double` + `DeterministicMath` only, and pass `AllocationProbe.MinAllocatedBytes == 0`.
- **Forward+ zero-stall `MultiMesh` streaming ([ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md)):** `AlpineOutcropStreamer` follows `GroundClutterRing`'s incremental cached-cell + `IThreadPoolWorkItem` worker architecture and uploads exclusively via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances` (never `SetInstanceTransform` or runtime `mm.Mesh` mutation).
- **Early-Z opaque & GPU budget ([ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md)):** `ground_clutter_rock.gdshader` stays strictly opaque `cull_back` (`WorldDrawOrder.Terrain - 2`) using smooth vertex-stage shrink fade with zero `discard` or `ALPHA_SCISSOR`. Flat lowlands fast-skip at `0.00 ms` CPU/GPU; mountain delta stays `<= +0.35 ms` `High` / `<= +0.55 ms` `Ultra`.
- **Flat & `--globe` parity ([ADR-0014](../adr/0014-round-earth-world.md)):** All slope checks, outcrop placements, and tangent-frame orientations work seamlessly in both flat `europe-1944` and `--globe`.
- **Strict safety exclusions & collision invariance:** Outcrops are visual-only (never mutating `CarvedTerrain` / `HeightAt`) and strictly excluded from `AirfieldSpatialIndex` airfields, `RoadsideExclusionSnapshot` roads/railways, `LandmarkPrecincts`, and water/rivers.
- **File-size caps & licensing (`tools/check_file_sizes.py`, [ADR-0015](../adr/0015-open-code-protected-assets.md)):** Keep `ForestStreamer.cs` at zero net line growth via `ForestStreamer.Alpine.cs`, keep all new C# files `<= 1,200` lines, and author all procedural rock meshes and `ground_clutter_rock.gdshader` 100% project-original under `LICENSE-ASSETS.md`.

## Design

### 1. Engine-Free `AlpineTreelineModel` & `ForestStreamer.Alpine.cs`

- **Range- and latitude-calibrated timberline & *krummholz* ceilings (`src/IronSkies.FlightModel/World/AlpineTreelineModel.cs`):**
  - `high-tatras`: timberline `1,550 m`, *kosodrevina* krummholz belt `1,550–1,800 m`.
  - `northern-calcareous-alps`: timberline `1,800 m`, *Latschen* belt `1,800–2,050 m`.
  - `western-alps-granite`: timberline `1,980 m`, krummholz `1,980–2,180 m`.
  - `dolomites`: timberline `2,000 m`, krummholz `2,000–2,180 m`.
  - `pyrenees`: timberline `2,050 m`, krummholz `2,050–2,220 m`.
  - `carpathians-fagaras`: timberline `1,700 m`, *Pinus mugo* `1,700–1,950 m`.
  - `norwegian-fjords-scandes`: `850 m` inland tapering smoothly to `~350 m` on outer western coast/fjords.
  - `scottish-highlands`: `400 m` (treeless upland heather and dark crags above `~400–450 m`).
  - `dinaric-balkan-karst`: `1,750 m` (lower coastal Velebit scrub).
  - `high-atlas`: `0 m` continuous mountain forest (restricting trees to low-slope valley oases).
  - Smooth latitude-based European fallback everywhere else (`~2,150 m` at `44°N` tapering to `~600 m` at `65°N`).
- **Hard slope culling:** `sin_slope <= 0.53` (`~32°`) retains full density; `0.53..0.67` (`32°..42°`) applies deterministic density + height taper; `> 0.67` (`~42°`) spawns **0 trees**.
- **Krummholz dwarf-pine transform:** Inside the timberline-to-krummholz elevation band, smoothly taper tree height (`1.0 -> 0.14`, producing `2–4 m` dark-olive low-sprawling *Pinus mugo* scrub), widen crown aspect ratio, and apply consistent culling across all `ForestStreamer` near, mid, and far rings (zero pop between rings).

### 2. Five Procedural ADR-0015 Faceted 3D Rock Meshes (`AlpineOutcropMeshes.cs`)

Generate five sharp, angular, non-blobby procedural rock meshes (`~60–140` triangles each) with crisp dihedral bevel normals and vertex `COLOR` channels (`R` = facet cavity/crevice AO, `G` = upward ledge mask for snow/lichen, `B` = per-facet tonal variation):

1. `CliffButtress` (`8–18 m`): vertical/diagonal jagged dihedral cliff rib embedded `45%` into steep bare rock (`sin_slope > 0.52`), protruding `2–6 m` normal to steep walls to break smooth `25 m` silhouettes, visible out to `2.8–3.5 km`.
2. `RidgeTooth` (`5–11 m`): sharp sawtooth spire / arête tooth anchored onto high-convexity bare rocky ridge crests and peaks.
3. `StratifiedLedge` (`7–15 m`): angular horizontally stepped calcareous slab/buttress favored in Dolomites, Northern Calcareous Alps, Pyrenees, and Dinaric Karst.
4. `TalusBoulder` (`1.5–4.5 m`): blocky angular scree boulders scattered densely across concave cliff-base talus aprons (`18–36°`), fading `1.3–1.9 km`.
5. `MoorCrag` (`3–7 m`): dark angular volcanic/granitic outcrop emerging on steep rocky Scottish Highland and sub-alpine heather slopes.

### 3. Zero-Alloc `AlpineOutcropStreamer.cs` & Upgraded `ground_clutter_rock.gdshader`

- **Streaming & budgets:** Mirror `GroundClutterRing`'s cached-cell worker pipeline with fast lowland skip (`0.00 ms` on London/Normandy). Instance caps: `MaxButtresses = 2,800`, `MaxCrags/Ledges = 2,200`, `MaxBoulders = 4,000`, scaled cleanly by `GraphicsQuality` (reduced/off on `Low`, full on `High`/`Ultra`; optional shadow casting on `CliffButtress`/`RidgeTooth` `< 1.2 km` on `Ultra` within `<= +0.15 ms`).
- **Lifecycle wiring:** Minimal clean attach/focus/dispose hooks in `Main` (`Main.cs` / `Main.World.cs`) and `MultiplayerMain.cs`, plus optional `WorldDrawOrder` constant (`WorldDrawOrder.Terrain - 2`).
- **Shader (`game/assets/shaders/ground_clutter_rock.gdshader`):**
  - Consume regional lithology linear albedo (`INSTANCE_CUSTOM.rgb` matching [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md)'s 10-range palette) and fade/archetype parameters (`INSTANCE_CUSTOM.a`).
  - Shade with directional rock lighting, vertex cavity AO (`COLOR.r`), procedural world-space micro-grain & roughness (`0.78–0.92`, darkening and glossing in rain via `ground_weather`), realistic snow retention strictly on upward ledges (`COLOR.g` + `NORMAL.y > 0.72` respecting `ground_weather_levels`), `direct_sun` cloud shadows, and `atmo_fog_lit` atmospheric perspective so 3D crags and boulders fuse seamlessly into the underlying cliff faces.

## Plan

1. [x] Implement engine-free `AlpineTreelineModel.cs`, `AlpineOutcropModel.cs`, and unit + zero-alloc tests (`AlpineTreelineModelTests.cs`, `AlpineOutcropModelTests.cs`).
2. [x] Implement `ForestStreamer.Alpine.cs` and wire minimal zero-net-growth slope/treeline/krummholz hooks into `ForestStreamer.cs` across all forest rings.
3. [x] Implement procedural faceted rock mesh generator (`AlpineOutcropMeshes.cs`) and cached-cell worker streamer (`AlpineOutcropStreamer.cs`) with flat/`--globe` support and airfield/road/rail/landmark/water exclusions.
4. [x] Upgrade `game/assets/shaders/ground_clutter_rock.gdshader` (opaque Early-Z, vertex shrink fade, shared BC7/BC5 rock atlas + view-space normals, `MODEL_NORMAL_MATRIX`, lithology `INSTANCE_CUSTOM`, terrain-normal wall self-shadowing, cavity AO, upward-ledge snow, `direct_sun`, `atmo_fog_lit`) and wire lifecycle hooks in `Main` and `MultiplayerMain` (`WorldDrawOrder.AlpineOutcrop = Terrain - 2`).
5. [x] Run unit tests, build, license, and file-size checks, then reimport and visually inspect panoramic & close-range (`~800 m`) High Tatras, Dolomites, Lysefjord, Trollveggen, Scotland Glencoe, and Tyrol Nordkette captures before/after (`14/14` verified clean).

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

- **Visual gates:** Zero full-height trees on `> 42°` cliff faces or treeless Scottish summits; visible dark-olive *krummholz* transition belt on High Tatras and Nordkette; crisp angular 3D cliff buttresses, ridge teeth, stratified ledges, and talus boulders blending seamlessly into mountain walls without floating, popping, or intersecting airfields/roads.
- **Performance & hygiene:** `AllocationProbe.MinAllocatedBytes == 0`, `ForestStreamer.cs` zero net line growth, `0.00 ms` GPU/CPU overhead on flat lowlands, and `<= +0.35 ms` `High` / `<= +0.55 ms` `Ultra` mountain delta.

## Risks and decisions

- **Seamless terrain blending:** Outcrop colours come from the same 10-range linear lithology palette as [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md) and embed `45%` into the cliff face along the surface normal so bases never detach on `LOD 0/1` geomorphing transitions.
- **Shadow cost on `Ultra`:** Optional shadow casting on `CliffButtress`/`RidgeTooth` is strictly distance-gated (`< 1.2 km`, `Ultra` only) and dropped automatically if GPU delta exceeds `0.15 ms`.

## Remaining work

- None.

## Changelog

- 2026-12-30 — done — Implemented engine-free `0 B` `AlpineTreelineModel` + `ForestStreamer.Alpine.cs` (hard `> 42°` cliff cull, 10-range/latitude timberline & *krummholz* belt across Near/Mid/Roadside/Canopy rings, `ForestStreamer.cs` net `0` lines), `AlpineOutcropModel` + `AlpineOutcropMeshes` (5 ADR-0015 faceted meshes, CW `cull_back`, deep roots) + `AlpineOutcropStreamer` (cached-RID `MultimeshSetBuffer`, shared `TerrainWorld` BC7/BC5 rock atlas & `MountainLithologyCatalog`, flat-lowland fast skip, strict airfield/road/precinct/water/surviving-forest exclusions, `WorldDrawOrder.AlpineOutcrop = Terrain - 2`, `Main`/`MultiplayerMain` hooks), and upgraded Early-Z `ground_clutter_rock.gdshader` (`MODEL_NORMAL_MATRIX`, triplanar BC5 normals, 23-bit packed terrain-normal wall self-shadowing, `ground_weather` snowline parity, `GroundClutterRing` backward compatibility). Verified `14/14` panoramic + close-range (`~800 m`) views, `0` crashes, 4K `High 4.38 ms` / `Ultra 9.22 ms`, `--only alloc 213.0 B/f` (`0` GCs), and `check_file_sizes.py` OK.
- 2026-12-30 — initial draft — Spec 0167 created under accepted [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md).
