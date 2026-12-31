# ADR-0073 — Modular Aircraft Livery: Decoupled Basic Camouflage, National Markings, and Immatriculation

- **Status:** Accepted
- **Date:** 2026-12-31
- **Extends:** [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0013](0013-content-distribution.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md)

## Context

Historically, WW2 combat aircraft routinely flew identical factory camouflage finishes under multiple air forces, insurgencies, captured-evaluation units, and squadrons. A prime European example is the **1944 Slovak National Uprising (SNP)**, where pilots of the insurgent *Kombinovaná letka* at Tri Duby (including Rudolf Božík in Bf 109 G-6 `W.Nr. 161742`) flew Messerschmitt Bf 109 fighters in factory RLM 74/75/76 camouflage with Axis crosses overpainted and replaced by Slovak insurgent national roundels and tactical markings — alongside regular Slovak Air Force (*Slovenské vzdušné zbrane*, SVZ), Luftwaffe, Hungarian, Romanian, Swiss, and liberated Czechoslovak aircraft.

Previously, Iron Skies baked the base camouflage, national insignia, tactical numbers, theatre bands, spinner spirals, and fin serial numbers into a single monolithic `*_paint_albedo.png` per aircraft model. Offering $C$ camouflages, $M$ national marking sets, and $I$ immatriculation codes via monolithic textures would require $C \times M \times I$ full-airframe textures (thousands of megabytes per aircraft, violating [ADR-0013](0013-content-distribution.md)) and prevent custom pilot immatriculations.

## Decision

We decouple aircraft exterior paint into **three independently selectable layers** driven entirely by data files and composed live on the GPU inside `game/assets/shaders/airframe_pbr_core.gdshaderinc`:

### 1. Layer 1 — Basic Camouflage (Clean Unmarked Base Albedo)
- Per-aircraft unmarked base camouflage textures live under `game/assets/aircraft/<id>/camo/<camo_id>.png` (BC7 GPU-compressed via Godot `.import`, sharing the existing 4K `normal`, `orm`, and `ao` maps and leaving `*_lod0/1/2.glb` untouched).
- Base camouflages carry authentic factory/field paint patterns, panel tonal variation, panel lines, flush rivets, exhaust soot, wing-root boot wear, oil seepage, canopy framing, and neutral factory stencils, with **zero** national insignia, tactical numbers, theatre bands, or spinner markings baked in.
- Every texture and generator script is 100% project-original ([ADR-0015](0015-open-code-protected-assets.md), `LICENSE-ASSETS.md`). Historical RLM paint chips and patterns are researched as facts only; third-party skins or copyrighted textures are never ingested.

### 2. Layer 2 — National Markings (Fleet-Shared 2×2 RGBA Insignia Atlases)
- Fleet-shared `1024×1024` sRGB+Alpha insignia atlases live under `game/assets/liveries/markings/<marking_id>.png` (~20–60 KiB each), indexed by `game/assets/liveries/markings.json`:
  - Quadrant `(0, 0)`: upper wing insignia
  - Quadrant `(1, 0)`: lower wing insignia
  - Quadrant `(0, 1)`: fuselage side insignia
  - Quadrant `(1, 1)`: fin / rudder national flash (strictly transparent for air forces where repository rules prohibit tail political emblems)
- Each aircraft adopting the modular livery system ships a compact `game/assets/aircraft/<id>/livery.json` declaring its available base camouflages, default selection, and exact aircraft-root rest-pose (`+X right, +Y up, -Z forward`) 3D projection rectangles for wings, fuselage sides, vertical fin/rudder, tactical bands, nose cowl, and spinner.

### 3. Layer 3 — Immatriculation & Tactical Markings (Runtime-Rasterized Strip + Accents)
- Curated historical presets live in `game/assets/liveries/immatriculations.json` (plus optional user-entered custom fuselage code and paint color).
- A deterministic, engine-free C# block/stencil vector glyph rasterizer in `src/IronSkies.FlightModel/Aircraft/AircraftLiveryGlyphRasterizer.cs` (zero external font dependencies, deterministic across Linux/Windows) generates a cached `1024×512` RGBA8 strip per unique `(aircraftId, immatKey)`:
  - Top band (`v ∈ [0.00, 0.39]`): port fuselage side (`px < 0`), reading left-to-right nose-to-tail.
  - Middle band (`v ∈ [0.39, 0.78]`): starboard fuselage side (`px >= 0`), reading left-to-right tail-to-nose so digits and letters **never** mirror backwards on the starboard side.
  - Bottom band (`v ∈ [0.78, 1.00]`): vertical fin Werknummer / serial strip.
- Optional tactical theatre accents (fuselage recognition band solid or tricolour, lower nose cowling paint, and spinner colour/spiral) are applied procedurally in the shader from uniform parameters so historical theatre finishes combine cleanly with any base camouflage without duplicating base textures.

### 4. GPU Composition in `airframe_pbr_core.gdshaderinc`
- Because `AircraftVisual.Materials.cs` already uploads per-instance `mesh_origin` and `mesh_rotation` for every articulated mesh (`Rudder`, `AileronL/R`, `FlapL/R`, `ElevatorL/R`, etc.) across LOD0, LOD1, and LOD2, `v_local_pos` and `v_local_n` already represent exact aircraft-root rest-pose coordinates that move rigidly with deflecting control surfaces.
- Livery overlays are blended onto `albedo` inside the `material_mode == 0` (`AirframeSkin`) branch **before** panel-line relief, baked AO, micro-weathering, rain wetness, and battle-damage scorching/fracture cuts, so national roundels and tactical digits inherit panel seams, rivets, specular sheen, shadow cascades, and combat damage automatically.
- Aircraft without `livery.json` keep `livery_has_marking == false && livery_has_immat == false`, executing zero extra texture fetches and remaining bit-identical.
- `AircraftVisual.ApplyLivery(AircraftLiverySelection)` swaps cached per-livery `ShaderMaterial` overrides on LOD0/1/2 in `< 0.1 ms` with zero mesh rebuilds and zero steady-state per-frame allocations (`0 B/frame`).

### 5. Persistence, UI, CLI, AAA Faction Boundary, and Multiplayer Sync
- Selections persist per aircraft in `user://settings.cfg` under `[livery]` (`<aircraft_id> = <camo>|<markings>|<immat>|<customCode>|<customColor>`), with non-persisted CLI overrides (`--camo`, `--markings`, `--immatriculation`, `--immat-code`, `--immat-color`).
- Independent **Camouflage**, **Markings**, and **Immatriculation** selectors appear in Single Player, Online, and live 3D Aircraft Gallery showroom whenever the selected aircraft defines `livery.json`.
- **Visual-only faction boundary:** Liveries are purely cosmetic by default and do not alter `AircraftFactionResolver` AAA/IFF identity or flight dynamics, keeping all physics and combat determinism untouched.
- **Multiplayer sync:** An additive reliable Channel 0 message `NetProtocol.TypePlayerLivery = 59` carries `(playerId, packedLiverySpec)` on join and spawn, leaving all existing wire types `1..58` byte-identical. Servers validate/sanitize string lengths and relay to peers so every player sees others' chosen camouflages, markings, and immatriculations.

## Alternatives Considered

1. **Pre-baked monolithic textures (`C × M × I`)** — Rejected: 12 camos × 10 markings × 13 immatriculations = 1,560 textures per aircraft (> 3 GB on disk), impossible to support custom codes.
2. **Runtime CPU/GPU UV-atlas baking per aircraft** — Rejected: each of the 47 aircraft has a distinct Blender UV layout and island orientation, requiring 47 custom UV-coordinate maps and high runtime VRAM per distinct livery.
3. **Floating 3D decal child meshes** — Rejected: suffers from z-fighting over curved fuselages and wing roots, breaks during LOD1/LOD2 decimation and battle-damage cuts, and fails to inherit 4K panel-line normals and AO.

## Consequences

- **Positive:** Constant-factor disk footprint ($O(C) + O(M)$ instead of $O(C \times M \times I)$); fleet-shared insignia atlases (`~400 KiB` total for 10 air forces) immediately reusable across all 47 aircraft; live showroom switching; crisp anti-aliased markings on LOD0/1/2 and moving rudders; zero GLB re-exports required; full battle-damage compatibility.
- **Negative / Trade-offs:** Adds two optional `sampler2D` uniforms and projection bounds to `airframe_pbr_core.gdshaderinc` (guarded by static-per-material booleans); adding future aircraft requires authoring their clean base camos and measuring their `livery.json` projection boxes (one small JSON per aircraft).
- **Rollout:** [Spec 0178](../specs/0178-bf109-modular-camouflage-markings-and-immatriculation.md) ships the complete architecture and initial curated library on the **Bf 109 family** (`bf109-g6`, `bf109-f2`, `bf109-k4`), establishing the template for iterative fleet rollout across the remaining 44 aircraft.
