# ADR-0057: Messerschmitt Bf 110 G-4/R6 non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md); preserves [ADR-0002](0002-flight-model.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, cameras, rendering, art, audio
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0106](../specs/0106-bf110-g4-non-pilot-stations.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md),
  [bf110-g4 validation](../../game/assets/aircraft/bf110-g4/validation.md)

## Context

Iron Skies models the **Messerschmitt Bf 110 G-4/R6** night fighter (`W.Nr. 730301`, `D5+RL`,
1./NJG 3, preserved at the RAF Museum London, Hendon; see
[validation.md](../../game/assets/aircraft/bf110-g4/validation.md)). Unlike two-seat daylight
Bf 110 Zerstörer variants, the late-war G-4 night fighter carried a **three-man crew** inside its
extended angular greenhouse canopy: the *Flugzeugführer* (pilot) in front, the *Bordfunker*
(radar/radio operator) in the cramped middle station **facing forward** at the **FuG 220b
Lichtenstein SN-2** radar scopes, and the *Bordschütze* (*Bordmechaniker*) in the rear cockpit
**facing aft** at the twin 7.92 mm **`MG 81Z`** mounted on a **`GSL-K 81Z`** (*Gleitschienenlafette
klein 81Z*) curved sliding-rail flexible mount.

Historical verification of `W.Nr. 730301` (`G-4/R6`) also confirms that:
- `/R6` denoted the *GM-1* nitrous oxide high-altitude boost + `MK 108` nose cannon kit.
- Although some operational units deleted the rear gun to compensate for GM-1 CG shift or
  *Schräge Musik*, **RAF Museum `W.Nr. 730301` retains the rear `MG 81Z` and carries NO *Schräge
  Musik* oblique cannons** — matching Iron Skies' existing `aircraft.json` (`2× MG 151/20` +
  `2× MK 108` nose) and `validation.md`.

Auditing `bf110-g4` uncovered **four concrete `gunners.json` bugs** plus **exterior 3D & camera
defects**:

1. **Double-ammo bug (`3,400` rounds instead of `1,700`):** `GunnerSystem.Fire()`
   (`GunnerSystem.cs:669-689`) fires `count` (`2`) projectiles per cycle while decrementing
   `m.Ammo--` once, meaning `gun.ammo` is **rounds per barrel**. Current
   [gunners.json](../../game/assets/aircraft/bf110-g4/gunners.json) sets `"ammo": 1700` with
   `"count": 2` — yielding **`3,400` rounds total** even though its own `notes` field explicitly
   states `1,700 rounds (850 per barrel)`.
2. **Wrong traverse, depression, and missing twin-fin occlusion:** Current `elevation: [-35, 75]`
   allows firing `20°` straight down through the aft fuselage spine (real `GSL-K 81Z` depressed
   only `-10°` to `-15°`); `azimuth: [130, 230]` (`±50°`) is `40°` too narrow (real `GSL-K 81Z`
   traversed `±65°–70°`, `[110, 250]`); and `occlusion` blocks only forward (`[1, 0, 0]` `32°`),
   completely omitting the **twin vertical tail fins** at `y = ±2.30 m`.
3. **Exterior 3D inaccuracies (`build_bf110.py`):**
   [build_bf110.py](../../tools/blender/build_bf110.py) models cylindrical **`MG 15` saddle ammo
   drums** (`ExtRearAmmoDrum`) on the rear `MG 81Z` (the `MG 81Z` was **belt-fed** from paired
   rectangular sheet-metal boxes and chutes, never saddle drums!), places only **2 crewmen** in
   the exterior canopy instead of **3** (omitting the middle forward-facing radar operator), and
   bakes all rear gun barrels statically into `ExteriorGunMetal`.
4. **Floating exterior camera & missing autopilot handoff:** Live QA (`#11`) shows
   `GunnerCameraRig` floating `+0.73 m` above the canopy over the DF loop with zero canopy framing
   or `MG 81Z` visible, and leaving the pilot seat does not engage Spec 0069 level autopilot.

## Decision

Lock the Bf 110 G-4/R6 (`W.Nr. 730301`) three-crew manifest, corrected `GSL-K 81Z` rear gunner
specification, FuG 220b Lichtenstein SN-2 radar operator interior, and exterior 3D fixes under
[ADR-0046](0046-non-pilot-crew-stations-architecture.md).

### 1. Variant lock, crew roster & autopilot handoff

Lock `bf110-g4` to **RAF Museum `W.Nr. 730301` (`Bf 110 G-4/R6`, 3-man crew, rear `MG 81Z`, NO
*Schräge Musik*)**. The aircraft has **no dedicated bombardier station** (`bombing.json` uses the
pilot's `Revi 16B` dive sight, `posture: "pilot"`). Three stations register in `CrewManifest`:

| # | Station ID | `StationKind` | Luftwaffe Role & `CrewMemberId` | `PlanformNormPos` `(x, y)` | `RequiresLeavingPilotSeat` | Autopilot Handoff Behavior |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | *Flugzeugführer* (`crew_pilot`) — nose cannons + `Revi 16B` dive bombing | `(0.00, +0.34)` | `false` | Manual flight & pilot dive bombing (`Revi 16B`). Option B stick breakout (`>20%` or `F6`) on return from `AutoCrewHandoff`. |
| 2 | `radar_op` | `Observer` | *Bordfunker* (`crew_radar_op`) — middle seat facing forward at **FuG 220b SN-2** CRT console & `FuG 16ZY` radio | `(0.00, +0.10)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). Provides authentic night-fighter radar/lookout cockpit seat view (`Observer`). |
| 3 | `rear` | `Gunner` | *Bordschütze / Bordmechaniker* (`crew_gunner`) — **Heckstand (`MG 81Z`)** | `(0.00, -0.14)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |

### 2. Rear *Heckstand* (`GSL-K 81Z`) armament, feed, kinematics, sight & interrupters

| Stand (`mount`) | Mount Hardware | Weapon & Barrels | Ballistics & Belt | Ammo (rpg / total) & Feed / Reload | Azimuth / Elevation (deg) | Slew (deg/s) | Historical 3D Gunsight | Airframe Interrupters & Occlusion |
|---|---|---|---|---|---|---|---|---|
| **Heckstand** (`rear`) | **GSL-K 81Z** (*Gleitschienenlafette klein 81Z*) curved sliding-rail flexible mount in aft canopy opening; manual (`powered: false`, `computingSight: false`) | `1× twin 7.92 mm MG 81Z` (2 barrels) | `760 m/s`, `1,600 rpm/barrel` (`3,200` combined), `0.0115 kg`, `lw-mg81-def` | **850 rpg / 1,700 total** continuous metal-link belts from paired rectangular sheet-metal boxes & flexible chutes (no reload) | Az `[110, 250]` (`±70°` aft), El **`[-12, +80]`** | `75 / 65` | Open **Kreiskorn** ring-and-bead / **VE 42** frame sight on twin cradle | Forward pilot canopy/rollover bulkhead (`[1, 0, 0]` `35°`); **twin vertical tail fins** at `y = ±2.30 m`, `x ≈ -7.4 m` (`[-0.948, -0.317, -0.02]` `8°` port fin, `[-0.948, +0.317, -0.02]` `8°` starboard fin); aft fuselage spine enforces `-12°` elevation stop. |

### 3. First-person 3D interior & exterior visual architecture (RLM 66, ADR-0015)

- **Dedicated station GLB (`tools/blender/build_bf110_stations.py` -> `game/assets/aircraft/bf110-g4/model/bf110-g4_stations.glb`):**
  - **`Station_rear_Root` (*Heckstand*):** Angular RLM 66 *Schwarzgrau* greenhouse rear compartment
    matching the redesigned G-series canopy (port-hinged mid entry framing, fixed aft glass
    section, open aft gun track slot), curved steel `GSL-K 81Z` sliding rail (`TurretYaw_rear` /
    `TurretPitch_rear`), twin `MG 81Z` receivers with dual spade grips and axial
    `BarrelRecoil_rear_0/1`, **paired rectangular sheet-metal `850-rd` ammunition boxes & flexible
    steel feed chutes** (no saddle drums), spent-brass catch bags, `Kreiskorn`/`VE 42` 3D open
    sight (`RingAndBead`), `EyeTrack_rear`/`EyeAds_rear`, and clear forward glimpse of the
    *Bordfunker* seat and `FuG 220b` console ahead.
  - **`Station_radar_op_Root` (*Bordfunker*):** Cramped middle compartment directly behind the
    pilot's sloped armour bulkhead and rollover bar, lightweight tubular frame seat with cord
    netting, dual hooded green-phosphor **FuG 220b Lichtenstein SN-2** CRT scopes (with subtle
    dimmable night glow), `FuG 16ZY` radio rack, `EyeTrack_radar_op`, and side canopy glazing
    looking over the twin DB 605B-1 nacelles & flame dampers.
- **Exterior GLB fixes (`tools/blender/build_bf110.py`):**
  - **Replace `ExtRearAmmoDrum` cylinders** with authentic paired rectangular `MG 81Z` ammunition
    boxes and chutes.
  - **Add the 3rd exterior crewman** (middle forward-facing *Bordfunker* at `s ≈ 3.72 m` facing
    `ExtRadarConsole`, shifting aft *Bordschütze* cleanly to `s ≈ 4.18 m` facing `-Y` at `MG 81Z`).
  - Export articulated `ExteriorTurretYaw_rear` -> `ExteriorTurretPitch_rear` driven by
    `GunnerSystem` and hideable `ExteriorHideCap_rear` / `ExteriorHideCap_radar_op` dummy geometry
    for `AircraftVisual.SetActiveCrewStation(...)`.
  - Apply `CockpitRigidView` across both non-pilot stations and retire the 2D crosshair in
    `GunnerSightOverlay`.

### 4. Station-aware acoustics, recoil & licensing

- **Acoustics:** `Station_radar_op_Root` uses enclosed greenhouse low-pass filtering with faint radio /
  CRT inverter hum; `Station_rear_Root` uses semi-open aft canopy acoustics (`isOpenSlipstream: true`
  moderate slipstream over the open rear gun slot) + unmistakable `3,200 rpm` `MG 81Z` dual buzz +
  metallic rail clack + fin cutout dead-click.
- **Licensing (ADR-0015):** `build_bf110_stations.py`, `build_bf110.py`, and GLBs are Protected
  (`LICENSE-ASSETS.md`); JSON and C# remain MIT.

## Historical sources

- Royal Air Force Museum London, *Individual History: Messerschmitt Bf 110 G-4/R6 W/Nr. 730301*
  (accession `78/AF/954`, Air Min 34, `D5+RL`, 1./NJG 3): three-man crew, FuG 220b SN-2, rear
  `MG 81Z`, no *Schräge Musik*.
- *D.(Luft) T. 2110 G-4* / Luftwaffe `GSL-K 81Z` (*Gleitschienenlafette klein 81Z*) and `MG 81Z`
  technical manuals: `800–850` rounds per barrel (`1,600–1,700` total) in belt boxes, `±65°–70°`
  traverse, `-10°..-15°` to `+80°` elevation, `VE 42` / *Kreiskorn* sight, G-series port-hinged
  canopy entry.
- `bf110-g4` airframe & geometry sources in
  [validation.md](../../game/assets/aircraft/bf110-g4/validation.md).

## Alternatives considered

| Alternative | Why rejected |
| --- | --- |
| Keep `"ammo": 1700` in `bf110-g4/gunners.json` | Fires `3,400` rounds total (`2 × 1,700`) due to per-barrel `GunnerSystem.Fire()` accounting — an unambiguous 2× bug contradicting even the file's own notes. |
| Add *Schräge Musik* (`2× MG FF/M`) to `bf110-g4` | Iron Skies models RAF Museum `W.Nr. 730301` (`D5+RL`), which did not carry *Schräge Musik* (`validation.md` & `aircraft.json`); adding oblique cannons belongs to a future dedicated sub-variant if ever introduced. |
| Omit `Station_radar_op_Root` and keep only 2 crewmen | Falsifies the defining G-4 night-fighter 3-man crew layout and hides the iconic `FuG 220b Lichtenstein SN-2` scope interior (`build_bf110_cockpit.py` already notes the SN-2 display lives in the rear cabin, not the pilot cockpit). |
| Keep cylindrical saddle drums on `MG 81Z` | `MG 15` used 75-rd *Doppeltrommel* saddle drums; `MG 81Z` was belt-fed from rectangular sheet-metal ammunition boxes with flexible chutes. |

## Consequences

- Fixes all four `bf110-g4/gunners.json` simulation bugs (exact `1,700` total ammo, physical `-12°`
  spine floor, full `±70°` rail sweep, twin vertical tail-fin cutouts).
- Brings the Bf 110 G-4's distinctive three-man night-fighter greenhouse — including the
  `FuG 220b SN-2` scope station and articulated `GSL-K 81Z` twin mount — to hero interior quality
  within `<= 2.5 MB` (`bf110-g4_stations.glb`, ADR-0013) and `0 B/f` simulation allocation.
