# ADR-0017: component airframe damage, structural failure and ground contact

- **Status:** Accepted (Ground Contact §1 accepted 2026-12-10; Battle Damage §2 accepted 2026-12-13 via [Spec 0034](../specs/0034-combat-simulation-and-structural-damage.md) and [ADR-0020](0020-inflight-structural-failure-and-damage-model.md))
- **Date:** 2026-12-09
- **Area:** flight-model, combat, net, aircraft data, art
- **Related:** [ADR-0002](0002-flight-model.md), [ADR-0004](0004-networking.md),
  [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0012](0012-multi-engine-propulsion.md),
  [ADR-0015](0015-open-code-protected-assets.md), [ADR-0016](0016-destructible-buildings-sync.md),
  [damage model](../damage.md), [flight model §6–7](../architecture/flight-model.md),
  [combat](../architecture/combat.md), specs [0012](../specs/0012-flight-model-realism.md) and
  [0023](../specs/0023-flight-handling-and-stability.md); rollout in
  [spec 0027](../specs/0027-airframe-damage-and-ground-contact.md)

## Context

The airborne flight model is in good shape. Specs 0012 and 0023 added wind, gyroscopics,
propwash, ground effect, stall/spin, control stiffening and differential brakes, and
`FleetEnvelopeTests` passes 184/184 across all 26 types. The gaps are at the edges of the
envelope: what happens when the aircraft meets the ground, and what happens when it is hit.
[`architecture/flight-model.md` §7](../architecture/flight-model.md) has described a
component damage tree since M0. It was never built.

**Method.** The numbers below were measured on `main` at `5b3a4629`. A throwaway console
probe (not committed) stepped `AircraftSimulator` at 240 Hz on `FlatGround` with the shipped
`aircraft.json` data. Touchdowns use the same attitude and speed as
`LandingAndGroundTests.FirmTouchdown_3MsSink_…`: 1.03 × flapped stall speed, first impact
only. Rollout step 1 turns every row into a test.

### Ground contact and landings

**G1 — Terrain never destroys an aircraft.** `PreventTunnel` lifts the CoG (and, with the
gear down, the wheels) back above the heightfield and removes only the inward velocity.
Only structures
(`CheckObstacles`) and forest canopy call `MarkCrashed`.

| Spitfire IX into flat ground | Result 3 s later |
| --- | --- |
| Gear up, 30° dive at 120 m/s | Health 1000/1000, still flying at 102 m/s |
| Gear up, 60° dive at 150 m/s | Health 1000/1000, 68 m/s |
| Gear down, 30° dive at 120 m/s | Peak gear reaction 164 × weight (W), health 1000/1000 |

**G2 — The airframe has no contact points.** When gear extension is ≤ 95 %,
`ApplyGearForces` returns no force. A gear-up landing at 45 m/s slides 1,925 m in 60 s and is
still doing 24 m/s, because only aerodynamic drag slows it. For comparison, a free gear-down
roll stops in 1,632 m. Telemetry never reports `OnGround`. The nose, tail and wingtip
sweep points are tested against structures only, never against terrain, and the propeller
has no contact point at all. Props cannot strike, and nose-overs have no end state.

**G3 — The gear cannot break, and support is binary.** There is no strut load limit, no
side-load limit and no gear-down speed limit (VLE/VLO). The legs carry load only above 95 %
extension. Fixed gear is emulated with `gearTravelSeconds: 999`: after 60 s of "gear up" on
the ground the Ju 52 reads 0.94 extension and drops onto its CoG (height 2.44 m → 0.00 m).

**G4 — The shock absorber produces a load spike.** The linear dashpot dominates first
contact. The table shows the first-impact peak total gear reaction (× W) and the peak
stroke (% of travel). Health stayed unchanged in all 40 runs.

| Type | V_td m/s | 3.0 m/s sink | 4.5 | 6.0 | 9.0 | 12.0 |
| --- | --- | --- | --- | --- | --- | --- |
| Spitfire IX | 36.7 | 4.19 / 41 % | 6.46 / 59 % | 8.86 / 77 % | 13.70 / 101 % | 19.74 / 117 % |
| P-51D | 40.3 | 5.26 / 33 % | 8.63 / 47 % | 12.06 / 61 % | 18.85 / 87 % | 25.90 / 101 % |
| Bf 109 G-6 | 41.4 | 4.17 / 50 % | 6.41 / 69 % | 8.81 / 87 % | 13.78 / 108 % | 20.83 / 124 % |
| Fw 190 A-8 | 46.9 | 4.22 / 44 % | 6.52 / 63 % | 8.96 / 82 % | 14.17 / 104 % | 21.08 / 121 % |
| B-17G | 40.0 | 3.82 / 39 % | 5.77 / 52 % | 7.73 / 65 % | 11.68 / 89 % | 15.61 / 104 % |
| Lancaster I | 45.0 | 4.10 / 41 % | 6.18 / 54 % | 8.26 / 67 % | 12.45 / 90 % | 16.38 / 105 % |
| Me 262 | 46.3 | 4.04 / 35 % | 6.11 / 48 % | 8.18 / 62 % | 13.69 / 87 % | 18.64 / 103 % |
| P-38J | 48.3 | 4.39 / 28 % | 6.68 / 39 % | 9.29 / 49 % | 14.80 / 70 % | 20.35 / 91 % |

Peak load grows linearly with sink rate (c·ẋ), while a firm 3 m/s landing uses only 28–50 %
of the stroke. An oleo that used 80–90 % of the same stroke at about 0.8 efficiency would peak
near 1.5–2 W. Strut limits taken from real data therefore cannot be added to the current law:
a normal landing already exceeds them.

**G5 — Tail and nose wheels steer ±34° by rudder at any speed** (`0.6 · rudder` for every
`steerable` leg). Test: Spitfire IX at idle, no brakes, full rudder for 3 s.

| Tail wheel | 5 m/s | 15 m/s | 30 m/s |
| --- | --- | --- | --- |
| As shipped (steered) | 70° heading change | 82° | 59° |
| Castering (free, lateral μ 0.03) | 6° | 102° | 107° |

Most WW2 tail and nose wheels castered, several could be locked, and pilots steered with
differential brakes, which spec 0023 now provides. The P-51D's tail wheel was the exception:
rudder-steered ±6° and full-swivel when unlocked. The shipped wheel gives unrealistic
low-speed authority, and at speed its lateral grip hides the ground-loop tendency. Each
type's wheel mode is a data-pass item sourced from its pilot's notes.

**G6 — Every surface is the same.** `IGroundSurface` answers height only. Tyre friction
(per leg: rolling 0.03–0.05, braking 0.60, lateral 0.5–0.9) is identical on concrete, PSP,
grass, mud
and snow, and on the rigid water plane from `WaterGround`, so ditching behaves like landing
on concrete.

**G7 — Multiplayer health has two writers (suspected bug).** `NetworkServer` recomputes
`Sim.Health` every tick from the attackers' sums and burn damage. That overwrites health
removed inside `Step`, so a server-side structure crash (`MarkCrashed`) is probably not a
kill. Single-player is correct: it copies the sim's loss back
(`Main.SyncTargetHealthAfterStep`). This must be confirmed with a regression test first.

### Battle damage

**D1 — One hit sphere per target, sized by the call site, not by the type.** The radius is
6 m on the server and 8 m on multiplayer clients. In single-player it is 6 m for the player
and fighters and 10 m for bombers. On the server
the B-17's outboard engines (7.1 m from the CoG), outer wings and tail cannot be hit. A round
passing 5 m above a Spitfire's spine counts as a hit.

**D2 — Zones are fixed metre thresholds** (`WeaponSystem.ApplyZoneDamage`). Outside the
1.5 m engine spheres of multi-engine types:
- `|Y| > 3` → "controls";
- `X > 1.2` → "engine";
- `X < −1` → "fuel";
- everything else → nothing.

As a result, tail hits become fuel damage, a hit on a bomber's cockpit counts as engine
damage, and a centre-fuselage hit does no component damage.

**D3 — Damage is one number.** Each aircraft has an HP pool (`structuralHealth`
1,000–8,000) plus three 0–1 aggregates, and per-engine values. Every round adds
`damage/600`. There are no ammunition types (ball, AP, HE, incendiary), no penetration or
armour, and no pilot, coolant, oil or hydraulic systems.

**D4 — Effects are global.**
- `ControlScale` weakens all three axes equally.
- `RollBias` always rolls the same way, whichever wing was hit.
- Surfaces jam in a fixed order (trim, rudder, aileron, elevator) wherever the hits land.
- A jammed elevator always sticks at 0.05.

**D5 — Damage has no aerodynamic or mass effect.** Lift, drag and stability never change,
there is no asymmetry, nothing separates, and mass and inertia never change. The data has no
load or speed limits, so a 15 g pull or a dive past Vne is harmless.

**D6 — Engine damage is just a power multiplier** (down to 0.2), with seizure at 0.98.
`EngineModel` already tracks coolant and oil temperatures and derates on over-temperature,
but piston engines never seize from heat (`SelfSeized => false`), no hit drains coolant or
oil, and propellers cannot be damaged.

**D7 — Nothing can visibly come off.** LOD0 models split out the control surfaces and gear
legs, but the wings, tailplane and fin stay inside `ExteriorStatic`. This was checked on the
Spitfire IX and B-17G.

**D8 — Wire and replay.** Snapshots carry `Health`, three component bytes, per-engine bytes
and fire. Replays deliberately exclude combat damage (`ReplayData`).

## Decision

The HP pool is replaced by a **component damage state owned by the simulation**. Hits are
resolved against measured part geometry, and structural limits are added. One **contact
model** serves both wheels and airframe. Consequences feed into the existing aero,
propulsion, mass and gear terms, never into new global multipliers. Every element is opt-in
per aircraft: when its data is absent the current path stays bit-identical, and each type
migrates deliberately.

### 1. Ground contact first (G1–G6)

- **Two contact kinds**, following JSBSim's ground reactions (the oracle chosen in
  ADR-0002):
  - *bogey*: the existing gear legs;
  - *structure*: points generated from the blueprint loft (ADR-0010) — keel and belly line,
    wingtips, nacelle bottoms, nose/spinner, lowest propeller-disc points, tail cone and
    ventral radiator.

  Structure contacts use a stiff penalty spring-damper with skid friction from the surface
  material. Each belongs to one airframe part and damages it from normal impulse and
  sliding energy. They are evaluated only when the CoG height above ground is less than the
  aircraft's bounding radius.
- **Terrain impact.** `PreventTunnel` stays as a last-resort guard. Above a part's threshold
  for normal closing speed or energy, a structure contact damages, collapses or destroys the
  aircraft. The crash cause (terrain, water, structure or canopy) is recorded once, at the
  event.
- **Shock absorbers** (optional per-leg `oleo` block): a polytropic gas spring, orifice
  damping ∝ ẋ|ẋ| and a series tyre spring. Calibration target: at 3.05 m/s sink, 60–90 %
  stroke and a peak at or below the type's limit load. The linear law remains the default
  until a type migrates.
- **Gear structure.** Each leg gets limit and ultimate loads for vertical, drag and side
  loads; the defaults come from the static share at maximum weight, and sourced values
  override them. Overload damages the leg, and ultimate load collapses it: support passes to
  the nearest structure contact. A leg carries load only when **down and locked**. Damaged
  hydraulics stop extension; each type's emergency extension method is data (gravity,
  hand pump or blow-down).
  - `retractable: false` replaces `gearTravelSeconds: 999`.
  - VLE/VLO exceedance damages or jams the gear.
- **Wheel modes per leg:** `steered` (limit in degrees, optional speed schedule),
  `castering` (free swivel with swivel friction and centring), and `lockable` (lock source:
  cockpit lever, stick aft, or stick forward to unlock). A lock lever is a new `Controls`
  field. It follows the spec 0023 precedent: a new input message type and a new replay
  version, with old packets and replays still decoding.
- **Surface materials.** An engine-free `ISurfaceMaterialQuery` returns the material at a
  point from four sources:
  1. airfield runway polygons with a per-profile surface (concrete, tarmac, PSP/SMT, grass);
  2. the existing `WaterMask`;
  3. the landcover class off the airfield;
  4. a wetness factor from the weather preset.

  The material table is data, modelled on JSBSim's `FGSurface`: rolling, braking, lateral
  and skid μ; roughness (a deterministic hash of theatre grid coordinates, so it works the
  same in flat and `--globe` frames); and soft-ground sink. Water applies hydrodynamic drag
  at the contacts and a `Ditched` end state. Buoyancy is not modelled in v1. All peers feed
  the same inputs; if the landcover bundle is missing, every peer falls back to grass
  off-airfield.

### 2. Damage layout (data, not code)

- **Canonical part list.** A fixed list of at most 32 airframe parts, addressed by index, so
  that state lives in fixed arrays and `uint` masks:
  - wing inner and outer, left and right;
  - aileron, flap, tailplane and elevator, left and right;
  - fin and rudder;
  - fuselage front, centre and rear;
  - engines 0–3, each with its propeller;
  - gear legs;
  - fuel tanks;
  - cockpit.

  A separate fixed list holds internal **systems**: elevator, rudder and aileron control
  runs, per-engine coolant and oil, hydraulics, and pilot.
- **`damage.json`** sits beside `aircraft.json` and is **generated** by a tool from inputs
  that are already measured: the accepted blueprint loft (`profiles.json`, IoU ≥ 0.93;
  24 of 26 types today, while Tempest V and Typhoon Ib use their measured exterior mesh)
  and the engine, gear and tank positions. It holds part volumes (capsules and oriented boxes in
  body axes), areas, moment arms, mass fractions and break stations. A reviewed overrides
  file holds sourced values such as armour plates (mm), self-sealing tanks and actual break
  joints. A type without `damage.json` keeps today's path.
- **Limits** go in `aircraft.json`, where the format already reserves them:
  - limit load factor, positive and negative; ultimate = 1.5 × limit;
  - dive limit (IAS);
  - gear VLE/VLO;
  - flap VFE.

  All are sourced from pilot's notes.
- **Ammunition** becomes weapon data: kind (ball, AP, API, HE, HEI or mine shell),
  projectile mass, HE filler, incendiary flag, and penetration at range. A `belt` pattern is
  indexed by the existing per-round `RoundIndex`, so mixed belts stay deterministic. Until a
  weapon is migrated, the legacy scalar `damage` is read as a calibrated ball round.

### 3. Hit resolution and single authority

- **Broad phase:** a per-type bounding sphere taken from the layout, replacing the radii
  hard-coded at call sites.
- **Narrow phase:** the round's segment is tested against part volumes in array order.
  - Kinetic rounds deposit energy along their path until their penetration budget is spent;
    armour plates consume budget.
  - HE rounds detonate at first skin contact and apply a blast/fragment kernel to the parts
    within range.
  - Any secondary randomness (for example incendiary ignition) uses the sortie-seeded
    `DeterministicRandom` that dispersion already uses, and is decided only where hits are
    authoritative (server or single-player).
- **One writer.** `AirframeDamageState` lives in the engine-free core and is allocated once at
  construction. It holds:
  - per-part integrity (0–1);
  - masks for detached, jammed and free-floating surfaces, plus each jam's deflection;
  - per-engine coolant and oil mass and propeller integrity;
  - per-tank leak area and fire per zone;
  - gear state (locked, unlocked, collapsed, jammed);
  - pilot state.

  Weapons, gunners, stores, ground contact, overload and fire all modify it through a single
  `ApplyHit`/event path.
- **`Health` and `Destroyed` become derived values.** Destroyed means one of: pilot killed,
  fuselage failure, wing or tail separation, fire burned through, or a terrain impact above
  threshold. The server no longer recomputes health (fixing G7). Kill credit moves to a
  server hit ledger: the last attacker who did damage within a time window gets the kill,
  whatever finally destroys the aircraft.
- **Legacy adapter.** `DamageModel` remains as an adapter that derives the existing
  `EngineDamage`/`ControlDamage`/`FuelDamage`/`Fire`/`Smoke` aggregates, so the HUD, FX,
  audio and the legacy snapshot bytes keep working.

### 4. Consequences in the flight model

| Part / system | Effect |
| --- | --- |
| Wing panels | The panel's share of lift falls by k_L(1−i) and its drag grows with damage, both applied at the panel centroid, so asymmetry produces roll and yaw from the geometry. A detached panel removes its share entirely. |
| Tailplane, elevator | `CmAlpha`, `CmQ` and `CmElevator` scale by the remaining tail share (no tail means pitch divergence, as it should). |
| Fin, rudder | `CnBeta`, `CnR`, `CnRudder` and `CyBeta` scale by the remaining share. |
| Control surfaces and runs | Each side has its own authority. A surface jams at its last deflection. A cut run leaves the surface free (zero authority, trailing drift). |
| Engine | Integrity scales power. Coolant and oil leaks drain mass into the existing thermal path, leading to derating and then a new over-temperature seizure for piston engines. Air-cooled engines have oil only. |
| Propeller | Damage lowers efficiency and adds vibration (for FX). Separation leaves zero thrust and hub drag only. A ground strike damages the propeller and shock-stops the engine. |
| Fuel tanks, fire | The leak rate follows hole area, reduced for self-sealing tanks. Fire is per zone and burns through that zone's parts, replacing the global 12 HP/s. |
| Structure and mass | Detached parts remove mass and shift the CoG and inertia (parallel-axis theorem). `FuelMassModel` generalises to a mass-properties model that is recomputed on events only, never per step. |
| Structural limits | Load beyond the limit factor builds up permanent overstress. The ultimate load, reduced by the weakest spar part's integrity, separates the weaker panel; the tie-break is the more loaded side, then left. Flying beyond the dive limit damages control surfaces and can lead to flutter separation. |
| Pilot | A wounded pilot gets attenuated inputs and a lower g tolerance. A killed pilot means destroyed. |

These partial-damage aerodynamic shares are engineering estimates and are documented as
such. Per-type precomputed tables for large damage states (for example a missing tail) may
override them later.

### 5. Determinism, budget, networking and replay

- **Determinism (ADR-0002 rules):** `DeterministicMath` only, fixed iteration order, explicit
  tie-breaks. All arrays are sized from data at construction, so `AircraftSimulator.Step`
  stays allocation-free; `AllocationTests` covers every new path.
- **CPU budget:** the narrow phase runs only after a broad-phase hit, and structure contacts
  only below the AGL gate. Target: no more than +0.5 ms on the 64-client load test
  (~6 ms/tick today).
- **Wire:** one event-driven message (the next free type, 29 today) that is also included in
  full and late-join snapshots. It carries:
  - masks for detached, jammed and free-floating surfaces;
  - 4-bit integrity per part;
  - per-engine system bytes;
  - gear and pilot state.

  That is ≤ 45 B per changed aircraft, with a target of ≤ 1 KB/s per client in the 64-client
  combat test, inside the 32 KB/s budget shared with ADR-0016. Types 1–28 stay
  byte-identical, and the legacy component bytes are still filled in from the adapter.
- **Prediction:** the client runs the same rules, but **irreversible transitions** (detach,
  collapse, kill) wait for the server's message (≤ 1 RTT). Reconciliation therefore never has
  to re-attach a wing.
- **Replays:** ground impacts, overload and overspeed follow deterministically from the
  inputs and replay without a format change. Combat damage stays out of the replay format,
  as it is today.

### 6. Presentation contract

- LOD0/LOD1 gain break pieces named after the canonical parts (`Part_WingOuterL`,
  `Part_TailplaneR`, `Part_Fin`, `Part_FuselageRear`, `Part_Propeller0`, …) plus
  `Stub_*` torn-root caps. They are cut from `ExteriorStatic` at the data break stations by
  each type's builder script.
- A detached part spawns client-side debris from the parent's state at the event tick. The
  debris is presentation only: never simulated by the server and never synced.
- A type without break pieces falls back to smoke, fire and generic debris; the physics is
  identical either way. The HUD and cockpit name failed parts and systems from the state.
- **Licensing and gating:** cutting an exterior keeps the licence recorded for that mesh in
  `docs/assets-and-licensing.md`. New geometry (stubs, debris) is project art under
  ADR-0015 and is never derived from share-alike sources. Exterior mesh work for any type
  waits for the owner's go-ahead on that type (ROADMAP M5).

## Alternatives considered

| Option | Why not |
| --- | --- |
| Tune the HP pool and add more zones | Cannot express asymmetry, separation, mass change or ground impact. Every new effect becomes another global multiplier, and the two-writer health problem (G7) stays. |
| Engine-physics fracture (Godot/Jolt rigid bodies) | float32, non-deterministic solver (ADR-0002) and no headless authority. Acceptable only for cosmetic debris. |
| Per-type tables for each damaged configuration (VLM/DATCOM) | Accurate for a few large states, but multiplies data per type and still needs a continuous model for partial damage. Kept as optional overrides. |
| Dice-roll critical hits per zone | Cheap, but opaque and hard to validate, and it decouples damage from where rounds actually go. Geometric resolution is explainable and testable. |
| Keep the linear oleo and add load limits | G4: real limits would fail normal landings, so the limits would become fudge factors. |
| Runway/off-runway friction only | Ignores grass ALGs, off-field landings and ditching, which the theatre is full of. Landcover costs little once the query exists. |

## Consequences

- **Gains:** crash landings, belly landings, ground loops, prop strikes and ditching become
  real outcomes. Damage becomes legible (which part failed, and why it flies the way it
  does). The authoritative server becomes the only damage writer. The §7 component tree
  finally exists.
- **Data effort:** 26 types. Layouts are generated from the existing lofts; limits, armour,
  wheel modes and oleo data are sourced. The aircraft playbook gains these steps.
- **Art effort:** break pieces for 26 types, gated per type and never blocking the physics
  (fallback above).
- **Goldens change when a type migrates:** the take-off golden (`CA807B7A96EA1777`, P-51D
  600 m), `--mission-test` `landed=1`, `--gunner-test` `6178/97` and `FleetEnvelopeTests`.
  Each migration records its new goldens with validation numbers in the spec. No test is
  weakened to pass.
- **Balance:** time-to-kill will change. The data pass calibrates against sourced
  rounds-to-kill estimates per weapon and target class.
- **Multiplayer:** the protocol version is bumped, so clients and servers from before and
  after the change cannot mix, as with earlier protocol changes.
- **Out of scope:** bail-out and parachutes, crew injury beyond the pilot and the existing
  gunners, mid-air aircraft collisions (the part volumes make them possible later),
  buoyancy, and persistence of damaged airframes between sorties.

## Rollout

[Spec 0027](../specs/0027-airframe-damage-and-ground-contact.md) owns the steps. Phase 1 (bug
fixes and test scaffolding) opened on 2026-12-09, ahead of acceptance; phases 2–8 start on
acceptance. Each phase merges on its own and is opt-in per type.

1. **Safety net and quick fixes:** probe-derived tests for G1–G5; fix the G7 health
   authority; `retractable: false`; record the crash cause.
2. **Structure contacts:** terrain impact rule, belly skid, prop strike and wingtip strike.
3. **Gear:** oleo/tyre law, strut limits and collapse, downlock, VLE/VLO; wheel modes and the
   lock control.
4. **Surface materials:** airfield profiles and water/ditching first, then landcover and
   wetness.
5. **Damage state and hits:** layout generator, narrow phase, ammunition, single writer,
   wire message.
6. **Consequences:** aero shares, per-surface controls, engine systems, fire zones, mass
   properties; then structural limits (overload, overspeed, flaps).
7. **Presentation:** break pieces, debris, HUD/cockpit damage report and audio.
8. **Fleet data pass and acceptance** across all 26 types.

**Acceptance targets for the spec.** The sink rates are the 10 ft/s design and 12 ft/s
reserve-energy values from civil certification; sourced per-type values override them.
- Every type at 3.05 m/s sink: no damage, peak within the type's limit load, rebound
  < 0.5 m (the spec 0023 check is kept).
- At 3.66 m/s: damage allowed, no collapse.
- At 6 m/s: main gear collapses.
- Gear-up landing at 1.1 Vs on grass: stops within 400 m with belly and propeller damage,
  and the pilot survives.
- Terrain impact at ≥ 30 m/s normal speed: destroyed, cause `terrain`.
- Castering tail wheel at idle: rudder alone gives < 10° in 3 s at 5 m/s; differential
  brake gives ≥ 45°.
- Spitfire with an outer wing panel lost: full opposite aileron cannot hold wings level.
- B-17 with one engine lost: remains trimmable.
- Scripted damage scenarios hash bit-identically on Linux and Windows.
- Zero bytes allocated per step.
- ≤ 1 KB/s damage traffic per client in the 64-client combat test.
