# ADR-0054: Vickers Wellington B Mk X Non-Pilot Crew Stations & Tail Turret Repair

- **Status:** Accepted
- **Date:** 2026-12-25
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md), [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md), [Spec 0103](../specs/0103-wellington-bx-non-pilot-stations.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md)

## Context

The Iron Skies `wellington-bx` models **Vickers Wellington B Mk X `HE239` (NA-Y, 428 Squadron RCAF, 1943–44, 2× Bristol Hercules VI/XVI radial engines)** with Barnes Wallis's signature geodetic airframe. Our codebase, historical, and visual audits exposed two **critical defects unique to `wellington-bx`** in addition to the fleet-wide non-pilot station overhaul:

1. **Phantom waist beam guns in `gunners.json` (`beam_left` and `beam_right`):**
   - `game/assets/aircraft/wellington-bx/gunners.json` currently defines 4 mounts (`nose`, `tail`, `beam_left`, `beam_right`).
   - Historically, while early Wellington **Mk IC** bombers added waist beam guns after deleting the retractable FN.25 ventral "dustbin", RAF Bomber Command **Wellington B Mk III and B Mk X** operated with a **5-man crew and NO waist beam guns** (plain doped-fabric geodetic fuselage sides and escape panels).
   - Visually, `tools/blender/build_wellington_bx.py:831` explicitly stripped the museum circular waist cutaway hatch, leaving `wellington-bx_lod0.glb` with **0 gun tris, 0 glass tris, and 0 frame tris** at both beam stations. Entering `beam_left`/`beam_right` floats the camera `+1.00 m` outside smooth bare rear fuselage fabric and fires bullets out of solid skin!
2. **CRITICAL 3D EXTERIOR DEFECT — Missing FN.20 tail turret in `wellington-bx_lod0.glb`:**
   - Mesh/raycast audit confirmed **`0` gun tris, `0` glass tris, and `0` frame tris** around the Wellington tail pivot `[-8.65, 0.0, -0.15]`!
   - `wellington-bx_lod0.glb` terminates at a bare elliptical recessed bulkhead plate (`TurretBulkheads` at `Y = -8.54 m`, `build_wellington_bx.py:1035`) with **NO Frazer-Nash FN.20 tail cupola, NO glazing, and NO 4× `.303` barrels** — even in exterior chase views, the Wellington is visibly missing its entire tail turret!
3. **Turret arc, slew, and tail ammo discrepancies in `gunners.json`:**
   - **Nose (FN.5 / FN.5A, 2× `.303`):** `ammo: 600 rpg` and `computingSight: false` are historically **correct**, but azimuth `[-75, +75]` and elevation `[-40, +45]` are narrower than historical `[-95, +95]` and `[-45, +60]`.
   - **Tail (FN.20 / FN.20A, 4× `.303`):** `ammo: 1,000 rpg` is less than half the historical **`2,500 rpg` (`10,000` total)** via fuselage tracks and servo-feed from mid-fuselage boxes; azimuth `[105, 255]` and elevation `[-40, +50]` are tighter than `[90, 270]` and `[-45, +60]`; slew `48/43°/s` exceeds the hydraulic `35°/s` rate.
4. **Broken bombardier view and missing autopilot handoff:** Live capture of `wellington-bx` Bombardier mode shows a jagged checkerboard mesh artifact behind a floating black cube inside a floating black torus (`BombardierCameraRig.BuildNoseFrameNode()`) with an overhead clipping turret ring, and leaving the pilot seat does not engage Spec 0069 straight-and-level `FlightAssist`.

## Decision

We lock the following authoritative crew roster, phantom-mount removal, exterior tail-turret repair, turret parameters, and geodetic 3D interior plan for `wellington-bx`:

### 1. Historical Crew Roster, Removal of Phantom Waist Guns & Playable `CrewManifest`

Wellington B Mk X `HE239` carried a **5-man crew**: Pilot (single pilot, port cockpit), Navigator (chart table aft of cockpit), **Air Bomber / Front Gunner** (dual-role prone chin bomb aimer and FN.5 nose gunner), Wireless Operator (mid-fuselage), and **Rear Gunner** (FN.20 tail turret).

- **Remove `beam_left` and `beam_right` permanently from `wellington-bx/gunners.json`** (and do not add waist gun windows to `build_wellington_bx.py`), aligning `wellington-bx` with Bomber Command B Mk X armament (**2 powered turrets, 6× `.303 Browning Mk II` total**).
- Expose **4 stations** in `CrewManifest` (1 pilot + 3 playable non-pilot stations):

| Station ID | `CrewStationKind` | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount / Sight | Autopilot Handoff (Airborne) |
|---|---|---|---|---|---|
| `pilot` | `Pilot` | `pilot` | `false` | Hero cockpit (`wellington-bx_cockpit.glb`) | Manual control (`F6` / stick breakout `>20%`) |
| `bombardier` | `Bombardier` | `air_bomber` | `true` | Prone lower glazed chin window beneath FN.5 turret; **RAF Mk XIV** vector sight, `VirtualPilotPdi` | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` active |
| `nose` | `Gunner` | `air_bomber` | `true` | Mount `0` — **Frazer-Nash FN.5 / FN.5A** (2× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `tail` | `Gunner` | `rear_gunner` | `true` | Mount `1` — **Frazer-Nash FN.20 / FN.20A** (4× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |

Dual-role crew rule: `bombardier` and `nose` share `CrewMemberId = "air_bomber"`. While the player occupies `bombardier`, the AI nose gunner is stood down because the Air Bomber is lying prone in the lower glazed chin beneath the FN.5 turret.

### 2. Authoritative Turret, Weapon, Slew, Sight & Interrupter Specification

| Mount ID | Turret & Drive | Weapon & Count | RPM | Ammo (`rpg` / total) & Feed | Azimuth (deg) | Elevation (deg) | Slew Az / El (°/s) | Sight (`computingSight`) | Interrupter / Cutout Zones |
|---|---|---|---|---|---|---|---|---|---|
| `nose` | **Frazer-Nash FN.5 / FN.5A** (hydraulic) | 2× `.303 Browning Mk II` | `1150` | **`600` / `1,200`** (Wellington FN.5 internal armrest boxes; already accurate) | `[-95, +95]` | `[-45, +60]` | `45` / `40` | **Mk II / Mk III** reflector (`false`) | Forward nose rim & Hercules propeller disc aft-beam cutouts |
| `tail` | **Frazer-Nash FN.20 / FN.20A** (hydraulic, `0.25°/s` fine creep) | 4× `.303 Browning Mk II` | `1150` | **`2,500` / `10,000`** (mid-fuselage boxes + servo-fed flexible steel tracks) | `[90, 270]` | `[-45, +60]` | `35` / `35` | **Mk III** reflector (`false`) | Tall single vertical fin & tailplane leading/trailing edge cutouts near `az = ±90°` |

### 3. Mandatory Exterior FN.20 Tail Turret Repair & Geodetic 3D Interior Pack (ADR-0015 Protected)

1. **Exterior `wellington-bx_lod0/1/2.glb` Repair (`tools/blender/build_wellington_bx.py`):**
   - Build a full blueprint-verified exterior **Frazer-Nash FN.20** quad-`.303` tail turret mounted cleanly aft of the elliptical `TurretBulkheads` sternpost (`Y = -8.54 m`, pivot `Body [-8.65, 0.0, -0.15]`): curved framed Perspex cupola, external ring collar, twin outboard gun-slot fairings, internal shadow cradle, and 4× `.303 Browning` barrels matching `barrelLateralOffsetsM = [-0.30, -0.18, 0.18, 0.30]` and `barrelLengthM = 0.66 m`.
   - Export both exterior turrets as animated contract nodes (`ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose`, `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail`) driven by `GunnerSystem`, rebuild `wellington-bx_lod0.glb`, `lod1.glb`, and `lod2.glb`, run the mandatory Godot reimport, and verify exterior silhouette and proportions per [ADR-0009](0009-aircraft-visual-review-loop.md) and [ADR-0010](0010-blueprint-driven-aircraft.md).
2. **Dedicated Interior Pack (`wellington-bx_stations.glb`):** Authored by `tools/blender/build_wellington_bx_stations.py` importing shared Frazer-Nash FN.5/FN.20 weapon and sight kits from `tools/blender/gunner_station_kit.py` (project-original art under `LICENSE-ASSETS.md` per [ADR-0015](0015-open-code-protected-assets.md)):
   - **Iconic Barnes Wallis Geodetic Interior:** Looking aft from the FN.5 nose cupola or forward through the tail-turret access doors reveals the unmistakable **diagonal crisscross alloy geodetic lattice** backed by doped linen fabric (`RAF Interior Grey-Green` metalwork + warm dark doped inner fabric) — immediately distinguishing the Wellington's interior from stressed-skin Lancasters and Halifaxes.
   - **FN.5 Nose Turret (`Station_nose_Root`):** Cramped framed Perspex nose cupola perched above the bomb-aimer's chin compartment; twin `.303 Browning Mk II` breeches beside the 600-round armrest boxes; Palmer dual hydraulic handlebars; centered **Mk II / Mk III** 3D reflector sight (`SightCombiner_nose`) for `EyeAds_nose` (`RMB` ADS).
   - **FN.20 Tail Turret (`Station_tail_Root`):** Isolated rear compartment behind the long geodetic tail tunnel and twin Perspex access doors; Bomber Command cut-out central night viewing panel; 9 mm frontal armour plate; four `.303 Browning` breeches in L/R pairs with servo steel ammunition tracks; Palmer handlebars and centered **Mk III** 3D reflector sight (`SightCombiner_tail`). Looking forward/outboard displays the tall single Wellington fin and fabric-covered tailplane.
   - **Prone Lower Chin Bomb Aimer (`Station_bombardier_Root`):** Clean glazed lower chin compartment directly below the FN.5 turret ring; flat lower aiming panel, prone cushion, intercom/selector box, and detailed 3D **RAF Mk XIV** vector bombsight replacing the broken `BombardierCameraRig` primitive cube/torus and eliminating the exterior checkerboard bleed-through.
3. **Selective Exterior Hiding & Clean HUD:** `AircraftVisual.SetActiveCrewStation(...)` hides only the occupied `ExteriorHideCap_<id>` group (`ExteriorHideCap_nose`, `ExteriorHideCap_tail`, `ExteriorHideCap_bombardier`) when inside that station while preserving exterior Hercules nacelles, wings, and tailplane. Retire 2D `GunnerSightOverlay` crosshairs and hide pilot engine gauges/key-bar per [ADR-0046](0046-non-pilot-crew-stations-architecture.md).

## Authoritative Historical Sources

- Air Ministry *A.P. 2099 / A.P. 1578 — Pilot's Notes for Wellington III and X* (5-man crew, defensive fit of FN.5 nose + FN.20 tail without waist guns).
- Nash & Thompson *Frazer-Nash FN.5/FN.5A and FN.20/FN.20A Hydraulic Turret Handbooks*.
- Brooklands Museum & RAF Museum Hendon *Vickers Wellington B Mk X* structural and turret documentation.

## Alternatives Considered

1. **Keep `beam_left` and `beam_right` and carve new waist gun windows into `wellington-bx_lod0.glb`:** Rejected. RAF Bomber Command B Mk X bombers did not carry waist beam guns (a 5-man crew had no dedicated waist gunners, and carving waist holes would also deface the rear `NA-Y` squadron markings and misrepresent `HE239`).
2. **Build only the interior `wellington-bx_stations.glb` tail turret and skip fixing exterior `wellington-bx_lod0.glb`:** Rejected. Leaving the exterior Wellington missing its entire tail turret (`0` tris) violates exterior visual parity ([ADR-0009](0009-aircraft-visual-review-loop.md)) and breaks multiplayer/chase/formation views where other players see bare bulkheads shooting tracers.
3. **Raise `nose` turret ammo from `600` to `1,000 rpg` to match Lancaster:** Rejected. Wellington's narrower FN.5 nose installation carried `600 rpg` (`1,200` total), which `wellington-bx/gunners.json` already recorded accurately.

## Consequences

- **Gameplay & Visuals:** Removes two non-historical phantom mounts (`beam_left`, `beam_right`), fixes a glaring missing exterior tail turret on `wellington-bx_lod0.glb`, restores authentic 10,000-round FN.20 tail defense with ±90° traverse, and showcases the iconic Barnes Wallis geodetic lattice inside the fuselage.
- **Fleet Mount Count Update:** Removing Wellington's 2 phantom beam mounts (`-2` mounts / `-2` barrels) combines with the Ju 88 dorsal B1/B2 split (`+1` mount / `0` net barrels, [ADR-0056](0056-ju88-a4-non-pilot-stations.md)) to bring the fleet total from `47` mounts / `79` barrels to **`46` mounts / `77` barrels** across the 12 armed multi-crew aircraft ([ADR-0046](0046-non-pilot-crew-stations-architecture.md)); `tools/check_gun_placement.py`, `tools/check_crew_stations.py`, and Spec 0091 notes will reflect the clean 2-turret Wellington fit.
- **Package Budget:** Adds `wellington-bx_stations.glb` (target `<= 3.8 MB` — only 2 turrets + chin bombardier) and adds the exterior FN.20 cupola to `wellington-bx_lod0/1/2.glb` (`~150–250 KB` delta).
- **Licensing:** `tools/blender/build_wellington_bx.py`, `tools/blender/build_wellington_bx_stations.py`, and exported `.glb` files are project-original art governed by `LICENSE-ASSETS.md` ([ADR-0015](0015-open-code-protected-assets.md)).
