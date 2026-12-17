# 0054 — Historical Train Bombing, Open Bomb-Bay View, Cockpit Cinema Modes & 40-Video Promo Set

**Status:** done
**Updated:** 2026-12-17
**Area:** flight-model, rendering, camera, tools, docs

> **Related ADRs & docs:** [ADR-0002](../adr/0002-flight-model.md), [ADR-0011](../adr/0011-world-structures.md),
> [ADR-0014](../adr/0014-round-earth-world.md), [Spec 0022](0022-destructible-buildings.md),
> [Spec 0007](0007-chase-camera-orbit.md), [`docs/wiki/camera-and-hud.md`](../wiki/camera-and-hud.md),
> [`docs/wiki/owner-preferences.md`](../wiki/owner-preferences.md).

## Goal

Add historically authentic WW2 heavy-bomber intervalometer/train (stick) bomb release (`1–2.5` bombs/s), an animated open bomb-bay view + camera (`--camera bombbay`) with timed cut to urban impact vantage, deterministic cockpit look-around and low-altitude ground-object fixation modes, and render a curated 40-video 1080p60 promotional showcase set highlighting destructible urban buildings and varied aircraft/altitudes/weather.

## Current State

- `StoreSystem` (`src/IronSkies.FlightModel/Combat/StoreSystem.cs`) supports `ReleaseMode.Single`, `Pairs`, and `Salvo`. All four 4-engine heavy bombers (`b17g`, `b24j`, `lancaster-b1`, `halifax-b3`) default to `ReleaseMode.Salvo`, releasing their entire 6–14 bomb payload in a single `1/240 s` tick.
- `StoreVisual.cs` (`1,299 / 1,300` line ratchet cap) skips `station.Internal` bomb-bay stores (`BuildAttached`) because no animated bomb-bay doors or interior bay geometry exist, and `UpdateReleased` indexes `_released[i]` by active falling index rather than stable loadout ordinal.
- `Main.Camera.cs` and `CameraCinemaModel.cs` support `Chase` sway/orbit and `Flyby` / `Track` / `--cam-fixed-offset`, but lack scripted cockpit look-around keyframes/sway, low-altitude cockpit ground-object fixation, `--altitude-agl`, and `--camera bombbay`.

## Historical Research Summary

- **USAAF Intervalometer (B-2 / B-3 / B-3A + Station Distributor, B-17G / B-24J):** Electromechanical timer linked to the Norden bombsight sent sequential pulses at preset time/ground-spacing intervals (`~0.40–0.80 s` per release = `1.25–2.5` bombs/s, yielding `50–150 ft` crater spacing along the stick at `160–200 mph` groundspeed), alternating port/starboard and fore/aft racks to preserve CoG trim and avoid mid-air store collisions in bomb-bay turbulence.
- **RAF Bomb Selector & Distributor (Type 5D/656 / Type VII, Lancaster B.I / Halifax B.III):** Pre-selected stick release (`~0.40–0.65 s` per bomb) releasing a centerline 4,000 lb HC "Cookie" first (when carried) followed by alternating port/starboard 500 lb / 1,000 lb MC bombs over a `5–10 s` stick across urban/industrial target zones.
- **Open Bomb-Bay Cinematography:** Bomb-bay doors open prior to release, framing the target terrain below and letting viewers watch each bomb shackle release in sequence before cutting to impact over destructible city blocks.

## Requirements and Constraints

- **Engine-free & deterministic `StoreSystem`:** `ReleaseMode.Train` uses `double` + `DeterministicMath` only, zero per-step heap allocations (`GC.GetAllocatedBytesForCurrentThread() == 0`), and preserves `Single`/`Pairs`/`Salvo` bit-for-bit.
- **File-size ratchet (`tools/check_file_sizes.py`):** `StoreVisual.cs` must not exceed `1,299` lines (extract bay/ordinal helpers into `StoreVisual.BombBay.cs`); new C# and Python files stay `<= 1,200` lines.
- **No external unlicensed assets (ADR-0015):** Bomb-bay interiors, doors, and racks are 100% procedural Godot meshes built in code (`BombBayVisual.cs`).
- **40 Promo Videos (`build/youtube-clips/promo-set-40/`):** 1080p60 MP4s with audio, covering still + look-around cockpit views across varied aircraft/altitudes/weather, low-altitude ground-object fixation flybys, and 4-engine bomber stick bombing with open bomb bay and urban building destruction.

## Plan

1. [x] **Step 1 — Spec & historical research:** Create Spec `0054` and index it in `docs/specs/README.md`.
2. [x] **Step 2 — `ReleaseMode.Train` & heavy-bomber loadouts:** Add `Train` + `ReleaseIntervalSeconds` in `LoadoutDefinition.cs`, `LoadoutLoader.cs`, `StoreSystem.cs`, `StoreHudState.cs`, `Main.PhysicsLoop.cs`, and update `b17g`, `b24j`, `lancaster-b1`, `halifax-b3` `loadouts.json` + unit tests.
3. [x] **Step 3 — Open bomb-bay visual & ordinal falling stores:** Add `BombBayVisual.cs`, `AircraftVisual.BombBay.cs`, and `StoreVisual.BombBay.cs` (internal bay racks, animated clamshell/roll-up doors, belly cutaway, ordinal-keyed falling meshes, 28-slot detonation pool).
4. [x] **Step 4 — Cockpit cinema modes & CLI options:** Add `PromoCameraModel.cs` + CLI flags (`--camera bombbay`, `--bomb-bay-open`, `--bombbay-cut-at`, `--cockpit-look-keyframes`, `--cockpit-look-sway`, `--cockpit-fixate-offset`, `--cockpit-fixate-latlon`, `--altitude-agl`, `--release-mode`, `--release-interval`) + unit tests.
5. [x] **Step 5 — Visual calibration:** Capture and inspect frames from 4 calibration clips + `b24j`/`halifax-b3` bay checks before batch rendering.
6. [x] **Step 6 — Batch render & audit all 40 promo videos:** Create `tools/render_promo_set.py`, render all 40 clips to `build/youtube-clips/promo-set-40/`, inspect contact sheets, and verify every MP4 via `ffprobe`.
7. [x] **Step 7 — Wiki delta, full gates & merge:** Update `owner-preferences.md`, `camera-and-hud.md`, and `flight-and-landing-physics.md`, merge to `main`, and run full `tools/run_gates.sh`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`
- `dotnet build game/IronSkies.Game.csproj`
- `python3 tools/check_docs.py && python3 tools/check_file_sizes.py && python3 tools/check_licenses.py`
- `python3 -m unittest discover -s tests/python`
- `tools/run_gates.sh` (full 13-check gate on merged `main`)
- Visual frame inspection of calibration clips and all 40 contact sheets in `build/youtube-clips/promo-set-40/contact-sheets/`.

## Risks and Decisions

- Reusing `ExteriorSkin` / `ExteriorFrame` belly cutaways (same pattern as `AircraftVisual.CockpitCutaways.cs`) keeps all GLBs untouched on disk and avoids Blender re-bakes; requires verifying exact `ExteriorSkin` transform and inner hull faces on each of the 4 heavy bombers.
- Switching heavy-bomber default loadouts from `Salvo` to `Train` updates `StoreReleaseTests.Lancaster_CookieRelease_IsOneHeavyStore`; `Salvo` mode remains covered by a dedicated unit test.

## Remaining Work

None — all steps implemented, rendered (40/40 1080p60 AV1/MP4 in `build/youtube-clips/promo-set-40/`, `1,937.9 MiB`), audited, and verified.

## Changelog

- 2026-12-17 — `0b637c20` — Created Spec 0054 after researching WW2 USAAF/RAF intervalometer stick bombing and planning the 40-video promo set.
- 2026-12-17 — `466ba9ae` — Implemented `ReleaseMode.Train` intervalometer stick cadence and balanced port/starboard loadouts for `b17g`, `b24j`, `lancaster-b1`, and `halifax-b3`.
- 2026-12-17 — `6d3f077a`, `a6e21d36` — Added procedural bomb-bay interiors, clamshell/roll-up doors, belly apertures, internal racks, and ordinal falling store visual sync.
- 2026-12-17 — `920dcb87` — Added `PromoCameraModel.cs`, cockpit look-around keyframes/sway, ground fixation, `--altitude-agl`, `--camera bombbay`, and timed impact vantage cuts.
- 2026-12-17 — `a0bf1089` — Added `tools/render_promo_set.py`, rendered and visually audited all 40 1080p60 MP4 promo videos (`1,937.9 MiB`, `ffprobe` 40/40 OK).
- 2026-12-17 — Updated L2 wiki pages (`owner-preferences.md`, `camera-and-hud.md`, `flight-and-landing-physics.md`), verified pre-merge checks, merged `--no-ff` into `main`, and ran full `tools/run_gates.sh`.
