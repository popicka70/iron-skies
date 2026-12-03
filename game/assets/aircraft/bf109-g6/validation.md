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
| Propeller inertia | 18 kg\u00b2 | estimate (3-blade + spinner) |
| Rotation (torque) | cw | real hand; torque kept |
| cnAileronPerRad | \u22120.012 | adverse yaw, estimate |
| clRudderPerRad | 0.011 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.3 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| MG 151/20 | 0.092 kg, gas 1.41 | MG 151/20 M-Geschoss \u2248 0.092 kg; gas 1 + 1.5\u00b7charge/mass |
| MG 131 | 0.036 kg, gas 1.37 | MG 131 13 mm \u2248 0.034\u20130.038 kg; gas 1 + 1.5\u00b7charge/mass |

Recoil while all guns fire at 160 m/s: **\u2248 0.74 m/s\u00b2** (3 guns, 2.3 kN avg).
The Bf 109 is not in the spec's validated take-off set (only the Spitfire 832 m and
P-51D 810 m are); its Godot take-off run is a pre-existing limitation (it fails with the
pre-spec data too) and is not a regression from this data pass.
