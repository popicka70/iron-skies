# 0041 — Realistic Distant Aircraft Visibility & Ground-Contrast Spotting

**Status:** done
**Updated:** 2026-12-14
**Area:** rendering, flight-model, ui, net

> **Related ADRs & docs:** [ADR-0007](../adr/0007-csharp-runtime.md), [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md), [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md), [Spec 0015](0015-view-range.md), [Spec 0037](0037-temporal-aa-experiment.md).

## Goal

Make distant WW2 aircraft realistically detectable and trackable against textured terrain on flat raster monitors (1080p through 4K) without arcade HUD flags or labels, by combining an aspect-preserving angular-clamped 3D far silhouette, analytical canopy/airframe sun glint, extended low-altitude ground shadow projection, and an optional bounded 3D scale mode.

## Current state

- `AircraftVisual` (`game/scripts/AircraftVisual.LoadingAndLods.cs`, `AircraftVisual.cs`) swaps `LOD0 -> LOD1 (140–520 m) -> LOD2 (500–1,600 m)` and then shows a flat unshaded side-card `Sprite3D` imposter (`1,500–6,000 m`).
- Past `~2–3 km`, aircraft shrink below one pixel, drop out between raster sample centers against ground clutter, lack sun glint flashes, and lose ground shadows beyond directional shadow cascades.
- `WheelContactShadows` covers only parked/takeoff altitudes (`<= 4 m` AGL, gear extended).

## Requirements and constraints

- **Engine-free deterministic core:** `AircraftVisibilityModel` (`src/IronSkies.FlightModel/Control/AircraftVisibilityModel.cs`) uses `DeterministicMath` only, zero Godot types, and `0 B/call` heap allocations.
- **Zero-alloc pooled GPU batching:** `AircraftVisibilityFx` (`game/scripts/AircraftVisibilityFx.cs`) preallocates 3 `MultiMesh` pools (`MaxAircraft = 128`, bulk `MultiMesh.Buffer`), `0 B/frame`, `Visible = false` when empty, GPU cost `<= 0.15 ms`.
- **Resolution & FOV independence:** Angular thickness and glint radii scale with `2 * tan(fov / 2) / viewportHeightPx` and arcminute angular floors so 1080p, 1440p, and 4K displays behave consistently.
- **No physics or hitbox mutation:** `Enhanced` 3D mesh scaling (`<= 1.55×`, ground-clamped below `120 m` AGL) touches `AircraftVisual.Scale` only, never `HitboxLayout` or flight dynamics.
- **File-size ratchet (`tools/check_file_sizes.py`):** All new files `<= 1,200` lines; no ratcheted file in `tools/file_size_baseline.json` (including `InGameMenu.cs` at `1,206` lines) may exceed its baseline.
- **Protected shaders (ADR-0015):** `aircraft_silhouette.gdshader`, `aircraft_glint.gdshader`, and `aircraft_ground_shadow.gdshader` are project-original (`LICENSE-ASSETS.md`).

## Plan

1. [x] Step 1 — Branch setup, [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md), and Spec 0041.
2. [x] Step 2 — Engine-free deterministic core (`AircraftVisibilityModel.cs`) & `AircraftVisibilityModelTests.cs`.
3. [x] Step 3 — Shaders (`aircraft_silhouette.gdshader`, `aircraft_glint.gdshader`, `aircraft_ground_shadow.gdshader`) and headless Godot import.
4. [x] Step 4 — Batched runtime renderer (`AircraftVisibilityFx.cs`) & integration in `AircraftVisual`, `Main`, and `MultiplayerMain`.
5. [x] Step 5 — `GameSettings` persistence (`graphics/aircraft_visibility`), `--visibility-mode` CLI override, Launcher/InGameMenu UI, 5-locale translations, and `--visibility-test` headless gate.
6. [x] Step 6 — GPU look-down visual verification (`off` vs `realistic` vs `enhanced`), wiki delta, full `run_gates.sh --changed main`, and merge to `main`.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — 0 failures (incl. `AircraftVisibilityModelTests` and `0 B` allocation probes).
- `dotnet build game/IronSkies.Game.csproj` — 0 errors.
- `python3 tools/check_licenses.py`, `python3 tools/check_docs.py`, `python3 tools/check_file_sizes.py` — all pass.
- `godot --headless --path game scenes/Main.tscn -- --visibility-test` — `[visibility-test] PASS`.
- GPU visual captures comparing `--visibility-mode off`, `realistic`, and `enhanced` over textured terrain verified cleanly.
- `tools/run_gates.sh --changed main` on merged `main` — passes.

## Risks and decisions

- **Decision ([ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md)):** Oriented 3D cruciform silhouette + analytical sun glint + extended low-AGL ground shadow instead of circular spotting dots, HUD labels, or unbounded Serfoss scaling.
- **Risk:** `LOD2` (`500–1,700 m`) and the oriented far silhouette overlap cleanly over `350–1,700 m`; monitor depth/fade transitions and steep-terrain ground shadow Z-offset in GPU visual captures.

## Remaining work

None.

## Changelog

- 2026-12-14 — branch init — Created ADR-0024 and Spec 0041 on `feature/0041-aircraft-visibility-spotting`.
- 2026-12-14 — completed — Shipped 4-layer realistic visibility pipeline (`AircraftVisibilityModel`, 3 protected shaders, batched `AircraftVisibilityFx`, SP/MP integration, `GameSettings` + UI + 5 locales + `--visibility-mode`): `15/15` `AircraftVisibilityModelTests` (incl. `0 B` allocation probe), `[visibility-test] PASS realistic=(3,1,1) enhanced=(3,1,1) farScale=1.55 off=(0,0,0)`, and matched 1600×900 Normandy look-down GPU verification (`off` vs `realistic` vs `enhanced`).
