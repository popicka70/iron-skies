# 0015 — View range grows with altitude

**Status:** active
**Updated:** 2026-12-03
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
- Outer range and fog follow altitude (≈40 km at 0–500 m AGL, 100 km at 3,000 m,
  150 km at 6,000 m+); the camera far plane follows while cockpit depth precision
  stays inside the documented bound.
- Matched captures prove the Alps from Munich, Monte Rosa from the Po plain, the
  Pyrenees from Toulouse and an unchanged Normandy coast at low level.
- Low-level Normandy frame time is within 10 % of the legacy base-mesh build.

## Current state

`game/scripts/World/TerrainWorld.cs` builds 1 km chunks only inside
`NearRadiusMeters = 10_000` (LOD steps 25–200 m) and covers everything beyond with
one `TerrainBase` mesh of roughly 200 × 200 quads. On the 4,000 km Europe map that
is a 20 km step, and the mesh is lowered 50 m (line ~116) and discarded inside a
7.5 km cutout. Mountains further than ~10 km are therefore flattened away. A
`MountainPatchManager` streams 50 m mountain patches within 75 km and the height
stack has 30/90 m tiles plus 250 m and 500 m continental layers, but none of that
resolution reached the far mesh.

`game/scripts/Main.cs` uses a 120 km far plane (`MaxViewDistance`), a 0.000035
exponential fog and a fixed environment; there is no altitude dependence. The
geometric horizon is 80 km at 500 m, 196 km at 3,000 m and 276 km at 6,000 m, so the
current far plane and fog hide the ranges the owner asked for.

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
- Altitude bands: 40 km at ≤500 m AGL, 100 km at 3,000 m, 150 km at 6,000 m, linear
  between. Render to 150 km, not the 276 km geometric horizon: at that distance the
  fog/aerial perspective is effectively opaque, so more geometry buys nothing.
- Camera far plane = outer range + 15 km (max 165 km); near plane stays 0.05 m in
  the cockpit and 1 m outside. Keep far/near ≤ ~3.3×10⁶ and re-run
  `tools/cockpit_smoke_test.sh`.
- Physics, determinism, multiplayer ground queries and package contents are
  untouched. No new data, so no licence or size change.
- Do not modify the water lane files (`WaterwayData.cs`, `WaterwayStreamer.cs`,
  `tools/mapgen/*water*`, spec 0014), `OsmDetail.cs` tree code or structures code.

## Plan

1. [x] Write this spec, add it to the spec index and record the diagnosed current
   state.
2. [ ] Replace the base mesh with the far LOD: `FarTerrainLod.cs`, TerrainWorld
   integration, curvature in the terrain and sea shaders, inner skirt/bias,
   incremental sampling + background meshing, diagnostics and telemetry.
3. [ ] Altitude-dependent view range: range mapping, depth fog + aerial
   perspective, camera far plane, cockpit depth check.
4. [ ] Evidence: matched before/after captures at 500/3,000/6,000 m AGL (Alps,
   Monte Rosa, Pyrenees) and the Normandy low-level regression, render-perf
   comparison, memory numbers.
5. [ ] Update the architecture docs, AGENTS current state and the remaining work.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 686 m
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
./tools/net_smoke_test.sh 7871
```

Matched captures (GPU lock, 1280×720, downscale before looking):

```bash
flock /tmp/iron-skies-gpu.lock godot --path game --resolution 1280x720 -- \
  --theatre europe-1944 --air-start --spawn-east 892017 --spawn-north -20180 \
  --altitude 1000 --heading 199 --screenshot <before-or-after>.png \
  --screenshot-delay 8 --no-hud --legacy-far          # before only
```

The same command without `--legacy-far` is the after capture. Sites: Munich
(892017, −20180) → Zugspitze bearing 199°, Turin (649724, −408613) → Monte Rosa
bearing 351°, Toulouse (167178, −617669) → Pyrenees bearing 208°, Normandy
airfield (5572, −13158) low level. `--legacy-far` reproduces the old base mesh and
exponential fog for a matched baseline; it is diagnostic and off by default.

Frame time:

```bash
python3 tools/check_render_perf.py --baseline-dir <before> <after>/normandy-low.log
```

Expect ≤10 % regression at the low-level Normandy start; report the high-altitude
cost separately. Telemetry carries `viewOuterKm`, `farPlaneKm`, `farVerts`,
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

## Remaining work

1. [ ] Optional: push the outer band to 200 km in clear weather once a weather
   preset drives visibility, and evaluate a 4 km angular step for sharper ridgelines.
2. [ ] Optional: terrain-cast the far silhouette into a horizon impostor when the far
   plane is reduced for performance modes.
3. [ ] Add a weather-preset hook so haze density is data, not an altitude curve.

## Changelog

- 2026-12-03 — spec written — diagnosed the 10 km near radius/20 km base mesh.
