# ADR-0056: Junkers Ju 88 A-4 non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md); preserves [ADR-0002](0002-flight-model.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, cameras, rendering, art, audio
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0105](../specs/0105-ju88-a4-non-pilot-stations.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md),
  [ju88-a4 validation](../../game/assets/aircraft/ju88-a4/validation.md)

## Context

Iron Skies models the **Junkers Ju 88 A-4** (twin Jumo 211J-1 fast medium/dive bomber; see
[validation.md](../../game/assets/aircraft/ju88-a4/validation.md)). Uniquely among WW2 medium
bombers, the Ju 88 concentrated all **four crew members** inside a single compact, heavily glazed
forward *Kampfkopf* (*Kanzel*) plus its starboard-offset ventral *Bola* (*Bodenlafette*) gondola.
According to *D.(Luft) T. 2088 A-4 Teil 12A: Schußwaffenanlage*, the standard A-4 defensive
battery transitioned completely from drum-fed `MG 15`s to belt-fed 7.92 mm **`MG 81J` / `MG 81Z`**
machine guns across the forward `A-Stand`, **two independent side-by-side rear dorsal
*Linsenlafetten* (`B1-Stand` port and `B2-Stand` starboard)** in the *Doppellinsendach*, and the
rear-facing ventral `C-Stand` twin `MG 81Z` in the *Bola*.

Auditing `ju88-a4` revealed major historical, simulation, and visual defects:

1. **Historically impossible 13 mm twin `MG 131` armament in `gunners.json`:** Current
   [gunners.json](../../game/assets/aircraft/ju88-a4/gunners.json) puts **twin 13 mm `MG 131`**
   (`count: 2`, `300` rpg) on **both** `dorsal` and `ventral` (`4 × 13 mm` total) — a fit that NO
   Ju 88 A-4 ever carried. Meanwhile `nose` carries only `300` rounds of `MG 81` (vs `750–1,000`),
   and the dorsal mount is collapsed into one centerline twin rather than independent port/starboard
   `B1` / `B2` *Linsenlafetten*.
2. **Exterior 3D model mismatches (`build_ju88.py`):**
   [build_ju88.py](../../tools/blender/build_ju88.py) draws a single centered dorsal twin `MG 81Z`
   (`DorsalMgGimbal` at `x = 0`) instead of twin side-by-side `B1`/`B2` *Linsenlafetten*, AND draws
   an unmapped forward starboard `BolaFwdGun` tube (an anti-shipping `MG FF` field mod) absent from
   `gunners.json` and `aircraft.json`. All exterior barrels are static (`ExteriorGunMetal`).
3. **Severe live camera obstructions (`#11`):**
   - `nose`: `pivot.X = 2.78 < 3.0` misses `GunnerCameraRig`'s nose-clearance rule, falls into
     `Up * 0.58`, and parks the eye **6 cm behind opaque `ExtCockpitRlm66`**, blocking **65% of the
     screen** with a blue-black wall!
   - `dorsal`: aims **straight into the vertical tail fin with an un-occluded GREEN bore pip**
     (`occlusion` only has `[0, 0, 1]` `55°`) and clips the aerial wire `0.12 m` from the camera.
   - `ventral`: floats `+0.87 m` below the belly with zero *Bola* interior or guns visible.
   - `bombardier` (`--camera bombardier`): **60% of the screen blocked** by an opaque black slab.
4. **Bombardier vs pilot dive-sight clarity:** Ju 88 A-4 carries **both** `Lotfe 7C` (prone nose
   level bombsight) and `Stuvi 5B` (pilot dive bombsight). Entering `Lotfe 7C` requires leaving the
   pilot seat; using `Stuvi 5B` in a dive does **not**.

## Decision

Lock the Ju 88 A-4 crew roster, four-gun-station Luftwaffe *Stand* specification (`A`, `B1`, `B2`,
`C`), autopilot handoff matrix, and shared compact glazed *Kanzel* + *Bola* 3D interior design
under [ADR-0046](0046-non-pilot-crew-stations-architecture.md).

### 1. Crew roster, dual-role linkage & autopilot handoff

All four crewmen occupy the forward *Kampfkopf* / *Bola* assembly, mapping to six interactive
`CrewManifest` stations:

| # | Station ID | `StationKind` | Luftwaffe Role & `CrewMemberId` | `PlanformNormPos` `(x, y)` | `RequiresLeavingPilotSeat` | Autopilot Handoff Behavior |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | *Flugzeugführer* (`crew_pilot`) — also operates **Stuvi 5B** dive sight & dive brakes | `(-0.20, +0.34)` | `false` | Manual flight & manual dive bombing (`Stuvi 5B` stays on pilot station; never auto-engages level AP during dives). Option B stick breakout on return from `AutoCrewHandoff`. |
| 2 | `bombardier` | `Bombardier` | *Beobachter / Bombenschütze* (`crew_observer`) — **dual-role w/ `nose`** | `(+0.18, +0.44)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`); superseded when player engages historical *Patin PDS* (`BombingAutopilot`) in `Lotfe 7C`. |
| 3 | `nose` | `Gunner` | *Beobachter* (`crew_observer`) — **A-Stand** | `(+0.18, +0.48)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 4 | `dorsal_l` | `Gunner` | *Bordfunker* (`crew_radio_op`) — **B1-Stand (Port Dorsal, dual-role w/ `dorsal_r`)** | `(-0.18, +0.16)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 5 | `dorsal_r` | `Gunner` | *Bordfunker* (`crew_radio_op`) — **B2-Stand (Stbd Dorsal, dual-role w/ `dorsal_l`)** | `(+0.18, +0.16)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |
| 6 | `ventral` | `Gunner` | *Bordschütze / Bordmechaniker* (`crew_ventral`) — **C-Stand (*Bola*)** | `(+0.06, +0.02)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |

Dual-role rules (`ADR-0046`):
- Killing `crew_observer` incapacitates both `nose` (`A-Stand`) and `bombardier` (`Lotfe 7C`).
- Killing `crew_radio_op` incapacitates both `dorsal_l` (`B1`) and `dorsal_r` (`B2`); under AI
  control, `crew_radio_op` mans whichever of `B1`/`B2` faces the highest-threat aft-quarter bandit
  (never firing both simultaneously).

### 2. Per-station Luftwaffe *Stand* armament, feed/reload, kinematics, sights & interrupters

All four gun mounts are **manual flexible** (`powered: false`, `computingSight: false`) and
**100% belt-fed 7.92 mm `MG 81J` / `MG 81Z`** (`lw-mg81-def`, `760 m/s`, `1,600 rpm/barrel`,
no mid-flight magazine reload).

| Stand (`mount`) | Mount Hardware | Weapon & Barrels | Ammo (rpg / total) & Feed | Azimuth / Elevation (deg) | Slew (deg/s) | Historical 3D Gunsight | Airframe Interrupters & Occlusion |
|---|---|---|---|---|---|---|---|
| **A-Stand** (`nose`) | Forward *Kanzel* / lower-nose *Linsenlafette* ball mount (starboard beetle-eye nose glazing) | `1× 7.92 mm MG 81J` (1 barrel) | **750 rds** continuous belt box/chute *(note: manuals up to 1,000 rds; 750 matches standard bomber weight/IL-2 A-4)* | Az `[-35, +35]`, El `[-25, +30]` | `60 / 55` | *Kreiskorn* + *Windfahnenkorn* | Mechanical ball stops clearing inboard Jumo 211 propeller discs (`±2.72 m` nacelles) and nose canopy mullions. |
| **B1-Stand** (`dorsal_l`) | Port rear-canopy hemispherical *Linsenlafette* (`Z10d` / `LL-K 81`) in *Doppellinsendach* | `1× 7.92 mm MG 81J` (1 barrel) | **750 rds** continuous belt box/chute *(manuals 500–1,000 rds/gun; 750 balances standard 1,500 combined dorsal load)* | Az `[170, 260]` (port-biased aft quarter to dead-6), El `[0, +52]` | `65 / 60` | *Kreiskorn* / **VE 42** | Mechanical stops + cutout over **vertical tail fin** (`[-1, 0, -0.14]` `9°`), fuselage spine (`[0, 0, 1]` `55°`), and port engine/wing. |
| **B2-Stand** (`dorsal_r`) | Starboard rear-canopy hemispherical *Linsenlafette* (`Z10d` / `LL-K 81`) in *Doppellinsendach* | `1× 7.92 mm MG 81J` (1 barrel) | **750 rds** continuous belt box/chute (`1,500` combined B1+B2) | Az `[100, 190]` (stbd-biased aft quarter to dead-6), El `[0, +52]` | `65 / 60` | *Kreiskorn* / **VE 42** | Mechanical stops + cutout over **vertical tail fin** (`[-1, 0, -0.14]` `9°`), fuselage spine (`[0, 0, 1]` `55°`), and starboard engine/wing. |
| **C-Stand** (`ventral`) | Armored **Bola 81Z** (*Bodenlafette*) rear flexible mount under starboard-offset belly | `1× twin 7.92 mm MG 81Z` (2 barrels) | **750 rpg / 1,500 total** continuous paired belt boxes & chutes *(manuals 500–950 rpg)* | Az `[140, 220]` (`±40°` aft), El `[-40, 0]` | `55 / 50` | **VE 42** / *Kreiskorn* | Fuselage belly (`[0, 0, -1]` `55°`) and aft belly / tailwheel (`[-0.99, 0, -0.10]` `8°`). |

*Note on forward windscreen second A-Stand gun & `BolaFwdGun`:* Standard bomber Ju 88 A-4s varied
between one and two forward `MG 81J`s (upper windscreen + lower nose), while anti-shipping field
mods fitted a fixed `MG FF` in the front starboard *Bola*. To match Iron Skies' existing bomber
role (`aircraft.json` `"weapons": []`, no fixed forward guns) and avoid visual/data drift, lock
`ju88-a4` to **one canonical flexible `A-Stand` `MG 81J`** in the forward beetle-eye nose and
**remove the unmapped `BolaFwdGun` exterior barrel** from `build_ju88.py` so the exterior airframe
matches the clean bomber `Bola` glazing.

### 3. First-person 3D interior & exterior visual architecture (RLM 66, ADR-0015)

- **Shared compact glazed *Kampfkopf* (`tools/blender/build_ju88_stations.py` -> `game/assets/aircraft/ju88-a4/model/ju88-a4_stations.glb`):**
  - **`Station_nose_Root` (A-Stand) & `Station_bombardier_Root` (*Lotfe 7C*):** Inside the authentic
    faceted "beetle-eye" RLM 66 greenhouse directly beside/below the pilot's right shoulder — full
    double-sided framing, starboard forward glass *Linsenlafette* with animated `MG 81J`
    (`TurretYaw_nose`/`TurretPitch_nose`, `BarrelRecoil_nose_0`, `EyeTrack_nose`/`EyeAds_nose`) +
    belt chute, prone floor pad, `Lotfe 7C` optics column/eyepiece over the clear lower optical
    flat, and zero obstructing slabs (fixing both the 65%-blocking `ExtCockpitRlm66` nose wall and
    the 60%-blocking bombardier slab from `#11`).
  - **`Station_dorsal_l_Root` (B1) & `Station_dorsal_r_Root` (B2):** Shared aft-facing *Bordfunker*
    station inside the rear *Kanzel* greenhouse with `FuG 10` radio racks on the aft bulkhead
    (`Spant 8b`), two distinct side-by-side convex glass *Linsenlafette* blisters overhead/aft
    (`y = ±0.24 m`), animated single `MG 81J` breeches/spade grips/belt chutes, and clean clearance
    below the aerial wire (`#11` wire-clip fixed).
  - **`Station_ventral_Root` (C-Stand *Bola*):** Narrow prone aft-facing RLM 66/02 ventral gondola
    bathtub beneath the crew floor, side observation windows, framed aft gunner glass, twin `MG 81Z`
    breech/spade grips (`BarrelRecoil_ventral_0/1`), `VE 42` sight, dual chutes, and canvas brass
    bags.
- **Exterior GLB fixes (`tools/blender/build_ju88.py`):**
  - Replace the single centered `DorsalMgGimbal` twin with **two side-by-side rear canopy
    *Linsenlafetten* (`ExteriorTurretYaw_dorsal_l/r` -> `ExteriorTurretPitch_dorsal_l/r`)**
    carrying single `MG 81J` barrels.
  - Remove the unmapped `BolaFwdGunJacket`/`BolaFwdGunBarrel` fairing on the forward starboard
    *Bola* (preserving the clean glazed *Bola* nose and `Lotfe 7C` optical pane).
  - Export articulated `ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>` for `nose`,
    `dorsal_l`, `dorsal_r`, `ventral` and hideable `ExteriorHideCap_<id>` dummy crew/blockers
    under `SetActiveCrewStation(...)`.

### 4. Station-aware acoustics, recoil & licensing

- **Acoustics:** All stations reside inside the fully enclosed glazed *Kanzel* and *Bola*
  (`IsOpenSlipstream: false`), using sealed cabin low-pass filtering with strong enclosed breech
  clatter, metallic brass-in-bag rattle, and unmistakable 3,200 rpm twin-buzz inside the cramped
  *Bola*.
- **Licensing (ADR-0015):** `build_ju88_stations.py`, `build_ju88.py`, and GLBs are Protected
  (`LICENSE-ASSETS.md`); JSON data and C# remain MIT.

## Historical sources

- *D.(Luft) T. 2088 A-4 Flugzeug-Handbuch Teil 12A: Schußwaffenanlage* and *Bedienungsvorschrift-Wa
  Ju 88 A-4*: A-Stand `MG 81J`, twin independent `B1`/`B2` *Linsenlafette* `MG 81J` mounts in the
  *Doppellinsendach*, and *Bola 81Z* `C-Stand` twin `MG 81Z`.
- British Air Ministry A.I.2(g) captured Ju 88 armament & blind-spot evaluation reports (ventral
  *Bola* `±40°` azimuth / `-30°..-40°` depression, tail blind spot, ergonomic asymmetry).
- `ju88-a4` aerodynamic & cockpit sources cited in
  [validation.md](../../game/assets/aircraft/ju88-a4/validation.md).

## Alternatives considered

| Alternative | Why rejected |
| --- | --- |
| Keep current `gunners.json` twin 13 mm `MG 131` on dorsal & ventral | Completely ahistorical for Ju 88 A-4 (single `MG 131` appeared only on late A-4/R conversions or Ju 188/A-17, never quad `MG 131`s). |
| Keep one centered dorsal twin `MG 81Z` instead of independent `B1`/`B2` `MG 81J`s | Contradicts the iconic Ju 88 A-4 *Doppellinsendach* layout where the *Bordfunker* swings between two side-by-side single `MG 81J` *Linsenlafetten* (giving much wider quarter coverage past the canopy rails). |
| Model two separate forward `A-Stand` `MG 81J` mounts (windscreen + lower nose) | Adds station-switching clutter inside the same 50 cm nose glazing with near-identical arcs; one canonical `A-Stand` `MG 81J` matches standard sim UX while remaining 100% authentic. |
| Auto-engage level autopilot when opening `Stuvi 5B` dive sight | `Stuvi 5B` is a **pilot-operated** dive-bombing sight used during steep `50°–60°` dives; only `Lotfe 7C` (`bombardier`) leaves the pilot seat. |

## Consequences

- Restores authentic Ju 88 A-4 defensive firepower (`4` mounts / `5` 7.92 mm barrels) and eliminates
  the ahistorical `4 × 13 mm MG 131` battery.
- Resolves all four critical visual defects (`65%` nose wall, `60%` bombardier slab, dorsal
  tail-fin green firing, aerial wire clipping) with a cohesive shared *Kanzel* + *Bola* interior.
- `ju88-a4_stations.glb` stays `<= 3.5 MB` (ADR-0013) and `0 B/f` in C# simulation.
