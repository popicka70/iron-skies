# Yakovlev Yak-3 Flight Model Validation

Production 1944 Yakovlev Yak-3 lightweight Eastern Front air-superiority fighter
powered by a Klimov VK-105PF2 liquid-cooled 60 deg V-12 (two-speed single-stage
supercharger, 3.00 m VISh-105SV 3-blade constant-speed propeller).

## Reference Data Sources

- NII VVS State Acceptance Trials of production Yak-3 (factory #1712 / #0415, 1944).
- Gordon, Y. & Khazanov, D., *Yakovlev's Piston-Engined Fighters* (Midland, 2002).
- Stepanez, A. T., *Istrebiteli Yak perioda Velikoy Otechestvennoy voyny* (Mashinostroenie, 1992).

## Geometry & Mass

| Parameter | Published | Modeled | Source |
|---|---:|---:|---|
| Wing span | 9.20 m | 9.20 m | NII VVS |
| Length | 8.50 m | 8.55 m | LOD0 mesh |
| Wing area | 14.85 m^2 | 14.85 m^2 | NII VVS |
| Empty weight | ~2,105 kg | 2,105 kg | Production average |
| Internal fuel | 272 kg (370 L) | 272 kg (2x 136 kg wing tanks) | Yak-3 TO |
| Normal loaded mass | 2,660 kg | 2,660 kg | NII VVS |
| Engine | Klimov VK-105PF2 | 1,240 PS (1,223 hp) SL / 1,290 PS (1,272 hp) @ 800 m / 1,225 PS ram (1,210 hp) @ 4,100 m | VK-105PF2 manual |
| Armament | 1x 20 mm ShVAK (120) + 2x 12.7 mm UBS (150 rpg) | 1x ShVAK (`vvs-shvak`) + 2x UBS (`vvs-ub-127`) | 1944 production |

## Performance Anchors (`Yak3DataTests.cs`)

| Metric | Published Anchor | Target Band | Modeled Result |
|---|---:|---:|---:|
| Max level speed (SL) | 567 km/h | +/-3% (550-584 km/h) | ~568 km/h (+0.2%) |
| Max level speed (4,100 m) | 646 km/h | +/-3% (627-665 km/h) | ~647 km/h (+0.2%) |
| Initial climb rate (SL) | 18.5-19.2 m/s | +/-5% (18.0-19.8 m/s) | ~19.1 m/s (+1.1%) |
| Clean stall speed (2,660 kg) | 145-150 km/h | +/-5% (141-155 km/h) | ~148 km/h (0.0%) |
| Sustained 360 deg turn (1,000 m) | 17-18 s | 16.0-19.5 s | ~17.8 s |

## Notes

- Flush wing-root oil cooler intakes and tightly cowled ventral water radiator yield
  the lowest clean parasite drag (`Cd0 = 0.0198`) among WW2 piston fighters in the fleet.
- Cockpit trim fit matches production Yak-3 hardware: elevator trim only (ground-adjustable
  rudder tab, no aileron trim).
- `finOffsetDeg = 1.3802`, `wingWashInDiffDeg = 0.1425`, and `fixedElevatorTabBias = -0.01056`
  are calibrated for hands-off 2,000 m cruise stability (`max|p| = 0.008 deg/s` over 60 s,
  Spec 0023 `CruiseStabilityTests` / `FleetEnvelopeTests`; trajectory golden hash
  `0xAB1A91AA118B13F7UL`).
- Headless Normandy airfield takeoff golden (`tests/data/takeoff_goldens.json`): lift-off
  at `520 m` (`49.2 m/s`), 15 m AGL clearance at **`800 m`** (`25 s`, `58.6 m/s`,
  `max-bank = 0.39 deg`, `max-heading-error = 1.77 deg`, `tick = 6224`, `hash = 41675A6DB7D51001`).
- Undercarriage geometry (spec 0119, 2026-12-25). The legs were 0.46 m too short: with the fuselage level
  the 3.00 m propeller reached 0.11 m below the ground, while two independent three-view drawings give
  0.33-0.37 m of clearance. Contacts are the lowest point of the extended wheels, as on the other types:

  | Contact (x fwd, y stbd, z down) | Before | After |
  |---|---|---|
  | Main wheels | `0.588, +/-1.355, 1.292` | `1.07, +/-1.60, 1.756` |
  | Tail wheel | `-4.149, 0, 0.462` | `-4.10, 0, 0.625` |

  Level propeller clearance is now 0.35 m. The ground attitude rises from 9.9 to 12.3 deg and the main wheels stand
  0.48 m further ahead of the centre of gravity, so the tail lifts a little later: lift-off `500 -> 520 m`,
  15 m AGL `783 -> 800 m`, max bank `0.57 -> 0.39 deg`, max heading error `1.55 -> 1.77 deg`. Springs, damping,
  mass and aerodynamics are unchanged, and the airborne trajectory golden did not move.
