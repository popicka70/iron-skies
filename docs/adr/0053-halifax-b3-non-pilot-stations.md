# ADR-0053: Handley Page Halifax B Mk III Non-Pilot Crew Stations & Turrets

- **Status:** Accepted
- **Date:** 2026-12-25
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md), [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md), [Spec 0102](../specs/0102-halifax-b3-non-pilot-stations.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md)

## Context

The Iron Skies `halifax-b3` models **Handley Page Halifax B Mk III `LV907` (NP-F "Friday the 13th", 158 Squadron RAF, 1944, 4× Bristol Hercules XVI radial engines, H2S belly radome)**. Unlike the Frazer-Nash-equipped Lancaster, the Halifax B Mk III combined a **hand-held `.303 Vickers K (GO)` pan-fed nose gun** inside a Series IA blown Perspex nose cone with two **Boulton Paul electro-hydraulic quad-.303 turrets** (Type A Mk VIII low-profile dorsal and Type E Mk II/III tail).

Our codebase, historical, and visual audits identified five critical defects on `halifax-b3`:

1. **Severe ammunition and reload inaccuracies in `game/assets/aircraft/halifax-b3/gunners.json`:**
   - **Nose (`.303 Vickers K`):** Currently modeled as a continuous `300`-round belt (`ammo: 300`), completely missing the Vickers K's iconic **97-round top-mounted circular pan drum magazine** that requires manual pan swaps in combat (`4` pans = `388` rounds total).
   - **Dorsal (Boulton Paul Type A Mk VIII, 4× `.303`):** Currently `290 rpg` (likely an erroneous division of `1,160 / 4`), massively under-loaded relative to the historical **`600 rpg` (`2,400` total)** internal turret capacity. Elevation `[7, 75]` is overly cramped compared to `[0, +84]`, slew `48/40°/s` is faster than the ~`35°/s` electro-hydraulic rate, and a forward cockpit/propeller cutout is missing alongside the existing twin-fin cones.
   - **Tail (Boulton Paul Type E, 4× `.303`):** Currently **`425 rpg`** — a clear 4× division error (`1,700 / 4`)! Real Halifax III Type E rear turrets carried **`2,500 rpg` (`10,000` total)** via forward port-fuselage ammunition boxes and feed assisters (or `1,700 rpg` = `6,800` total on reduced-weight combat loads). Azimuth `[116, 244]` and elevation `[-38, +48]` are narrow relative to `[90, 270]` and `[-45, +60]`, and slew `48/43°/s` exceeds `35°/s`.
2. **Ventral turret verification:** Standard H2S-equipped Halifax B Mk III aircraft (`LV907`) carried **NO ventral gun/turret** because the optional .50 Preston-Green ventral cupola was mutually exclusive with the H2S belly radome. Omitting a ventral mount is historically correct and must be preserved.
3. **Disembodied floating gunner cameras and static exterior turrets:** Exterior turrets in `halifax-b3_lod0.glb` are merged statically into `ExteriorGunMetal`/`ExteriorGlass`/`ExteriorFrame` with solid backing boxes (`DorsalTurretCradle`, `TailTurretCradle`, `NoseRearBulkhead`) and dummy heads (`DorsalGunnerHead`, `TailGunnerHead`). `GunnerCameraRig` floats the camera `+1.86 m` ahead of the nose, `+0.92 m` above the dorsal dome, and `+2.31 m` behind the tail into empty sky/ocean with zero visible guns or turret structure.
4. **Severely obstructed bombardier station:** Live capture of `halifax-b3` Bombardier mode shows floating brown slabs, an opaque black block, and a clipped primitive torus from `BombardierCameraRig.BuildNoseFrameNode()` inside the exterior nose.
5. **Missing autopilot handoff and dual-role nose crew modeling:** Leaving the pilot seat for `bombardier`, `nose`, `dorsal`, or `tail` does not engage Spec 0069 straight-and-level `FlightAssist`, and the Bomb Aimer / Nose Vickers K dual role is unlinked.

## Decision

We lock the following authoritative crew roster, station definitions, pan-drum reload mechanics, turret parameters, and 3D interior/exterior art plan for `halifax-b3`:

### 1. Historical Crew Roster & Playable `CrewManifest`

Halifax B Mk III `LV907` carried a **7-man crew**: Pilot (upper flight deck), Flight Engineer (folding seat beside/behind pilot), Navigator (lower forward compartment), Wireless Operator (lower deck aft of cockpit), **Bomb Aimer** (dual-role prone bomb aimer and nose Vickers K gunner), **Mid-Upper Gunner**, and **Rear Gunner**.

Five stations are exposed in `CrewManifest` (1 pilot + 4 playable non-pilot stations; zero ventral station due to H2S radome):

| Station ID | `CrewStationKind` | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount / Sight | Autopilot Handoff (Airborne) |
|---|---|---|---|---|---|
| `pilot` | `Pilot` | `pilot` | `false` | Hero cockpit (`halifax-b3_cockpit.glb`) | Manual control (`F6` / stick breakout `>20%`) |
| `bombardier` | `Bombardier` | `bomb_aimer` | `true` | Prone Series IA blown Perspex nose cone; **RAF Mk XIV** vector sight, `VirtualPilotPdi` | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` active |
| `nose` | `Gunner` | `bomb_aimer` | `true` | Mount `0` — Flexible **`.303 Vickers K (GO)`** ball-socket mount | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `dorsal` | `Gunner` | `mid_upper_gunner` | `true` | Mount `1` — **Boulton Paul Type A Mk VIII** (4× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |
| `tail` | `Gunner` | `rear_gunner` | `true` | Mount `2` — **Boulton Paul Type E Mk II/III** (4× .303 Browning Mk II) | Auto-engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) |

Dual-role crew rule: `bombardier` and `nose` share `CrewMemberId = "bomb_aimer"`. Both operate inside the same Series IA blown Perspex nose compartment — prone over the flat lower optical panel for the Mk XIV bombsight, or kneeling/braced behind the ball-mounted Vickers K gun. While the player occupies `bombardier`, the AI nose gunner is stood down.

### 2. Authoritative Turret, Pan-Drum Reload, Slew, Sight & Interrupter Specification

| Mount ID | Turret / Mount & Drive | Weapon & Count | RPM | Ammo (`rpg` / total) & Feed / Reload | Azimuth (deg) | Elevation (deg) | Slew Az / El (°/s) | Sight (`computingSight`) | Interrupter / Cutout Zones |
|---|---|---|---|---|---|---|---|---|---|
| `nose` | Flexible Perspex ball-socket/pintle mount (manual, slipstream & G drag) | 1× `.303 Vickers K (GO)` | `950` | **`97`-rd circular top pan drum**, `3` reserve pans (`388` total); **`4.5 s` manual pan swap** (`Shift+R` or on empty) | `[-35, +35]` | `[-30, +25]` | `50` / `45` (manual) | **Ring-and-bead / Norman vane** iron sight (`false`) | Perspex nose blister aperture rim |
| `dorsal` | **Boulton Paul Type A Mk VIII** (electro-hydraulic, self-contained electric motor + hydraulic pump) | 4× `.303 Browning Mk II` | `1150` | **`600` / `2,400`** (internal turret base bins + case bags, belt-fed) | `[-180, +180]` | `[0, +84]` | `35` / `35` | **Mk II / Mk III** reflector (`false`) | Electrical/mechanical interrupter: twin D-shaped fins (`dir=[-0.852, ±0.501, -0.15]`, half-angle `9°`), forward cockpit greenhouse/propellers (`dir=[1.000, 0.000, -0.009]`, half-angle `12°`), fuselage/wing down-cone (`[0, 0, 1]`, `55°`) |
| `tail` | **Boulton Paul Type E Mk II/III** (electro-hydraulic, `0.25°/s` crawl) | 4× `.303 Browning Mk II` | `1150` | **`2,500` / `10,000`** standard (`1,900` fwd port-fuselage boxes + `600` feed-assisted tracks; belt-fed) | `[90, 270]` | `[-45, +60]` | `35` / `35` | **Mk III** reflector on adjustable arm (`false`) | Forward-outboard tailplane/rudder leading/trailing edge cutouts near `az = ±90°` |

The Vickers K nose mount exercises the `GunnerSystem.AmmoHeat.cs` magazine/pan-reload state machine from [ADR-0046](0046-non-pilot-crew-stations-architecture.md) and exposes `MagazineDrum` rotation/swap animation hooks to the 3D interior. The Boulton Paul Type A and Type E electro-hydraulic drives use continuous belt feed with air-cooled barrel overheat modeling and smooth electro-hydraulic inertia.

### 3. First-Person 3D Interior & Animated Exterior Art Plan (ADR-0015 Protected)

1. **Dedicated Interior Pack (`halifax-b3_stations.glb`):** Authored by `tools/blender/build_halifax_b3_stations.py` importing shared weapon/turret modules from `tools/blender/gunner_station_kit.py` (project-original art under `LICENSE-ASSETS.md` per [ADR-0015](0015-open-code-protected-assets.md)):
   - **Shared Blown Perspex Nose Compartment (`Station_nose_Root` & `Station_bombardier_Root`):** Series IA moulded frameless-style blown Perspex nose cone with minimal structural rim collar and flat lower optical aiming panel; **Vickers K** cylindrical receiver in ball socket with its unmistakable **flat circular 97-round top pan magazine** (`MagazineDrum_nose` + `ChargingHandle_nose` with animated rotation during burst and lift/swap animation during 4.5 s reload), spade grip, canvas spent-case bag, and **ring-and-bead / Norman vane** 3D iron sight aligned to `EyeAds_nose` (`RMB` ADS); below and slightly aft, the bomb aimer's prone cushion, intercom cord, stowed spare Vickers K pan rack on sidewall, and clean 3D **RAF Mk XIV** vector bombsight replacing the primitive Godot `BoxMesh`/`TorusMesh` blocks.
   - **Boulton Paul Type A Mk VIII Dorsal Turret (`Station_dorsal_Root`):** Distinctive low-profile, bulbous multi-frame Perspex cupola atop the spine; four tightly banked `.303 Browning Mk II` breeches (two port, two starboard) flanking the seated gunner; central **Boulton Paul single-column electro-hydraulic control handle** with 4-gun electric trigger switch; centered **Mk II / Mk III** 3D reflector sight (`SightCombiner_dorsal`); canvas spent-case chutes and turret base ammo bins. Exterior Hercules radial nacelles, greenhouse canopy, astrodome, and twin D-shaped vertical fins remain visible outside.
   - **Boulton Paul Type E Tail Turret (`Station_tail_Root`):** Framed bulbous rear Perspex turret behind twin sliding rear access doors; frontal steel armour plate and armoured seatback; Bomber Command clear night-vision viewing slot; four `.303 Browning` breeches in outboard pairs; Boulton Paul control column, table-mounted **Mk III** 3D reflector sight (`SightCombiner_tail`) on adjustable arm, and port-fuselage ammunition chutes entering the turret ring.
2. **Exterior Animated Contract Nodes (`build_halifax_b3.py`):** Split exterior `ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose`, `ExteriorTurretYaw_dorsal`/`ExteriorTurretPitch_dorsal`, and `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail` into independent animated contract nodes driven by `GunnerSystem` angles. When the player enters a station, `AircraftVisual.SetActiveCrewStation(...)` hides only the occupied `ExteriorHideCap_<id>` group (cupola cap, dummy heads `DorsalGunnerHead`/`TailGunnerHead`, and backing cradle/bulkhead `DorsalTurretCradle`, `TailTurretCradle`, `NoseRearBulkhead`) while leaving the rest of the Halifax exterior and unmanned turrets active and animated.
3. **No 2D HUD Crosshair or Pilot Engine-Gauge Clutter:** Retire 2D `GunnerSightOverlay` reticles and hide pilot `ENGINES ×4` / pilot key-legend HUD overlays in all Halifax non-pilot stations per [ADR-0046](0046-non-pilot-crew-stations-architecture.md).

## Authoritative Historical Sources

- Air Ministry *A.P. 1480A — Pilot's and Flight Engineer's Notes: Halifax Mk III*, Section D, A.L. 111.
- Air Ministry *Halifax III Aircraft Data Sheet* Card 6 (15 January 1945, standard defensive armament & ammunition stowage).
- Boulton Paul Aircraft Heritage Project & RAF Museum *Type A Mk VIII and Type E Mk II/III Electro-Hydraulic Turret Manuals*.

## Alternatives Considered

1. **Add an optional ventral `.50` Preston-Green gun to `halifax-b3`:** Rejected. `LV907` carries the H2S ventral radome, which physically occupies the belly station where the Preston-Green cupola would otherwise mount; adding both would be historically impossible on the same airframe.
2. **Use `1,700 rpg` reduced combat load on the Type E tail turret instead of `2,500 rpg` standard:** Rejected as default. Standard Air Ministry Halifax III data specifies `2,500 rpg` (`10,000` rounds total), matching the Lancaster FN.20 tail endurance; `1,700 rpg` was a mission-specific weight reduction when flying extreme-range fuel/bomb profiles. (Future mission-loadout weight presets may optionally select reduced ammo loads.)
3. **Keep the Vickers K nose gun as a continuous 300-round belt:** Rejected. The 97-round top circular pan drum is the defining visual silhouette and tactical cadence of the RAF Vickers K (GO) flexible nose gun; authentic pan swaps make the nose defense meaningfully distinct from the powered belt-fed Browning turrets.

## Consequences

- **Gameplay:** Halifax dorsal firepower jumps from an artificially starved `290 rpg` to its real `600 rpg` quad-Browning punch, tail endurance fixes its 4× bug (`425` -> `2,500 rpg`) and gains full ±90° rear hemisphere defense, and the nose Vickers K introduces tactile 97-round pan-drum reloads through a crisp blown Perspex nose cone shared with the Bomb Aimer.
- **Package Budget:** Adds `halifax-b3_stations.glb` (target `<= 4.5 MB` reusing shared turret/gun kit materials) with negligible (`< 2%`) exterior `halifax-b3_lod0.glb` delta from contract node splitting.
- **Licensing:** `tools/blender/build_halifax_b3_stations.py` and `halifax-b3_stations.glb` are project-original art governed by `LICENSE-ASSETS.md` ([ADR-0015](0015-open-code-protected-assets.md)).
