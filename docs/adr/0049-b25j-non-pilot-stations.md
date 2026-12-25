# ADR-0049: North American B-25J Mitchell non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md) for `b25j`; preserves [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, rendering, art, camera, flight-model
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0098](../specs/0098-b25j-non-pilot-stations.md),
  [Spec 0069](../specs/0069-ground-roll-flight-aids-and-rail-bed.md),
  [Spec 0090](../specs/0090-mouse-bombsight-and-gunners.md),
  [Spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [`b25j/gunners.json`](../../game/assets/aircraft/b25j/gunners.json),
  [`b25j/bombing.json`](../../game/assets/aircraft/b25j/bombing.json),
  [`b25j/aircraft.json`](../../game/assets/aircraft/b25j/aircraft.json),
  [`b25j/validation.md`](../../game/assets/aircraft/b25j/validation.md)

## Context

Iron Skies models the **glass-nose** North American B-25J-25-NC Mitchell / RAF Mitchell Mk III
(`HD358` NO-J, No. 320 (Netherlands) Squadron RAF, 2nd TAF, February 1945) — combining heavy
pilot-fired forward firepower (`4 × .50` external cheek package guns + `1 × .50` fixed starboard nose
gun via `N-3B` reflector sight in [`aircraft.json`](../../game/assets/aircraft/b25j/aircraft.json))
with **6 non-pilot playable stations**: 5 defensive gun stations (`7 × .50 AN/M2` Brownings) plus a
framed greenhouse Norden M-9 bombardier nose. Audits revealed five core defects:

1. **Wrong `computingSight: true` & 3× excessive slew on the Bendix forward dorsal turret:** Current
   [`gunners.json`](../../game/assets/aircraft/b25j/gunners.json) flags `top` with
   `computingSight: true` and `90/90°/s` slew. Historically, the B-25J's **Bendix Model R (Type A-9)**
   electric amplidyne upper turret used a non-computing **N-6 / N-6A** reflector sight (with backup
   ring-and-bead) and slewed at `12°/s` slow track / `33°/s` high-speed slew.
2. **Missing twin-fin fire-interrupter cones on `top`:** The B-25J has iconic **twin oval vertical
   fins**, yet `top` only defines a downward occlusion cone, letting gunners fire straight through both
   vertical stabilizers and the cockpit canopy roof.
3. **Cramped tail arc & under-loaded tail/nose ammo:** The **Bell Type M-7** manually operated tail
   turret (`powered: false`, verified authentic vs the B-26's hydraulic Bell M-6) is restricted to
   `[150, 210]` (`±30°`) and `[-30, 30]` with `400 rpg`; primary specs establish **`±47°` azimuth
   (`[133, 227]`), `±45°` elevation**, **N-8** reflector sight, and **`600 rpg`** (`1,200` total via
   electric booster chutes). Flexible nose gun ammo is `200` vs **`300 rpg`** (SAC).
4. **Severe visual breakage in gunner & bombardier views:** `waist_l`/`waist_r` sit over uncarved
   `WaistWinBack` stickers (`0.06 m` skin clip / `+1.00 m` float); dorsal & tail float outside culled
   dummy heads; and the bombardier view suffers a black square blocking the horizon plus a pole
   clipping through the primitive `NordenSightHead` dummy.

## Decision

### 1. Modeled Variant & Glass-Nose Lock

Preserve the **glass-nose North American B-25J-25-NC / RAF Mitchell Mk III** (`HD358` NO-J) airframe
with **12 total `.50 AN/M2` guns**: 5 pilot-fired fixed guns (`4` external fuselage cheek blisters +
`1` fixed starboard glass-nose gun in [`aircraft.json`](../../game/assets/aircraft/b25j/aircraft.json))
and 7 defensive guns (`1` flexible nose, `2` forward Bendix dorsal, `2` staggered waist, `2` Bell M-7
tail). Do not convert to the solid 8-gun strafer nose (which would require a separate variant ID).

### 2. Historical 6-Man Crew Roster, Dual-Role `CrewMemberId` & Autopilot Handoff

| `CrewMemberId` | Historical Role | Assigned Playable Station(s) | `CrewStationKind` | `RequiresLeavingPilotSeat` | Autopilot Handoff (Airborne) |
| --- | --- | --- | --- | --- | --- |
| `pilot` | Pilot (port flight deck; fires 5 fixed `.50` + low-level `N-3B`) | `pilot` (Flight Deck `F1`) | `Pilot` | `false` | Manual (or player `F6`) |
| `copilot` | Co-Pilot (starboard flight deck) | *(Shared flight-deck cockpit)* | — | — | — |
| `bombardier` | Bombardier / Navigator / Nose Gunner | `bombardier` (Norden M-9), `nose` (flexible `.50`) | `Bombardier` + `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` (`C-1` in bombsight) |
| `flight_engineer` | Flight Engineer / Upper Turret Gunner | `top` (Bendix Model R / A-9) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `radio_operator` | Radio Operator / Waist Gunner | `waist_l`, `waist_r` (staggered waist `.50`s) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `tail_gunner` | Tail Gunner | `tail` (Bell M-7) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |

**Dual-role combat rules (ADR-0046):**
- `bombardier` links `bombardier` and `nose`: killing `bombardier` disables both, and AI cannot fire
  the flexible nose gun while actively running a `C-1` bomb run.
- `radio_operator` links `waist_l` and `waist_r` (reflecting the authentic 6-man B-25J crew): AI fires
  whichever waist gun faces the higher-priority threat (never both sides simultaneously), and killing
  `radio_operator` disables both waist guns.
- Entering any of the 6 non-pilot stations while airborne auto-engages Spec 0069 level `FlightAssist`
  unless `C-1` is active. Using the pilot's `N-3B` secondary dive/strafe sight stays in the pilot seat
  (`RequiresLeavingPilotSeat = false`).

### 3. Per-Station Armament, Kinematics, Sights & Interrupters

All 5 defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
continuous belt feed — `feedKind: "belt"`).

| Station ID | Historical Mount & Power | Barrels | Ammo (rpg / total) | Azimuth / Elevation (deg) | Slew Az / El (°/s) | Sight & `computingSight` | Interrupter / Occlusion Zones |
| --- | --- |---:|---:|---|---|---|---|
| `top` | **Bendix Model R (Type A-9)** forward dorsal turret (**electric amplidyne**) | 2 | `400` / `800` | `[-180, 180]` / `[0, 85]` *(to 90°)* | **`33 / 33`** *(12°/s slow track / 33°/s high-speed)* | **N-6 / N-6A** reflector + ring backup (`false`) | **Twin vertical fins (`[-0.93, ±0.35, -0.05]` 12°)**, fuselage/wing down (`[0, 0, 1]` 55°), cockpit greenhouse fwd (`[0.95, 0, 0.30]` 16°) |
| `tail` | **Bell Type M-7** tail gun mount (**manual counterbalanced** flexible yoke) | 2 | **`600`** / `1,200` *(electric booster chutes)* | **`[133, 227]`** (`±47°`) / **`[-45, 45]`** | `55 / 50` | **N-8** illuminated reflector (`false`) | Twin vertical fins & elevator horns fwd-outboard (`[0.42, ±0.90, 0]` 14°) |
| `waist_l` | Staggered port-fwd waist pintle (**manual flexible**) | 1 | `200` / `200` | `[-130, -50]` / `[-30, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Port fin/tailplane (`[-0.86, -0.50, 0]` 14°), gull-wing TE/nacelle (`[0.76, -0.65, 0]` 14°) |
| `waist_r` | Staggered stbd-aft waist pintle (**manual flexible**) | 1 | `200` / `200` | `[50, 130]` / `[-30, 35]` | `45 / 45` | **Ring-and-bead** (`false`) | Stbd fin/tailplane (`[-0.86, 0.50, 0]` 14°), gull-wing TE/nacelle (`[0.76, 0.65, 0]` 14°) |
| `nose` | Flexible nose-tip ball-socket (**manual flexible**) | 1 | **`300`** / `300` | `[-40, 40]` / `[-30, 30]` | `45 / 45` | **Ring-and-bead** (`false`) | Nose cone glazing frame rim |

### 4. First-Person 3D Interior & Exterior Visual Design (ADR-0015 Protected)

Build `game/assets/aircraft/b25j/model/b25j_stations.glb` via `tools/blender/build_b25j_stations.py`
using Spec 0095's canonical node contract (`Station_<id>_Root`, `TurretYaw/Pitch_<id>`,
`BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`, shaded with
`cockpit_rigid.gdshaderinc`; ANA 611 Interior Green / Bronze Green interior surfaces):

- **Shared Framed Glass Nose (`bombardier`, `nose`):** Multi-pane faceted Plexiglas nose greenhouse
  ahead of the under-cockpit crawlway; kneeling pad; detailed **Norden M-9** bombsight on shock mount
  over flat lower optical window (eliminating the black horizon square and clipping pole); visible
  fixed starboard `.50 M2` breech tucked along the right wall; flexible center `.50 M2` protruding
  through a rubberized nose-tip ball collar with spade grips, ring-and-bead sight, and floor ammo box.
- **Forward Bendix Upper Turret (`top`):** Elevated standing platform immediately aft of the flight
  deck (iconic B-25J forward dorsal placement — pilots' canopy frames visible just ahead); clear
  ribbed hemispherical Plexiglas cupola; twin `.50 M2` receivers flanking the gunner's head; Bendix
  amplidyne handlebar grip with high-speed thumb switch; centered **N-6A** collimated reflector sight
  and folding backup ring-and-bead.
- **Staggered Waist Compartment (`waist_l`, `waist_r`):** Narrow rear fuselage tunnel aft of bomb bay
  with bare aluminum ribs, staggered hinged/open-framed waist windows (`WAIST_GUN_PORT_S = 8.20 m`,
  `WAIST_GUN_STBD_S = 8.60 m`) with clear acrylic wind-deflector lips, pintle-mounted `.50 M2`
  breeches, wall ammo boxes, and canvas brass bags.
- **Bell M-7 Tail Compartment (`tail`):** Tight crawled-into tail cone; seated/crouched gunner behind
  sloped bulletproof glass and wrap-around tail canopy; closely spaced twin `.50 M2` breeches at chest
  height on spring-counterbalanced frame with dual grip handles, feed booster chutes, and collimated
  **N-8** reflector sight.
- **Exterior Articulation (`build_b25j.py` + `AircraftVisual`):** Separate live-driven
  `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 5 mounts, carve true waist
  window openings in `ExteriorStatic`, and apply per-station `ExteriorHideCap_<id>` cutaways via
  `SetActiveCrewStation` so the gull wing, twin R-2600 nacelles, and twin oval fins remain crisply
  visible from every compartment.

## Historical Sources

- USAAF *AN 01-60GE-1 / -2*: *Pilot's Flight Operating Instructions & Erection and Maintenance Manual
  for B-25J-1, -5, -10, -15, -20, -25 and PBJ-1J* (25 December 1944, public domain).
- USAF *Standard Aircraft Characteristics / Characteristics Summary: B-25J Mitchell* (6-man crew;
  300 rpg flex nose, 400 rpg top, 200 rpg waist, 600 rpg tail; 400 rpg package guns).
- Bendix Aviation Corp. *Upper Turret Model R / Type A-9 Service Data* (Heroic Relics & Lone Sentry
  archives — 0°–90° el, 12°/s slow track, 33°/s high-speed slew, N-6/N-6A reflector sight).
- Bell Aircraft Corp. *Type M-7 Tail Gun Mount* documentation (`airpages.ru` / Delaware Aviation Museum
  — manually operated counterbalanced twin `.50`, ±47° az, ±45° el, N-8 reflector sight, 600 rpg).

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Mark the Bell M-7 tail turret `powered: true` like the B-26's Bell M-6 | Historically wrong: Bell built the hydraulic-boosted **M-6** for the B-26 Marauder, while the lighter **M-7** on the B-25H/J was manually trained on a counterbalanced flexible frame. Keeping `powered: false` preserves authentic B-25J vs B-26B mechanical differentiation. |
| Add a second fixed starboard nose `.50` to match late USAAF B-25J-20+ glass noses | `b25j` depicts RAF Mitchell Mk III `HD358` (No. 320 Sqn), whose existing 5-slot `aircraft.json` + 3D GLB nose (`1` fixed + `1` flex + `4` package = `12` total `.50`s) is already validated and balanced. |
| Assign two separate waist gunners (7-man crew) | Standard B-25J crew was 6 men; the radio operator manned both staggered waist windows as needed. Linking `waist_l`/`waist_r` under `radio_operator` reflects historical manpower limits. |

## Consequences

- `b25j` gains an authentic glass-nose dual-role bombardier/nose-gunner station, realistic Bendix
  amplidyne slew with twin-fin fire interrupters, proper manual Bell M-7 tail arcs and 600-rpg load,
  and unobstructed first-person interiors across all 6 non-pilot stations.
