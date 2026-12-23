# ADR-0025: Two-milestone ground photorealism pipeline within open-geodata and 4K GPU budgets

- **Status:** Accepted
- **Date:** 2026-12-15
- **Area:** rendering, terrain, structures, atmosphere, assets
- **Related:** [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md),
  [ADR-0008](0008-ortho-imagery-source.md), [ADR-0011](0011-world-structures.md),
  [ADR-0013](0013-content-distribution.md), [ADR-0015](0015-open-code-protected-assets.md),
  [Spec 0014](../specs/0014-water-and-rivers.md), [Spec 0015](../specs/0015-view-range.md),
  [Spec 0028](../specs/0028-volumetric-3d-clouds.md), [Spec 0033](../specs/0033-forest-gc-and-megacity-gpu.md),
  [Spec 0043](../specs/0043-ground-photorealism-milestone-a.md)

## Context

Visual inspection of in-engine captures across Normandy, London, Cologne, Edinburgh, Marseille, and Barrage de Vezins compared against modern flight simulators (Microsoft Flight Simulator 2024, DCS World 2.9, IL-2 *Korea*, War Thunder Dagor 6.x, and X-Plane 12) identified six concrete causes behind Iron Skies' current "cartoonish / toy diorama" ground look:

1. **Dead-zone aerial perspective (`0–66 km` zero haze):** `ViewRangeController.ComputeFogBand` started depth fog at `0.55 * outerRange` (`55–82 km`) with `FogDepthCurve = 2.0`. Everything inside `~55 km` had near-zero atmospheric haze, keeping distant ridges and towns at the exact same black level and chroma as the foreground.
2. **Pitch-black shadow crush & ACES contrast:** World meshes use `GIMode.Disabled` (Spec 0031), `High` disables SDFGI/SSIL, and `Godot.Environment` left `AmbientLightColor` at default black `(0, 0, 0)` while midday sun energy (`1.40`) plus ACES tonemapping on `Medium`/`High` crushed shaded building walls, trees, and terrain hollows to near-black.
3. **Untextured flat-palette buildings & paper-tape roads:** `structure_common.gdshaderinc` shaded L0/L1 buildings purely from a 16-entry flat colour palette with hard `step()` window/roof-course cutouts, bright unweathered white/terracotta sRGB values, and zero PBR normal/roughness maps. `network_common.gdshaderinc` rendered roads as flat vertex-coloured ribbons with sharp geometric edges against terrain.
4. **Short-range terrain micro-detail cutoff:** The 8-biome ground detail atlas (`terrain_common.gdshaderinc`) faded normals out at `1.8 km`, faded albedo out at `2.8 km`, and topped out at a `32 m` tile octave—leaving the `2–15 km` oblique midground smooth/airbrushed over `30–120 m` Sentinel-2 ortho and `< 200 m` AGL low-altitude flight soft.
5. **Hard polygonal shorelines:** `river.gdshader` clamped shallow bank alpha to a `0.10` floor and terrain lacked damp/wet soil transitions at water contacts, leaving jagged blue polygon edges along rivers and reservoirs.
6. **Foliage shading & bare low-AGL ground:** Matte `diffuse_lambert` tree crowns, regular roadside tree dots, and absent `< 250 m` ground clutter / crisp landuse parcel boundaries.

## Decision

Adopt a **two-milestone, open-geodata-compatible ground photorealism architecture** built on Godot 4.7 Forward+ while preserving the `~10 GB` offline package budget, `0 B/frame` steady-state allocations, Early-Z opaque city rendering, and 4K `High`/`Ultra` GPU budgets:

> **2026-12-24:** the aerial perspective and sky fill of Milestone A are replaced by the calculated atmosphere
> of [spec 0075](../specs/0075-physical-atmosphere-and-exposure.md) (ADR-0040). The old values serve `--legacy-light`.

1. **Milestone A — Lighting, PBR Atlases, Extended Ground Detail & Organic Shorelines ([Spec 0043](../specs/0043-ground-photorealism-milestone-a.md)):**
   - **Continuous aerial perspective (`AtmosphericFogModel`):** Start atmospheric depth haze cleanly from `<= 1,200 m` (`Curve = 1.35`, `AerialPerspective = 0.78`, `SkyAffect = 0.32`) across clear/calm regimes while preserving storm/fog-bank visibility scaling below `8.5 km`.
   - **Sky-filled shadow lift & AgX tonemapping:** Drive `AmbientLightColor` and `AmbientLightEnergy` from `SkyAtmosphereModel` (`Cool` sky-horizon/top blend, `~1.36` clear daylight fill tapering for overcast/night) and standardize `AgX` tonemapping across `Medium`, `High`, and `Ultra`.
   - **Project-original PBR `Texture2DArray` atlases for structures & networks (`gen_structure_and_network_textures.py`):** Author seamless `512×512` albedo+roughness and tangent-normal slices (`8` building materials: plaster, brick, stone, timber, clay tile, slate, corrugated metal, concrete; `4` network materials: tarmac, gravel track, rail ballast, bridge masonry) under ADR-0015 (`LICENSE-ASSETS.md`). Calibrate `ColourTable` weathering, soften `structure_common.gdshaderinc` windows/base AO/eave shading, and add Early-Z-preserving (`0` `discard`) irregular verge feathering to `network_common.gdshaderinc`.
   - **3-octave + midground macro terrain detail & wet shorelines (`terrain_common.gdshaderinc`, `river.gdshader`):** Add a `6.4 m` close micro-octave (`< 360 m`), extend near/mid octaves out to `5.5 km` (`3.2 km` normals), add a `682.7 m` midground macro breakup octave (`1.2–14 km`), restrain synthetic `landcover.g` green push (`0.30 → 0.12`), add damp/wet soil bank darkening on terrain water edges, and eliminate `river.gdshader`'s hard `0.10` shore alpha floor.
2. **Milestone B — Crisp OSM Landuse Splatting / Clipmap, Foliage SSS & Low-AGL Clutter (deferred to [ROADMAP](../ROADMAP.md)):**
   - Rasterize streamed OSM landuse/parcel/road footprints into `1–2 m/px` material ID pages (or GPU-baked virtual clipmap tiles), using Sentinel-2 strictly as low-frequency regional colour tint (`macro_tint`) so field borders and urban ground lose all `30–120 m` satellite blur.
   - Upgrade `tree.gdshader` / `tree_impostor.gdshader` with foliage normals, backlit subsurface translucency, and continuous bocage hedgerow strips, plus GPU-instanced `< 250 m` grass/shrub/rock ground clutter and optional `2–4 m/px` open-portal airfield ortho packs.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Continental `1–2 m/px` ortho streaming | Violates the `~10 GB` offline package cap (`~2.5–4 TB` for Europe) and fails in countries without anonymous WMS portals (ADR-0008, ADR-0013). |
| Enabling runtime SDFGI on all presets | Triggers synchronous Vulkan shader/voxelization stalls and blows the 4K `High` GPU budget alongside `GIMode.Disabled` world meshes. |
| Alpha-`discard` feathered road edges | Breaks Early-Z opaque depth prepass on dense city meshes (`network_cull_back_opaque.gdshader`, Spec 0032). |
| Third-party Megascans / CC BY texture packs | Megascans is restricted to Unreal; CC BY / CC BY-SA third-party packs conflict with ADR-0015 project-original asset discipline. |

## Consequences

- **Package & VRAM impact (Milestone A):** `~6–8 MiB` compressed PNGs in `game/assets/structures/textures/` (`~24 MiB` GPU `Texture2DArray` memory); zero changes to generated terrain/structure/forest bundles or deterministic flight physics.
- **GPU & GC budgets:** Distance-gated sampling keeps far/high-altitude overhead minimal (`<= +0.6 ms` target at 1440p/4K `High`) and `0 B/frame` steady-state allocations (`--only alloc`).
- **ADR-0015 boundary:** `game/assets/structures/textures/` and `tools/textures/gen_structure_and_network_textures.py` are protected original assets (`LICENSE-ASSETS.md`); shaders and `AtmosphericFogModel` remain MIT.
