# ADR-0059: Unarmed Multi-Crew Observer Stations (Mosquito FB Mk VI, C-47A) & Ar 234 B-2 Single-Seat Verification

- **Status:** Accepted
- **Date:** 2026-12-25
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md), [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md), [Spec 0108](../specs/0108-unarmed-multicrew-observer-stations.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)

## Context

Of the 33 flyable aircraft in Iron Skies, 12 carry defensive gunners (covered by [ADR-0047](0047-b17g-non-pilot-stations.md)–[ADR-0058](0058-ju52-3m-non-pilot-stations.md)). Auditing the remaining 21 aircraft identified three distinct categories that require an explicit architectural decision under [ADR-0046](0046-non-pilot-crew-stations-architecture.md):

1. **Unarmed Multi-Crew Allied Aircraft (2 aircraft) — `mosquito-fb6` and `c47`:**
   - **de Havilland Mosquito FB Mk VI Series 2 (`MM417` EG-T):** 2-man side-by-side crew under a single framed canopy (Pilot on port; **Navigator / Observer / Wireless Operator** slightly staggered aft on starboard). Zero defensive guns; pilot aims all 4× 20 mm Hispano Mk II, 4× `.303` Browning, bombs, and RP-3 rockets via the `Mk II*` reflector sight (`bombing.json` `posture = "pilot"`). Notably, `tools/blender/build_mosquito_fb6_cockpit.py` *already* models the starboard Navigator seat (`NAV_X = +0.258`, `Y = 0.675`), starboard electrical/fuel sub-panel, R.1155 side wireless console, and aft Marconi T.1154/R.1155 radio rack!
   - **Douglas C-47A-15-DK Skytrain (`42-92847`):** 3–4 flight crew (Pilot port, **Co-Pilot** starboard side-by-side, Radio Operator aft of pilot, **Navigator** aft of flight deck beneath the dorsal blown Perspex **Astrodome** at `ASTRODOME_S = 4.10`, Blender `Y = 2.90 m`). Unarmed transport (`sight = None`, 0 guns). Notably, `tools/blender/build_c47_cockpit.py` *already* models the complete starboard Co-Pilot seat (`COPILOT_X = +0.340`, `Y = 4.410`), dual rudder pedals, and starboard cranked Douglas ram's-horn yoke, while `tools/blender/build_c47.py` models the exterior dorsal `Astrodome`!
2. **Single-Seat Jet Bomber Misclassified in Bombing Code (1 aircraft) — `ar234-b2`:**
   - **Arado Ar 234 B-2 Blitz (`W.Nr. 140312`, 8./9. KG 76):** Historically a strictly **1-man single-seat jet bomber (Pilot ONLY)** with zero defensive gunners and zero non-pilot crew stations. To bomb level, the lone pilot pivoted the control column aside, engaged the **Patin PDS** three-axis autopilot, and leaned forward in his own seat into the centrally mounted **`Lotfe 7K`** tachometric bombsight (`bombing.json` already correctly records `posture: "single-seat-lean"` and `autopilot: "PatinPds"`), or used the overhead **PV 1B** periscope + **BZA 1** for glide/dive bombing and rear-view observation.
   - **Confirmed Code Bug:** `game/scripts/Main.Bombing.cs:1008-1016` (`HasDedicatedBombardierStation`) returns `true` for any aircraft with `IsGlazedNose == true || Sight == Lotfe7K`, **erroneously classifying `ar234-b2` as having a separate dedicated bombardier station**. Left unfixed, migrating to the unified `CrewManifest` would spawn a phantom non-pilot crew station on a single-seat jet!
   - **Minor Art Comment Misnomer:** `tools/blender/build_ar234_b2.py:1453` refers to the roof periscope as `RF 2C` instead of the historical **`PV 1B`** periscope.
3. **Remaining Strictly Single-Seat Aircraft (18 aircraft):**
   - 10 Allied single-seat fighters (`hurricane-mk2b`, `spitfire-mk2a`, `spitfire-mk9`, `spitfire-mk14`, `typhoon-1b`, `tempest-v`, `p38j`, `p47b`, `p47d-25`, `p51d-25`) and 8 Axis single-seat fighters/jets/interceptors (`bf109-e4`, `bf109-g6`, `bf109-k4`, `fw190-a5`, `fw190-d9`, `me262-a1a`, `me163-b1a`, `ho229-v3`). All 18 are single-crew (`pilot` only, zero `gunners.json`, `posture: "pilot"`).

## Decision

### 1. Optional Playable `CrewStationKind.Observer` Stations for `mosquito-fb6` and `c47`

Both unarmed multi-crew aircraft gain optional, authentic **`CrewStationKind.Observer`** stations declared via `crew.json` in `CrewManifest` (accessible via `F7` / station-cycling / `Ctrl+C` Crew Schematic; `F1` always returns immediately to `pilot`). Because leaving the pilot seat hands flight control to the virtual co-pilot/autopilot, **all observer stations set `RequiresLeavingPilotSeat = true`** and trigger the same airborne Spec 0069 straight-and-level `FlightAssist` (`AutopilotOrigin.AutoCrewHandoff`) as bomber stations per [ADR-0046](0046-non-pilot-crew-stations-architecture.md).

#### A. `mosquito-fb6` — Starboard Navigator / Observer Station

| Station ID | `CrewStationKind` | `CrewMemberId` | `RequiresLeavingPilotSeat` | Interior Source & Eye Datum (Body Frame) | Autopilot Handoff (Airborne) |
|---|---|---|---|---|---|
| `pilot` | `Pilot` | `pilot` | `false` | `mosquito-fb6_cockpit.glb`; eye `[0.905, -0.238, -0.850]` | Manual control (`F6` / stick breakout `>20%`) |
| `navigator` | `Observer` | `navigator` | `true` | **Shared `mosquito-fb6_cockpit.glb`** (enhanced starboard station); eye `[0.790, +0.258, -0.835]` | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |

- **Shared-Cockpit Reuse (Zero Duplicate 10 MB GLB):** Because the Mosquito's Pilot and Navigator sit side-by-side inside the exact same moulded birch-plywood canopy tub, `navigator` keeps `mosquito-fb6_cockpit.glb` active under `CockpitRigidView` and repositions the rigid camera to the starboard seat eye datum (`Blender (+0.258, 0.790, 0.835)` -> `Body [+0.790, +0.258, -0.835]`).
- **Navigator Visual Upgrades (`build_mosquito_fb6_cockpit.py`):** Retain the existing starboard Navigator seat, sloped electrical/fuel sub-panel, R.1155 side wireless console, and aft Marconi T.1154/R.1155 rack; add a stowed/foldable starboard chart kneeboard/clip, **Gee Mk II** navigation indicator unit, and bomb-selector/fuzing switch box on the starboard sill/coaming without obstructing the pilot's view from the port seat. Keep `bombing.json` `posture = "pilot"` unchanged (pilot aims all forward weapons and bombs via `Mk II*` reflector sight).

#### B. `c47` — Co-Pilot Seat & Navigator Dorsal Astrodome Stations

| Station ID | `CrewStationKind` | `CrewMemberId` | `RequiresLeavingPilotSeat` | Interior Source & Eye Datum (Body Frame) | Autopilot Handoff (Airborne) |
|---|---|---|---|---|---|
| `pilot` | `Pilot` | `pilot` | `false` | `c47_cockpit.glb`; eye `[4.480, -0.340, -1.220]` | Manual control (`F6` / stick breakout `>20%`) |
| `copilot` | `Observer` | `copilot` | `true` | **Shared `c47_cockpit.glb`** (existing starboard seat); eye `[4.480, +0.340, -1.220]` | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `navigator_astrodome` | `Observer` | `navigator` | `true` | Dedicated compact **`c47_stations.glb`**; eye `[2.900, 0.000, -1.780]` (inside dorsal blown Perspex astrodome at `ASTRODOME_S = 4.10`) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |

- **Co-Pilot Station (`copilot`):** Reuses `c47_cockpit.glb` directly (already populated with starboard seat, rubber heel mat, dual rudder pedals, and cranked Douglas ram's-horn yoke). Optionally slave the starboard yoke and pedals to pilot flight-control deflections so the Co-Pilot seat feels alive when `FlightAssist` flies the transport.
- **Navigator Astrodome Station (`navigator_astrodome`):** Dedicated lightweight `c47_stations.glb` (`Station_navigator_astrodome_Root`, `EyeTrack_navigator_astrodome`, built by `tools/blender/build_c47_stations.py`, ADR-0015 Protected) directly beneath the dorsal blown Perspex astrodome (`ASTRODOME_S = 4.10`, `Body X = +2.90 m`): circular cast aluminum astrodome clamping collar, clear double-sided Perspex hemisphere, standing navigation step, starboard chart table with dead-reckoning protractor and **A-10 bubble sextant** stowage, forward bulkhead doorway to the flight deck, and US Interior Green / Zinc Chromate framing. `AircraftVisual.SetActiveCrewStation(...)` hides only `ExteriorHideCap_navigator_astrodome` (exterior opaque `AstrodomeWell` plug and exterior single-sided `Astrodome` shell) when occupied, giving a full 360° horizon and celestial lookout over the C-47's wings, twin R-1830 engines, and tailplane.

### 2. Explicit `ar234-b2` Single-Seat Verification & `Main.Bombing.cs` Bug Fix

1. **`CrewManifest` for `ar234-b2` contains ONLY `pilot` (`RequiresLeavingPilotSeat = false`):**
   - Zero `CrewStationKind.Gunner`, zero `CrewStationKind.Bombardier`, zero `CrewStationKind.Observer`.
   - `F7` produces a clean status notice (`No defensive gunner stations on this aircraft`); `Ctrl+C` schematic is suppressed on single-seat aircraft.
2. **Fix `HasDedicatedBombardierStation` in `game/scripts/Main.Bombing.cs:1008-1016`:**
   - Replace the heuristic `spec.Station.IsGlazedNose || spec.Sight is Lotfe7K ...` with an explicit check against `CrewManifest` (or `!string.Equals(spec.Station.Posture, "single-seat-lean", ...)` backed by `CrewManifest.HasNonPilotBombardier`).
   - Pressing the bombsight view key (`V` / `F8` eyepiece toggle) in `ar234-b2` enters **pilot-seat lean mode** directly inside `ar234-b2_cockpit.glb` (moving the camera forward/down from pilot eye `[3.50, 0.0, -0.22]` to the `Lotfe 7K` eyepiece `[3.95, 0.0, 0.05]`), engages/allows the historical **Patin PDS** 3-axis bombing autopilot (`BombingAutopilot`), and **never** creates a separate bombardier crew station or spawns an extra crewman.
   - Keep secondary **BZA 1** / overhead **PV 1B** periscope dive-aiming behavior inside the pilot cockpit, and correct the misleading `RF 2C` comment in `tools/blender/build_ar234_b2.py:1453` to **`PV 1B`**.
3. **Confirm all 18 single-seat fighters/jets remain strictly single-seat:** No `CrewManifest` non-pilot stations, no `gunners.json`, no auto-autopilot side effects.

## Authoritative Historical Sources

- Air Ministry *A.P. 2019F — Pilot's Notes for Mosquito FB Mk VI* (2-man side-by-side crew, pilot-aimed fixed armament & bombs, starboard navigator/wireless duties).
- USAAF *T.O. 01-40NC-1 — Flight Operating Instructions for Army Models C-47 and C-47A Airplanes* (flight-deck layout, navigator compartment, dorsal astrodome station).
- RLM *D.(Luft) T.2234 B-2 — Ar 234 B-2 Flugzeug-Handbuch* & Smithsonian NASM *Arado Ar 234 B-2 (W.Nr. 140312)* documentation (single-seat cockpit, central `Lotfe 7K` + Patin PDS autopilot + `PV 1B` periscope + `BZA 1`).

## Alternatives Considered

1. **Omit observer stations on `mosquito-fb6` and `c47` entirely:** Rejected. Both aircraft are historically multi-crew, already have high-detail starboard crew seats modeled inside their existing 10 MB hero cockpit GLBs, and C-47's dorsal astrodome is an iconic WW2 navigation station. Exposing them via `CrewStationKind.Observer` delivers authentic crew-station immersion and validates the unified `CrewManifest` + autopilot handoff architecture on non-combat crew roles at minimal asset cost.
2. **Treat `ar234-b2`'s `Lotfe 7K` as a separate `CrewStationKind.Bombardier` station to reuse bomber HUD code:** Rejected. The Ar 234 B-2 was famously the world's first operational single-seat jet bomber; faking a second crewman violates historical authenticity and breaks the `RequiresLeavingPilotSeat` invariant. Fixing `HasDedicatedBombardierStation` keeps `ar234-b2` clean and faithful.
3. **Build a separate `mosquito-fb6_stations.glb` duplicating the birch-plywood canopy:** Rejected. Duplicating the ~10 MB Mosquito cockpit canopy would waste package size and create visual divergence from the pilot view; moving the rigid camera to the existing starboard Navigator seat inside `mosquito-fb6_cockpit.glb` keeps the package lean and preserves animated instruments and canopy lighting.

## Consequences

- **Gameplay:** Mosquito pilots can hand off straight-and-level flight to look out from the Navigator's seat beside the Marconi wireless rack; C-47 pilots can step into the Co-Pilot seat or climb into the dorsal Perspex Astrodome for 360° scenic and navigation observation while `FlightAssist` holds level cruise.
- **Correctness:** Eliminates the `ar234-b2` single-seat misclassification bug in `Main.Bombing.cs`, cleanly separating single-seat pilot-lean bombsights (`RequiresLeavingPilotSeat = false`) from multi-crew bombardier compartments (`RequiresLeavingPilotSeat = true`).
- **Package Budget:** Zero new `.glb` for `mosquito-fb6` (in-place enhancement of `mosquito-fb6_cockpit.glb`), zero new `.glb` for `ar234-b2`, and one compact `c47_stations.glb` (target `<= 1.8 MB` for the single astrodome/navigator compartment).
- **Licensing:** `tools/blender/build_c47_stations.py`, `c47_stations.glb`, and cockpit script updates are project-original art under `LICENSE-ASSETS.md` ([ADR-0015](0015-open-code-protected-assets.md)); `Main.Bombing.cs` and `CrewManifest` code are MIT.
