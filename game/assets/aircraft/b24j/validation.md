# B-24J flight-model validation

The exterior represents Consolidated-built B-24J-155-CO **44-40250**, RN-O,
703rd BS / 445th BG, Tibenham, December 1944. The operating weights below are
type references, not a reconstruction of that aircraft's individual loading.

## Data and assumptions

- [AN 01-5E-3 general arrangement, p. ix](../../../../docs/art/reference/b24j/b24j-AN01-5E-3.png):
  110 ft span, 1,048 ft² wing, 14 ft mean aerodynamic chord, 11 ft 7 in props.
  Published overall dimensions are 33.53 × 20.47 × 5.49 m
  ([WRG dimensions](https://www.warbirdsresourcegroup.org/URG/b24liberator_specifications.html)).
  Engine stations and wheel contacts use the drawing. The datum is 7.85 m aft of
  the nose, using the 29.8% MAC loading of [B-24D 40-696](https://www.wwiiaircraftperformance.org/B-24/B-24D_40-696_PHQ-M-19-1401-A.pdf)
  as a proxy, not a measured CG for 44-40250.
- [RAF AP 1746A Liberator VI data sheet](https://www.wwiiaircraftperformance.org/B-24/Liberator_VI_Data_Sheet.pdf):
  39,500 lb operating light (17,917 kg, used as the model's empty mass),
  1,960 US gal fuel (5,340 kg at 0.72 kg/L), and four 1,200 hp radials rated
  to 25,000 ft. One existing supercharger range models the continuously
  regulated turbo plateau; above 7,620 m the model drops power with density.
  The normal climb source and takeoff trial use different settings.
- [A&AEE report 769(c), fourth part, EW.126](https://www.wwiiaircraftperformance.org/B-24/Liberator_VI_EW126_Handling.pdf):
  exact R-1830-65 fit; takeoff at 2,700 rpm, 52 inHg and 15° flaps. The
  release limits of 300 s and 1,500 m are game assumptions, not clearance for
  the real aircraft. The harness rotates at 48.3 m/s with an 8° pitch target
  and 0.375 flap command. Gear springs, control derivatives, mass inertias,
  propulsive efficiency and polar coefficients are engineering estimates.

## Measured comparisons

`dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~B24j --logger 'console;verbosity=detailed'`
uses the game aero table and turbo gearbox. Speed and climb are steady
force/excess-power calculations at the stated weight, not instrument readings
from an in-game climb. The two failure cases use the 240 Hz integrator.

| Metric and condition | Model | Published comparison | Gate |
|---|---:|---|---|
| Clean level TAS, 59,100 lb, 23,000 ft | 470.6 km/h | 291 mph (468.3 km/h), [AAF B-24G 42-78095](https://www.wwiiaircraftperformance.org/B-24/B-24.html), 1,255 bhp/engine | +0.5%, within ±3% **against a variant proxy** |
| Clean level TAS, 59,100 lb, 25,000 ft | 478.7 km/h | No weight-matched B-24J point; [WRG](https://www.warbirdsresourcegroup.org/URG/b24liberator_specifications.html) quotes 290 mph, with no speed-test weight or altitude | Estimate at the rated altitude |
| Initial climb at 150 mph TAS, gills open, 65,000 lb | 4.55 m/s | 900 ft/min (4.57 m/s), [WRG B-24J](https://www.warbirdsresourcegroup.org/URG/b24liberator_specifications.html); its 65,000 lb loaded mass is assumed for the separate climb figure | −0.5%, within ±5% **at assumed weight** |
| Clean power-off stall estimate, 59,100 lb, sea level | 185.5 km/h | No matched clean, power-off B-24J/VI point located. The AAF B-24D report flags some stall runs without recording a speed; EW.126 ground-run speeds are not stall speeds. | **±5% unverified** |

At 21,217 kg, 1,500 m initially and 77 m/s, a 20 s closed-loop run with the
port outer propeller feathered lost at most 10.4 m, with 1.2° heading error,
1.3° bank and 85.4 m/s final speed. Feathering both port engines yielded
17.1 m, 1.9°, 1.3° and 79.2 m/s, respectively. Neither run saturated the
rudder. These are controllability checks with a scripted pilot; they do not
establish a service ceiling, minimum control speed, or an engine-out takeoff.

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft b24j --theatre normandy-1944 --start-location airfield`
at the shipped starting mass (23,257 kg, about 51,273 lb) lifted off at
**706 m, 53.2 m/s** and finished at **1,147 m, 33 s, 60.9 m/s**. Maximum
bank was 1.71°, maximum heading error 0.45°; tick 8040, hash
`E66EA05EBCE8BDCE`. This is not a matched takeoff-distance validation:
EW.126 reports 1,180 yd ground roll and 1,730 yd to 50 ft at 60,000 lb
(1,550 yd and 2,630 yd at 65,000 lb), with no 51,273 lb run.

The ball-turret lift (`BallTurretLift`) and outward gear swing animate on the
exterior, while the simulation uses the three calibrated ground contacts.
Defensive armament and non-pilot crew stations follow ADR-0048 / Spec 0097:
`gunners.json`, `crew.json`, and `bombing.json` (`hasExteriorCutout: true`)
define the 10-man ETO crew across 7 non-pilot stations (6 defensive gun mounts
with `10 × .50 AN/M2` and AN 01-5E ammo loads 250–500 rpg, Consolidated A-6B
nose/tail, Martin 250CE-13 / A-3D upper turret with twin-fin occlusion,
retractable Sperry A-13 ball turret with `Sperry K-4` `computingSight: true`
and `BallTurretLift` stowage sync, staggered K-6 waist mounts, plus the
enclosed under-turret Norden M-9 bombardier nose). First-person 3D interiors
for all 7 non-pilot stations live in `model/b24j_stations.glb`.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `322.3 km/h`) | `max|p| = 0.0043 °/s`, `max|phi| = 0.225°`, `max|beta| = 0.004°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `342.4 km/h`) | Dutch roll `ζ_d = 0.245` (`ζ_d·ω_nd = 0.530 rad/s`), short period `ζ_sp = 0.600` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`1.9 G` / `2.0 G` coord, `1.9 G` uncoord) | `3G` coord `|β_max| = 0.63°`, `p_p2p = 0.71 °/s`, `q_p2p = 0.13 °/s` (`2.0G`: `|β_max| = 0.63°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `21.9 / 27.9 / 25.1 / 21.0 °/s` (`700 km/h` = `21.0 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`14.1°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 0.4/0.0 °/s`, spin `max|r| = 19.4 °/s`, recovery loss `115.8 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.03°`, flap+gear `maxUpVz = 1.52 m/s`, takeoff `1182 m` (`tick 8436`, hash `34D9E8E5DF6572FD`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
