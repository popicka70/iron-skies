# 0015 — View range grows with altitude

**Status:** active
**Updated:** 2026-12-08
**Area:** terrain, rendering, streaming

## Goal

The horizon must read as a real European landscape from altitude: mountain ranges
80–100 km away are visible as simplified but correctly placed silhouettes, and the
visible range grows with the camera altitude instead of ending at the 10 km near
chunks. Low-level flight keeps its current look and frame time.

Done means:

- One camera-centred far mesh, sampled from the real height stack (no global −50 m
  drop), replaces the single ~200 × 200 continental base mesh.
- The far mesh is seam-free against the 1 km near chunks, applies earth curvature
  (≈785 m at 100 km) and fades into aerial perspective rather than ending at a hard
  edge.
- Outer range and fog follow altitude (100 km at 0–500 m AGL, 125 km at 3,000 m,
  150 km at 6,000 m+); the camera far plane follows while cockpit depth precision
  stays inside the documented bound.
- Matched captures prove the Alps from Munich, Monte Rosa from the Po plain, the
  Pyrenees from south of Toulouse and an unchanged Normandy coast at low level.
- Low-level Normandy frame time is within 10 % of the legacy base-mesh build.

## Current state

Baseline (main before this branch): `TerrainWorld.cs` builds 1 km chunks only inside
`NearRadiusMeters = 10_000` (LOD steps 25–200 m) and covers everything beyond with
one `TerrainBase` mesh of roughly 200 × 200 quads. On the 4,000 km Europe map that
is a 20 km step, and the mesh is lowered 50 m and discarded inside a 7.5 km cutout.
Mountains further than ~10 km are therefore flattened away. A
`MountainPatchManager` streams 50 m mountain patches within 75 km and the height
stack has 30/90 m tiles plus 250 m and 500 m continental layers, but none of that
resolution reached the far mesh. `Main.cs` uses a fixed 120 km far plane, a 0.000035
exponential fog and no altitude dependence.

Implemented state on this branch:

- `game/scripts/World/FarTerrainLod.cs` — one camera-centred polar grid from 7 km to
  the altitude range. 256 shared angular columns (seam-free), radial spacing ≈500 m
  (7–25 km), 1.5 km (25–60 km) and 2.5 km+ (60–150 km). Height sampling is spread
  over frames (2,048 vertices/frame) from `TerrainWorld`'s composed map; positions,
  normals and the `ArrayMesh` are built on one background thread. Inner skirt plus an
  8 m inner bias under the 10 km near chunks.
- `game/assets/shaders/terrain.gdshader` / `water_plane.gdshader` — earth curvature
  `drop = d²/2R` relative to the camera (785 m at 100 km), ramped in over 8–16 km so
  the near field stays flat; the sea plane is subdivided 128 × 128.
- `game/scripts/Main.cs` — altitude bands 100 km at ≤500 m AGL, 125 km at 3,000 m,
  150 km at 6,000 m; depth fog + aerial perspective; far plane
  `max(120 km, outer + 15 km)`; telemetry fields `viewOuterKm`, `farPlaneKm`,
  `farVerts`, `farTris`, `farSampleMs`, `farBuildMs`, `farMb`, `farRebuilds`.
  `--heading` sets the spawn heading; `--legacy-far` reproduces the old base mesh
  and exponential fog for matched captures; `--no-fullscreen` renders evidence at
  the requested `--resolution` without touching the saved user setting.
- `game/scripts/World/ViewRangeController.cs` — the altitude/weather range logic
  (both altitude curves, Koschmieder fog, far plane, `[view]` log) shared by
  `Main.cs` and the multiplayer `MultiplayerMain.cs` client, so the MP client gets
  the same far terrain, outer band and haze (it no longer uses the legacy
  exponential fog / fixed 120 km far plane).
- `tools/view_range_review.gd` — static evidence camera in the floating-origin frame.
- `docs/media/view-range/*-compare.jpg` — matched before/after captures.

Measured far mesh: 19,968 vertices / 39,424 triangles / 0.91 MB at 100 km;
22,784 / 45,056 / 1.04 MB at 125 km; 24,064 / 47,616 / 1.10 MB at 150 km. Sampling
31.9–41.3 ms spread over 10–12 frames (≤3.4 ms/frame); mesh build 4.4–6.1 ms on the
worker. One draw call replaces the base mesh (low-level draw calls 1,462 → 1,458).

## Requirements and constraints

- Sample the far field from the same height source as the near chunks
  (`TerrainWorld._map`: streamed 30/90 m tiles, 50 m mountain patches, 250/500 m and
  local layers). Do not invent a second height stack and do not lower the far field
  globally.
- One mesh, camera-centred, 7 km inner radius (under the 10 km near chunks) to the
  altitude-dependent outer radius. Variable radial spacing: ~500 m inner,
  ~1.5 km mid, ≥2.5 km outer; 256 angular segments. Shared rows make the rings
  seam-free; an inner skirt and a small inner bias hide the near-chunk overlap.
- Earth curvature is a vertex-shader displacement, `drop = d²/2R` relative to the
  camera with a short ramp so the un-curved 10 km near field does not sink. The
  sea plane is subdivided and curved by the same rule, otherwise lowland beyond
  ~30 km would disappear under a flat sea sheet.
- Stream: height sampling is spread over frames (bounded samples per frame) and
  mesh/normal construction runs on one background thread. Bounded memory
  (≈1 MB mesh, one mesh resident), zero steady-state per-frame allocations.
- Altitude bands: 100 km at ≤500 m AGL, 125 km at 3,000 m, 150 km at 6,000 m, linear
  between. The brief's 40 km low band was illustrative; the Zugspitze is 92 km from
  Munich and the owner asked for 80–100 km mountains from low level too, so the low
  band starts at 100 km. Denser low-altitude haze keeps the near field unchanged.
  Render to 150 km, not the 276 km geometric horizon: at that distance the
  fog/aerial perspective is effectively opaque, so more geometry buys nothing.
- Camera far plane = max(120 km, outer range + 15 km), i.e. 165 km at 6,000 m; near
  plane stays 0.05 m in the cockpit and 1 m outside. Keep far/near ≤ ~3.3×10⁶ and
  re-run `tools/cockpit_smoke_test.sh` plus a 6,000 m cockpit capture.
- Physics, determinism, multiplayer ground queries and package contents are
  untouched. No new data, so no licence or size change.
- For steps 1–6, do not modify the water lane files (`WaterwayData.cs`, `WaterwayStreamer.cs`,
  `tools/mapgen/*water*`, spec 0014), `OsmDetail.cs` tree code or structures code.

## Plan

1. [x] Write this spec, add it to the spec index and record the diagnosed current
   state.
2. [x] Replace the base mesh with the far LOD: `FarTerrainLod.cs`, TerrainWorld
   integration, curvature in the terrain and sea shaders, inner skirt/bias,
   incremental sampling + background meshing, diagnostics and telemetry.
3. [x] Altitude-dependent view range: range mapping, depth fog + aerial
   perspective, camera far plane, cockpit depth check.
4. [x] Evidence: matched before/after captures at 500/3,000/6,000 m AGL (Alps,
   Monte Rosa, Pyrenees) and the Normandy low-level regression, render-perf
   comparison, memory numbers.
5. [x] Update the architecture docs, AGENTS current state and the remaining work.
6. [x] Weather-preset visibility hook (remaining work 3 + 1): optional `visibilityKm`
   (meteorological visibility, 5 % contrast) + `hazeTopM` (haze-layer top) per preset
   (loader + finite/positive validation, the `WeatherVisibility` Koschmieder helper in
   the engine-free core). `UpdateViewRange` derives the depth-fog density (sigma = 3.912/V,
   thinned exponentially above the haze top with a 1,500 m scale height) and the far-mesh
   outer band (min of the clear-weather altitude range and 1.5x the effective visibility,
   up to **200 km** in clear air at altitude) from the visibility. `--visibility <km>`
   overrides it; the `TypeWeather` message carries the visibility (two extra doubles, old
   layouts still parse) so multiplayer clients derive the same value. An absent visibility
   key keeps the altitude-only curve and today's fog bit-identical. Logged per change:
   `[view] preset=... visibility=... km fog=... outer=... km agl=...`.
7. [ ] Visual acceptance not met: smooth London-altitude terrain, city and water
   transitions; compare the same views over London, Paris and the Normandy bocage.
   `--lod-debug` colours the 25/50/100/200 m meshes green/yellow/orange/red, the polar
   mesh violet, the sea cyan and the near river blue. At London, 2,743 m MSL,
   heading 270, chase, 10 s, pixel (60, 344) in the 1,200 px capture was
   RGB (195, 192, 175); the tint changed it to (134, 165, 230), identifying
   the mapped river surface, not a missing terrain chunk.
   `--lod-debug-ortho`, `--lod-debug-photo` and `--lod-debug-canopy` isolate
   the imagery blend, unlit photograph and canopy coverage respectively.
   The bright west-facing smears also appear in the unlit photograph and with
   clouds disabled. The near chunks and the polar mesh both sample the same
   535 px (120 m) Sentinel-2 tile there; the smears are not a separate mid
   texture. The real detail band is the change in overlays over that photo.
   Use five 30 m tiles from the same S2GM quarter/exposure curve around the
   review locations; no height, water or structures bundles need rebuilding.
   The replacement textures add 6.04 MiB to the optional local bundle.
   The [72-view review](../media/terrain/lod-transitions/README.md) shows a
   sharper middle distance and no apparent missing-terrain wedge, but visible
   building-to-photo transitions and angular quay edges remain. The uncapped
   +5% gate failed in both London cameras and in Paris chase.
8. [x] Fill missing near-terrain coverage over London and the Thames estuary.
   The terrain tint left the grey patch uncoloured; removing the sea plane and,
   separately, the mapped-river underlay did not remove it. At the 55 s estuary
   capture, uploading all nine imagery cells did not help. Instead, the old
   eight-build cap per 0.75 s refresh spent its quota on stale chunks ahead of
   missing chunks. Behind the moving far-mesh inner edge this exposed the sky
   background. Prioritize missing chunks and drain the queue on the shared
   per-frame budget. Keep old meshes visible while refreshing their heights.
9. [x] Bound the streamed atlas to 60 m when sharper imagery is available.
   The same material covers the 3–15 km band across the near/polar geometry
   handoff: around the review spawns it samples London cells `(31,26)` /
   `(31,27)` and Paris cell `(34,31)`. Those were 120 m stock; with the optional
   tiles they sample 60 m. The estuary still crosses into stock 120 m cells.
   There is no extra shader pass or sharpening filter.

### Owner play-test round 2

At the same 55 s estuary tick, a terrain LOD tint replaced 6,978 of 7,005
exact-grey pixels in the left-side test region with the 200 m near-mesh tint
after prioritizing coverage. In a fixed crop of the 90 s London chase image,
the exact-grey pixel count fell from 13,545 to zero. The sea-plane, terrain
correction-mask and river-underlay ablations each left the hole intact. The
staircase in the remaining **water outline** is distinct and is not a
missing-ground patch.

For the London/Paris visual review, use the [five existing 30 m inputs](../media/terrain/lod-transitions/README.md#optional-30-m-ortho-upgrade)
in a local overlay only. The five files add 6.04 MiB over stock. The same 12 km
source crops show mean absolute horizontal luma steps (8-bit levels) of
**1.75 / 3.39 / 4.50 / 8.75** in London and **1.43 / 2.85 / 3.45 / 8.17**
in Paris (stock 120 m, 120 m unsharp mask, 30 m resampled to 60 m, native 30 m,
all displayed on the same pixel grid). Mean absolute error to the native photo
fell from 11.72 to 6.23 in London and 10.28 to 6.11 in Paris with the 60 m
resample; sharpening the stock photo only reduced it to 11.34 and 10.10. Fine
imagery improves real texture rather than adding noise or emphasizing existing
smears. Runtime resampling keeps the optional data format and single atlas bind.

Reviewed 24 matched autopilot pairs over London, the Thames estuary, Paris
and Normandy at 1,000 / 2,400 / 4,000 m MSL, with chase and cockpit cameras.
The foreground hole is gone on the 90 s London route and on the eastbound
estuary crossing (including the separate 2,425 m captures at 30/55/80 s).
The sharpest visible changes are the Thames-side texture in London and the
field boundaries in Normandy; in Paris the park and riverside edges sharpen
but the bright roofs remain. The cockpit hides much of the near handoff,
and stock 120 m cells remain soft. The estuary still has a stepped shoreline
and visible water-colour transitions. At 2,400 m, matched spot checks found
no missing ground along the Seine meanders at Rouen, the developed Rhine
banks at Köln, the Staines reservoirs, or the still-angular Dover coast.

Six round-three river replays retain the Tower Bridge quays and dock openings,
the continuous Orne canal, the Saint-Quentin canal and wetland outline, the
low-contrast Loire bars, and the thin Loire/Seine bends in the distant cockpit
views. The images are not pixel-identical; no water code or packs changed.
Local evidence: `~/.cache/iron-skies/grey-fix/` (`matrix-*.jpg`, `perf-*.jpg`,
`river-*.jpg`, and individual images and run logs under `baseline-stock/`
and `after-hi/`).

The London spawn on stock 120 m took 42 ms to prepare and 139 ms to bind
(7.4 MiB RGB, 9.8 MiB with mips). With the same optional tiles, native and
capped builds took 924 and 333 ms to prepare, 8,728 and 8,575 ms from request to
bind, and 117.5 and 29.4 MiB RGB (156.7 and 39.2 MiB with mips), respectively.
These are CPU image payloads, not driver allocations. Spawn handoff includes
prewarming the world and is not an 8 s in-flight frame stall. On the matched
2,400 m estuary crossing, the next ring took 38 ms to prepare and 59 ms to
bind on stock, versus 327 ms and 367 ms capped, both with full coverage
(`0x1FF`). The separate 2,425 m capped replay took 318 ms and 357 ms.

The 20 structure bounds intersect 485 distinct 64,080 m ortho cells, of which
38 already have imagery at least as fine as 60 m, 402 have coarser imagery and
45 have no local file. For the 447 potential replacements/additions, five 60 m
JPEG Q90 re-encodes estimate **184 MiB of new files / 155 MiB net growth**; the
30 m source files imply 579 MiB / 551 MiB net at the same tile count. These are
projections, not measured regional bundles; water-only cells can be excluded.
For rollout, deduplicate the region bounds on the ortho grid, keep existing
60 m-or-finer files, filter land/coverage, dry-run `tools/build_ortho_batch.py
--source s2gm --quarter 2024/Q3 --resolution 60 --dry-run --tile X,Y …`, build to scratch
and check with `tools/check_ortho_tiles.py` before staging optional data. No
rollout data was built or installed into the shared terrain. Native 30 m
beyond this atlas would need a separate paged/BCn or ETC2 design with verified
seams, mip chains and GPU residency; compression on the whole stitched atlas
does not remove decode/upscale churn.

Frame-time gate: eight 1,152×648 Forward+ views at 2,400 m MSL, with VSync
disabled and autopilot on. Each entry is the median of the last five Godot
`--print-fps` reports before the 18 s screenshot (stock → final with optional
imagery). The worst measured delta was **+2.44%**, under the +5% threshold.

| Site | Chase, ms | Cockpit, ms |
| --- | ---: | ---: |
| London | 3.59 → 3.66 | 3.55 → 3.63 |
| Thames estuary | 1.06 → 1.08 | 1.23 → 1.26 |
| Paris | 3.21 → 3.24 | 3.25 → 3.25 |
| Normandy | 0.92 → 0.94 | 1.08 → 1.07 |

Round 2 gates: solution and game builds, 699 .NET tests, 444 Python tests,
licence audit, five-tile ortho audit, takeoff 612 m / `CA807B7A96EA1777`,
mission `landed=1`, and `./tools/net_smoke_test.sh 7961`.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 612 m
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
./tools/net_smoke_test.sh 7871
```

Matched captures (GPU lock, 1280×720, downscale before looking):

```bash
flock /tmp/iron-skies-gpu.lock \
  godot --path game --resolution 1280x720 \
    --script tools/view_range_review.gd -- \
    --theatre europe-1944 --air-start --bandits 0 --wingmen 0 \
    --spawn-east <e> --spawn-north <n> --altitude <msl> --heading <az> \
    --no-hud --no-fullscreen --legacy-far \
    --review <before.png> <e> <n> <msl> <az> <pitch> 60
```

Remove `--legacy-far` for the after capture. Sites: west of Munich
(884017, −20180) at 1,020 m MSL (493 m AGL) → Zugspitze bearing 199°; Munich
(892017, −20180) at 3,520 / 6,520 m MSL (3,003 / 6,003 m AGL); Turin
(649724, −408613) at 3,250 m MSL (3,001 m AGL) → Monte Rosa bearing 351°; south of
Toulouse (167178, −647669) at 3,150 m MSL (2,908 m AGL) → Pyrenees bearing 208°;
Normandy airfield (5572, −13158) at 350 m MSL (264 m AGL). Visible ridges:
Zugspitze 92 km, Monte Rosa 102 km, Aneto/Pyrenees ~100 km. The after captures show
the Alps/Pyrenees as snow-flecked blue-grey ridge lines; the matched before
captures show a flat hazy plain.

Measured gates on this branch:

- `dotnet test` — 460 passed / 0 failed.
- `dotnet build game/IronSkies.Game.csproj` — 0 warnings, 0 errors.
- `--takeoff-test` — `success at 686 m (22s, 58.8 m/s)`, hash `A0E1D7AC00984729`.
- `--mission-test` — `complete=True failed=False objective0=3/3 landed=1`.
- `./tools/net_smoke_test.sh 7871` — passed, 2 clients, 30 Hz snapshots.
- `python3 tools/check_licenses.py` — all assets registered.
- `tools/cockpit_smoke_test.sh` — passed; a 6,000 m cockpit capture at a 165 km far
  plane wrote a 537 KB screenshot with zero `create_frustum_points` errors.

Frame time (`--disable-vsync --max-fps 0`, 1280×720, same camera):

```bash
python3 tools/check_render_perf.py --baseline-dir <before> --max-regression-pct 10 \
  <after>/normandy-low.log <after>/alps-6000.log
```

- Normandy low level: before 1.52 ms / 638 fps, after 1.39 ms / 677 fps,
  **−8.55 %** (budget ≤10 %); draws 1,462 → 1,458, primitives 706,935 → 675,090,
  video memory 1,553.1 → 1,554.4 MB.
- Alps 6,000 m: before 1.19 ms / 798 fps, after 1.19 ms / 778 fps, **0.00 %**;
  draws 239 both, primitives 1.17 M → 1.14 M, video memory 1,943.9 → 1,944.9 MB.
- A previous matched run on the same branch measured −1.35 % low and +9.62 % high:
  run-to-run noise on this box is comparable to the far-field cost, and every run
  stays inside the 10 % budget.

Telemetry carries `viewOuterKm`, `farPlaneKm`, `farVerts`, `farTris`,
`farSampleMs`, `farBuildMs`, `farMb`, `farRebuilds` and `agl`.

## Risks and decisions

- **One polar mesh, not three independent LOD rings.** Three rings need stitching or
  skirts at every ring boundary; one camera-centred polar grid with variable radial
  spacing and 256 shared angular columns is seam-free by construction and costs one
  draw call. Chosen for correctness and simplicity; radial density is tuned per band.
- **Sample from `_map`, not directly from the 90/250/500 m layers.** It guarantees the
  far field matches the near chunks (same patches, 30 m tiles and water carving) and
  reuses the existing ortho insets, whose resolution already matches (detail ortho at
  30 m inside 192 km, the 500 m continental ortho beyond). Sampling runs on the game
  thread because the streamed tile set and patch layer list are main-thread state;
  sampling is spread over frames and only mesh construction runs on the worker.
- **Curvature in the vertex shader, not baked into the mesh.** It follows the camera
  without rebuilding; the sea plane is subdivided so its curvature is not a 4-corner
  approximation.
- **Fog: Godot depth fog + aerial perspective.** Exponential fog cannot be both clear
  at 10 km and opaque at 150 km. Depth fog starts at 30 % of the outer range, so the
  near field keeps its current clarity and the far mesh fades into sky radiance.
- **Render to 150 km, not the horizon.** At 6,000 m the geometric horizon is 276 km;
  fog at 150 km is already effectively opaque and the geometry/memory budget is
  better spent on near detail. Documented here rather than silently clipping.
- **Low band 100 km, not 40 km.** The brief's numbers were illustrative. A 40 km
  low-level range would leave the 92 km Zugspitze outside the mesh exactly in the
  "500 m" proof and fail the owner's 80–100 km request at low level. The 100 km
  band is hazed by the depth-fog band (begin 55 km, curve exponent 2), so the
  Normandy near field is unchanged (matched capture; −8.55 % and −1.35 % frame
  time in two runs).

## Remaining work

1. [x] Sharper far mountain ridgelines (`TerrainLodMath.ClipmapHalfCells` 48 → 72,
   morph 44–68 steps, `ParentSampleMinSteps` 42): extends 800 m Ring 1 to 57.6 km and
   1,600 m Ring 2 to 115.2 km (so Zugspitze 92 km, Aneto 100 km, and Monte Rosa 102 km
   sit on 1,600 m posts instead of 3,200 m; 66,384 verts / 129,384 tris / 5.03 MB flat,
   7.42 MB `--globe`; flat Alps `frame p50` +0.024 ms, `render-gpu p50` +0.031 ms;
   `--globe` Alps `frame p50` +0.088 ms, `render-gpu p50` +0.116 ms, both ≤ +0.15 ms with
   inland >25 m `GlobeSea` quad culling; `--globe-terrain-check` 0.122 mm edges,
   50,184/50,184 land/sea grid; matched captures in `docs/media/view-range/ridgelines/`).
2. [ ] Optional: terrain-cast the far silhouette into a horizon impostor when the far
   plane is reduced for performance modes.
3. [x] Weather-preset hook (done, step 6): haze density and the far-mesh outer band are
   data (the preset `visibilityKm` + `hazeTopM`), not an altitude curve. Koschmieder
   sigma = 3.912/V, thinned above the haze top; outer = min(clear-weather range, 1.5x the
   effective visibility) up to 200 km. An absent visibility key keeps the altitude-only
   curve bit-identical.
4. [x] Mixed-ring spawn prewarm & decode latency: eliminated redundant coarse-layer
   queries inside `blend == 1.0` interiors (`CompositeTerrain`, `MountainPatchManager`,
   `TiledDetailTerrain`), replaced `GeodeticTerrain`/`TiledDetailTerrain` hot-path mutexes
   with `ReaderWriterLockSlim`, removed `MemoryStream` double-buffers in `.r16`/tile reads,
   parallelized `FarTerrainLod.Prewarm`, `TerrainWorld.Prewarm` near chunks (with 5×
   finite-difference height reuse), `TiledDetailTerrain` immediate height + 3×3 JPEG
   decode, `GeodeticImagery` page decode, and `ProjectGlobeLand`, and collected completed
   detail ortho at prewarm/handoff (`[far] prewarm` flat Alps 915.5 → 263.4 ms, Pyrenees
   1,177.9 → 214.4 ms, `--globe` Alps 1,180.5 → 558.7 ms, `alps-1944` 284.4 → 152.8 ms;
   London 3×3 mixed-ring ortho latency 11,501 → 442 ms).

## Changelog

- 2026-12-03 — spec written — diagnosed the 10 km near radius/20 km base mesh.
- 2026-12-03 — far LOD implemented — polar mesh, curvature, incremental sampling,
  background meshing; 0.91–1.10 MB, one draw call.
- 2026-12-03 — altitude range + fog — 100/125/150 km AGL, depth fog with aerial
  perspective, far plane to 165 km; low-level perf −8.55 % / −1.35 % (two runs),
  high-altitude 0.00 % / +9.62 %.
- 2026-12-03 — evidence and docs — matched captures in `docs/media/view-range/`,
  review camera, architecture/AGENTS updates; all gates re-run.
- 2026-12-03 — weather visibility (remaining work 3 + 1) — optional per-preset
  `visibilityKm` + `hazeTopM` (Koschmieder, haze thinning) drive the fog density and the
  far-mesh outer band (up to 200 km clear at altitude); `--visibility` override; the
  weather message carries the visibility (old layouts parse). Absent key = altitude curve
  bit-identical. 485 tests; takeoff 634 m; mission landed=1; calm outer 100 km / stormy
  30 km; 200 km at 6,000 m AGL in calm.
- 2026-12-03 — multiplayer client (this branch) — the MP client reuses the extracted
  `ViewRangeController` (game/scripts/World/ViewRangeController.cs): camera-centred far
  LOD, altitude/weather outer band, far plane and depth haze now follow the local
  aircraft and the received preset instead of the fixed 120 km far plane and legacy
  0.000035 exponential fog. The `[view]` line is logged after the weather message
  (stormy: visibility 9 km / outer 30 km; calm: 80 km / 118 km at 1,500 m AGL). The SP
  `[view]` log is bit-identical before/after the refactor (calm/stormy/6,000 m).
  529 tests; takeoff 634 m; mission landed=1; net smoke 2 clients.
- 2026-12-04 — `031912c`, `d7083c3`, `fa20c76` — identified the London wedge as
  river glint, not terrain; preserved near water colour and antialiased natural
  banks; widened the building handoff to 4–6 km with complementary dithering.
- 2026-12-04 — London ortho follow-up — partial imagery rings retain ready cells
  and feather to the coarser imagery, with anisotropic filtering. The takeoff
  run bound a 7/9 ring (`0x1FC`), finished at 612 m with hash
  `CA807B7A96EA1777`; mission landed=1 and two-client smoke passed.
- 2026-12-04 — `547776d` — mixed 30/120 m edges feather the fine-side mip
  footprint without an additional texture sample. London accepted two 30 m and
  seven 120 m tiles in its ring. Source crops establish the case for the optional
  30 m set.
- 2026-12-04 — `c932510`, `65f757f`, `2dc6da5` — confirmed the 30 m benefit in
  engine. Close bank views show softer natural Thames edges, but angular quays
  remain. The uncapped +5% gate failed in three of six views (worst +6.61%).
  See the [LOD review](../media/terrain/lod-transitions/README.md).
- 2026-12-04 — matrix evidence — completed 18 review sheets at 1,000, 2,743
  and 4,000 m, with 72 baseline/final pairs. A resized timing window was
  excluded and replaced at 1280×720; the gate result is unchanged.
- 2026-12-04 — `370f444`, `a9dca60` — reproduce the grey ground as missing near
  chunks rather than water shading; prioritize coverage and cap the optional
  sharper imagery ring at 60 m.
- 2026-12-05 — round 2 acceptance — review 24 matched altitude/camera pairs,
  four water-area spot checks and six river replays. Worst steady frame-time
  delta at 2,400 m: +2.44%; takeoff, mission and multiplayer gates pass.
- 2026-12-07 — `e31b07b2` — low-sun atmospheric sky and fog coupling (`SkyAtmosphereModel`
  + `sky_atmosphere.gdshader`): Kasten–Young optical air-mass curve drives warm golden/dawn
  Rayleigh–Mie horizon, solar disc/corona, directional light colour/energy, depth-fog tint,
  water/cloud reflections and IBL below 24° solar elevation while keeping midday (≥ 24°)
  bit-identical (`ProceduralSkyMaterial`, 42° sky-band CIE76 ΔE mean 0.18, p95 0.73 ≤ 2.0).
- 2026-12-07 — `5ec21071`, `b063b681`, `f20ab3d0` — visual polish pass 1:
  (1) Held the exact azimuthal horizon sky (+ low-sun Mie glow) across the Earth-curvature
  dip in `sky_atmosphere.gdshader` (`EYEDIR.y` 0..−0.06) and matched `ProceduralSkyMaterial`
  `GroundHorizonColor` to `skyHorizon` (`GroundCurve = 0.65`, upper sky unchanged), removing
  the curved sea-horizon grey skirt in flat and `--globe` modes at noon and low sun;
  (2) Replaced `Cloudscape` `Sprite3D` with a shared `QuadMesh` + `cloud_billboard.gdshader`
  and `CloudLightingModel` adding dual-lobe Henyey–Greenstein forward scattering, thin-edge
  silver lining, and azimuthal low-sun sky ambient (dawn/dusk backlit cloud floor 117.1 →
  138.5 / peak 210.6 → 245.5; midday fixed-pose cloud-pixel mean ΔE = 1.56 ≤ 2.0; Normandy
  dawn frame p50 −0.220 ms);
  (3) Added axis-aligned mip + distance fading and large-scale ALG wear lanes / repair bays
  to `airfield.gdshader` (`AirfieldPspFadeModel`; 50 m waffle row-diff 3.33 → 0.41, −88%;
  16 px macro variation 4.53 → 7.06, +56%; airfield ground frame p50 +0.036 ms).
- 2026-12-08 — sharper far ridgelines & spawn prewarm (remaining work 1 + 4) — raised
  `TerrainLodMath.ClipmapHalfCells` 48 → 72 (`ParentSampleMinSteps = 42`, morph 44–68
  steps; 66,384 verts / 129,384 tris / 5.03 MB flat, 7.42 MB `--globe`) so 80–115 km
  Alpine/Pyrenees horizons sample 1,600 m posts (2× finer), plus >25 m inland `GlobeSea`
  quad culling; parallelized `FarTerrainLod.Prewarm`, `TerrainWorld.Prewarm` (5× finite-diff
  reuse), `TiledDetailTerrain` height+JPEG decode, `GeodeticImagery`, and `ProjectGlobeLand`,
  added `blend == 1.0` interior early-outs, zero-copy `.r16`/tile decompression, and
  `ReaderWriterLockSlim` read-mostly caches (`[far] prewarm` flat Alps 915.5 → 263.4 ms,
  Pyrenees 1,177.9 → 214.4 ms, `--globe` Alps 1,180.5 → 558.7 ms; London 3×3 mixed-ring
  ortho latency 11,501 → 442 ms; 3-run median `frame p50` / `render-gpu p50` deltas
  +0.024 / +0.031 ms flat Alps and +0.088 / +0.116 ms `--globe` Alps; matched 1280×720
  before/after JPEGs in `docs/media/view-range/ridgelines/`).
