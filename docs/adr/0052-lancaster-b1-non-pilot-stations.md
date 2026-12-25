# ADR-0052: Avro Lancaster B Mk I Non-Pilot Crew Stations & Turrets

- **Status:** Accepted
- **Date:** 2026-12-25
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md), [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md), [Spec 0101](../specs/0101-lancaster-b1-non-pilot-stations.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md)

## Context

The Iron Skies `lancaster-b1` models **Avro Lancaster B Mk I `R5868` (PO-S "S for Sugar", 467 Squadron RAAF, mid-1944, 4× Rolls-Royce Merlin 24)**. Under the shared architecture locked in [ADR-0046](0046-non-pilot-crew-stations-architecture.md), every bomber's non-pilot stations must be historically grounded, mechanically accurate, visually authentic from inside genuine 3D first-person compartments, and protected by automatic straight-and-level autopilot handoff when the player leaves the pilot seat.

Our codebase, historical, and visual audits uncovered four severe gaps on `lancaster-b1`:

1. **Wrong turret sight, ammo, arc, slew, and interrupter data in `game/assets/aircraft/lancaster-b1/gunners.json`:**
   - All three Frazer-Nash turrets erroneously set `computingSight: true`. Mid-1944 Bomber Command Lancaster B Mk I aircraft (including `R5868`) used non-computing **Mk II / Mk IIIA** free-gun reflector sights (the G.G.S. Mk IIC gyro sight entered service later in 1944–45).
   - `.303 Browning Mk II` rate of fire is set to `1000` rpm instead of the historical **`1150` rpm**.
   - **Nose (FN.5):** `ammo: 500` (real: `1,000 rpg`), azimuth `[-60, +60]` (real: `[-95, +95]`), elevation `[-60, +60]` (real: `[-45, +60]`).
   - **Mid-Upper (FN.50):** `ammo: 500` (real: `1,000 rpg`), slew `90/90°/s` (2× too fast vs `~35–45°/s`), and **zero twin-fin or forward cockpit/propeller fire-interrupter cones** (only a downward fuselage cone).
   - **Tail (FN.20):** `ammo: 800` (real: **`2,500 rpg` / `10,000` total** via mid-fuselage boxes and servo-fed steel tracks), azimuth `[150, 210]` (severely cramped ±30° vs historical **`[90, 270]`** ±85–90° overhanging the fins), elevation `[-45, +45]` (short of `+60°`), and slew `60/60°/s` (real: `35°/s` max with `0.25°/s` fine creep).
2. **Disembodied exterior gunner cameras and static un-animated turrets:** All 3 exterior turrets in `lancaster-b1_lod0.glb` are merged statically into `ExteriorGunMetal`, `ExteriorGlass`, `ExteriorFrame`, and `ExteriorCockpitDark` with dummy silhouettes (`NoseGunnerHead`, `DorsalGunnerHead`, `TailGunnerHead`) and solid backing blocks (`*TurretCradle`, `TailTurretBulkhead`). `GunnerCameraRig.ComputeExteriorHullClearance` pushes the camera `+1.86 m` ahead of the nose, `+0.87 m` above the dorsal cupola, and `+2.31 m` behind the tail into empty sky/ocean, showing zero guns, zero turret glass, and an arcade 2D crosshair.
3. **Obstructed bombardier view:** Live in-game capture of `lancaster-b1` Bombardier mode shows an opaque upper-center black block (exterior `NoseTurretDeck` / `NoseTurretCradle` intrusion) and primitive Godot `BoxMesh`/`TorusMesh` overlays from `BombardierCameraRig.BuildNoseFrameNode()`.
4. **No autopilot handoff or crew-roster linkage:** Leaving the pilot seat for `bombardier`, `nose`, `mid_upper`, or `tail` does not engage Spec 0069 straight-and-level `FlightAssist`, and the dual-role Air Bomber (Bomb Aimer + FN.5 Nose Gunner) relationship is not modeled.

## Decision

We lock the following authoritative crew roster, station configuration, gunnery physics, and 3D interior/exterior art plan for `lancaster-b1`:

### 1. Historical Crew Roster & Playable `CrewManifest`

Lancaster B Mk I `R5868` carried a **7-man crew**: Pilot (port cockpit, sole pilot seat with back armour), Flight Engineer (folding seat starboard of pilot), Navigator (chart table aft of cockpit on port), Wireless Operator (aft of navigator), **Air Bomber / Bomb Aimer** (dual-role prone bomb aimer and FN.5 nose turret gunner), **Mid-Upper Gunner**, and **Rear Gunner ("Tail-End Charlie")**.

Five stations are exposed in `CrewManifest` (1 pilot + 4 playable non-pilot stations; Flight Engineer, Navigator, and Wireless Operator remain non-playable background stations in this iteration):

| Station ID | `CrewStationKind` | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount / Sight | Autopilot Handoff (Airborne) |
|---|---|---|---|---|---|
| `pilot` | `Pilot` | `pilot` | `false` | Hero cockpit (`lancaster-b1_cockpit.glb`) | Manual control (`F6` / stick breakout `>20%`) |
| `bombardier` | `Bombardier` | `air_bomber` | `true` | Prone nose blister; **RAF Mk XIV** vector sight (`Secondary: SABS Mk II`), `VirtualPilotPdi` | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` active |
| `nose` | `Gunner` | `air_bomber` | `true` | Mount `0` — **Frazer-Nash FN.5** (2× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `mid_upper` | `Gunner` | `mid_upper_gunner` | `true` | Mount `1` — **Frazer-Nash FN.50** (2× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `tail` | `Gunner` | `rear_gunner` | `true` | Mount `2` — **Frazer-Nash FN.20** (4× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |

Dual-role crew rule: `bombardier` and `nose` share `CrewMemberId = "air_bomber"`. While the player occupies `bombardier`, the AI nose gunner is stood down (the Air Bomber is prone beneath the FN.5 floor hatch, not in the cupola above). When switching from `bombardier` to `nose` (or vice versa), the Air Bomber transitions vertically between the prone blister and the FN.5 turret directly overhead.

### 2. Authoritative Turret, Weapon, Slew, Sight & Interrupter Specification

All three mounts retain their verified body-frame pivots (`check_gun_placement.py` aligned) and `raf-303-4to1` ammunition belt, updated to historical mid-1944 `R5868` values:

| Mount ID | Turret & Drive | Weapon & Count | RPM | Ammo (`rpg` / total) & Feed | Azimuth (deg) | Elevation (deg) | Slew Az / El (°/s) | Sight (`computingSight`) | Interrupter / Cutout Zones |
|---|---|---|---|---|---|---|---|---|---|
| `nose` | **Frazer-Nash FN.5** (hydraulic, 285 psi engine pump) | 2× `.303 Browning Mk II` | `1150` | `1,000` / `2,000` (internal armrest boxes, belt-fed) | `[-95, +95]` | `[-45, +60]` | `45` / `40` | **Mk II / Mk IIIA** reflector (`false`) | Aft-high nose fairing & windscreen rim cutout |
| `mid_upper` | **Frazer-Nash FN.50** (hydraulic) | 2× `.303 Browning Mk II` | `1150` | `1,000` / `2,000` (internal turret boxes, belt-fed) | `[-180, +180]` | `[0, +85]` | `40` / `35` | **Mk II / Mk III** reflector (`false`) | Mechanical cam **Fire Interrupter & Elevation Lift Cam**: twin oval vertical fins (`dir=[-0.673, ±0.730, -0.116]`, half-angle `12°`), forward cockpit greenhouse/propellers (`dir=[1.000, 0.000, -0.011]`, half-angle `12°`), fuselage/wing down-cone (`[0, 0, 1]`, `55°`) |
| `tail` | **Frazer-Nash FN.20** (hydraulic, fine creep `0.25°/s`) | 4× `.303 Browning Mk II` | `1150` | **`2,500` / `10,000`** (`1,900` fuselage boxes + `600` servo-fed steel tracks per gun) | `[90, 270]` | `[-45, +60]` | `35` / `35` | **Mk III** reflector (`false`) | Forward-outboard tailplane leading/trailing edge cutouts near `az = ±90°` |

All three powered turrets adopt [ADR-0046](0046-non-pilot-crew-stations-architecture.md) hydraulic drive inertia, fine creep near small control deflections (matching the FN.20's documented `0.25°/s` precision creep), and air-cooled `.303 Browning Mk II` barrel thermal overheat modeling (continuous belt feed, no mid-air drum swaps).

### 3. First-Person 3D Interior & Animated Exterior Art Plan (ADR-0015 Protected)

1. **Dedicated Interior Pack (`lancaster-b1_stations.glb`):** Authored by `tools/blender/build_lancaster_b1_stations.py` importing shared modular assemblies from `tools/blender/gunner_station_kit.py` (all project-original art under `LICENSE-ASSETS.md` per [ADR-0015](0015-open-code-protected-assets.md)):
   - **Shared RAF visual language:** RAF Interior Grey-Green (`#5c6b58`) structural framing, matte black tubular cradles, worn anodized hydraulic manifolds, cast aluminum turret rings, double-sided low-distortion Perspex glazing with fine specular glare and rim mullions, and authentic **Palmer dual hydraulic handlebars** (twist/tilt grip + twin thumb triggers) that animate subtly with slew/fire input.
   - **FN.5 Nose Turret (`Station_nose_Root`):** Hemispherical framed Perspex cupola directly above the bomb-aimer's hinged floor hatch; twin `.303 Browning Mk II` receivers flanking the gunner's elbows atop twin internal 1,000-round armrest ammunition boxes; centered **Mk II / Mk IIIA** reflector sight head (`SightCombiner_nose`) with glowing 3D ring-and-dot reticle aligned to `EyeAds_nose` (`RMB` Nestle-to-Sight).
   - **FN.50 Mid-Upper Turret (`Station_mid_upper_Root`):** Seated cylindrical domed Perspex cupola atop the rear fuselage; twin `.303 Browning` breeches flanking the cradle; hydraulic control column, ring gear, and mechanical interrupter track rim visible around the turret well; centered **Mk II / Mk III** reflector sight (`SightCombiner_mid_upper`). Exterior wings, four Merlin nacelles, greenhouse canopy, and twin oval fins remain visible outside the glazing.
   - **FN.20 Tail Turret (`Station_tail_Root`):** Isolated unheated rear compartment behind twin sliding Perspex access doors; **central Perspex viewing panel removed / cut out** in authentic Bomber Command night-operations configuration for glare-free target acquisition; 9 mm frontal steel armour plate; four `.303 Browning` breeches stacked in left/right outboard pairs; curved flexible steel servo ammunition tracks entering through right-angle turret joints; Palmer handlebars and centered **Mk III** reflector sight (`SightCombiner_tail`).
   - **Prone Bomb Aimer Blister (`Station_bombardier_Root`):** Clean unobstructed blown Perspex nose blister directly beneath the FN.5 turret well; flat circular/oval lower optical aiming window; padded prone mattress, intercom plug, bomb-distributor/selector box on starboard sidewall, and detailed 3D **RAF Mk XIV** vector bombsight head (plus SABS Mk II variant mounting) cleanly replacing the primitive Godot `BoxMesh`/`TorusMesh` proxy geometry.
2. **Exterior Animated Contract Nodes (`build_lancaster_b1.py`):** Split the three static exterior turrets into independent animated contract nodes (`ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose`, `ExteriorTurretYaw_mid_upper`/`ExteriorTurretPitch_mid_upper`, `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail`) driven by `GunnerSystem` angles. When the player occupies a station, `AircraftVisual.SetActiveCrewStation(...)` hides only that occupied `ExteriorHideCap_<id>` group (exterior cupola/dummy head `NoseGunnerHead`, `DorsalGunnerHead`, `TailGunnerHead` and backing cradle `*TurretCradle`, `TailTurretBulkhead`, `NoseTurretDeck` occlusion block) while preserving the rest of the exterior Lancaster airframe and the two unmanned animated turrets.
3. **No 2D Arcade Crosshair or Pilot Gauge Clutter:** Retire `GunnerSightOverlay` 2D crosshairs and pilot `ENGINES ×4` / pilot key-legend HUD overlays inside Lancaster non-pilot stations; sight aiming uses the 3D Mk II/III reflector reticle via `RMB` ADS and `Ctrl+C` schematic overlay per [ADR-0046](0046-non-pilot-crew-stations-architecture.md).

## Authoritative Historical Sources

- Air Ministry *A.P. 2062A — Pilot's and Flight Engineer's Notes: Lancaster Mark I, III and X*.
- Bomber Command Museum of Canada & Canadian Museum of Flight *Frazer-Nash FN.5, FN.50, and FN.20 Hydraulic Gun Turret Service Documentation*.
- War Department *FM 30-30* Sheet 233 (Avro Lancaster B Mk I general arrangement & turret stations).

## Alternatives Considered

1. **Keep `computingSight: true` (G.G.S. Mk IIC) on all Lancaster turrets:** Rejected. `R5868` represents mid-1944 Bomber Command configuration; equipping automatic gyro lead-computing sights across all three turrets would misrepresent mid-war RAF gunnery and remove the historical distinction against USAAF K-4/K-14 computing turrets.
2. **Reuse exterior `lancaster-b1_lod0.glb` turrets for first-person camera views:** Rejected. Exterior cupolas are built as low-poly closed silhouette shells with single-sided frames, solid backing blocks, and dummy gunner heads parked `0.10–0.30 m` from the pivot. Only a dedicated interior pack (`lancaster-b1_stations.glb`) matches the visual bar of `lancaster-b1_cockpit.glb`.
3. **Leave `tail` turret at `800 rpg` and `±30°` azimuth:** Rejected. The FN.20's defining combat characteristic was its 10,000-round fuselage-fed belt supply and wide ±85–90° traverse overhanging the tailplane, enabling sustained beam/quarter defense against Luftwaffe night fighters.

## Consequences

- **Gameplay:** Lancaster rear defense gains its authentic wide ±90° FN.20 traverse and 10,000-round endurance, while mid-upper fire is realistically protected against shooting off the twin oval fins or cockpit canopy. Non-computing Mk II/III sights reward genuine deflection shooting through 3D reflector glass.
- **Package Budget:** Adds one compressed interior pack (`lancaster-b1_stations.glb`, target `<= 4.5 MB` sharing textures/materials with the turret kit) and modest exterior node splitting in `lancaster-b1_lod0.glb` (`< 2%` size delta).
- **Licensing:** `tools/blender/build_lancaster_b1_stations.py` and `lancaster-b1_stations.glb` are project-original art governed by `LICENSE-ASSETS.md` ([ADR-0015](0015-open-code-protected-assets.md)).
