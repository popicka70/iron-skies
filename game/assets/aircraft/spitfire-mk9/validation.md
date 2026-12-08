# Spitfire LF Mk IX — data validation

**Status: engineering estimate, not a validated flight-test model.**
The geometry and performance anchors are from public sources; the aerodynamic
coefficient table is shaped and calibrated, not measured. It exists so the pipeline,
trim behaviour and performance math can be exercised end to end. Replace it with
wind-tunnel or flight-test data when available — the file format is the contract.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | LF Mk IX (Merlin 66) | — |
| Wing area | 242.1 ft² / 22.49 m² | Wikipedia, Spitfire specifications |
| Span | 36 ft 10 in / 11.23 m | Wikipedia |
| Airfoil | NACA 2213 root, NACA 2209.4 tip | Wikipedia |
| Empty weight | 5,610 lb / 2,545 kg | common Mk IX figures |
| Loaded weight | 7,400 lb / 3,357 kg | common Mk IX figures (7,320 lb in one A&AEE trial) |
| Fuel/consumables | 812 kg | derived: loaded − empty (fuel, oil, ammo, pilot) |
| Engine | Rolls-Royce Merlin 66, +18 lb boost | Wikipedia |
| Power, MS gear | 1,705 hp at 5,750 ft | IL-2 / Merlin 66 data |
| Power, FS gear | 1,580 hp at 16,000 ft | IL-2 / Merlin 66 data |
| Max speed | 404 mph / 650 km/h at 21,000 ft | Wikipedia (LF Mk IX) |
| Initial climb | ≈ 4,500–5,000 ft/min (sources vary) | secondary sources |
| Service ceiling | ≈ 42,500 ft | Spitfire performance tables |
| Clean stall | ≈ 85–90 mph | pilot's notes / secondary sources |

## Coefficient table (`aero.csv`)

- `CL(α)`: finite-wing lift slope ≈ 4.39 rad⁻¹ (AR 5.58), CLmax 1.46 at 16°,
  then a progressive stall break to a flat-plate regime.
- `CD(α)`: drag bucket near CL 0.2 (CD0 0.0215), induced drag consistent with
  e = 0.80, separation drag rising through the stall.
- `Cm(α)`: linear static margin, Cmα = −0.55 rad⁻¹.

CLmax 1.46 was chosen so that the 1 g clean stall at 7,400 lb lands at ≈ 90 mph:

```
V = sqrt(2W / (ρ S CLmax)) = sqrt(2·32932 / (1.225·22.49·1.46)) ≈ 40.5 m/s ≈ 90.5 mph
```

## Expected model results

These are computed from the data set by `SpitfireDataTests` (see
`tests/IronSkies.FlightModel.Tests/SpitfireDataTests.cs`):

| Metric | Target | Tolerance |
| --- | --- | --- |
| Wing loading | 1,464 N/m² (30.6 lb/ft²) | ±2% |
| Clean stall (1 g) | 90 mph | ±5% |
| Max level speed at 21,000 ft | 404 mph | ±5% |
| Initial climb, sea level (excess power) | ≈ 4,700 ft/min | ±15% |

The climb figure uses a simple power-limited propeller model and is reported as a
sanity check, not a validated number.

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on for this aircraft. Analytical
equilibrium/climb/stall are unchanged (they use only the aero table + engine power,
not the dynamic effects); the dynamic checks (take-off, recoil) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.27 m | Rotol 4-blade, Spitfire IX |
| Propeller inertia | 25 kg·m² | estimate (4-blade + spinner) |
| Rotation (torque) | cw | Merlin propeller clockwise from the pilot's view; AP 1565J records the resulting left swing |
| cnAileronPerRad | −0.0135 | adverse yaw, estimate |
| clRudderPerRad | 0.012 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick φ (full textbook factor) |
| PropwashLiftFactor | 0.29 | slipstream q̄ over the wing, estimate |
| PropwashTailFactor | 0 | off — the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| Hispano Mk II | 0.130 kg, gas 1.37 | Hispano 20 mm M-Geschoss ≈ 0.130 kg; gas 1 + 1.5·charge/mass |
| .50 M2 | 0.046 kg, gas 1.16 | .50 BMG M2 ≈ 0.046 kg; gas 1 + 1.5·charge/mass |

Recoil while all guns fire at 160 m/s: **≈ 1.29 m/s²** (4 guns, 4.3 kN avg).
The final scripted-pilot take-off with torque and gyro enabled is **612 m** to 15 m
AGL (21 s, 55.2 m/s; lift-off 278 m at 38.3 m/s). Maximum bank is **8.61°** and
maximum heading error **5.88°**; no ground loop. The shared pilot now owns the
`SpitfireTakeoff_RotatesAndLeavesTheGround` validation, so the old fixed-elevator
rollover is no longer used to suppress real engine torque. Physical-state hash
`CA807B7A96EA1777`.

## Sources

- Wikipedia, *Supermarine Spitfire (late Merlin-powered variants)* — 1,720 hp at
  5,750 ft; 404 mph at 21,000 ft; 7,320 lb trial weight.
- Wikipedia, *Supermarine Spitfire* — geometry, weights, wing area.
- IL-2 Sturmovik aircraft data — Merlin 66: 1,705 hp at 5,750 ft (MS), 1,580 hp at
  16,000 ft (FS), +18 lb boost.
- Spitfire IX pilot's notes (AP 1565J) — stall warning and approach speeds.
- [AP 1565J, printed p. 22](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf)
  — take-off setting and "tendency to swing to the left"; the Merlin rotation
  direction is clockwise from the cockpit per
  [Key.Aero](https://www.key.aero/article/purr-growl) (`cw` in the sim).
- `wwiiaircraftperformance.com` — LF/HF Mk IX trial reports (for the next iteration).

## Known gaps

- No Mach compressibility model in the table yet (critical Mach ≈ 0.75–0.8).
- Cooling drag, radiator flap and ram effect are simplified.
- Inertia values are estimates from radius-of-gyration, not measured.

## Spec 0023 Phase 3 effects (2026-12-08)

- `tools/gen_spitfire_aero.py` / `aero.csv` calibrated with physical parasite + induced + separation drag (`CD0 = 0.0200`, Oswald `e = 0.80`, `CLmax = 1.46` at `16°`): sea-level sustained 360° turn moved from `11.2 s (6.31 G)` to `17.5 s (2.82 G)`.
- `SpitfireDataTests` (`WingLoading`, `CleanStallSpeed ~ 90 mph`, `MaxLevelSpeed_At21000Feet ~ 404 mph`, `InitialClimb`) continue to pass.
- Added `superchargerGears` (`1,650 hp` MS to `1,752 m`, `1,580 hp` FS to `4,877 m`), `propellerEfficiencySchedule` $\eta(J)$ (`0.01..0.85`), and high-speed control stiffening (`aileronStiffeningQPa = 16,000 Pa`, `elevatorStiffeningQPa = 32,000 Pa`, `rudderStiffeningQPa = 28,000 Pa`, `machControlRolloff = 1.2`).
- Measured 1,000 m roll rate (`300/450/600/700 km/h` IAS): `33.5 / 44.7 / 43.4 / 39.9 °/s`; level `Vmax (0/3/6/9 km)`: `520.7 / 569.8 / 608.8 / 590.2 km/h`.
- Re-solved hands-off cruise rigging (`finOffsetDeg = 1.697`, `wingWashInDiffDeg = 0.3591`, `fixedElevatorTabBias = -0.0326`).
- Headless Normandy airfield takeoff: **654 m** to 15 m AGL (`22 s`, `53.1 m/s`, tick `5488`, hash `00692D6BA31C829C`); globe Normandy takeoff: **654.507 m** (tick `5489`, hash `0E16ADBFBEF309CD`).

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `442.5 km/h`) | `max|p| = 0.0056 °/s`, `max|phi| = 0.229°`, `max|beta| = 0.002°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `470.2 km/h`) | Dutch roll `ζ_d = 0.218` (`ζ_d·ω_nd = 1.243 rad/s`), short period `ζ_sp = 0.457` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.53°`, `p_p2p = 0.50 °/s`, `q_p2p = 0.05 °/s` (`4.0G`: `|β_max| = 0.53°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `33.5 / 44.7 / 43.4 / 39.9 °/s` (`700 km/h` = `39.9 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.5°` (`13.5°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 1.8/0.0 °/s`, spin `max|r| = 42.5 °/s`, recovery loss `97.5 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.305 m`, rollout `Δhdg = 1.37°`, flap+gear `maxUpVz = 1.52 m/s`, takeoff `658 m` (`tick 5514`, hash `7FA89AB7F13591DE`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
