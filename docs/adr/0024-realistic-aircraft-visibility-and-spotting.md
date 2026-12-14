# ADR-0024: Realistic distant aircraft visibility and ground-contrast spotting

- **Status:** Accepted
- **Date:** 2026-12-14
- **Area:** rendering, combat, ui, net
- **Related:** [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md),
  [ADR-0015](0015-open-code-protected-assets.md),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
  [spec 0015](../specs/0015-view-range.md),
  [spec 0037](../specs/0037-temporal-aa-experiment.md),
  [spec 0041](../specs/0041-realistic-aircraft-visibility-and-spotting.md)

## Context

On flat raster displays, distant WW2 aircraft vanish far sooner than real human pilots acquire them—especially in look-down geometries over textured terrain, forests, and villages. Four rendering limits combine to cause this in Iron Skies:

1. **Sub-pixel rasterization dropout:** `AircraftVisual` transitions to `LOD2` over `500–1,600 m` at 1:1 true scale and then swaps to a flat unshaded side-card `Sprite3D` imposter (`1,500–6,000 m`). Past `~2–3 km`, thin wings/fuselages and side-card imposters shrink below one pixel on 1080p/1440p/4K displays, drop between raster sample centers, or get attenuated by anti-aliasing.
2. **Resolution & zoom disparity:** Raw pixel sizing advantages 1080p monitors over 4K displays and causes contacts to vanish or jump inconsistently when zooming FOV.
3. **Missing sub-pixel specular glint:** Real pilots routinely spot camouflaged low-flying aircraft via brief sunlight flashes off canopies, polished aluminum skins, and spinners as the aircraft banks. Standard PBR shaders lose these sub-pixel highlights at 2–8 km.
4. **Shadow cascade & contrast cutoff:** Directional shadow cascades end well before tactical air-to-air ranges, so low-flying aircraft lose ground-projected shadows and directional top/belly contrast against busy terrain textures.

Arcade HUD flags, floating nameplates, or unshaded black dots destroy historical immersion and discard aircraft aspect/orientation cues.

## Decision

Adopt a layered, physically grounded, resolution- and FOV-independent aircraft visibility pipeline (`AircraftVisibilityModel` + `AircraftVisibilityFx`) with zero arcade HUD markers:

1. **Aspect-preserving 3D oriented far silhouette (`aircraft_silhouette.gdshader`):**
   - Replace the flat side-card `_imposter` when visibility FX is enabled (`Realistic` or `Enhanced`) with a pooled `MultiMesh` (`MaxAircraft = 128`) rendering an oriented 3D cruciform aircraft silhouette (`wings + fuselage + horizontal tailplane + vertical fin`).
   - Enforce a **resolution- and FOV-independent angular thickness floor** (`~1.1–1.45 arcmin` half-width in `Realistic`/`Enhanced`, floored by `1.15 px` converted via `2 * tan(fov / 2) / viewportHeightPx`) by inflating along vertex normals in `aircraft_silhouette.gdshader`. Unlike circular spotting dots, the silhouette preserves true 3D bank, pitch, and heading aspect cues.
   - Maintain a realistic lit-top / dark-belly directional shading split past shadow cascade cutoffs, and smoothly bridge `LOD2` (`500–1,700 m`) with Beer–Lambert atmospheric transmittance (`exp(-3 * d / visibilityM)`) out to wingspan-scaled ranges (`~10.5–15 km` in clear air).
2. **Analytical sun glint (`aircraft_glint.gdshader`):**
   - Evaluate canopy dome, upper-wing, and fuselage-side specular alignment against `(sunDir, toCamDir)` in `AircraftVisibilityModel.EvaluateSunGlint`, weighted by per-type metallic/gloss reflectivity (`ProfileFor`), and gated by `(1 - overcast)^2`, solar elevation (`> 2°`), night factor, and atmospheric transmittance.
   - Render brief, sharp HDR additive 4-point diffraction flashes clamped to `~2.0–3.2 arcmin` when banking in sunlight.
3. **Extended low-altitude ground shadow (`aircraft_ground_shadow.gdshader`):**
   - Project a sun-offset cruciform airframe shadow onto `IGroundSurface` for airborne aircraft in `[4 m .. 480 m]` AGL (handing off cleanly above `WheelContactShadows` `<= 4 m`), growing softly with altitude penumbra and fading under overcast or low sun.
4. **User-selectable mode & bounded 3D compensation (`AircraftVisibilityMode`):**
   - Persist `graphics/aircraft_visibility` in `GameSettings` (`Off`, `Realistic` [default], `Enhanced`) with CLI override `--visibility-mode off|realistic|enhanced`.
   - `Off` restores legacy `_imposter` / 1:1 behavior. `Realistic` (default) enables Layers 1–3 with strict `1.0×` 3D mesh scale. `Enhanced` adds subtle Serfoss-style bounded 3D scale compensation (`1.0×` inside `400 m` and clamped toward `1.0×` below `120 m` AGL, smoothly capped at `<= 1.55×`) strictly on `AircraftVisual.Scale` without touching hitboxes or flight physics.
5. **Budgets & licensing:**
   - `AircraftVisibilityModel` lives in `src/IronSkies.FlightModel/Control/` using `DeterministicMath` only and `0 B/call` heap allocations.
   - `AircraftVisibilityFx` preallocates fixed `MultiMesh` buffers (`0 B/frame`, `Visible = false` when empty, GPU cost `<= 0.15 ms`).
   - All three shaders are project-original under ADR-0015 (`LICENSE-ASSETS.md`).

## Alternatives considered

| Option | Why not |
| --- | --- |
| Floating HUD tags / colored brackets | Breaks WW2 cockpit immersion and turns visual scanning into icon hunting. |
| Raw screen-pixel circular dots | Destroys aspect/orientation/type-ID cues and creates unfair 1080p vs 4K spotting gaps. |
| Unbounded static Serfoss 3D scaling | Oversizes close formations, overlaps wings in combat boxes, and looks cartoonish near runways. |

## Consequences

- **Fair, authentic spotting:** 1080p, 1440p, 4K, and zoomed views receive consistent angular cues while preserving real 3D aircraft orientation, sun-glint flashes, and low-AGL ground shadows over terrain.
- **Zero physics/net coupling:** All logic is client-side presentation driven from existing render transforms, weather state, and `IGroundSurface`; multiplayer bandwidth remains `0 B/s` extra.
- **Reversible per setting:** Players can switch between `Off`, `Realistic`, and `Enhanced` in Settings or via `--visibility-mode` at any time.
