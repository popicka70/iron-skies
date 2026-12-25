# ADR-0055: Heinkel He 111 H-16 non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md); preserves [ADR-0002](0002-flight-model.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, cameras, rendering, art, audio
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0104](../specs/0104-he111-h16-non-pilot-stations.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md),
  [he111-h16 validation](../../game/assets/aircraft/he111-h16/validation.md)

## Context

Iron Skies models the **Heinkel He 111 H-16** (`A1+AF`, 6./KG 53 "Legion Condor", late 1944;
see [validation.md](../../game/assets/aircraft/he111-h16/validation.md)). Introduced in late 1942
with uprated Jumo 211F-2 engines and revised defensive armament (*L.Dv.T. 2111 H-11, H-14 und
H-16 / Wa*), the H-16 retired the earlier drum-fed `MG 15` suite in favour of a mixed 20 mm /
13 mm / belt-fed 7.92 mm battery across five Luftwaffe *Stände* (`A-Stand`, `B-Stand`,
`C-Stand`, and port/starboard `D-Stand`) plus the prone starboard *Lotfe 7C* bombardier station
in the glazed *Bugkanzel* nose.

Codebase, historical, and live GPU visual audits of `he111-h16` uncovered severe discrepancies
between the current simulation data, the exterior 3D model, and the real aircraft:

1. **Wrong weapons across all five mounts in `gunners.json`:** Current
   [gunners.json](../../game/assets/aircraft/he111-h16/gunners.json) declares **every single
   station as a 7.92 mm `MG 15`** (`1×` nose, `1×` dorsal, `2×` ventral, `1×` waist L/R; `200–300`
   rounds each) even though [validation.md](../../game/assets/aircraft/he111-h16/validation.md) and
   [build_he111.py](../../tools/blender/build_he111.py) already document and visually build the
   real H-16 weapons (offset port `MG FF` nose cannon, dorsal `MG 131` hood, ventral *Bola* twin
   `MG 81Z`, and waist `MG 81`s). In addition,
   [ammunition.json](../../game/assets/weapons/ammunition.json) contains no `20×80mmRB` `MG FF/M`
   cartridge or belt (`lw-mgff`).
2. **Broken exterior camera, missing occlusion, and zero 3D station interiors:**
   `GunnerCameraRig.ComputeExteriorHullClearance` floats the camera `+1.86 m` ahead of the nose,
   `+0.87 m` above/below the dorsal/ventral mounts, and `+1.00 m` outboard of uncarved waist
   windows (`WaistWinBack` 8-triangle stickers over solid skin). The dorsal `B-Stand` lacks any
   vertical tail-fin exclusion cone (`occlusion` only blocks straight down `[0, 0, 1]` `55°`),
   letting the player aim straight through the fin with an un-occluded green bore pip. All exterior
   barrels are merged statically into `ExteriorGunMetal` with zero articulated turret/gun nodes.
3. **Obstructed bombardier view:** Live `--camera bombardier` capture shows a low-poly grey
   exterior interior block filling ~75% of the forward nose screen.
4. **No autopilot handoff:** Switching from Pilot (`F1`) to Bombardier or any of the five gunner
   stations leaves `FlightAssist` disengaged.

## Decision

Lock the historical crew roster, Luftwaffe *Stand* weapon/kinematic specification, autopilot
handoff rules, and RLM 66/02 first-person 3D station design for `he111-h16` under
[ADR-0046](0046-non-pilot-crew-stations-architecture.md).

### 1. Variant lock, crew roster, dual-role linkage & autopilot handoff

Lock `he111-h16` to the **standard production He 111 H-16** (manual sliding-hood `B-Stand`
`MG 131`, **not** the `/R1` electric `DL 131` turret; forward ventral gondola gun deleted per
H-16 standard). The five-man Luftwaffe crew maps to seven interactive `CrewManifest` stations:

| # | Station ID | `StationKind` | Luftwaffe Role & `CrewMemberId` | `PlanformNormPos` `(x, y)` | `RequiresLeavingPilotSeat` | Autopilot Handoff Behavior |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | *Flugzeugführer* (`crew_pilot`) | `(-0.18, +0.42)` | `false` | Manual flight; Option B smooth stick breakout (`>20%` or `F6`) on return from `AutoCrewHandoff`. |
| 2 | `bombardier` | `Bombardier` | *Beobachter / Bombenschütze* (`crew_observer`) — **dual-role w/ `nose`** | `(+0.18, +0.46)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`); superseded when player engages historical *Kurssteuerung K 4ü* (`BombingAutopilot`) in `Lotfe 7C`. |
| 3 | `nose` | `Gunner` | *Beobachter* (`crew_observer`) — **A-Stand** | `(-0.16, +0.49)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 4 | `dorsal` | `Gunner` | *Bordfunker* (`crew_radio_op`) — **B-Stand** | `(0.00, +0.08)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 5 | `ventral` | `Gunner` | *Bordmechaniker* (`crew_engineer`) — **C-Stand (*Bodenwanne*)** | `(0.00, -0.18)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 6 | `waist_l` | `Gunner` | *Bordschütze* (`crew_waist`) — **D-Stand Links (dual-role w/ `waist_r`)** | `(-0.34, -0.10)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 7 | `waist_r` | `Gunner` | *Bordschütze* (`crew_waist`) — **D-Stand Rechts (dual-role w/ `waist_l`)** | `(+0.34, -0.10)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |

Dual-role rules (`ADR-0046`):
- Killing `crew_observer` incapacitates both `nose` (`A-Stand`) and `bombardier` (`Lotfe 7C`).
- Killing `crew_waist` incapacitates both `waist_l` and `waist_r` (`D-Stand`); when AI-controlled,
  `crew_waist` engages threats on only one waist mount at a time (highest threat priority).

### 2. Per-station Luftwaffe *Stand* armament, feed/reload, kinematics, sights & interrupters

All five mounts are **manual flexible** (`powered: false`, `computingSight: false`). Ammunition
counts below are **per barrel** (`gun.ammo` in `gunners.json`, matching `GunnerSystem.Fire()`).

| Stand (`mount`) | Mount Hardware | Weapon & Barrels | Ballistics & Belt | Ammo (rpg / total) & Feed / Reload | Azimuth / Elevation (deg) | Slew (deg/s) | Historical 3D Gunsight | Airframe Interrupters & Occlusion |
|---|---|---|---|---|---|---|---|---|
| **A-Stand** (`nose`) | *Ikaria-Kugellafette* spherical ball mount, port-offset in glazed *Bugkanzel* | `1× 20 mm MG FF/M` (1 barrel) | `600 m/s`, `540 rpm`, `0.092–0.115 kg`, `lw-mgff` (**new** `20×80mmRB` belt) | **240 rds** (`8 × 30-rd` flexible drums: `1` ready + `7` stowed; `4.5 s` drum swap) | Az `[-25, +25]`, El `[-18, +15]` | `40 / 38` | **V 41** (*Visier 41*) 20 mm open ring-and-bead frame | Mechanical ball collar stops clear of *Bugkanzel* mullions, pilot rudder pedals & *Lotfe 7C* column; no own-airframe cone needed inside clamped arc. |
| **B-Stand** (`dorsal`) | Enclosed rear-sliding glazed cupola + manual *Drehkranz* / swivel cradle with armoured glass front shield | `1× 13 mm MG 131` (1 barrel) | `750 m/s`, `900 rpm`, `0.034 kg`, `lw-mg131-mix` | **1,000 rds** continuous disintegrating metal-link belt (left feed, right eject; no reload) | Az `[110, 250]`, El `[0, +72]` | `50 / 48` | Flexible illuminated **Revi** (*Reflexvisier* 3D collimated combiner) | Electrical firing cut-out (*Feuerunterbrecher*) + cam over **vertical tail fin** (`[-1, 0, -0.18]` `10°`), fuselage belly (`[0, 0, 1]` `55°`), dorsal `PeilG V` DF loop / HF mast (`[-0.95, 0, 0.25]` `12°`). |
| **C-Stand** (`ventral`) | Rear ventral *Bodenwanne* (*Bola*) ball/swivel mount *(forward ventral gun deleted on H-16)* | `1× twin 7.92 mm MG 81Z` (2 barrels) | `760 m/s`, `1,600 rpm/barrel`, `0.0115 kg`, `lw-mg81-def` | **850 rpg / 1,700 total** continuous belt boxes & flexible chutes (no reload) | Az `[135, 225]`, El `[-65, 0]` | `60 / 55` | **VE 42** mechanical deflection ring-and-bead sight | Mechanical stops clearing gondola sill, aft belly skin, and tailwheel (`[0, 0, -1]` `55°`, `[-0.99, 0, -0.12]` `9°`). |
| **D-Stand Links** (`waist_l`) | Port fuselage *Fensterlafette* with hinged sliding glass shutter & slipstream baffle | `1× 7.92 mm MG 81` (1 barrel) | `760 m/s`, `1,600 rpm`, `0.0115 kg`, `lw-mg81-def` | **500 rds** continuous belt box beside window frame (no reload) | Az `[-125, -55]`, El `[-40, +30]` | `65 / 60` | *Kreiskorn* ring-and-bead + *Windfahnenkorn* | Window sill stops clearing port wing/nacelle forward and tailplane aft. |
| **D-Stand Rechts** (`waist_r`) | Starboard fuselage *Fensterlafette* with hinged sliding glass shutter & slipstream baffle | `1× 7.92 mm MG 81` (1 barrel) | `760 m/s`, `1,600 rpm`, `0.0115 kg`, `lw-mg81-def` | **500 rds** continuous belt box beside window frame (no reload) | Az `[+55, +125]`, El `[-40, +30]` | `65 / 60` | *Kreiskorn* ring-and-bead + *Windfahnenkorn* | Window sill stops clearing starboard wing/nacelle forward and tailplane aft. |

New `20×80mmRB` **MG FF/M** entries required in [ammunition.json](../../game/assets/weapons/ammunition.json) (preserving ADR-0045 caliber separation):
- `20mm-mgff-minengeschoss` (`92 g`, `18.6 g` RDX/wax filler, `k_d = 0.00185`, non-tracer, `600 m/s` gun MV).
- `20mm-mgff-heit-sd` (`115 g`, `6.5 g` HEI, green *L'spur* `Zerleger`, `2.2 s` self-destruct).
- `20mm-mgff-api` (`115 g`, `15 mm` RHA AP-I, non-tracer).
- Belt `lw-mgff`: `[20mm-mgff-minengeschoss, 20mm-mgff-minengeschoss, 20mm-mgff-heit-sd, 20mm-mgff-api]`.

### 3. First-person 3D interior & exterior visual architecture (RLM 66/02, ADR-0015)

- **Shared weapon/sight modules (`tools/blender/gunner_station_kit.py`):** Instantiates animated
  `MG FF/M` (with top `30-rd` `MagazineDrum` + `V 41` sight + `BarrelRecoil`), `MG 131` (heavy
  jacket, spade grips, left belt chute, flexible `Revi` collimated combiner), `MG 81Z` (twin
  receivers, dual spade grips, `VE 42` ring sight, paired chutes, brass bags), and single `MG 81`
  (`Kreiskorn` / *Windfahnenkorn*).
- **Dedicated station GLB (`tools/blender/build_he111_stations.py` -> `game/assets/aircraft/he111-h16/model/he111-h16_stations.glb`):**
  - **`Station_nose_Root` (A-Stand) & `Station_bombardier_Root` (*Lotfe 7C*):** Shared RLM 66 *Schwarzgrau*
    multi-pane geodesic *Bugkanzel* interior with double-sided extruded mullions, port-offset
    *Ikaria-Kugellafette* collar and animated `MG FF/M` (`TurretYaw_nose`/`TurretPitch_nose`,
    `BarrelRecoil_nose_0`, `MagazineDrum_nose`, `ChargingHandle_nose`) + stowed `30-rd` drum rack
    on the port wall, prone starboard leather mattress, detailed `Lotfe 7C` optical
    column/eyepiece/setting drums over the clear lower-starboard flat optical pane, and
    unobstructed view into the pilot station aft-port (eliminating the 75%-blocking low-poly grey
    block seen in live QA).
  - **`Station_dorsal_Root` (B-Stand):** Raised sliding-hood cupola with RLM 66 arch bows, circular
    traverse ring, armoured front glass shield, left-side 13 mm feed chute/box, right-side link
    chute, and animated `MG 131` with collimated 3D `Revi` reflector sight (`SightCombiner_dorsal`,
    `ReflectorFixed`).
  - **`Station_ventral_Root` (C-Stand *Bodenwanne*):** Cramped prone RLM 02/66 sheet-metal ventral
    bathtub with aft framed glass hood, padded chest mat, dual `MG 81Z` ammo boxes/flexible chutes,
    canvas spent-brass catch bags, and animated twin `MG 81Z` (`BarrelRecoil_ventral_0/1`).
  - **`Station_waist_l_Root` & `Station_waist_r_Root` (D-Stand):** Dark RLM 02/66 stringer-ribbed
    aft fuselage tunnel, genuinely carved rectangular waist openings with open glazed shutter &
    clear slipstream baffle, adjacent `500-rd` belt box, and animated single `MG 81`.
- **Exterior GLB & runtime cutaways (`build_he111.py` + `AircraftVisual.SetActiveCrewStation`):**
  - Export named articulated exterior nodes (`ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>`
    for `nose`, `dorsal`, `ventral`, `waist_l`, `waist_r`) driven live by `GunnerSystem`.
  - Carve actual waist window apertures in `build_he111.py` (retiring `WaistWinBack` stickers) and
    keep exterior wings, Jumo 211 nacelles, props, and tailplane visible while hiding only the
    occupied station's `ExteriorHideCap_<id>` (exterior cupola cap, `DorsalGunnerHead`, static nose
    dummy).
  - Apply `CockpitRigidView` across all six non-pilot interior views (`EyeTrack_<id>` /
    `EyeAds_<id>`); retire the 2D crosshair in `GunnerSightOverlay`.

### 4. Station-aware acoustics, recoil & licensing

- **Acoustics:** Enclosed low-pass cabin filtering in `A-Stand`, `Bombardier`, and `C-Stand`;
  moderate aft-canopy airflow in sliding-hood `B-Stand`; strong `IsOpenSlipstream: true` wind
  roar in open `D-Stand` waist windows. Distinct 20 mm heavy thump + `30-rd` drum clack (`A-Stand`),
  13 mm punchy report (`B-Stand`), and 3,200 rpm dual-buzz (`C-Stand`), plus electrical cutout
  dead-click over the fin in `B-Stand`.
- **Licensing (ADR-0015):** `tools/blender/build_he111_stations.py`, `build_he111.py`, and
  `he111-h16_stations.glb` are Protected project-original art (`LICENSE-ASSETS.md`); JSON data and
  C# code remain MIT.

## Historical sources

- *L.Dv.T. 2111 H-11, H-14 und H-16 / Wa — Schußwaffenanlage, Bedienungsvorschrift-Wa*
  (Dec 1942 / Jan 1943): A/B/C/D-Stand weapon fits, 30-rd flexible MG FF drums, 1,000-rd MG 131
  belt, 1,700-rd MG 81Z *Bodenwanne*, 500-rd MG 81 waist boxes, and *Schußbereiche*.
- *Kurzbetriebsanleitung He 111 H* and US War Department FM 30-30 p. 124 (referenced in
  [validation.md](../../game/assets/aircraft/he111-h16/validation.md)).
- RAF Museum London He 111 H-20 (`701152`) airframe interior & *Bugkanzel* / *Bodenwanne* framing
  documentation.

## Alternatives considered

| Alternative | Why rejected |
| --- | --- |
| Keep current all-`MG 15` `gunners.json` fit | Contradicts H-16 primary manuals, contradicts Iron Skies' own `validation.md` and `build_he111.py` meshes, and leaves the H-16 severely under-armed against 1944 Allied fighters. |
| Fit the H-16/R1 electric `DL 131` power turret in `B-Stand` | `/R1` was a secondary sub-variant (later standard on H-20); standard H-16 (`A1+AF`) used the lighter manual sliding-hood `B-Stand` `MG 131` with `1,000` rounds (vs `500` in `DL 131`) and matches `build_he111.py`'s sliding hood silhouette. |
| Restore the H-6 forward ventral `MG FF` in the *Bodenwanne* | Officially deleted on the H-16 when the 20 mm `MG FF/M` moved into the *Bugkanzel* `A-Stand`. |
| Reuse `20mm-mg151-*` (`790 m/s`, `700 rpm`) for the `A-Stand` `MG FF/M` | Falsifies `MG FF/M` ballistics (`600 m/s` MV, `540 rpm`, noticeably steeper drop that the `V 41` sight is calibrated for) and breaks ADR-0045 ordnance authenticity. |
| Keep 60-round drums on the flexible nose `MG FF/M` | 60-round drums were too bulky for the cramped *Ikaria-Kugellafette* ball mount; Luftwaffe bomber flexible `MG FF/M` stations used 30-round drums (`8 × 30 = 240` rounds). |

## Consequences

- `he111-h16` gains historically authentic, caliber-diverse defensive firepower (`20 mm` / `13 mm` /
  twin `7.92 mm` / single `7.92 mm`) with realistic `30-rd` drum reloads on `A-Stand` and continuous
  belts on `B/C/D-Stände`.
- All six non-pilot stations (`Bombardier` + five *Stände*) become unobstructed, rigid-mounted 3D
  RLM 66/02 compartments with real physical sights and automatic Spec 0069 level autopilot handoff.
- Adding `lw-mgff` to `ammunition.json` and articulated nodes to `he111-h16_lod0.glb` stays
  `0 B/f` in simulation and within ADR-0013 package budgets (`<= 3.5 MB` for `he111-h16_stations.glb`).
