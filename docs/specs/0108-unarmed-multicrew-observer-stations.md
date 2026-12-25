# Spec 0108: Unarmed Multi-Crew Observer Stations (Mosquito FB Mk VI, C-47A) & Ar 234 B-2 Single-Seat Fix

- **Status:** done
- **Updated:** 2026-12-25
- **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0059](../adr/0059-unarmed-multicrew-observer-stations.md), [Spec 0095](0095-non-pilot-crew-stations-core.md), [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md), [Spec 0090](0090-mouse-bombsight-and-gunners.md), [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)

## Goal

Complete the fleet-wide non-pilot station coverage across all 33 aircraft by implementing optional **`CrewStationKind.Observer`** stations on the two unarmed multi-crew Allied aircraft (**de Havilland Mosquito FB Mk VI** and **Douglas C-47A Skytrain**) and fixing the single-seat bombardier misclassification bug on **Arado Ar 234 B-2 Blitz**, per [ADR-0059](../adr/0059-unarmed-multicrew-observer-stations.md):

1. **`mosquito-fb6`:** Add optional playable `navigator` (`CrewStationKind.Observer`, `RequiresLeavingPilotSeat = true`, declared in `game/assets/aircraft/mosquito-fb6/crew.json`) reusing the existing hero `mosquito-fb6_cockpit.glb` starboard seat (`NAV_X = +0.258`, staggered aft of pilot), enhanced with a stowed/foldable starboard chart kneeboard, **Gee Mk II** indicator unit, and bomb-selector/fuzing switch box, with airborne Spec 0069 straight-and-level `FlightAssist` handoff.
2. **`c47`:** Add two optional playable `CrewStationKind.Observer` stations (`RequiresLeavingPilotSeat = true` -> airborne Spec 0069 `FlightAssist` handoff, declared in `game/assets/aircraft/c47/crew.json`):
   - `copilot` reusing existing hero `c47_cockpit.glb` starboard flight-deck seat (`COPILOT_X = +0.340`) with animated slaved yoke/pedals;
   - `navigator_astrodome` backed by a compact dedicated `c47_stations.glb` interior compartment directly beneath the dorsal blown Perspex astrodome (`ASTRODOME_S = 4.10`, `Body X = +2.90 m`) for 360° celestial and horizon observation.
3. **`ar234-b2`:** Fix `HasDedicatedBombardierStation` in [Main.Bombing.cs](../../game/scripts/Main.Bombing.cs) so `ar234-b2` is strictly a **1-man single-seat jet bomber** (`CrewManifest` = `pilot` ONLY, `RequiresLeavingPilotSeat = false`), keeping pilot-seat lean into `Lotfe 7K` + **Patin PDS** bombing autopilot + overhead **PV 1B** periscope / **BZA 1** cleanly inside `ar234-b2_cockpit.glb` without spawning any phantom second crew station. Correct the `RF 2C` comment misnomer in [build_ar234_b2.py](../../tools/blender/build_ar234_b2.py) to `PV 1B`.
4. **Fleet completeness regression test:** Verify all 18 remaining strictly single-seat fighters/jets (`hurricane-mk2b`, `spitfire-mk2a/9/14`, `typhoon-1b`, `tempest-v`, `p38j`, `p47b`, `p47d-25`, `p51d-25`, `bf109-e4/g6/k4`, `fw190-a5/d9`, `me262-a1a`, `me163-b1a`, `ho229-v3`) plus `ar234-b2` expose `pilot` only in `CrewManifest`.

## Current State

- **`mosquito-fb6` (`mosquito-fb6_cockpit.glb` = `10,247 KB`, `mosquito-fb6_lod0.glb` = `14,859 KB`):**
  - No `gunners.json` (correct); [bombing.json](../../game/assets/aircraft/mosquito-fb6/bombing.json) sets `sight: "ReflectorDive"`, `sightVariantId: "mk2-star"`, `posture: "pilot"`, `autopilot: "None"` (correct).
  - [build_mosquito_fb6_cockpit.py](../../tools/blender/build_mosquito_fb6_cockpit.py) already models the starboard Navigator seat (`NAV_X = 0.258`, `Y = 0.675`, canvas upholstery), sloped electrical/fuel sub-panel, starboard R.1155 wireless side console (`Y = 0.885`), and aft Marconi T.1154/R.1155 radio rack (`Y = 0.470`), but there is no playable camera station to sit in the navigator's seat.
- **`c47` (`c47_cockpit.glb` = `10,131 KB`, `c47_lod0.glb` = `13,715 KB`):**
  - No `gunners.json` (correct); [bombing.json](../../game/assets/aircraft/c47/bombing.json) sets `sight: "None"`, `posture: "pilot"`, `autopilot: "None"` (correct).
  - [build_c47_cockpit.py](../../tools/blender/build_c47_cockpit.py) already models the complete starboard Co-Pilot seat (`COPILOT_X = 0.340`, `Y = 4.410`), heel mat, dual rudder pedals, and starboard cranked Douglas yoke (`animate=False`), plus the aft navigator doorway bulkhead (`Y = 4.060`).
  - [build_c47.py](../../tools/blender/build_c47.py) models the exterior dorsal `Astrodome` (`ASTRODOME_S = 4.10`, `Y = 2.90 m`), `AstrodomeSill`, and opaque `AstrodomeWell` plug (`mats["cockpit_dark"]`), but there is no interior astrodome station or playable Co-Pilot / Navigator view.
- **`ar234-b2` (`ar234-b2_cockpit.glb` = `9,174 KB`, `ar234-b2_lod0.glb` = `12,989 KB`):**
  - No `gunners.json` (correct); [bombing.json](../../game/assets/aircraft/ar234-b2/bombing.json) correctly sets `sight: "Lotfe7K"`, `secondarySight: "ReflectorDive"` (`bza-1`), `autopilot: "PatinPds"`, `eyeBody: [3.95, 0.0, 0.05]`, `opticalFlatBody: [4.08, 0.0, 0.56]`, `isGlazedNose: true`, `posture: "single-seat-lean"`.
  - **Bug in [Main.Bombing.cs](../../game/scripts/Main.Bombing.cs#L1008-L1016):** `HasDedicatedBombardierStation` evaluates `spec.Station.IsGlazedNose || spec.Sight is ... or BombsightKind.Lotfe7K`, returning `true` for `ar234-b2` despite `posture == "single-seat-lean"`.
  - **Comment misnomer in [build_ar234_b2.py](../../tools/blender/build_ar234_b2.py#L1450-L1455):** Calls the roof periscope `RF 2C` instead of the historical `PV 1B`.

## Requirements & Constraints

- **Core dependency:** Depends on [Spec 0095](0095-non-pilot-crew-stations-core.md) (`CrewManifest`, `crew.json` loader, `CrewStationKind.Observer`, `RequiresLeavingPilotSeat`, `FlightAssist` `AutoCrewHandoff`, `CockpitRigidView` multi-seat interior camera, `AircraftVisual.SetActiveCrewStation`).
- **Shared-cockpit efficiency:** `mosquito-fb6` `navigator` and `c47` `copilot` MUST reuse their existing hero `*_cockpit.glb` scenes (no duplicate 10 MB canopy/flight-deck `.glb` files).
- **Single-seat invariant:** `ar234-b2` MUST NEVER expose a second crew member or `RequiresLeavingPilotSeat = true` station; leaning forward into `Lotfe 7K` keeps `ar234-b2_cockpit.glb` active and continues to support `PatinPds` bombing autopilot seamlessly.
- **Autopilot discipline:** Entering `mosquito-fb6` `navigator`, `c47` `copilot`, or `c47` `navigator_astrodome` while airborne (`!OnGround && SpeedMs >= 20 m/s`) auto-engages pure Spec 0069 straight-and-level `FlightAssist` (`AutoCrewHandoff`); returning to `pilot` (`F1`) keeps smooth stick breakout (`>20%` or `F6`).
- **Clean observer HUD:** In all `Observer` stations, hide pilot engine gauges (`ENGINES ×2`), hide pilot key-legend bar, and render zero crosshairs/reticles; allow full smooth mouse / `MMB` / OpenTrack free-look and `Ctrl+C` clickable Crew Schematic.
- **File size & licensing:** C# changes respect `<= 1,200` lines (`tools/check_file_sizes.py`). `tools/blender/build_c47_stations.py`, `c47_stations.glb`, and Blender cockpit edits are project-original art under `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)); C# code and unit tests are MIT.
- **Package size budget:** Zero new `.glb` for `mosquito-fb6` or `ar234-b2`; `c47_stations.glb` target **`<= 1.8 MB`**.

## Target Configuration & Asset Deliverables

### 1. Target `CrewManifest` Entries

| Aircraft | Station ID | Kind | `CrewMemberId` | `RequiresLeavingPilotSeat` | Interior Source | Eye Datum (Body m) | Planform Norm Pos `(x, y)` |
|---|---|---|---|---|---|---|---|
| `mosquito-fb6` | `pilot` | `Pilot` | `pilot` | `false` | `mosquito-fb6_cockpit.glb` | `[0.905, -0.238, -0.850]` | `(0.44, 0.30)` |
| `mosquito-fb6` | `navigator` | `Observer` | `navigator` | `true` | `mosquito-fb6_cockpit.glb` (shared) | `[0.790, +0.258, -0.835]` | `(0.56, 0.34)` |
| `c47` | `pilot` | `Pilot` | `pilot` | `false` | `c47_cockpit.glb` | `[4.480, -0.340, -1.220]` | `(0.44, 0.13)` |
| `c47` | `copilot` | `Observer` | `copilot` | `true` | `c47_cockpit.glb` (shared) | `[4.480, +0.340, -1.220]` | `(0.56, 0.13)` |
| `c47` | `navigator_astrodome` | `Observer` | `navigator` | `true` | `c47_stations.glb` | `[2.900, 0.000, -1.780]` | `(0.50, 0.21)` |
| `ar234-b2` | `pilot` | `Pilot` | `pilot` | `false` | `ar234-b2_cockpit.glb` (`Lotfe 7K` lean is pilot posture) | `[3.500, 0.000, -0.220]` (lean `[3.950, 0.000, +0.050]`) | Single-seat (no schematic) |

### 2. Code & 3D Asset Deliverables

- **`ar234-b2` single-seat fix (`game/scripts/Main.Bombing.cs`, `CrewManifest`):**
  - Replace `HasDedicatedBombardierStation(BombingSpec? spec)` (`Main.Bombing.cs:1008-1016`) so it checks `CrewManifest.HasNonPilotBombardier` (and explicitly returns `false` when `spec.Station.Posture == "single-seat-lean"`).
  - Verify `ar234-b2` bombsight lean toggle (`V` / `F8`) shifts the rigid pilot cockpit camera cleanly into `ar234-b2_cockpit.glb`'s `Lotfe 7K` eyepiece without hiding the hero cockpit or triggering `AutoCrewHandoff` (while preserving `PatinPds` `BombingAutopilot` engagement).
  - Fix the `RF 2C` -> `PV 1B` comment in [build_ar234_b2.py](../../tools/blender/build_ar234_b2.py#L1450-L1455).
- **`mosquito-fb6` Navigator enhancement (`tools/blender/build_mosquito_fb6_cockpit.py` -> `mosquito-fb6_cockpit.glb`):**
  - Verify clearance from `NavigatorEye` (`Blender (+0.258, 0.790, 0.835)`) to the starboard canopy arch and forward windscreen framing (zero canopy clipping; clear forward/starboard/downward view).
  - Add compact starboard navigator details strictly clear of pilot sightlines: stowed/angled chart kneeboard clip, **Gee Mk II** CRT/indicator housing beneath starboard coaming, and RAF bomb-selector/fuzing switch box on the lower starboard sill.
- **`c47` Co-Pilot & Navigator Astrodome (`tools/blender/build_c47_cockpit.py`, `tools/blender/build_c47.py`, new `tools/blender/build_c47_stations.py` -> `c47_stations.glb`):**
  - In `build_c47_cockpit.py`, enable animation contract binding for the starboard Co-Pilot yoke and rudder pedals (`animate=True` slaved to control deflections) so flight controls move authentically when viewed from the Co-Pilot seat.
  - In `build_c47.py`, tag `ExteriorHideCap_navigator_astrodome` (`Astrodome`, `AstrodomeWell`) so `AircraftVisual.SetActiveCrewStation(...)` removes the opaque exterior plug when the player occupies the astrodome while keeping the wings, twin R-1830 engines, propellers, HF wire aerials, and tailplane visible outside.
  - Author `tools/blender/build_c47_stations.py` -> `game/assets/aircraft/c47/model/c47_stations.glb` (`<= 1.8 MB`, canonical [Spec 0095](0095-non-pilot-crew-stations-core.md) `Station_navigator_astrodome_Root` + `EyeTrack_navigator_astrodome`, shaded with `cockpit_rigid.gdshaderinc`): circular cast-aluminum astrodome clamping ring with radial latches, clear double-sided blown Perspex hemisphere (`ASTRODOME_S = 4.10`, `Body X = +2.90 m`), standing navigation step platform, starboard chart table with map/protractor and stowed **A-10 bubble sextant**, forward bulkhead doorway toward the flight deck, and US Interior Green / Zinc Chromate interior stringers.

## Plan

1. [x] **Fix `ar234-b2` single-seat classification in `Main.Bombing.cs` & verify `CrewManifest` across all 19 single-seat aircraft:** Replace `HasDedicatedBombardierStation` heuristic with `CrewManifest`-backed lookup; confirm `ar234-b2` exposes `pilot` only (`RequiresLeavingPilotSeat = false`), preserves `Lotfe 7K` lean + `PatinPds` + `BZA 1`/`PV 1B` behavior inside `ar234-b2_cockpit.glb`, and fix the `RF 2C` -> `PV 1B` comment in [build_ar234_b2.py](../../tools/blender/build_ar234_b2.py).
2. [x] **Add `crew.json` observer definitions for `mosquito-fb6` and `c47`:** Register `navigator` in `game/assets/aircraft/mosquito-fb6/crew.json` and `copilot` + `navigator_astrodome` in `game/assets/aircraft/c47/crew.json`, all with `CrewStationKind.Observer` and `RequiresLeavingPilotSeat = true` wired to Spec 0069 `AutoCrewHandoff`.
3. [x] **Upgrade `mosquito-fb6_cockpit.glb` starboard Navigator details & validate eye clearance:** Add Gee Mk II indicator, bomb-selector/fuzing box, and compact chart kneeboard clip in [build_mosquito_fb6_cockpit.py](../../tools/blender/build_mosquito_fb6_cockpit.py), audit BVH clearance at `EyeTrack_navigator`, and rebuild `mosquito-fb6_cockpit.glb` under `flock /tmp/iron-skies-blender.lock`.
4. [x] **Upgrade `c47_cockpit.glb` Co-Pilot controls, tag `c47` exterior astrodome hide group & build `c47_stations.glb`:** Slave Co-Pilot yoke/pedals in [build_c47_cockpit.py](../../tools/blender/build_c47_cockpit.py), tag `ExteriorHideCap_navigator_astrodome` in [build_c47.py](../../tools/blender/build_c47.py), author `tools/blender/build_c47_stations.py` -> `c47_stations.glb` (`<= 1.8 MB`), and rebuild under `flock /tmp/iron-skies-blender.lock`.
5. [x] **Reimport, capture & visual sign-off:** Run mandatory Godot headless reimport, revert stray `.import`/`default_bus_layout.tres` diffs, capture live screenshots of `mosquito-fb6` (`navigator`), `c47` (`copilot` + `navigator_astrodome` forward/aft/side), and `ar234-b2` (pilot + `Lotfe 7K` single-seat lean) under isolated `XDG_DATA_HOME` + `flock /tmp/iron-skies-gpu.lock`, confirming unobstructed views, live instruments/yoke motion, clean HUD, and zero `AstrodomeWell` blockage.
6. [x] **Run full required verification gates & update docs/wiki:** Verify `c47_stations.glb` package size, run `python3 tools/check_crew_stations.py`, `dotnet test`, `dotnet build`, `check_file_sizes.py`, `check_licenses.py`, `check_docs.py`, and `tools/run_gates.sh --changed origin/main`.

## Acceptance & Verification

- **Unit, build & doc gates:**
  ```bash
  python3 tools/check_crew_stations.py
  dotnet test tests/IronSkies.FlightModel.Tests -c Release
  dotnet build game/IronSkies.Game.csproj
  python3 tools/check_file_sizes.py
  python3 tools/check_licenses.py
  python3 tools/check_docs.py
  ```
- **Automated unit & regression assertions (`IronSkies.FlightModel.Tests`):**
  - `mosquito-fb6`: `CrewManifest` has 2 stations (`pilot`, `navigator`); `navigator.Kind == Observer` and `RequiresLeavingPilotSeat == true`; `bombing.json` remains `posture == "pilot"`.
  - `c47`: `CrewManifest` has 3 stations (`pilot`, `copilot`, `navigator_astrodome`); both observer stations have `RequiresLeavingPilotSeat == true`; airborne transition engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`).
  - `ar234-b2`: `CrewManifest` has **exactly 1 station (`pilot`)**; `HasDedicatedBombardierStation` returns `false`; `RequiresLeavingPilotSeat` is never `true`; `Lotfe 7K` lean engages `PatinPds` normally without creating a second crewman.
  - All 18 single-seat fighters/jets (`hurricane-mk2b`, `spitfire-mk2a/9/14`, `typhoon-1b`, `tempest-v`, `p38j`, `p47b`, `p47d-25`, `p51d-25`, `bf109-e4/g6/k4`, `fw190-a5/d9`, `me262-a1a`, `me163-b1a`, `ho229-v3`) expose `pilot` only in `CrewManifest`.
- **Blender build, Godot reimport & live visual capture (isolated `XDG_DATA_HOME`):**
  ```bash
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_mosquito_fb6_cockpit.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_c47.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_c47_cockpit.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_c47_stations.py
  godot --headless --path game --import
  git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true
  flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME="$PWD/build/gates/xdg-spec0108" \
    godot --path game -- --aircraft c47 --camera crew:navigator_astrodome
  ```
- **Visual sign-off checklist:**
  - `mosquito-fb6` `navigator`: Clean starboard canopy framing, R.1155 console, Gee Mk II & bomb-selector switches visible, unobstructed view of pilot panel & starboard Merlin 25 engine; zero HUD crosshairs or pilot gauge boxes.
  - `c47` `copilot`: Authentic starboard flight-deck perspective with moving ram's-horn yoke and readable center/engine instruments.
  - `c47` `navigator_astrodome`: Unobstructed 360° panorama through clear double-sided Perspex astrodome with clamping ring, chart table/sextant below, and exterior wings/R-1830 engines/tailplane visible outside (zero `AstrodomeWell` opaque cylinder).
  - `ar234-b2`: Clean single-seat pilot cockpit and `Lotfe 7K` lean view; `F7` reports no gunner stations; `Ctrl+C` schematic is not shown.
- **Merge gate:** `./tools/run_gates.sh --changed origin/main` passes green.

## Risks & Decisions

- **Risk — `c47` `AntennaMast` proximity aft of the dorsal astrodome:** In [build_c47.py](../../tools/blender/build_c47.py#L1603-L1608), the dorsal HF antenna mast sits at `s = 4.75` (`0.65 m` aft of `ASTRODOME_S = 4.10`). **Mitigation:** Historically authentic! Looking dead aft from the astrodome naturally sees the slender `1.4 cm` dorsal HF mast and twin tensioned wire aerials leading to the fin tip — confirm clean rendering with no Z-fighting against the astrodome rim.
- **Risk — `mosquito-fb6` starboard navigator props encroaching on pilot FOV:** **Mitigation:** Re-run the existing pilot card/BVH clearance audit inside [build_mosquito_fb6_cockpit.py](../../tools/blender/build_mosquito_fb6_cockpit.py) and inspect both pilot and navigator live captures before merge.
- **Decision (locked in [ADR-0059](../adr/0059-unarmed-multicrew-observer-stations.md)):** Reuse existing `mosquito-fb6_cockpit.glb` and `c47_cockpit.glb` for shared-cabin observer seats rather than duplicating 10 MB cockpit assets; enforce `ar234-b2` as strictly single-seat.

## Remaining Work

- None (all observer stations and `ar234-b2` single-seat fix delivered and verified: `mosquito-fb6` shared-cockpit `navigator`, `c47` shared-cockpit `copilot` + `c47_stations.glb` `472.5 KB` / `9,576` tris 360° dorsal Perspex `navigator_astrodome` w/ clamping collar & brass latches, `ar234-b2` strictly pilot-only + `PV 1B` comment fix, `18/18` single-seat fighters pilot-only, Round 2 live GPU QA PASS).

## Changelog

- **2026-12-25:** Initial proposed specification authored against [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and [ADR-0059](../adr/0059-unarmed-multicrew-observer-stations.md).
- **2026-12-25 (`feature/0096-0108-fleet-stations`):** Completed all 6 plan items (`mosquito-fb6`/`c47` `crew.json`, `c47_stations.glb` dorsal Perspex astrodome, `ar234-b2` `single-seat-lean` fix & `PV 1B` comment fix, `--crew-station-test` `14/14 + ar234`, Round 2 live GPU QA PASS); marked **done**.
