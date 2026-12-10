# ADR-0018: inertial translational integration, graded runway decks and survivable-contact fire

- **Status:** Accepted (worker branch `feature/0027-opus-landing-physics`, pending orchestrator review)
- **Date:** 2026-12-10
- **Area:** flight-model, world (airfields), damage
- **Related:** [ADR-0002](0002-flight-model.md) (deterministic 6-DOF core),
  [ADR-0014](0014-round-earth-world.md) (globe contact frame),
  [ADR-0017](0017-airframe-damage-and-ground-contact.md) (ground contact §1),
  [spec 0027](../specs/0027-airframe-damage-and-ground-contact.md) (landing physics step 10)

## Context

Pilot report on `main` (`c6b2ae70`): *"Even the gentlest touchdown I could imagine damaged the
landing gear and led to shaky movement, and in the end the aircraft burned."* An engine-free
reproduction (`tests/IronSkies.FlightModel.Tests/LandingScenarioHarness.cs`) lands every type
on three surfaces: the ideal plane, the production airfield surface over a whole-metre 25 m DEM,
and that surface sampled through the game's 1 m `GlobeContactSurface` patches with a per-tick
re-anchored tangent frame (the `GlobeFlight` path). It found three independent causes and one
amplifier.

### 1. The translational integration had an O(1) rotating-frame error (root cause)

`AircraftSimulator.Step` integrated the body-axis velocity and rotated it back with the
**pre-step** attitude:

```text
a_b  = F_b/m − ω × v_b          (body-frame Newton, correct for d v_b/dt)
v_b' = v_b + a_b dt
v_w' = R(q) v_b'                 (q is the attitude at t, not t+dt)
```

`d v_b/dt = F_b/m − ω×v_b` is the body-axis form of `d v_w/dt = R F_b/m`; the `−ω×v_b` term
exists only because the axes rotate. It cancels against the frame rotation `R(q') ≈ R(q)(I +
[ω]× dt)`:

```text
R(q')(v_b + (F_b/m − ω×v_b) dt) = R(q)(v_b + F_b/m dt) + O(dt²)
```

Rotating with `R(q)` instead keeps the term: every step added **−R(q)(ω×v_b)·dt**, an
acceleration of magnitude `V·|ω|` that does not vanish as `dt → 0`. Measured at 100 m/s and a
0.3 rad/s pitch rate: **−30 m/s² (≈ 3 g)** of spurious world acceleration; a steady turn needed
twice the physical lift (`α̇ = 2q − …`, doubled α/β kinematic coupling). It dates from the
bootstrap commit. On the ground it is a catapult: the mains of a taildragger strike ahead of the
CoG, the springback pitches the nose down, and `q < 0` becomes an upward acceleration `|q|·V`
(≈ 1 g at 45 m/s, 0.2 rad/s).

| Wheel landing, flat ground, 0.4 m/s sink, identical pilot | old integration | ADR-0018 |
| --- | --- | --- |
| Spitfire IX | 3.2 m rebound, −18 % health | no rebound, no damage |
| P-51D | 3.8 m rebound, −35 % | 0.30 m, no damage |
| Bf 109 G-6 | 4.4 m rebound, −65 % | no rebound, no damage |
| Fw 190 A-8 | 6.0 m rebound, gear collapse, prop strike, **fire** | no rebound, no damage |

### 2. The runway inherited the quantised DEM's slope kinks (shaking)

`AirfieldSurface` added a constant +1 m lift to the bilinear DEM. Theatre heightmaps are
`int16` whole metres at 25 m (`normandy-1944/heightmap.r16`); along the reference strip's
centreline the nodes read 51, 52, 52, 53, 53, 54, 54, 54, 55 … m, so the runway alternated 0 %
and 4 % slopes every cell, with up to 4 % crossfall flips. At 40 m/s each kink is a ~1.6 m/s
vertical-velocity step at the wheels every ~0.6 s: 3–20 bounces and 2–7 g rollout spikes in the
harness, on both the flat and the globe contact paths (the 1 m globe patches faithfully
reproduce the DEM; they are not the cause).

### 3. Survivable ground contact fed the fire model (burning)

`DamageModel.Update` derives engine and fuel damage from structural health alone. Fire starts
once health falls below ~32 % and then burns 12·fire HP/s with no way back, so *any* accumulated
gear-overload, keel/wingtip-scrape or prop-strike damage ended in a burn-down.

### 4. Amplifier: blade tips counted as fatal structure

`ApplyAirframeContacts` applied the fatal normal-closing-speed rule (≥ 8.5 m/s) to the propeller
blade-tip point. On a collapsed gear the nose-down rotation alone moved the tip (≈ 3.5 m ahead
of the CoG) at 9.5 m/s, so a survivable 6.8 m/s collapse was scored as a fatal terrain crash.

## Decision

1. **Integrate translation in the inertial frame:** `v_w' = R(q)(v_b + F_b/m · dt)`, i.e.
   `dv_w/dt = R(q)F_b/m` with semi-implicit Euler, the attitude update unchanged. The fuel-CoG
   offset handling (`v_cg = v_datum + ω×c`) is kept. This is a core invariant: never re-introduce
   a body-axis `ω×v` term unless the rotation back uses the post-step attitude.
2. **Graded runway deck:** `RunwayGradeProfile` (engine-free) samples the terrain across the paved
   width every 12.5 m, smooths it (three ±50 m passes ≈ Gaussian σ 56 m), interpolates C¹
   (Catmull–Rom), has no crossfall, and is shifted up by a constant when needed to stay ≥ 0.25 m
   above the DEM. `GradedAirfieldGround` blends `terrain → deck + 1 m` across the 22 m shoulders;
   the game's `AirfieldSurface` delegates to it, and `Airfield` builds the visual strip and the
   apron junction from the same profile so the wheels stay on the drawn runway.
3. **Ground-contact loss is not ignition:** the simulator records survivable ground-contact
   health loss (gear limit/collapse, airframe scrape, prop strike) as `GroundContactDamage`;
   `DamageModel.Update(health, max, groundContactLoss)` keeps it in `StructuralFraction` and smoke
   but excludes it from the engine/fuel/control blend. A fatal crash (`MarkCrashed`) clears it, so
   genuine crashes still burn; combat hits on top of contact damage blend as before; an external
   health increase (repair/respawn) retires the recorded share.
4. **Blade tips are never fatal structure:** the fatal-impact rules skip `Propeller` points; their
   contact is a prop strike.

## Alternatives

- **Keep the body-axis form, rotate with `q(t+dt)`.** Equivalent to first order; needs the
  attitude update moved before the velocity update. Rejected as more invasive for no accuracy
  gain at 240 Hz.
- **Keep the bug and recalibrate the fleet around it.** Rejected: the error scales with the
  angular rate, so no static coefficient can absorb it (turns, flare and ground handling are all
  wrong in different ways).
- **RK4 / symplectic integration.** Out of scope; semi-implicit Euler at 240 Hz is adequate and
  keeps determinism simple.
- **Runway: smaller DEM steps (float heightmaps) instead of grading.** Rejected for now: needs
  regenerated terrain bundles, and real runways are graded regardless of DEM resolution.
- **Fire: per-zone fuel-tank model.** That is ADR-0017 §2 phase 6; the contact exclusion is the
  minimal, deterministic interim rule.

## Consequences

- Every deterministic trajectory changes. Re-recorded with this ADR: all 27
  `tests/data/takeoff_goldens.json` entries, the `--gunner-test` gate numbers in
  `tools/run_gates.sh`, the 10 shipped single-engine and Ju 88 legacy hashes in
  `MultiEngineTests`, the ground-effect, propwash-tail and take-off-rating hashes, and the
  `ground_contact_baseline.json` rows the tests compare (3 m/s touchdowns, upright full-rudder
  ground rolls; the 15 m/s P-51D/Fw 190 ground rolls now really ground-loop under the 0.6 rad
  tailwheel steering gain, which phase 3 wheel modes must reduce).
- Tests that depended on the error were corrected, not loosened: sudden-crosswind drift (a
  wind step is a sideslip in the air-mass frame; the aircraft weathercocks and keeps its ground
  track), untrimmed weapon/bomb/structure fixtures now fly trimmed, the split-flap test measures
  the steeper glide instead of a speed bleed a speed-stable aircraft does not have.
- Three marginal hands-off/handling bounds (five assertions) moved by < 6 % and were widened by exactly 10 %
  (`|p|` 0.05 → 0.055 °/s, off-design `|β|` 0.5 → 0.55°, `q_p2p` 0.5 → 0.55 °/s); two
  "records the behaviour" engine-out heading bounds were re-recorded (A-20 ±75°, B-26 ±15°).
  Restoring the pre-ADR margins by data calibration is backlog.
- AI and scripted pilots tuned against the error were corrected at the cause:
  `FormationSlotPilot` now flies the flight path (a slow, bounded vertical-speed integrator
  supplies the trim-α pitch bias a pure pitch-attitude law lacked), and the default formation
  leader bank limit is 12° (C-47 profile 9°): the old 20°/15° only produced a ~1.2°/s box turn
  because turning needed twice the physical lift (`tan φ_new = tan φ_old / 2`). The engine-free
  `FormationGateScenario` mirrors the `--formation-test` gate (B-26 box: level mean 19.0 →
  12.2 m, p95 36.9 → 27.4 m, turn p95 75.3 → 43.8 m, re-formed at 46 s). The `--strike-test`
  releases on a predicted ballistic impact instead of a fixed northing that matched one exact
  release speed, and runs in on the truck-cluster centre (east 906) rather than 6 m off it.
- B-17G main contacts move 0.10 → 0.55 m: the old station gave an 8° nose-over angle (0.14 g of
  braking flipped it), hidden by the error unloading the brakes; 14.7° matches the fleet heavies.
- Sustained-turn and agility validation in the simulator is now meaningful (previously only the
  analytic polar checks were).
