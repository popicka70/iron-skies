# ADR-0048: Consolidated B-24J Liberator non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md) for `b24j`; preserves [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, rendering, art, camera, flight-model
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0097](../specs/0097-b24j-non-pilot-stations.md),
  [Spec 0069](../specs/0069-ground-roll-flight-aids-and-rail-bed.md),
  [Spec 0090](../specs/0090-mouse-bombsight-and-gunners.md),
  [Spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [`b24j/gunners.json`](../../game/assets/aircraft/b24j/gunners.json),
  [`b24j/bombing.json`](../../game/assets/aircraft/b24j/bombing.json),
  [`b24j/validation.md`](../../game/assets/aircraft/b24j/validation.md)

## Context

The Consolidated B-24J-155-CO Liberator (`b24j`, `44-40250` RN-O, 703rd BS / 445th BG, Tibenham,
December 1944) carries **7 non-pilot playable stations**: 6 defensive gun stations (`10 × .50 AN/M2`
Brownings across 4 powered turrets and 2 staggered waist positions) plus a cramped glazed under-turret
Norden M-9 bombardier station. Codebase, visual, and historical audits identified six concrete defects:

1. **Missing `computingSight: true` on the retractable Sperry A-13 ball turret:** Current
   [`gunners.json`](../../game/assets/aircraft/b24j/gunners.json) omits `computingSight` on `ball`
   even though the Sperry Type A-13 used the **Sperry K-4** automatic gyro computing sight.
2. **`BallTurretLift` camera & retraction desync:** `b24j` is the sole aircraft with a retractable
   ventral ball turret (`BallTurretLift` animated with landing gear). While `GunnerVisual.cs` tracks
   `BallTurretLift`, `GunnerCameraRig.cs` ignores its vertical offset, and no firing lockout prevents
   firing the ball turret while stowed inside the fuselage on gear extension.
3. **Uniform `200 rpg` ammo & inaccurate arcs/slew/interrupters:** All 6 stations declare `200 rpg`
   (`2,000` rounds total vs ~`3,876+` AN 01-5E combat load: `400` nose, `380–400` top, `500` ball,
   `250` waist, `400+` tail). Consolidated A-6B nose/tail elevation caps at `+40°/+45°` instead of
   `+70°`; Martin A-3D top elevation `[5, 85]` omits `-5°` depression and uses a single `12°` dead-aft
   occlusion cone that misses the B-24's **twin oval vertical fins**; powered slew rates (`55–70°/s`)
   exceed real hydraulic/electric speeds (`30–50°/s`).
4. **Severe visual breakage in gunner & bombardier views:** The exterior `BallTurret` sphere is
   single-sided (`0.49 m BACK CULLED` from inside); waist windows are uncarved 8-tri glass stickers;
   nose/top/tail turrets contain solid dummy heads/bulkheads pushing cameras `+0.91–2.31 m` outside the
   hull; and the bombardier station (`hasExteriorCutout: false`) renders a primitive floating black
   torus, cylinder, and brown box in empty air because the single-sided exterior nose culls away.

## Decision

### 1. Modeled Variant & Block Lock

Lock `b24j` as **Consolidated-built B-24J-155-CO** (`44-40250`, RN-O, 703rd BS / 445th BG, 2nd Air
Division, 8th AF, December 1944), equipped with Consolidated A-6B hydraulic nose and tail turrets,
Martin 250CE-13 (Type A-3D) electric "high-hat" upper turret, retractable Sperry Type A-13 ball
turret, and late-production **staggered enclosed K-6 waist windows** (`waist_r` forward of `waist_l`,
matching existing pivots `X = -6.26 m` vs `-6.66 m`).

### 2. Historical 10-Man Crew Roster, Dual-Role `CrewMemberId` & Autopilot Handoff

| `CrewMemberId` | Historical Role | Assigned Playable Station(s) | `CrewStationKind` | `RequiresLeavingPilotSeat` | Autopilot Handoff (Airborne) |
| --- | --- | --- | --- | --- | --- |
| `pilot` | Pilot (port flight deck) | `pilot` (Flight Deck `F1`) | `Pilot` | `false` | Manual (or player `F6`) |
| `copilot` | Co-Pilot (starboard flight deck) | *(Shared flight-deck cockpit)* | — | — | — |
| `navigator` | Navigator (forward nose compartment, aft of bombardier) | *(Non-gunner crew)* | — | — | — |
| `bombardier` | Bombardier (kneeling below A-6B nose turret) | `bombardier` (Norden M-9) | `Bombardier` | `true` | Auto-engage Spec 0069 `FlightAssist` (`C-1` in bombsight) |
| `nose_gunner` | Nose Turret Gunner (dedicated 10-man ETO crew) | `nose` (Consolidated A-6B) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `flight_engineer` | Flight Engineer / Top Turret Gunner | `top` (Martin 250CE-13 / A-3D) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `radio_operator` | Radio Operator / Starboard Waist Gunner | `waist_r` (staggered fwd K-6) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `ball_gunner` | Ball Turret Gunner | `ball` (Sperry A-13 retractable) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `waist_gunner_l` | Port Waist Gunner | `waist_l` (staggered aft K-6) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `tail_gunner` | Tail Gunner | `tail` (Consolidated A-6B) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |

Every non-pilot station (6 gunners + bombardier) sets `RequiresLeavingPilotSeat = true`, engaging
Spec 0069 level `FlightAssist` automatically when airborne unless `C-1` bombing autopilot is active.

### 3. Per-Station Armament, Kinematics, Sights & Interrupters

All 6 gun stations fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
continuous belt feed — `feedKind: "belt"`).

| Station ID | Historical Mount & Power | Barrels | Ammo (rpg / total) | Azimuth / Elevation (deg) | Slew Az / El (°/s) | Sight & `computingSight` | Interrupter / Occlusion Zones |
| --- | --- |---:|---:|---|---|---|---|
| `nose` | **Consolidated A-6B** nose turret (**hydraulic**) | 2 | `400` / `800` *(AN 01-5E std; extended tracks up to 825)* | `[-61, 61]` / `[-40, 70]` | `45 / 50` | **N-6A / N-8** reflector (`false`) | Nose collar rim / pitot / open nose gear doors (`[0.20, 0, 0.98]` 18°) |
| `top` | **Martin 250CE-13 (Type A-3D)** upper turret (**electric amplidyne**) | 2 | `400` / `800` *(380–400 AN 01-5E)* | `[-180, 180]` / `[-5, 85]` | `40 / 38` | **N-6** reflector (`false`) | **Twin vertical fins (`[-0.93, ±0.34, -0.14]` 11°)**, fuselage/Davis wing down (`[0, 0, 1]` 55°), cockpit/props fwd-low (`[0.92, ±0.34, 0.16]` 13°) |
| `ball` | **Sperry Type A-13** retractable ball (**electro-hydraulic**, `retractNode: "BallTurretLift"`) | 2 | `500` / `1,000` *(508 AN 01-5E via overhead fuselage cans)* | `[-180, 180]` / `[-89, 0]` | **`45 / 30`** *(AN 11-45G-1)* | **Sperry K-4** gyro computing (`true`) | Belly/wing up (`[0, 0, -1]` 55°), forward props (`[0.85, ±0.50, -0.10]` 12°), **stowed-gear lockout** when `BallTurretLift` retracted |
| `waist_l` | **Type K-6** enclosed swivel, port aft (**manual flexible**) | 1 | `250` / `250` *(AN 01-5E ready box)* | `[-130, -50]` / `[-30, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Port twin fin/tailplane (`[-0.86, -0.50, 0]` 15°), high Davis wing TE (`[0.75, -0.62, -0.22]` 14°) |
| `waist_r` | **Type K-6** enclosed swivel, stbd fwd (**manual flexible**) | 1 | `250` / `250` *(AN 01-5E ready box)* | `[50, 130]` / `[-30, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Stbd twin fin/tailplane (`[-0.86, 0.50, 0]` 15°), high Davis wing TE (`[0.75, 0.62, -0.22]` 14°) |
| `tail` | **Consolidated A-6B** tail turret (**hydraulic**) | 2 | `400` / `800` *(AN 01-5E std; remote tracks up to 825–1,075)* | `[115, 245]` / `[-40, 70]` | `45 / 50` | **N-6A / N-8** reflector (`false`) | Twin vertical fins & horizontal stabilizer forward-outboard (`[0.42, ±0.90, 0]` 15°) |

### 4. First-Person 3D Interior, `BallTurretLift` Sync & Bombardier Design (ADR-0015)

Build `game/assets/aircraft/b24j/model/b24j_stations.glb` via `tools/blender/build_b24j_stations.py`
using Spec 0095's canonical node contract (`Station_<id>_Root`, `TurretYaw/Pitch_<id>`,
`BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`, shaded with
`cockpit_rigid.gdshaderinc`; Zinc Chromate / Dull Dark Green / Interior Green slab-sided fuselage
interiors):

- **Bombardier Under-Turret Nose Station (`bombardier`):** Fix the broken `hasExteriorCutout: false`
  empty-air view by building an enclosed lower nose compartment directly beneath the A-6B turret
  bearing ring (visible overhead!), with sloped chin glazing, flat optical aiming window, detailed
  **Norden M-9** bombsight, kneeling pad, intercom box, and C-1 control switches. Set
  `hasExteriorCutout: true` once the exterior nose lower hatch is cut cleanly in `build_b24j.py`.
- **Consolidated A-6B Nose & Tail Turrets (`nose`, `tail`):** Rounded/slab-framed Plexiglas housing
  with heavy flat armored front viewing glass, staggered twin `.50 M2` breeches flanking the gunner's
  shoulders, bi-fold rear entry doors, central hydraulic twin-grip control column, feed chutes, and
  collimated **N-6A/N-8** reflector sight.
- **Martin 250CE-13 / A-3D Upper Turret (`top`):** Cylindrical blown Plexiglas *"high-hat"* dome
  directly aft of flight deck; rotating lower steel armor collar; twin `.50 M2` receivers above
  shoulders; twist/rock electric handgrips; central yoke-mounted **N-6** collimated reflector sight.
- **Retractable Sperry A-13 Ball Turret (`ball`):** Same inward-facing 44-in cast-aluminum ball interior
  and **Sperry K-4** collimated computing sight as B-17G A-2, **plus** visible heavy twin hydraulic
  retraction yoke arms and overhead fuselage chute brackets. Both `GunnerCameraRig` and the interior
  `BallTurret` station node bind to `BallTurretLift` vertical translation (`0..0.72 m`); when landing
  gear extends and stows the turret, firing locks out (`TURRET STOWED`) and view sits inside the
  fuselage bay.
- **Staggered Waist Compartment (`waist_l`, `waist_r`):** Tall slab-sided B-24 rear fuselage box with
  narrow bomb-bay catwalk visible forward, exposed aluminum ribs/stringers, staggered enclosed K-6
  hinged Plexiglas waist windows (`waist_r` ahead of `waist_l`), exposed `.50 M2` breeches, spade
  grips, ring-and-bead sights, and brass chutes.
- **Exterior Articulation (`build_b24j.py` + `AircraftVisual`):** Add live-articulated
  `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 6 stations (`BallTurret*`
  already under `BallTurretLift` upgraded to yaw/pitch) and per-station `ExteriorHideCap_<id>`
  cutaways via `SetActiveCrewStation`.

## Historical Sources

- USAAF *AN 01-5E-1 / -2 / -3*: *Pilot's Flight Operating Instructions, Erection & Maintenance, and
  General Arrangement for B-24J* (public domain — 10-gun armament & `3,876`-rd combat allocation:
  400 nose, 380 top, 508 ball, 250 waist, 400 tail).
- A&AEE Report `769(c)` Part 4 (`EW.126` Liberator VI, §2 armament layout).
- Wings Museum UK Consolidated A-6 / A-6B turret restoration documentation (`±61°` az, `-40°/+70°` el,
  `45°/s` az, `45–70°/s` el, N-6A/N-8 reflector sights).
- Hangar Thirteen archive: *AN 11-45G-1* Sperry A-13 retractable ball turret & K-4 computing sight;
  Martin 250CE / Type A-3D upper turret (`-5°..+85°` el, 400 rpg, N-6 sight).

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Share one `bombardier` `CrewMemberId` across both `bombardier` and `nose` turret | While 9-man Pacific/late crews sometimes dual-roled the bombardier, 8th AF ETO 10-man B-24J crews (`445th BG`, December 1944) carried a dedicated nose gunner alongside the bombardier. |
| Keep `BallTurretLift` visual-only and allow firing while stowed on the ground | Produces rounds firing straight through the closed belly skin and misaligns the gunner eye `0.72 m` below the retracted ball sphere. Synchronizing `BallTurretLift` + stowed lockout is clean and authentic. |
| Use the `825–1,075 rpg` extended fuselage track capacity on `nose`/`tail` | That maximum track figure applies to specialized late/modified tracks; `AN 01-5E` standard combat allocation for the B-24J-155-CO (`400 rpg` nose/tail, `3,876` total) better matches standard 8th AF payload/range tradeoffs. |

## Consequences

- Fixes all 6 `b24j` gunner stations and the currently floating empty-air bombardier view, adds true
  **Sperry K-4** gyro computing lead to the retractable ball turret, and adds authentic twin-fin
  fire-interrupter cones on the Martin dorsal turret.
- `b24j` showcases retractable-turret kinematics (`BallTurretLift` sync + gear-down stowage lockout)
  as a reusable pattern in `GunnerSystem.Kinematics.cs`.
