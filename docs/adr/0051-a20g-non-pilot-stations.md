# ADR-0051: Douglas A-20G Havoc non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md) for `a20g`; preserves [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, rendering, art, camera, flight-model
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0100](../specs/0100-a20g-non-pilot-stations.md),
  [Spec 0069](../specs/0069-ground-roll-flight-aids-and-rail-bed.md),
  [Spec 0090](../specs/0090-mouse-bombsight-and-gunners.md),
  [Spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [`a20g/gunners.json`](../../game/assets/aircraft/a20g/gunners.json),
  [`a20g/bombing.json`](../../game/assets/aircraft/a20g/bombing.json),
  [`a20g/aircraft.json`](../../game/assets/aircraft/a20g/aircraft.json),
  [`a20g/validation.md`](../../game/assets/aircraft/a20g/validation.md)

## Context

The Douglas A-20G Havoc (`a20g`, solid 6-gun attack nose, `43-9701` 5H-H, 668th BS / 416th BG, 9th AF,
summer 1944) is an attack bomber with **NO dedicated bombardier nose**: the pilot fires all `6 × .50
AN/M2` fixed nose guns and aims low-level/skip bombs directly from the forward cockpit using an **N-3B**
reflector sight (`bombing.json` `posture: "pilot"`, `autopilot: "None"`). Behind the bomb bay, an
isolated rear compartment (with no crawlway to the pilot cockpit) houses **2 defensive gun stations**
(`3 × .50 AN/M2` Brownings): a power-operated **Martin 250CE-10 (Type A-11)** dorsal turret and a
flexible downward-aft `.50` ventral tunnel gun. Audits uncovered four issues:

1. **Internal block-label drift:** [`aircraft.json`](../../game/assets/aircraft/a20g/aircraft.json)
   and [`validation.md`](../../game/assets/aircraft/a20g/validation.md) title the type `A-20G-20-DO`,
   while [`build_a20g.py`](../../tools/blender/build_a20g.py), `scheme.json`, and
   [`gunners.json`](../../game/assets/aircraft/a20g/gunners.json) identify `A-20G-35-DO` `43-9701`
   (both blocks share the exact 6-gun solid nose, 6-in widened upper fuselage, taller fin, Martin
   250CE-10 dorsal turret, and `.50` ventral tunnel gun).
2. **Crew count & dual-role aft gunner modeling:** Standard USAAF ETO solid-nose A-20G operations
   flew with a **2-man crew** (pilot + 1 rear gunner/radio operator sharing both dorsal turret and
   ventral tunnel gun), though `AN 01-40AL` included space for a cramped 3rd crewman in some theaters.
   Current `gunners.json` has no `CrewMemberId` linkage, so AI fires both aft stations simultaneously
   and crew casualties act independently.
3. **Live dorsal aerial-mast obstruction & missing forward cutouts:** Live in-game capture (#11) shows
   a thick black vertical `AntennaMast`/wire (`0.31 m` ahead) slicing dead-center down the dorsal
   gunner's crosshair! The dorsal turret lacks forward canopy/propeller occlusion cones, misses `-5°`
   depression, and slews at `60/50°/s` (real Martin 250CE: `~35–45°/s`). The ventral tunnel gun
   (`350` vs `400 rds`, `[145, 215]` / `[-50, 0]`) floats `+0.87 m` beneath an uncarved belly hatch.

## Decision

### 1. Modeled Variant & Block Lock

Standardize `a20g` across all metadata files (`aircraft.json`, `validation.md`, `gunners.json`,
`build_a20g.py`) as **Douglas A-20G-35-DO Havoc** (`43-9701`, codes `5H-H`, 668th BS / 416th BG,
9th Air Force, summer 1944): solid 6-gun `.50` nose (`350 rpg` pilot-fired), Martin 250CE-10 (Type
A-11) electric twin-`.50` dorsal turret, and flexible `.50` ventral tunnel gun. Keep
[`bombing.json`](../../game/assets/aircraft/a20g/bombing.json) strictly pilot-operated
(`posture: "pilot"`, `sightVariantId: "n-3b"`, `autopilot: "None"`, `isGlazedNose: false` — no
bombardier station exists on solid-nose A-20G airframes).

### 2. Historical 2-Man Operational Crew Roster, Dual-Role `CrewMemberId` & Autopilot Handoff

| `CrewMemberId` | Historical Role | Assigned Playable Station(s) | `CrewStationKind` | `RequiresLeavingPilotSeat` | Autopilot Handoff (Airborne) |
| --- | --- | --- | --- | --- | --- |
| `pilot` | Pilot (forward single-seat attack cockpit; fires `6 × .50` nose + `N-3B` bombing) | `pilot` (Flight Deck `F1`) | `Pilot` | `false` | Manual (or player `F6`) |
| `rear_gunner` | Rear Gunner / Radio Operator (isolated aft fuselage compartment) | `dorsal` (Martin 250CE-10), `ventral` (`.50` tunnel gun) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |

**Dual-role combat rules (ADR-0046):**
- Lock the standard **USAAF 9th AF ETO 2-man crew** (`pilot` + `rear_gunner`). Linking both `dorsal`
  and `ventral` to `CrewMemberId = "rear_gunner"` accurately models historical single-gunner switching
  between the Martin turret and ventral hatch (AI tracks the active threat on one station at a time,
  and a `Killed` hit to `rear_gunner` disables both aft stations).
- Leaving the pilot seat (`F7`) to operate either `dorsal` or `ventral` while airborne sets
  `RequiresLeavingPilotSeat = true` -> automatically engages Spec 0069 straight-and-level `FlightAssist`.
  Low-level/skip bombing stays in the pilot seat (`RequiresLeavingPilotSeat = false`).

### 3. Per-Station Armament, Kinematics, Sights & Interrupters

Both defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
continuous belt feed — `feedKind: "belt"`).

| Station ID | Historical Mount & Power | Barrels | Ammo (rpg / total) | Azimuth / Elevation (deg) | Slew Az / El (°/s) | Sight & `computingSight` | Interrupter / Occlusion Zones |
| --- | --- |---:|---:|---|---|---|---|
| `dorsal` | **Martin Model 250CE-10 (Type A-11)** electric dorsal turret (**electric amplidyne**) | 2 | `400` / `800` | `[-180, 180]` / **`[-5, 85]`** | **`40 / 38`** | **N-6** reflector (`false`) | Tall vertical fin (`[-1, 0, -0.15]` 14°, preserved), fuselage/wing down (`[0, 0, 1]` 55°), **forward pilot canopy & twin R-2600 props (`[0.96, ±0.25, 0.08]` 14°)** |
| `ventral` | Flexible rear-belly tunnel gun (**manual flexible**) | 1 | **`400`** / `400` *(AN 01-40AL .50 upgrade)* | **`[155, 205]`** (`±25°` narrow tunnel) / **`[-45, -5]`** | `40 / 40` | **Ring-and-bead** (`false`) | Fuselage belly overhead (`[0, 0, -1]` 55°) + tunnel cheek walls |

### 4. First-Person 3D Interior & Exterior Visual Design (ADR-0015 Protected)

Build `game/assets/aircraft/a20g/model/a20g_stations.glb` via `tools/blender/build_a20g_stations.py`
using Spec 0095's canonical node contract (`Station_<id>_Root`, `TurretYaw/Pitch_<id>`,
`BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`, shaded with
`cockpit_rigid.gdshaderinc`; ANA 611 Interior Green narrow aft fuselage bay):

- **Unified Isolated Aft Gunner Compartment (`dorsal` + `ventral`):** Gunner occupies the compact
  aft compartment sealed forward by the rear bomb-bay bulkhead (showing the authentic structural
  isolation from the pilot cockpit) with radio rack and bare aft tailcone stringers visible behind.
- **Martin 250CE-10 Dorsal Turret (`dorsal`):** Multi-panel blown Plexiglas turret dome seated cleanly
  on the widened upper spine collar; twin `.50 M2` receivers, twin ANA 611 400-rd ammo boxes, dual
  twist/rock electric handgrips, and central yoke-mounted **N-6** collimated reflector sight. Fix the
  `0.31 m` aerial-mast crosshair obstruction from #11 by verifying authentic mast placement (`s = 5.15`
  well ahead of turret `s = 7.65`) and ensuring the exterior mast/wire clears the turret eye-box and
  never spawns at the camera rig's old `+0.87 m` exterior pole.
- **Ventral `.50` Tunnel Station (`ventral`):** Kneeling/prone downward-aft position in the darkened
  aft belly trough beneath the dorsal turret ring; hinged/glazed ventral belly blister port carved
  cleanly through the lower skin (`build_a20g.py` + `a20g_stations.glb`); inverted/cradled single
  `.50 M2` with spade grips, ring-and-bead iron sight, sidewall 400-rd ammo box/chute, and canvas
  brass bag.
- **Exterior Articulation (`build_a20g.py` + `AircraftVisual`):** Separate live-articulated
  `ExteriorTurretYaw_dorsal` / `ExteriorTurretPitch_dorsal` and `ExteriorTurretYaw_ventral` /
  `ExteriorTurretPitch_ventral` nodes driven by `GunnerSystem`, carve physical ventral hatch & dorsal
  ring openings, and hide only `ExteriorHideCap_dorsal` / `ExteriorHideCap_ventral` via
  `SetActiveCrewStation` while keeping exterior wings, R-2600 nacelles, and tall vertical fin visible.

## Historical Sources

- USAAF *AN 01-40AL-1 / -2 / -4*: *Pilot's Flight Operating Instructions, Erection & Maintenance, and
  Parts Catalog for Douglas A-20G Havoc* (public domain — solid 6×.50 nose, 350 rpg nose, 400 rpg
  Martin 250CE-10 dorsal, 400 rds `.50` ventral tunnel gun, 6-in widened upper aft fuselage on G-20+).
- Hangar Thirteen archive: *Martin Model 250CE-10 (Type A-11) Electric Upper Turret* (amplidyne drive,
  N-6 reflector sight, tail/canopy/propeller electrical fire interrupters).
- 416th Bomb Group (9th AF) operational histories for A-20G-35-DO `43-9701` (`5H-H`, 2-man ETO crew
  with isolated aft gunner/radio operator).

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Model a 3-man crew with independent dorsal & ventral gunners | While Soviet VVS Lend-Lease and occasional USAAF missions squeezed a 3rd man into the cramped rear fuselage, standard 9th AF ETO A-20G-35-DO (`416th BG`) attack missions operated with a 2-man crew (pilot + 1 aft gunner sharing dorsal/ventral). Linking both aft guns under `rear_gunner` captures the real tactical tradeoff. |
| Add a glazed-nose bombardier station | The solid-nose A-20G had 6 fixed `.50` guns in place of glass; glazed-nose lead bombers were the **A-20J / A-20K** (separate airframe). Pilot-only `N-3B` aiming is 100% accurate for `a20g`. |
| Equip the dorsal Martin 250CE-10 with a K-15 gyro computing sight | The K-15 was only trialed late-war on A-11A upgrades; summer 1944 ETO A-20G-35-DO turrets carried the non-computing **N-6** reflector sight. |

## Consequences

- `a20g` unifies its `-35-DO` identity across all data/art files, eliminates the dorsal antenna-mast
  crosshair obstruction, carves an authentic ventral tunnel firing bay, and accurately enforces 2-man
  dual-station crew linkage and autopilot handoff.
