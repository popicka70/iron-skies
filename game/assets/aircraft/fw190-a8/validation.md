# Focke-Wulf Fw 190 A-8 — data validation

**Status: engineering estimate, not a validated flight-test model.**
Geometry, weights, the BMW 801 D-2 rating points and the performance anchors are
public. The aerodynamic coefficient table is shaped and calibrated, not measured;
the propeller is the simple power/velocity model (constant efficiency, static-thrust
cap). Replace the table with measured data when available — the file format is the
contract.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | Fw 190 A-8 | — |
| Wing area | 18.30 m² | Focke-Wulf / Wikipedia A-8 specifications |
| Span | 10.51 m | Focke-Wulf / Wikipedia (34 ft 6 in) |
| Length | 9.00 m | Focke-Wulf / Wikipedia |
| Height | 3.95 m published; 3.05 m modelled over the wheels with the propeller disc | Wikipedia; the model's bounding box is measured by `validate_aircraft.py` |
| Mean chord | 1.741 m | derived: S / b |
| Airfoil | NACA 23015.3 root, 23009 tip | Wikipedia |
| Empty weight | 3,490 kg | Wikipedia A-8 |
| Loaded weight / model mass | 4,400 kg | Wikipedia A-8 normal loaded |
| Fuel and consumables | 910 kg | derived: loaded − empty (fuel, oil, ammo, pilot, equipment) |
| Engine | 1 × BMW 801 D-2 14-cylinder radial | Wikipedia / Focke-Wulf |
| Take-off / emergency rating | 1,700 PS at 1.42 ata, 2,700 rpm | Wikipedia / Focke-Wulf; **not** modelled as a separate mode |
| Rated power at full-throttle height | 1,440 PS at 5,700 m | Wikipedia / Focke-Wulf |
| Increased emergency (C3 / Erhöhte Notleistung) | 1.58 ata low gear / 1.65 ata high gear from July 1944, +22–25 km/h, 10 min limit | Focke-Wulf Technical description No. 284, 30 Nov 1944 (translation at wwiiaircraftperformance.org) |
| Propeller | 3-blade VDM, 3.3 m, efficiency 0.83 (estimate) | model; efficiency is an estimate |
| Max speed | 645 km/h at 6,200 m; 555 km/h at sea level | Focke-Wulf *Flugleistungen Normaljäger Fw 190 A-8*, 25 Oct 1944; Flugbericht 733705 (401 mph at 20,341 ft) |
| Initial climb | 16.8 m/s at 9,480 lb, 1.32 ata (17.5 m/s at 1.42 ata) | Focke-Wulf climb chart, 13 Nov 1943 / 25 Oct 1944 |
| Climb at 3,000 m | ~12.4 m/s | same chart, interpolated |
| Climb at 6,000 m | ~9.9 m/s | same chart, interpolated |
| Service ceiling | 10,300 m | Focke-Wulf / Wikipedia |
| Clean stall | ~180 km/h | common A-8 figures (175–188 km/h depending on weight) |
| Sustained turn, sea level, 280 km/h IAS | 24.2 s | IL-2 Sturmovik Fw 190 A-8 data (secondary cross-check) |

## Power curve in `aircraft.json`

The engine model has one power curve and no separate take-off/climb/combat rating, so
the curve is fitted to the **1.32–1.42 ata normal-fighter sheet** and the sea-level
value is close to the take-off rating. The C3 / Erhöhte Notleistung increase is not
modelled: the model's over-boost timer only derates above 55 inHg, while 1.42 ata is
42 inHg and 1.65 ata is 48.7 inHg. This is recorded as a gap, not hidden.

```
altitude m -> PS
0 -> 1700, 1500 -> 1600, 3000 -> 1500, 4500 -> 1450,
5700 -> 1430, 6200 -> 1410, 7000 -> 1180, 8500 -> 780, 10000 -> 420
```

The 1,700 PS take-off rating is what the takeoff test uses (the sim's single-engine
model has no time-limited mode); the level-speed and climb fits use the 1,410–1,430 PS
points around 5,700–6,200 m.

## Coefficient table (`aero.csv`)

- `CL(α)`: finite-wing lift slope from AR 6.04, CLmax **1.46** at 15°, then a
  progressive stall break. The 1 g clean stall at 4,400 kg is 184.9 km/h.
- `CD(α)`: physical polar `CD = 0.0215 + CL²/(π·0.65·6.04)` plus a separation rise
  through the stall. The effective Oswald efficiency **0.65** is deliberately
  conservative for a thick-root radial-engine fighter with root/tip interference; it
  is an estimate and is the main tuning parameter for the climb fit.
- `Cm(α)`: linear static margin, Cmα = −0.55 rad⁻¹.
- Inertia (4,200 / 9,500 / 12,500 kg m²) is estimated from radius-of-gyration, not
  measured.

## Measured model vs published

Measured by `tests/IronSkies.FlightModel.Tests/Fw190DataTests.cs` (equilibrium speed,
climb from excess power, 1 g stall, lift-limited turn) at 4,400 kg.

| Metric | Measured | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed, sea level | **567.8 km/h** | 555 km/h | ±3 % | pass (+2.3 %) |
| Level speed, 3,000 m | **594.8 km/h** | 590 km/h | ±3 % | pass (+0.8 %) |
| Level speed, 5,950 m | **641.2 km/h** | 645 km/h | ±3 % | pass (−0.6 %) |
| Initial climb, sea level (95 m/s) | **15.99 m/s** | 16.8 m/s | ±5 % | pass (−4.8 %) |
| Climb at 3,000 m (105 m/s) | **12.35 m/s** | 12.4 m/s | ±5 % | pass (−0.4 %) |
| Climb at 6,000 m (115 m/s) | **10.29 m/s** | 9.9 m/s | ±5 % | pass (+3.9 %) |
| Clean stall, 4,400 kg | **184.9 km/h** | 180 km/h | ±5 % | pass (+2.7 %) |
| Sustained turn, SL, 280 km/h | **24.1 s** (2.29 g) | 24.2 s | noted | pass (−0.4 %) |

The climb values use the Focke-Wulf 1.32 ata / 9,480 lb chart, not the lower IL-2
climb-power figures (13.8 / 10.1 / 7.8 m/s). The chart and the level-speed sheet are
the primary sources; the IL-2 numbers are a secondary cross-check and are reported in
the table above only for the turn.

## Takeoff

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft fw190-a8`
measured **1154 m** (27 s, 75.7 m/s) with the new effects off (main, new gear); **878 m**
(24 s, 68.3 m/s) with the spec 0012 effects on (ground effect + propwash shorten the run;
the torque is off — see the spec 0012 effects section). Published ground runs are commonly
quoted at ~450–500 m, but the sim's conservative ground/thrust model gives 686 m for the
Spitfire (real ~300–400 m) and 707 m for the P-51D; the Fw 190 figure is consistent
with those, not a claim about the real aircraft.

## Weapons

| Installation | Guns | Muzzle velocity | Rate | Ammo | Damage |
| --- | --- | --- | --- | --- | --- |
| Cowl, synchronised | 2 × MG 131 (13 mm) | 750 m/s | 850 rpm (synchronised; 900 unsynchronised) | 475 rpg | 3 |
| Wing roots, synchronised | 2 × MG 151/20 (20 mm) | 790 m/s | 600 rpm (synchronised; 700–750 unsynchronised) | 250 rpg | 10 |
| Outer wings | 2 × MG 151/20 (20 mm) | 790 m/s | 700 rpm | 140 rpg | 10 |

Muzzle positions are taken from the model: cowl guns at ±0.19 m on the cowl front,
wing-root guns at ±1.15 m, outer guns at ±2.55 m. The synchronised-rate reduction is
an estimate; the damage values follow the existing Bf 109 MG 131/MG 151 scale.

## Cockpit

The 3D cockpit has a **Revi 16 B** reflector sight, German blind-flying panel layout
and the A-8 head armour. The 2D `CockpitPanel` draws MPH/FT/RPM for every aircraft and
has no per-aircraft unit selection, so the HUD remains in imperial units; this is a
presentation gap, not an FDM gap.

## Package size

| Artifact | Size |
| --- | --- |
| `fw190-a8_lod0.glb` | **10.9 MB** (10.4 MiB), textures embedded |
| `fw190-a8_lod1.glb` / `_lod2.glb` | 280 KB / 140 KB |
| `imposter.png` | 23 KB |
| Packed textures (normal / AO+ORM / albedo) | 4.7 / 3.1 / 2.4 MB |
| `game/assets/aircraft/fw190-a8/` total (masters + extracted copies) | **31 MB** |

This is in line with the P-51D (33 MB directory, 11 MB LOD0 GLB) and the
Bf 109 (24 MB, 12 MB). The LOD0 GLB plus the `aircraft.json`/`aero.csv` data is
the shipped aircraft cost; the `.blend` master is not shipped.

## Sources

- Focke-Wulf *Flugleistungen Normaljäger Fw 190 A-8*, 25 Oct 1944, and the
  *Flugbericht* Fw 190 A-8/733705 Nr. 3, Langenhagen, 20 Mar 1945 — via
  <https://www.wwiiaircraftperformance.org/fw190/fw190a8.html>.
- Focke-Wulf climb and level-speed sheets (same page); Focke-Wulf Technical
  description No. 284, 30 Nov 1944 (C3 / Erhöhte Notleistung).
- Wikipedia, *Focke-Wulf Fw 190* — geometry, weights, BMW 801 D-2 ratings.
- IL-2 Sturmovik Fw 190 A-8 data — secondary climb/turn cross-check.
- `docs/art/aircraft-references.md` — drawing provenance (US War Department FM 30-30,
  April 1943, public domain).

## Known gaps

- One power curve cannot represent the 1.32 ata climb, 1.42 ata combat and 1.58/1.65
  ata emergency ratings; the C3 increase is not modelled.
- Constant propeller efficiency and a static-thrust cap; no CT/CP map or blade element.
- The effective Oswald efficiency (0.65) and the separation-drag rise are estimates
  tuned to the published climb; the induced-drag level is therefore uncertain.
- No Mach compressibility model in the table yet (critical Mach ≈ 0.75–0.8).
- Inertia values are estimates, not measured.
- The 2D cockpit panel has no German-unit variant (see Cockpit above).

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (take-off, recoil) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.3 m | BMW 801 VDM 4-blade |
| Propeller inertia | 21 kg\u00b2 | estimate (4-blade + spinner) |
| Rotation (torque) | none | torque off — with the new gear contact the 1,700 PS torque rolls the Fw 190 (2.45 m/s at 10 s vs 32.6 m/s with the new effects off); the gyro was slightly helping, so both are off (rotation none). Needs a pilot model (spec 0013) to keep the torque. |
| cnAileronPerRad | \u22120.015 | adverse yaw, estimate |
| clRudderPerRad | 0.012 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.31 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| MG 131 | 0.036 kg, gas 1.37 | MG 131 13 mm \u2248 0.034\u20130.038 kg; gas 1 + 1.5\u00b7charge/mass |
| MG 151/20 | 0.092 kg, gas 1.41 | MG 151/20 M-Geschoss \u2248 0.092 kg; gas 1 + 1.5\u00b7charge/mass |

Recoil while all guns fire at 160 m/s: **\u2248 1.25 m/s\u00b2** (6 guns, 5.5 kN avg).
Take-off **878 m** (24 s, 68.3 m/s) with the new effects on; **1154 m** (27 s, 75.7 m/s)
with the new effects off (main, new gear). The ground effect + propwash shorten the run;
the torque is off (see Rotation above).

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `454.8 km/h`) | `max|p| = 0.0456 °/s`, `max|phi| = 0.846°`, `max|beta| = 0.017°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `483.2 km/h`) | Dutch roll `ζ_d = 0.228` (`ζ_d·ω_nd = 1.334 rad/s`), short period `ζ_sp = 0.432` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.28°`, `p_p2p = 0.35 °/s`, `q_p2p = 0.05 °/s` (`4.0G`: `|β_max| = 0.28°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `62.9 / 98.4 / 115.3 / 115.6 °/s` (`700 km/h` = `115.6 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `1.4°` (`13.6°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 5.6/4.5 °/s`, spin `max|r| = 67.6 °/s`, recovery loss `231.5 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.342 m`, rollout `Δhdg = 1.01°`, flap+gear `maxUpVz = 2.84 m/s`, takeoff `906 m` (`tick 6308`, hash `B96C72ACA8A498A6`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Fin & Rudder Tip Pass (2026-12-27)

- Added `[[tip]]` in `art/aircraft/fw190-a8/gear.toml` to replace the flat-cut fin block and 28 mm drop behind the hinge with one continuous rounded outline (`validate_aircraft.py` OK: `63,894` tris LOD0, 0 missing nodes/warnings/failures; `check_fin_tip.py`: `28.0 / 27.4 / 26.3 mm` -> `2.4 / 2.4 / 0.8 mm` across LOD0/1/2; textures unchanged; takeoff golden `893 m`, tick `6117`, hash `73E7EA730A87CB96` OK).
