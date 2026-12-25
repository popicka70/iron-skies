# ADR-0047: Boeing B-17G Flying Fortress non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md) for `b17g`; preserves [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, rendering, art, camera, flight-model
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0096](../specs/0096-b17g-non-pilot-stations.md),
  [Spec 0069](../specs/0069-ground-roll-flight-aids-and-rail-bed.md),
  [Spec 0090](../specs/0090-mouse-bombsight-and-gunners.md),
  [Spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [`b17g/gunners.json`](../../game/assets/aircraft/b17g/gunners.json),
  [`b17g/bombing.json`](../../game/assets/aircraft/b17g/bombing.json),
  [`b17g/validation.md`](../../game/assets/aircraft/b17g/validation.md)

## Context

The Boeing B-17G Flying Fortress (`b17g`) is Iron Skies' flagship heavy bomber, carrying **10 non-pilot
playable stations** (9 defensive gun stations mounting `13 × .50 AN/M2` Brownings plus a glazed-nose
Norden M-9 bombardier station). Forensic codebase, visual, and historical audits uncovered critical
inconsistencies across `b17g` data, 3D models, and docs:

1. **Internal variant contradiction:** [`validation.md`](../../game/assets/aircraft/b17g/validation.md)
   describes B-17G-30-BO `42-31909` *"Nine-O-Nine"* with a standard *"stinger"* tail turret, whereas
   [`build_b17g.py`](../../tools/blender/build_b17g.py) models the **Cheyenne** tail turret and
   **staggered enclosed K-6 waist windows** (`WAIST_PORT_S = 13.80 m`, `WAIST_STBD_S = 14.25 m`), and
   [`gunners.json`](../../game/assets/aircraft/b17g/gunners.json) conflates both as *"Cheyenne/Stinger"*
   with an `N-6A` sight.
2. **Inverted `computingSight` flags & wrong arcs/slew/ammo:** Current `gunners.json` sets
   `computingSight: true` on the **Bendix Model D chin turret** (historically remote-operated via a
   non-computing **N-6A** reflector sight) and `false` on the **Sperry A-2 ball turret** (which
   historically housed the **Sperry K-4** automatic gyro computing sight). Both cheek guns (`cheek_l`,
   `cheek_r`) declare `azimuth: [-35, 35]` (aiming straight through the Plexiglas nose cone instead of
   outboard port/starboard). Chin azimuth is clipped to `[-70, 70]` despite its own `source` citing
   `±86°`. Slew rates (`90/90` top, `60/60` chin & ball) run `1.5–3×` faster than USAAF manuals
   (`34/28°/s` Sperry A-1A, `45/30°/s` Sperry A-2, `12/33°/s` Bendix chin). Ammo is uniformly truncated
   to `200 rpg` on six mounts vs USAAF SAC combat loads (`305–600 rpg`).
3. **Visual & occlusion failures:** All 9 gunner stations float `+0.87–2.31 m` outside the hull with
   zero 3D gun/turret interiors; `ball` is single-sided and backface-culled from inside; `cheek_l/r`
   and `waist_l/r` sit over uncarved fuselage skins (`WaistWinBack` stickers); `radio` aims straight
   into the vertical tail fin with an un-occluded green reticle; and the bombardier view shows a
   primitive 3-cylinder Norden dummy + floating torus over crude exterior ribs.

## Decision

### 1. Modeled Variant & Block Lock

Standardize `b17g` across data, exterior GLB, stations GLB, and docs as **Boeing B-17G-30-BO**
(`42-31909` *"Nine-O-Nine"*, 323rd BS / 91st BG, 8th AF, June 1944) in its **1944 ETO combat-modified
Cheyenne tail turret and staggered enclosed K-6 waist window configuration**, matching the already-built
exterior silhouette in [`build_b17g.py`](../../tools/blender/build_b17g.py). Update
[`validation.md`](../../game/assets/aircraft/b17g/validation.md) to explicitly note the Cheyenne tail
modification and staggered enclosed waist windows so geometry, paint, and defensive specs agree.

### 2. Historical 10-Man Crew Roster, Dual-Role `CrewMemberId` & Autopilot Handoff

| `CrewMemberId` | Historical Role | Assigned Playable Station(s) | `CrewStationKind` | `RequiresLeavingPilotSeat` | Autopilot Handoff (Airborne) |
| --- | --- | --- | --- | --- | --- |
| `pilot` | Pilot (Aircraft Commander, port flight deck) | `pilot` (Flight Deck `F1`) | `Pilot` | `false` | Manual (or player `F6`) |
| `copilot` | Co-Pilot (starboard flight deck) | *(Shared flight-deck cockpit; no separate playable slot)* | — | — | — |
| `bombardier` | Bombardier (nose compartment) | `bombardier` (Norden M-9), `chin` (Bendix Model D), `cheek_r` (stbd cheek) | `Bombardier` + `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` (`C-1` in bombsight) |
| `navigator` | Navigator (port nose chart table / astrodome) | `cheek_l` (port cheek) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `flight_engineer` | Flight Engineer / Top Turret Gunner | `top` (Sperry A-1A) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `radio_operator` | Radio Operator (radio room aft of bomb bay) | `radio` (K-5 dorsal radio hatch) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `ball_gunner` | Ball Turret Gunner | `ball` (Sperry A-2 / A-2A) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `waist_gunner_l` | Port Waist Gunner | `waist_l` (staggered fwd K-6) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `waist_gunner_r` | Starboard Waist Gunner | `waist_r` (staggered aft K-6) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |
| `tail_gunner` | Tail Gunner | `tail` (Cheyenne tail turret) | `Gunner` | `true` | Auto-engage Spec 0069 `FlightAssist` |

**Dual-role combat rules (ADR-0046):** Because `bombardier` owns `bombardier`, `chin`, and `cheek_r`,
a `Killed` hit to `bombardier` disables all three stations, and AI gunners cannot fire `chin` and
`cheek_r` simultaneously (or fire either while the bombardier is running a C-1 bomb run). Entering any
of the 10 non-pilot stations while airborne (`!OnGround && SpeedMs >= 20`) automatically engages
Spec 0069 straight-and-level `FlightAssist` (`AutopilotOrigin.AutoCrewHandoff`) unless `BombingAutopilot`
(`C-1`) is already active.

### 3. Per-Station Armament, Kinematics, Sights & Interrupters

All 9 gun stations fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
continuous disintegrating-link belt feed — `feedKind: "belt"`, zero drum-swap reload, subject to
`GunnerSystem.AmmoHeat` barrel thermal management). Body frame: `+X` fwd, `+Y` right, `+Z` down;
azimuth `0°` fwd, `+` right, `±180°` aft; elevation `+` up.

| Station ID | Historical Mount & Power | Barrels | Ammo (rpg / total) | Azimuth / Elevation (deg) | Slew Az / El (°/s) | Sight & `computingSight` | Interrupter / Occlusion Zones |
| --- | --- |---:|---:|---|---|---|---|
| `chin` | **Bendix Model D** remote chin turret (**electric amplidyne**) | 2 | `365` / `730` | `[-86, 86]` / `[-46, 26]` | `33 / 33` *(12°/s slow track)* | **N-6A** reflector (`false`) | Nose dome overhead (`[0.35, 0, -0.94]` 22°), aft belly (`[-1, 0, 0]` 25°) |
| `cheek_l` | **K-5 / ball-socket** port cheek (**manual flexible**) | 1 | `305` / `305` | `[-75, -10]` / `[-25, 25]` | `45 / 45` | **Ring-and-bead** (`false`) | Port inner nacelle/prop (`[-0.55, -0.83, 0]` 16°) |
| `cheek_r` | **K-5 / ball-socket** stbd cheek (**manual flexible**) | 1 | `305` / `305` | `[10, 75]` / `[-25, 25]` | `45 / 45` | **Ring-and-bead** (`false`) | Stbd inner nacelle/prop (`[-0.55, 0.83, 0]` 16°) |
| `top` | **Sperry Type A-1A** upper turret (**electro-hydraulic**) | 2 | `500` / `1,000` *(375 internal + ready cans; SAC max 650)* | `[-180, 180]` / `[0, 85]` *(10° zenith dead cone)* | **`34 / 28`** *(T.O. 11-45C-1: 600/500 mils/s)* | **Sperry K-3** gyro computing (`true`) | A-1A cam interrupter: fuselage/wing down (`[0, 0, 1]` 55°), vertical fin (`[-1, 0, -0.12]` 12°), cockpit/props fwd-low (`[0.92, ±0.35, 0.18]` 14°) |
| `ball` | **Sperry Type A-2 / A-2A** non-retractable ball (**electro-hydraulic**) | 2 | `500` / `1,000` *(250 internal + ready cans; SAC 500)* | `[-180, 180]` / `[-89, 0]` | **`45 / 30`** *(AN 11-45G-1: 800/500 mils/s)* | **Sperry K-4** gyro computing (`true`) | Belly/wing up (`[0, 0, -1]` 55°), tailwheel (`[-0.99, 0, 0.10]` 10°), forward props (`[0.85, ±0.50, -0.10]` 12°) |
| `waist_l` | **Type K-6** enclosed swivel, port fwd (**manual flexible**) | 1 | `600` / `600` | `[-135, -45]` / `[-30, 40]` | `45 / 45` | **Ring-and-bead / vane** (`false`) | Port tailplane (`[-0.86, -0.50, 0]` 14°), port wing TE (`[0.78, -0.62, 0]` 14°) |
| `waist_r` | **Type K-6** enclosed swivel, stbd aft (**manual flexible**) | 1 | `600` / `600` | `[45, 135]` / `[-30, 40]` | `45 / 45` | **Ring-and-bead / vane** (`false`) | Stbd tailplane (`[-0.86, 0.50, 0]` 14°), stbd wing TE (`[0.78, 0.62, 0]` 14°) |
| `tail` | **Cheyenne** tail turret (**manual counterbalanced** gimbal) | 2 | `565` / `1,130` | `[120, 240]` / `[-45, 45]` | `55 / 50` | **N-8** illuminated reflector (`false`) | Horizontal tailplane tips fwd-outboard (`[0.45, ±0.89, 0]` 14°) |
| `radio` | **Type K-5** dorsal radio hatch (**manual flexible**) | 1 | `300` / `300` | `[135, 225]` / `[5, 65]` | `45 / 45` | **Ring-and-bead** (`false`) | **Vertical tail fin (`[-0.97, 0, -0.24]` 14°)** + forward hatch rim |

### 4. First-Person 3D Interior & Exterior Visual Design (ADR-0015 Protected)

Build `game/assets/aircraft/b17g/model/b17g_stations.glb` via `tools/blender/build_b17g_stations.py`
using the shared `tools/blender/gunner_station_kit.py` kit and Spec 0095's canonical node contract
(`Station_<id>_Root`, `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`,
`SightCombiner_<id>`, shaded with `cockpit_rigid.gdshaderinc`, all interior geometry double-sided or
inward-faced with calibrated roughness/metallic PBR, `CockpitRigidView` rigid attachment, zero 2D HUD
crosshair):

- **Shared Nose Compartment (`bombardier`, `chin`, `cheek_l`, `cheek_r`):** Blown one-piece Plexiglas
  nose cone with curved stiffener ribs and flat lower optical aiming glass; ANA 611 Interior Green
  deck/bulkhead, navigator wood table aft-port; detailed **Norden M-9** stabilized bombsight on shock
  mount (replacing the primitive 3-cylinder dummy in `BombardierCameraRig`); hinged swing-down
  **Bendix Model D handlebar yoke** with grip safety, high-speed thumb switch, and **N-6A** collimated
  reflector sight head for `chin` (muzzles/flash visible beneath the lower nose glazing); recessed
  trapezoidal side cheek panes with oval gun slots, exposed `.50 M2` breeches, spade grips, sidewall
  ammo cans, and canvas brass bags for `cheek_l`/`cheek_r`.
- **Sperry A-1A Upper Turret (`top`):** Elevated standing turntable directly aft of flight deck; framed
  hemispherical Plexiglas dome; twin `.50 M2` receivers flanking head with 375-rd curved saddle ammo
  cans; central dual-axis hydraulic hand-control yoke with triggers, wingspan dial, and live collimated
  **Sperry K-3** angular-rate gyro computing reticle.
- **Sperry A-2 Lower Ball Turret (`ball`):** Claustrophobic 44-in cast-aluminum sphere (interior skin
  modeled inward-facing — eliminating backface culling!), rotating with the gunner via gimbal-safe
  mount-frame camera basis (world rotates upside-down cleanly at steep depression); circular flat
  armored viewing disc between foot stirrups; twin `.50 M2` breeches inches from head; dual pistol
  handles and live collimated **Sperry K-4** computing sight projected on the armored glass.
- **Staggered Waist Compartment (`waist_l`, `waist_r`):** Bare unpainted Alclad corrugated stringers
  and bulkheads (authentic late-production B-17G), steel deckplate, staggered flat framed Plexiglas
  enclosed K-6 window panels with horizontal track bars, swivel collars, exposed `.50 M2` breeches,
  spade grips, ring-and-bead iron sights, sidewall ammo chutes, and brass bags.
- **Radio Room (`radio`):** Aft of bomb bay; angled hinged overhead Plexiglas hatch opened into
  slipstream with wind deflector; BC-348 / BC-375 radio racks visible below; gunner standing on step
  behind single K-5 `.50 M2` with ring-and-bead sight and clear sightline past the vertical fin
  interrupter zone.
- **Cheyenne Tail Turret (`tail`):** Adjustable tail gunner seat behind thick sloped bulletproof glass
  trapezoid and wrap-around side Plexiglas; frontal steel armour plate below chest; twin `.50 M2`
  breeches on counterbalanced gimbal with twin pistol grips/thumb triggers, side feed tracks, and
  overhead linked **N-8** collimated reflector sight.
- **Exterior Articulation (`build_b17g.py` + `AircraftVisual`):** Separate named exterior
  `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 9 mounts driven by live
  `GunnerSystem` azimuth/elevation, with per-station `ExteriorHideCap_<id>` occupied-dome/dummy-head
  cutaways (`SetActiveCrewStation`) while preserving visible exterior wings, Wright R-1820 nacelles,
  spinning propellers, and empennage.

## Historical Sources

- USAAF *T.O. 01-20EF-1 / -2*: *Pilot's Flight Operating Instructions & Erection and Maintenance
  Instructions for B-17F / B-17G* (public domain).
- USAF Air Materiel Command *Standard Aircraft Characteristics: B-17G* (27 April 1949;
  `wwiiaircraftperformance.org` — per-station ammunition table: chin 365, cheek 305, top 650 max,
  ball 500, waist 400–600, tail 565, radio 200–300).
- USAAF *T.O. 11-45C-1*: *Handbook of Overhaul & Service Instructions for Sperry Upper Turrets
  A-1, A-1A, A-1B* (azimuth 5–600 mils/s = 33.8°/s, elevation 5–500 mils/s = 28.1°/s, K-3 sight).
- USAAF *AN 11-45G-1*: *Sperry Lower Ball Turret A-2 / A-2A & K-4 Automatic Computing Sight*
  (Hangar Thirteen archive — azimuth 800 mils/s = 45°/s, elevation 500 mils/s = 30°/s).
- Bendix Aviation Corp. *Model D Chin Turret Service Manual* (Lone Sentry archive — ±86° az,
  +26°/−46° el, 12°/s slow track, 33°/s high-speed slew, N-6A reflector sight).
- 91st Bomb Group / 323rd BS museum records for `42-31909` *"Nine-O-Nine"* & Cheyenne Modification
  Center tail turret documentation.

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Revert exterior 3D model to factory-early B-17G-30-BO Stinger tail + open unstaggered waist windows | Requires rebuilding the already validated `b17g_lod0.glb` silhouette (`validation.md` / Spec 0006) and loses the iconic Cheyenne N-8 reflector sight and staggered K-6 waist layout already built in `build_b17g.py`. |
| Keep `chin` as `computingSight: true` and `ball` as `false` to preserve `--gunner-test` golden | Historically backwards: Sperry A-2 ball was famous for its K-4 gyro computing sight while Bendix chin used an N-6A reflector sight. Re-pinning the `--gunner-test` golden transparently (as in Spec 0092) is superior to shipping inverted WW2 fire-control physics. |
| Model Bendix chin view from inside the exterior under-nose chin turret pod | Physically impossible: the Bendix Model D pod was unmanned and remotely controlled by the bombardier from the nose compartment via a swing-down handlebar + N-6A optical sight. Placing the player at the bombardier's remote control column is both authentic and visually rich. |

## Consequences

- `b17g` becomes the canonical 10-station heavy-bomber reference showcase for ADR-0046, uniting
  Norden M-9 bombing, Bendix remote chin fire, Sperry K-3/K-4 gyro-computing powered turrets, K-6
  staggered waists, K-5 cheek/radio flexible mounts, and Cheyenne N-8 tail defense.
- Updating `b17g/gunners.json` (plus Spec 0095's AI `IsWithinArc` fix) will deterministically shift the
  pinned `--gunner-test` golden (`rounds=1248 hits=2`), which Spec 0096 re-verifies and re-pins.
