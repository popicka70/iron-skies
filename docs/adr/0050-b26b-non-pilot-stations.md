# ADR-0050: Martin B-26B Marauder non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md) for `b26b`; preserves [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, rendering, art, camera, flight-model
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0099](../specs/0099-b26b-non-pilot-stations.md),
  [Spec 0069](../specs/0069-ground-roll-flight-aids-and-rail-bed.md),
  [Spec 0090](../specs/0090-mouse-bombsight-and-gunners.md),
  [Spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [`b26b/gunners.json`](../../game/assets/aircraft/b26b/gunners.json),
  [`b26b/bombing.json`](../../game/assets/aircraft/b26b/bombing.json),
  [`b26b/aircraft.json`](../../game/assets/aircraft/b26b/aircraft.json),
  [`b26b/validation.md`](../../game/assets/aircraft/b26b/validation.md)

## Context

The Martin B-26B-55-MA Marauder (`b26b`, long-wing `71 ft`, tall-fin airframe, `42-96142` *"Dee-Feater"*,
X2-A, 596th BS / 397th BG, 9th AF, June 1944) carries 4 pilot-fired external package `.50 M2` guns in
[`aircraft.json`](../../game/assets/aircraft/b26b/aircraft.json) plus **6 non-pilot playable stations**:
5 defensive gun stations (`7 × .50 AN/M2` Brownings) and a bullet-shaped glazed Norden M-9 bombardier
nose. Audits exposed six concrete historical and visual defects:

1. **Bell M-6 tail turret wrongly flagged `powered: false`:** Starting at B-26B-20-MA (and standard on
   B-26B-55-MA), the Marauder's tail defense was the **Bell Type M-6 hydraulically boosted** turret
   (Bell-Sundstrand hydraulic pump/motor, `35°/s` slew, `90°` cone = `±45°`, rigid Plexiglas cap,
   **N-8** reflector sight). Current [`gunners.json`](../../game/assets/aircraft/b26b/gunners.json)
   marks `tail` as `powered: false` with cramped `[150, 210]` / `[-30, 30]` arcs, `60/60°/s` slew, and
   `400 rpg` (vs `600–800+ rpg` via aft booster tracks).
2. **Martin 250CE dorsal turret wrongly flagged `computingSight: true`, `90/90°/s` & missing fin cutout:**
   1944 B-26B-55-MA Martin 250CE turrets used the non-computing **N-6** reflector sight, slewed around
   `35–45°/s`, depressed to `-5°`, and relied on mechanical/electrical cams to protect the tall vertical
   fin, cockpit, and propellers.
3. **Live dorsal antenna-mast crosshair obstruction & uncarved waist/broken bombardier views:** In-game
   captures (#11) show a thick black vertical `AntennaMast`/wire bisecting the dorsal crosshair,
   uncarved `WaistWinBack` stickers on both beam windows, and a primitive black cube + grey cylinder
   (`NordenSightHead` dummy) blocking **60%** of the bombardier view.
4. **Minor doc/note mismatches:** `validation.md` mentions B-26B-25-MA `41-31773` paint while
   [`build_b26b.py`](../../tools/blender/build_b26b.py) builds **B-26B-55-MA `42-96142` *"Dee-Feater"***;
   `gunners.json` notes misleadingly say *"the ventral tunnel gun is represented by the waist mounts"*
   (whereas Martin physically **deleted** the ventral tunnel gun from B-26B-10-MA onward when introducing
   enlarged `.50` waist hatches).

## Decision

### 1. Modeled Variant & Block Lock

Standardize `b26b` as **Martin B-26B-55-MA Marauder** (`42-96142` *"Dee-Feater"*, X2-A, 596th BS /
397th BG, 9th AF, June 1944, D-Day invasion stripes): long-wing (`71 ft`), tall-fin glass-nose
airframe with 4 fixed side-fuselage package `.50`s, 1 flexible glass-nose `.50`, Martin 250CE dorsal
turret, 2 recessed `.50` waist hatches, **hydraulically boosted Bell Type M-6 tail turret** (rigid
Plexiglas dome — the canvas-boot M-6A began at B-26F-2), and **no ventral tunnel gun** (deleted at
B-26B-10-MA). Update `validation.md` and `gunners.json` notes to match `build_b26b.py`.

### 2. Historical 7-Man Crew Roster, Dual-Role `CrewMemberId` & Autopilot Handoff

| `CrewMemberId` | Historical Role | Assigned Playable Station(s) | `CrewStationKind` | `RequiresLeavingPilotSeat` | Autopilot Handoff (Airborne) |
| --- | --- | --- | --- | --- | --- |
| `pilot` | Pilot (port flight deck; fires 4 fixed package `.50` + `N-3B`) | `pilot` (Flight Deck `F1`) | `Pilot` | `false` | Manual (or player `F6`) |
| `copilot` | Co-Pilot (starboard flight deck) | *(Shared flight-deck cockpit)* | — | — | — |
| `bombardier` | Bombardier / Navigator / Nose Gunner | `bombardier` (Norden M-9), `nose` (flexible `.50`) | `Bombardier` + `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` (`C-1` in bombsight) |
| `dorsal_gunner` | Engineer / Dorsal Turret Gunner | `top` (Martin 250CE) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `radio_operator` | Radio Operator / Port Waist Gunner | `waist_l` (port recessed waist hatch) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `waist_gunner_r` | Starboard Waist Gunner | `waist_r` (stbd recessed waist hatch) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `tail_gunner` | Tail Gunner | `tail` (Bell M-6 hydraulic-boosted) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |

**Dual-role combat rules (ADR-0046):** `bombardier` links `bombardier` and `nose` (killing disables
both; AI does not fire `nose` during active `C-1` bomb runs). All 6 non-pilot stations set
`RequiresLeavingPilotSeat = true` -> auto-engage Spec 0069 level `FlightAssist` when airborne unless
`C-1` is active. Pilot's `N-3B` secondary sight stays in the pilot seat (`false`).

### 3. Per-Station Armament, Kinematics, Sights & Interrupters

All 5 defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
continuous belt feed — `feedKind: "belt"`).

| Station ID | Historical Mount & Power | Barrels | Ammo (rpg / total) | Azimuth / Elevation (deg) | Slew Az / El (°/s) | Sight & `computingSight` | Interrupter / Occlusion Zones |
| --- | --- |---:|---:|---|---|---|---|
| `top` | **Martin Model 250CE** aft-dorsal turret (**electric amplidyne**) | 2 | `400` / `800` | `[-180, 180]` / **`[-5, 85]`** | **`40 / 38`** | **N-6** reflector (`false`) | **Tall single vertical fin (`[-0.98, 0, -0.18]` 13°)**, fuselage/wing down (`[0, 0, 1]` 55°), forward canopy/props (`[0.95, ±0.28, 0.14]` 13°) |
| `tail` | **Bell Type M-6** tail turret (**hydraulically boosted**, Bell-Sundstrand) | 2 | **`800`** / `1,600` *(aft booster tracks; 600–1,500 hist.)* | **`[135, 225]`** (`±45°` cone) / **`[-45, 45]`** | **`35 / 35`** | **N-8** illuminated reflector (`false`) | Tailplane/fin edges forward-outboard (`[0.45, ±0.89, 0]` 14°) |
| `waist_l` | Recessed port waist hatch (**manual flexible**) | 1 | **`240`** / `240` *(overhead gravity track)* | `[-130, -50]` / `[-35, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Tailplane aft (`[-0.86, -0.50, 0]` 14°), high-wing TE fwd (`[0.75, -0.64, -0.18]` 14°) |
| `waist_r` | Recessed stbd waist hatch (**manual flexible**) | 1 | **`240`** / `240` *(overhead gravity track)* | `[50, 130]` / `[-35, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Tailplane aft (`[-0.86, 0.50, 0]` 14°), high-wing TE fwd (`[0.75, 0.64, -0.18]` 14°) |
| `nose` | Flexible nose-tip ball-socket (**manual flexible**) | 1 | **`270`** / `270` | `[-40, 40]` / `[-30, 30]` | `45 / 45` | **Ring-and-bead** (`false`) | Cigar-nose glazing rim |

### 4. First-Person 3D Interior & Exterior Visual Design (ADR-0015 Protected)

Build `game/assets/aircraft/b26b/model/b26b_stations.glb` via `tools/blender/build_b26b_stations.py`
using Spec 0095's canonical node contract (`Station_<id>_Root`, `TurretYaw/Pitch_<id>`,
`BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`, shaded with
`cockpit_rigid.gdshaderinc`; ANA 611 Interior Green / Zinc Chromate interiors inside the circular
`2.01 m`-diameter fuselage):

- **Shared Bullet-Nose Compartment (`bombardier`, `nose`):** Iconic streamlined cigar-shaped multi-pane
  Plexiglas cone; detailed **Norden M-9** bombsight over flat lower optical panel (eliminating the
  60%-blocking black cube/cylinder dummy); kneeling pad; single `.50 M2` mounted through a nose-tip
  ball socket with spade grips, ring-and-bead sight, and nose ammo box.
- **Martin 250CE Dorsal Turret (`top`):** Aft-mounted ribbed Plexiglas dome with Martin's distinctive
  rotating lower armor skirt; twin `.50 M2` receivers flanking head; internal lower-front 400-rd ammo
  boxes with electric boosters; dual twist/rock electric handgrips; central yoke-mounted **N-6**
  collimated reflector sight. Relocate/cut away the interfering dorsal `AntennaMast`/aerial wire inside
  `SetActiveCrewStation` and verify realistic mast clearance in `build_b26b.py`.
- **Recessed Waist Compartment (`waist_l`, `waist_r`):** Circular-section rear aluminum fuselage ribs;
  rectangular waist hatches cleanly cut into the skin (`build_b26b.py` + `b26b_stations.glb`); flexible
  `.50 M2` mounts with overhead/side gravity ammo tracks and brass chutes.
- **Powered Bell M-6 Tail Turret (`tail`):** Seated tail gunner behind blunt rounded transparent
  Plexiglas dome and thick flat bulletproof viewing glass; steel armor divider shielding the gunner from
  the side-by-side twin `.50 M2` breeches; dual hydraulically boosted control handgrips mechanically
  linked to the collimated **N-8** reflector sight; aft-fuselage booster feed chutes.
- **Exterior Articulation (`build_b26b.py` + `AircraftVisual`):** Separate live-driven
  `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 5 mounts, carve physical waist
  hatches, and apply per-station `ExteriorHideCap_<id>` cutaways via `SetActiveCrewStation`.

## Historical Sources

- USAAF *AN 01-35E-1 / -2*: *Pilot's Flight Operating Instructions & Erection and Maintenance Manual
  for Martin B-26B / B-26C Marauder* (public domain — 7-man crew, 270 rpg nose, 400 rpg dorsal,
  240 rpg waist, ventral tunnel deletion from B-26B-10-MA).
- 320th Bomb Group Archive: *Martin 250CE Electric Upper Turret* (amplidyne drive, 400 rpg, N-6 sight,
  tail/wing/propeller fire interrupters) and *Bell Type M-6 / M-6A Tail Turret* (Bell-Sundstrand
  hydraulic boost, 35°/s, 90° cone, N-8 reflector sight, rigid Plexiglas cap on B-26B-20..55).
- Glenn L. Martin / USAAF B-26B-55-MA production block records (`42-96142` *"Dee-Feater"*, 397th BG).

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Add a 6th ventral `.30` tunnel gun station | Martin deleted the lower camera-hatch ventral tunnel gun beginning at **B-26B-10-MA**; B-26B-55-MA (`42-96142`) never carried one. |
| Model the Bell M-6A canvas weather boot instead of the M-6 Plexiglas dome | The canvas-boot M-6A entered production at **B-26F-2**; B-26B-55-MA used the rigid Plexiglas Bell M-6 dome already sculpted in `build_b26b.py`. |
| Keep Bell M-6 as `powered: false` | Directly contradicts primary Bell-Sundstrand hydraulic-boost documentation and erases the real engineering distinction between B-26B's powered Bell M-6 and B-25J's manual Bell M-7. |

## Consequences

- `b26b` gains authentic hydraulically boosted Bell M-6 tail defense (`35°/s`, `±45°`, N-8 sight),
  unobstructed Martin 250CE dorsal defense with tall-fin interrupter, clean bullet-nose bombardier +
  flexible nose `.50` compartment, and historically accurate deletion of the early-block ventral tunnel.
