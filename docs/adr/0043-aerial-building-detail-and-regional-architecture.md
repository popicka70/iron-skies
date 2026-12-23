# ADR-0043: Zero-rebuild aerial building detail, two-tier near kit and regional facade grammar

- **Status:** Accepted (extends [ADR-0011](0011-world-structures.md) and [ADR-0025](0025-ground-photorealism-pipeline.md); refines step P3 of [ADR-0040](0040-photoreal-rendering-architecture.md); preserves [ADR-0015](0015-open-code-protected-assets.md), [ADR-0016](0016-destructible-buildings-sync.md), [ADR-0028](0028-modular-pck-world-distribution.md), and [ADR-0042](0042-photoreal-explosions-shockwaves-and-animated-destruction.md))
- **Date:** 2026-12-23
- **Area:** structures, rendering, shaders, assets, tools
- **Related:** [architecture/structures.md](../architecture/structures.md),
  [structures playbook](../structures-playbook.md),
  [spec 0009](../specs/0009-world-structures-normandy.md),
  [spec 0010](../specs/0010-europe-structures.md),
  [spec 0022](../specs/0022-destructible-buildings.md),
  [spec 0043](../specs/0043-ground-photorealism-milestone-a.md),
  [spec 0078](../specs/0078-regional-building-kits.md),
  [spec 0088](../specs/0088-photoreal-explosions-shockwaves-and-animated-destruction.md)

## Context

In a WW2 combat flight simulator, ordinary buildings are viewed almost exclusively from `100 m`
to `4,000 m` AGL at `250–650 km/h`. Evaluation of four live `HEAD` captures across London City,
London Victorian suburbs, Caen (Normandy), and Prague Old Town alongside measurements from the
installed `ISST v2` bundles confirms six structural causes behind the current "simplified box" look:

![Current-build building baseline across London, Caen, and Prague](../media/structures/building-detail-baseline-2026-12-23.jpg)

| # | Visible fault (`150–1,500 m` AGL) | Verified cause in code or data |
| --- | --- | --- |
| 1 | Knife-edge bare prisms: zero eaves/overhangs, zero chimneys, zero dormers, zero parapets, blank gable triangles. | `StructureKit.cs` builds 10–22 triangle flush boxes shared unchanged across `0–6 km`; `structure_common.gdshaderinc` suppresses all openings above `body_top - 0.6`. |
| 2 | Historic courtyard & irregular blocks are dead-flat pancakes (`10.9–12.7 %` of urban footprint area in Normandy, Prague, and Paris). | `StructureStreamer.MeshBuild.cs` (`AddBakedMesh`) caps every `StructureCell.Mesh` flat at `topY` and overrides roof colour to `FlatRoofColours = {0, 1, 5}`. |
| 3 | Mechanical punch-card facades with flat dark dots sliced in half at building corners and zero glass reflection. | `structure_common.gdshaderinc` uses an unsnapped `facade.x / bay` grid with no corner margins, no ground-floor plinth/shopfront zone, no floor cornices, no recess parallax, and no Fresnel sky/sun glint. |
| 4 | Checkerboard terrace confetti and clashing multi-part OBB seams. | `PaletteColour` hashes `record.Variant` independently per box, ignoring terrace neighbours and multi-part siblings (`record.Id >> 3`). |
| 5 | Overscaled brick/tile textures (`42 × 21 cm` brick scale) and brittle RGB-heuristic material selection. | `wall_uv = facade * 0.24` over `struct_1_brick.png` (`10×20` grid = `4.17 m` tile); slice picked by RGB ratios instead of palette metadata. |
| 6 | Single `0–6 km` instanced LOD traps geometry budgets. | Adding triangles to `StructureKit` multiplies across ~30–40 resident cells in megacity London even where features are `< 0.5 px`. |

At the same time, street-level micro-detail (3D window frames, doors, railings, drainpipes,
interior rooms, unique per-building GLBs) would waste millions of sub-pixel triangles, breach 4K
GPU limits, and bloat packages. Moreover, 49 Europe/North Africa regions already ship as modular
`ISST v2` `.pck` packs (ADR-0028), making a full continental rebuild costly and unnecessary.

### Flight-sim aerial detail discipline

| Band | `0.5 m` angular size (`1080p` / `4K`, `70°` VFOV) | Pilot-visible cues | Mechanism |
| --- | --- | --- | --- |
| **L0a Near (`0–1.6 km`)** | `1.0–4.0 px` / `2.0–8.0 px` | Eave overhangs, parapets, chimneys, dormers, party walls, pitched courtyard roofs, industrial monitors/vents, recessed reflective windows, ground-floor zones | Metric-offset near kit + instanced rooftop furniture + pitched/parapeted extruded roofs + aerial facade shader |
| **L0b/L1 Mid (`1.6–6.0 km`)** | `< 0.5 px` / `< 1.0 px` | Massing, roof pitches/colours, terrace coherence, ridge/hip shading, weathered roof/wall material tone | Existing `10–22` tri simple kit + harmonized terrace palette + macro weathering (zero extra triangles) |
| **L2 Far (`4–21 km`)** | Sub-pixel | Urban fabric tone, shadows, skyline landmarks | Unchanged L2 merged prisms + ADR-0026 baked urban LOD |

**Explicit non-goals (never model in 3D for generic buildings):** 3D window frames/sills/shutters/panes,
3D doors/steps/porches, 3D balconies/railings, gutters/downpipes, interior rooms, street furniture,
or unique per-building GLBs outside the landmark system.

## Decision

Upgrade generic building fidelity across all 49 regions with **zero `ISST v2` format changes and
zero `.pck` rebuilds** through six coordinated runtime and asset decisions:

1. **Zero-rebuild runtime enrichment (keep `ISST v2` unchanged):**
   - Preserve `StructureCell.FormatVersion = 2`, stable IDs, obstacle queries, destruction sync/animation
     (ADR-0016, ADR-0042), and all shipped `world-pck-*` structure bundles.
   - Perform terrace clustering, multi-part harmonization, extruded roof lofting, and rooftop furniture
     placement deterministically on `StructureStreamer`'s background worker thread (`0 B/f` steady-state
     main-thread allocation).
2. **Two-tier instanced building LOD (`L0a <= 1.6 km` vs `L0b/L1 1.6–6.0 km`):**
   - **L0a Near (`0–1.6 km`, ~1–4 closest cells around camera):**
     - Upgraded metric-offset unit kit meshes (`~28–56` tris per roof): `0.30–0.45 m` eave overhangs
       with soffits, gable verge depth, ridge caps, and `0.50–0.70 m` recessed parapets on flat/mansard
       roofs. Offsets divide by `(size_x, size_y, size_z)` in `vertex()` (clamped for small sheds) so
       thickness stays metric at every building scale.
     - Up to four cell-local instanced rooftop-furniture `MultiMesh` layers (`NearChimneys`,
       `NearDormers`, `NearPartyWalls`, `NearRoofMonitors`), visible strictly within `0–1.6 km` (fading
       `1.2–1.6 km`, `CastShadow = Off`), keeping every chimney/dormer/monitor at true metric scale
       independent of footprint aspect ratio and automatically hidden on parent building destruction.
   - **L0b/L1 Mid (`1.6–6.0 km`, ~85 % of resident cell area):** retains the existing `10–22` tri simple
     meshes with zero rooftop-furniture instances. `Low` disables L0a furniture; `Medium` compresses L0a
     range to `1.0 km`.
3. **Worker-thread pitched and parapeted roofs for extruded polygons (`ExtrudedRoofBuilder`):**
   - Engine-free pure-C# roof generator on `StructureCell.Mesh` polygons (`11–13 %` of historic city area):
     - Pitched/courtyard residential & civic polygons compute a bounded mitered inward ridge-offset
       (`min(local_span * 0.45, 5.5 m)`, with self-intersection validation and clean parapet fallback)
       lifted to `topY + roofH`, restoring sloped clay/slate roofs around inner courtyards, L-shapes,
       and U-shapes with true regional roof colours.
     - Flat/industrial/large-span polygons receive a `0.65 m` perimeter parapet wall over a recessed deck
       populated with OBB-aligned `NearRoofMonitors` (skylight bays, vents, penthouses).
4. **Worker-thread multi-part and terrace coherence (`TerraceClusterer`):**
   - Deterministic pooled `O(N)` spatial-hash pass per 2 km cell (`< 1.5 ms` off-thread):
     - Multi-part siblings sharing `record.Id >> 3` unify wall/roof palette variant and eave/ridge
       alignment so decomposed L/T/U buildings never clash.
     - Adjacent residential/townhouse boxes (`|Δyaw| < 8°`, `|Δeave| < 1.5 m`, gap `< 1.4 m`) cluster
       into terrace rows that share base wall/roof palette entries, carry subtle deterministic per-house
       soot/age drift, and emit raised party-wall dividers and rhythmic chimney stacks.
5. **Data-driven regional architectural kits and explicit PBR atlases:**
   - Add ~8 regional architectural kit profiles (`game/assets/structures/kits/*.json`:
     `british_victorian`, `french_atlantic`, `paris_haussmann`, `central_europe`, `nordic`,
     `mediterranean`, `eastern_europe`, `north_africa`) referenced via an optional `"kit"` key in
     `game/assets/structures/palettes/*.json`, with explicit per-entry PBR material slice indices
     replacing RGB heuristics.
   - Upgrade the project-original ADR-0015 PBR `Texture2DArray` (`game/assets/structures/textures/`)
     to calibrated realistic metric tiling scales (12 slices: plaster, weathered brick, ashlar stone,
     timber, clay pan-tile, Welsh/French slate, corrugated steel, concrete, standing-seam zinc,
     tar/gravel deck, beaver-tail tile, and stucco/render; `<= 25 MiB` total package growth).
6. **Aerial facade and roof grammar shader (Early-Z safe, `0 discard` on opaque):**
   - Upgrade `structure_common.gdshaderinc` with integer bay snapping + corner wall margins (no
     corner-sliced windows), three-zone vertical elevation (ground-floor plinth/shopfront/loading bay,
     storey string-courses/cornices, gable-end attic windows), 1-step interior-parallax recessed windows
     with Fresnel sky reflection + grazing sun glint, and roof ridge/hip/eave/soot weathering.
   - Works immediately on current lighting and plugs directly into ADR-0040 P1 physical light/sky
     reflection without shader rewrites.

## Alternatives considered

| Option | Why rejected |
| --- | --- |
| Rebuild all 49 `.pck` packs (`ISST v3`) | Multi-day continental build and multi-GB release churn; `ISST v2` already carries all IDs, OBBs, archetypes, and polygon rings needed off-thread. |
| Bespoke Blender `.glb` residential sets per city | Bloats package size, increases draw calls/materials, complicates destruction sync, and leaves most of Europe unimproved. |
| Expand existing single `0–6 km` kit meshes | Pays vertex/depth/shadow cost across ~30–40 resident cells where chimneys and eaves are `< 0.3 px`. |
| Shader-only pass | Leaves knife-edge bare boxes, zero chimneys/dormers/eaves, and dead-flat courtyard pancakes in Prague, Paris, and London. |
| Street-level 3D micro-detail (frames, balconies, doors) | Sub-pixel from cockpit flight altitudes, blows 4K GPU budgets, and shimmers in motion. |

## Consequences

- **Zero `.pck` rebuilds & 100 % destruction parity:** Every shipped theatre pack benefits immediately;
  `TargetDestructionAnimator` and `DestructionNetProtocol` stay unchanged, and destroying a building
  hides its associated rooftop-furniture slots alongside its main `MultiMesh` instance.
- **Strict budgets:** London sideways `3608×2030` `High` delta `<= +0.6 ms` GPU (within ADR-0040's
  `8.5 ms` `High` / `16 ms` `Ultra` limits); main-thread streaming `<= 1.8 ms` mean / `<= 4.0 ms` max;
  `structGeoms <= 900`, `structTris <= 6,000,000`, `0 B/frame` steady-state alloc (`--only alloc`);
  package growth `<= 25 MiB` (ADR-0015 protected textures).
- **Spec alignment:** Executed directly via updated [spec 0078](../specs/0078-regional-building-kits.md),
  piloted in London, Caen, and Prague and rolled out across all 49 regions via the 8 kit JSON profiles.
  Final albedo/specular response will be re-checked after ADR-0040 P1 physical atmosphere lands.

## Owner decisions (2026-12-23)

1. Approved zero-rebuild `ISST v2`, two-tier `L0a <= 1.6 km` / `L0b 1.6–6 km` instancing, worker-thread
   extruded roofs & terrace clustering, regional kit JSONs, and aerial facade/roof shader.
2. Approved proceeding now (Option A: pilot in London, Caen, and Prague + pan-European kit rollout,
   interoperating cleanly with future ADR-0040 P1/P2 calibration).
