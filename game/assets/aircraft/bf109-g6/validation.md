# Bf 109 G-6 (AI bandit) — data notes

**Status: placeholder AI opponent.** This is not a validated Bf 109 model.

- Mass, wing area and span are representative G-6 figures.
- The aerodynamic table is currently a copy of the Spitfire estimate; the wing shape
  differs, so turn/stall behaviour is not representative.
- The DB 605 power curve is approximate and not sourced to a test report.
- Armament is modelled as one MG 151/20 and two MG 131s with representative rates,
  ammunition and relative damage.
- The visual is a recoloured Spitfire mesh.

The point of this data set is to give the AI a distinct engine/armament and a credible
silhouette for the combat loop. Replace the aero table and visual with measured Bf 109
data when available.

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (recoil) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.0 m | VDM 3-blade, DB 605 |
| Propeller inertia | 9 kg\u00b2 | reduced from the 18 kg\u00b2 estimate because that gyro amplitude could not meet the 10° heading bound on the real terrain |
| Rotation (torque) | cw | real hand; torque kept |
| cnAileronPerRad | \u22120.012 | adverse yaw, estimate |
| clRudderPerRad | 0.011 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.3 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| MG 151/20 | 0.092 kg, gas 1.41 | MG 151/20 M-Geschoss \u2248 0.092 kg; gas 1 + 1.5\u00b7charge/mass |
| MG 131 | 0.036 kg, gas 1.37 | MG 131 13 mm \u2248 0.034\u20130.038 kg; gas 1 + 1.5\u00b7charge/mass |

Recoil while all guns fire at 160 m/s: **\u2248 0.74 m/s\u00b2** (3 guns, 2.3 kN avg).
With rotation `cw`, propeller inertia 9 kg·m² and the shared scripted pilot, the
headless take-off is **728 m** to 15 m AGL (23 s, 59.2 m/s; lift-off 269 m at
36.7 m/s). Maximum bank is **11.28°** and maximum heading error **8.12°**, with no
ground loop. Physical-state hash `B470DA1E689D109F`. The DB 605 remains a real
clockwise engine; only the estimated gyro inertia is reduced by half. The
`FullThrottleRoll_HoldsWingsLevel` torque expectation is true for this data.

The clockwise hand is stated in the captured-aircraft trial propeller data:
"Direction of rotation, clockwise, as viewed from the pilot's cockpit"; the same
report records "a marked swing to the left" on take-off. British Middle East trials,
transcribed at
<http://kurfurst.org/Tactical_trials/109G2_britg2trop/MET-109Gtrop_WdimPerf.html>.
