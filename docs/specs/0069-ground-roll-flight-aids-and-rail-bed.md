# 0069 — Ground roll, flight aids and rail bed

**Status:** done
**Updated:** 2026-12-22
**Area:** flight model, controls, HUD, world, trains

> **Related:** [ADR-0018](../adr/0018-inertial-translational-integration.md),
> [ADR-0032](../adr/0032-continental-railway-network.md),
> [spec 0027](0027-airframe-damage-and-ground-contact.md),
> [spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md)

## Goal

Fix five owner reports (2026-12-22): aircraft roll forever without brakes and barely slow down
off the tarmac; aircraft creep backwards on the runway; add rudder assistance on a hotkey; add a
straight-and-level autopilot on a hotkey; railway tracks sink below the ground.

## Findings

| Report | Root cause |
|---|---|
| Rolls forever | The surface material table was never enabled in the game: every wheel used the per-leg 0.03 everywhere, runway or meadow. |
| Creeps backwards | Near standstill the tyre was only a viscous damper. Any steady push (1.5 % grade: 16–22 m/min, 8 m/s headwind: 1–7 m/min) moved a parked aircraft. |
| Rails sink | The terrain is drawn as 25 m triangles lifted 0.35 m; rails were laid 0.60 m above the height at the track *centre*, every 25 m, then simplified by up to 0.35 m. Trains used the collision ground, tracks the structure map. |

## Work

- [x] **Rolling resistance.** `SurfaceMaterialTable`: concrete 0.040, tarmac 0.042, steel mat 0.045,
  limestone 0.052, earth 0.075, grass 0.090, snow 0.110, sand 0.130, mud 0.200, new `RoughField`
  0.140 with soft sink. `AirfieldSurface` enables materials; `GlobeFlight` forwards them. Within 180 m
  of a strip is mown grass, beyond it rough field; over water the neutral legacy material stays.
- [x] **Standstill hold.** Per-wheel tyre anchor (`StepTyreGrip`): a spring limited to the friction
  available. Above about 0.7 m/s it is plain Coulomb friction as before.
- [x] **Rudder assistance** (`Shift+F6`, saved) and **autopilot** (`F6`): engine-free `FlightAssist`,
  `FlightAssistController` shared by single player and multiplayer, HOTAS parity, HUD indicator,
  29 locales.
- [x] **Rail bed.** `RailBed` samples the drawn triangles across the whole track width. Ribbons,
  embankments, level crossings, rail cuts and trains share it. `network_common.gdshaderinc` slides
  far road/rail vertices along the view ray so coarse terrain LODs no longer cover them.
- [x] **Checks.** `--rail-bed-check`, `--flight-assist-test`, `GroundRollResistanceTests`,
  `FlightAssistTests` (whole fleet), `RailBedTests`.

## Behaviour of the aids

- **Rudder assistance:** in the air it centres the ball; on the ground it latches the runway line when
  the roll starts (or the ground track at touchdown) and steers back to it. The pilot's rudder always
  wins: from 5 % pedal the aid fades and at 25 % it is off.
- **Autopilot:** levels the wings, then holds that heading and the altitude where the climb stops.
  Throttle, gear and flaps stay with the pilot. Without power it sinks instead of stalling. It lets go
  on `F6`, on stick movement of 20 %, on landing, on a crash, or when the bombing autopilot engages.

## Validation

| Measure | Before | After |
|---|---|---|
| Roll-out from 40 m/s, no brakes, B-25J: runway / grass / field | 2,092 m on every surface | 1,608 / 791 / 496 m |
| Parked 60 s on 1.5 % grade | −16 to −22 m | 0.00 m (33 aircraft) |
| Hands-off-rudder take-off, maximum offset (33 aircraft) | up to 1,397 m, ground loops | ≤ 9 m |
| Autopilot, 100 s: altitude error (33 aircraft) | – | ≤ 0.5 m |
| Rail surface below the drawn terrain, full detail (3 places) | 6–17 %, worst 1.6–2.0 m | 0.00 % |
| Train wheel to rail, p99 / max | 1.31 / 2.27 m | 0.16 / 0.38 m |

Take-off goldens (33 flat, 3 globe) were re-recorded: distance grows about 1 %, at most 4 % (Me 262).

## Remaining work

- [ ] **Idle propeller drag.** A piston engine at idle makes exactly zero thrust, so a wind-milling
  propeller does not slow the roll-out or the glide. This changes glide and dive data for the whole
  fleet, so it needs its own validation pass.
- [ ] **Roads.** They still use the old centre-height drape with 0.08–0.20 m of clearance. The painted
  ground mask hides most of it. Move them to the same bed if the owner sees gaps; watch vertex count.
- [ ] Gate: run the `LearnedPilotTests` latency budgets without other jobs; they fail on `main` too under load.
- [ ] Wet runway friction (`wetness` is always 0 in the game).

## Changelog

- 2026-12-22 — Railway clips 02, 04, 05 and 06 re-rendered with continuous track; bridge decks added to
  `--rail-bed-check`; washed-out colours of the procedural showcase track fixed.
- 2026-12-22 — Implemented all five items on `feature/0070-ground-roll-assists-rail`.
