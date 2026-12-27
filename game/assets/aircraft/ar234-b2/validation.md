# Arado Ar 234 B-2 — validation

**Status:** tier B (AI-flown) data set. Model origin at a stated 26 % MAC (tier B has
no cockpit camera; lessons 6 and 18). Engine: two Junkers Jumo 004B-1 turbojets,
8.8 kN static each. Sources and licences are recorded in
[`docs/art/aircraft-references.md`](../../../docs/art/aircraft-references.md) and
[`docs/assets-and-licensing.md`](../../../docs/assets-and-licensing.md).

## 1. Drawing, licence and geometry

* **Drawing:** Joy Cohn, *Arado Ar 234 B 3-view* (Wikimedia Commons, 6 April 2008,
  SVG 1000 × 800), **CC BY-SA 4.0** — a recorded licence exception under the Bf 109
  K-4 / Fw 190 D-9 precedent (ADR-0010). No public-domain dimensioned B-2 three-view
  exists: the US War Department FM 30-30 / Navy BUAER 3 manual and its four
  supplements (April 1946) carry no Ar 234 sheet, and the Wikimedia category holds a
  CC BY-SA illustration plus four public-domain Greg Goebel silhouettes at ~30 px/m
  of the A/C/V prototypes. The model bundle ships **CC BY-SA 4.0**; the drawing is
  reference only and is not shipped.
* **Sheet:** six views (top, bottom, front, rear, two sides). The side is a level
  in-flight elevation (gear up); the plan is drawn nose-up and is rotated −90; the
  front is schematic and is reported only. Masks are flood fills of the drawing's
  own vector lines: **no typed `silhouette_polygon`**. Two documented clean rects
  remove non-airframe ink: the drawn under-nacelle bomb + rack (2.97 × 0.84 m) and
  the drawn extended nose wheel in the front view (0.94 × 0.47 m). Proof images:
  `build/blueprint/ar234-b2/ar234-b2-mask-on-source-{side,top,front}.png`.
* **IoU (honest masks):** side **0.948**, top **0.979**, front **0.772** (reported
  only; gear-down schematic). Both gate views pass 0.93.
* **Dimensions (published).** Span 14.41 m (47 ft 3 in; NASM object record prints
  14.44 m), length 12.64 m (41 ft 6 in), height 4.29 m (14 ft 1½ in) fin-top to
  ground on the tricycle gear, wing area 26.4 m², empty 5,200 kg, maximum take-off
  9,800 kg with RATO.
* **Airframe.** Fuselage 1.484 m wide over the wing (half-width windowed 3.6–7.0 m
  and 10.0–12.63 m; top windowed over the periscope 0.85–1.15 m, the antenna mast
  4.60–4.90 m and the fin 10.0–12.63 m; belly windowed over the nacelle 3.9–7.3 m
  and rear tail cone 9.5–12.63 m), terminating cleanly at sternpost `s = 11.976 m`.
  Shoulder double-taper wing (root LE `s = 4.25 m`, C¹ blended kink at `|x| = 4.18 m`,
  super-elliptical rounded tips `|x| = 6.80–7.205 m`), straight-tapered cruciform
  tailplane `±2.56 m` with elliptical tips, continuous watertight fin and full-height
  rudder (`z = −0.068..+2.358 m`, TE at `s = 12.640 m`) with rounded lower heel flush
  with the tail cone. Two nacelles on `±2.0 m` axes, intake bullet (Riedel starter
  cone) and exhaust cone. Geared LOD0 **50,653 tris**.

## 2. Model frame, gear and take-off stance

Tier-B origin at the real CoG: the exposed wing root LE is s 4.25 m and the taper
gives MAC 1.69 m, so a stated **26 % MAC** is s 5.05 m. The published 4.29 m height
puts the ground 1.86 m below the CoG; all three wheel bottoms sit on that line.

| Leg | Body x (m) | y (m) | z down (m) | spring N/m | braked |
| --- | ---: | ---: | ---: | ---: | --- |
| Main L/R | −0.95 | ±0.75 | 1.86 | 420 000 | yes |
| Nose (steerable, unbraked) | +3.15 | 0.0 | 1.86 | 200 000 | no |

`GearSupportTests` static-compression and `TakeoffPilot_RollsOnTheGround` pass
(the latter now allows a jet 20 s for its ~15 s spool; the 10 m/s assertion is
unchanged).

## 3. Weights

| State | Mass | Use |
| --- | ---: | --- |
| Empty | 5,200 kg | published |
| Internal fuel | 1,900 kg | estimate (range ~1,100–1,500 km with a bomb load) |
| Shipped sim mass | 7,100 kg | empty + fuel |
| Clean performance test mass | 8,000 kg | stated normal clean load for the published anchors |
| Max take-off | 9,800 kg | published (with RATO) |

## 4. Measured vs published

Measured from the data model with `tools/gen_ar234_aero.py` coefficients
(`CD0 = 0.0185`, `e = 0.80`, `CLmax ≈ 1.48`, all estimates) using the S3 jet thrust
at full rpm. `Ar234DataTests` regression-locks these bands.

| Quantity | Condition (mass) | Published | Measured | Δ | Gate |
| --- | --- | ---: | ---: | ---: | --- |
| Max level speed | 6,000 m, 8,000 kg clean | 742 km/h | **741.1 km/h** | −0.1 % | ±3 % ✅ |
| Max level speed | sea level, 8,000 kg | — | 718 km/h | — | reported |
| Initial climb | sea level, 119 m/s, 8,000 kg | 13 m/s | **13.5 m/s** | +3.9 % | ±5 % ✅ |
| Climb | 6,000 m, 130 m/s, 8,000 kg | 6.3 m/s | 7.0 m/s | +11.1 % | reported (IL-2 sim figure) |
| Clean stall | sea level, 8,000 kg | ~200 km/h (landing) | **206.2 km/h** | +3.1 % | ±5 % ✅ (clean vs flaps note) |
| Service ceiling | 0.5 m/s climb, 8,000 kg | 10,000 m | ~11,650 m | +16.5 % | reported gap (see §5) |
| Lift-limited turn | sea level, 270 km/h, 8,000 kg | (22.4 s, IL-2) | 34.5 s | — | noted |

The published **~200 km/h** is a flaps-down landing/touchdown figure; the clean
stall is expected a few percent higher, which is what the model gives. The IL-2
**22.4 s** turn at 270 km/h would need n ≈ 2.7, beyond the clean CLmax at that
speed, so the model's 34.5 s lift-limited turn is the physical limit at 1.48 CLmax;
the 22.4 s figure is not achievable with this wing at that speed (noted, not a
regression).

## 5. Jet model comparison (S3)

The pre-S3 `JetEngineModel` used **σ¹** (mass flow ∝ density), a **1 − 0.5 M** ram
slope and a **0.1/s** throttle-rate flame-out limit. Per the orchestrator's S3
review, three per-engine data parameters were added (defaults **1.0 / 0.5 / 0.1**,
so an absent key is byte-identical and the existing jet fixture tests are unchanged):

* `jetThrustAltitudeExponent` — the Ar 234 uses **0.70**, the low end of the
  measured 0.7–0.8 turbojet range.
* `jetRamThrustSlope` — left at the first-order **0.5** (a Mach 0.65 cruise loses
  ~32 % of static thrust to ram; the Me 262 task should revisit a second-order
  curve).
* `jetFlameoutThrottleRatePerSec` — the Ar 234 uses **0.5/s** so the game's normal
  keyboard ramp (0.35/s, `_throttle += delta * 0.35 * PhysicsDt`) does not flame
  out; a slam still does. `Ar234DataTests.KeyboardThrottleRamp_DoesNotFlameOut`
  and `FastThrottleBelowStallRpm_StillFlamesOutAtTheDataLimit` prove both.

Speed vs altitude, 8,000 kg, full rpm (the S3 model, not the aero table alone):

| Altitude | σ¹ (pre-S3 default) | σ^0.70 (Ar 234 data) | Published |
| --- | ---: | ---: | ---: |
| Sea level | 718 km/h | 718 km/h | — |
| 3,000 m | 703 | 733 | — |
| 6,000 m | 673 | 741 | **742** |
| 9,000 m | (thrust-starved) | 732 | — |
| 10,000 m | — | 721 | ceiling 10,000 m |
| 0.5 m/s ceiling | 9,090 m | 11,650 m | 10,000 m |

**Conclusion.** σ¹ is clearly too pessimistic (673 km/h at 6,000 m, a 9.1 km
ceiling); σ^0.70 fits the 6,000 m speed (−0.1 %) and the sea-level climb (+3.9 %).
The modelled ceiling is still ~1,650 m too high: the real Jumo 004B lost more
thrust near its altitude limit (compressor/nozzle limits) than a single σ^k fit
captures. This is recorded as a known gap; a two-point (6 km speed + 10 km ceiling)
fit or a Mach/altitude table should replace the single exponent when the Me 262
data lands. The ram slope 0.5 is retained and also flagged for that pass.

## 6. Take-off

`--takeoff-test --aircraft ar234-b2 --start-location airfield`, tricycle harness,
7,100 kg, rotate 60 m/s, 13° target pitch, flaps 0:

| Event | Distance | Speed | Time |
| --- | ---: | ---: | ---: |
| Lift-off | 1,132 m | 63.1 m/s | ~42 s |
| 15 m AGL | **1,302 m** | 66.7 m/s | 45 s |

Finish tick 10,842, state hash `311F34BFFDD72841`, max bank 6.73°, heading error
2.77°. The run is long because the Jumo 004 spools idle→full in ~15 s and the
scripted pilot ramps the throttle from 50 % over 4 s; the aircraft accelerates
slowly (the brief's expected jet behaviour). The commonly published **~700 m**
take-off run is the **RATO-assisted** figure: 2 × Walter 109-500 (9.8 kN extra)
lifts thrust/weight from ~0.25 to ~0.33, which is the 700 m case. The sim models
**no RATO** (the brief makes the pods optional), so 1,302 m to 15 m is the no-RATO
run and is consistent with the ~1,200 m physics estimate; it is reported, not
gated against the RATO figure. Adding the Walter pods would need an S5/S3 boost
model.

## 7. One-engine-out

`Ar234DataTests.OneEngineOut_RemainsFiniteWithBoundedDrift`: one Jumo 004 feathered
at 2,000 m / 140 m/s with a −0.16 rudder trim stays finite and within a 900 m
altitude band for 20 s; it settles into a shallow descent. The asymmetric thrust
(yaw arm 2.0 m) needs a small rudder trim, which the test applies.

## 8. Weapons and loadout

The chosen airframe is the surviving NASM B-2 (W.Nr. 140312), flown by 8./9. KG 76 in
1945. It is a bomber fit with **no defensive guns**: most Ar 234 B-2s did not carry
the two rearward-firing MG 151/20 (that was a field modification on some aircraft),
and 140312 has none, so `weapons` is empty and there is no `gunners.json` (the S2
gunner system is not used). This is stated rather than silently omitted.

Bomb loads in `loadouts.json`:

| Loadout | Stores | Release | Note |
| --- | --- | --- | --- |
| `3xsc500` | 3 × SC 500 | salvo | one under each nacelle + one on the semi-recessed centreline station (standard KG 76 bomber load) |
| `2xsc500` | 2 × SC 500 | pairs | under the nacelles only |

Stations are body-frame estimates matching the drawing's under-nacelle bomb/rack and
the bottom-plan centreline cradle; the airframe model is the bare aircraft and the
bombs are S5 `StoreVisual` objects, so the LOD0 silhouette is unchanged. With the
three-bomb load (8,600 kg) and the S5 attached drag (3 × 0.32 × 0.1735 m²), the
6,000 m speed is **~643 km/h** — the published 692 km/h with bombs is −7 % away,
but its exact load and mass are unspecified and the clean 742 km/h anchor is the
gated figure. The SC 1000 single-bomb option is not in `stores.json` yet (no
`sc-1000` store exists); the brief's SC 500 × 3 option is used.

## 9. Sources and known gaps

* **Speed / ceiling / climb:** [Wikipedia, *Arado Ar 234 Blitz*, Specifications
  (Ar 234B-2)](https://en.wikipedia.org/wiki/Arado_Ar_234_Blitz) (742 km/h at
  6,000 m, 13 m/s, 10,000 m), citing Green, *Aircraft of the Third Reich* vol. 1;
  [IL-2 Sturmovik museum, Ar 234 B-2](https://il2sturmovik.com/museum/bombers/ar-234-b-2/)
  (692 km/h with bombs at 6,000 m, 14.3 m/s SL / 6.3 m/s at 6,000 m, 22.4 s turn)
  as a secondary comparison. The IL-2 figures are a simulator's, not a primary
  test report.
* **With-bombs speed.** 692 km/h at 6,000 m is quoted with a bomb load; the
  airframe aero table gives 734.5 km/h at 8,600 kg *without* external-store drag,
  and ~643 km/h with the three SC 500 attached drag. The clean figure is the
  hard-gated one.
* **Ceiling** is over-predicted by ~1,650 m (§5); the single σ^k fit is the cause.
* **Turn** 34.5 s vs the IL-2 22.4 s (lift-limited at 270 km/h; see §4).
* **RATO** not modelled; the no-RATO take-off run is reported.
* Coefficients `CD0`, `e`, `CLmax`, the static margin and the inertias are
  estimates shaped to the anchors, marked as such above.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `584.7 km/h`) | `max|p| = 0.0000 °/s`, `max|phi| = 0.000°`, `max|beta| = 0.000°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `621.2 km/h`) | Dutch roll `ζ_d = 0.233` (`ζ_d·ω_nd = 0.679 rad/s`), short period `ζ_sp = 0.484` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.31°`, `p_p2p = 0.28 °/s`, `q_p2p = 0.06 °/s` (`4.0G`: `|β_max| = 0.38°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `23.5 / 33.9 / 39.3 / 38.7 °/s` (`700 km/h` = `38.7 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`13.0°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 0.2/0.0 °/s`, spin `max|r| = 10.1 °/s`, recovery loss `166.0 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.00°`, flap+gear `maxUpVz = 0.75 m/s`, takeoff `1292 m` (`tick 10805`, hash `6D02376FD891D070`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Spec 0138 Shape & Tail Rework

Rebuilt aft tail cone, fin/rudder, and wing/tailplane planform in `tools/blender/build_ar234_b2.py` and `build_ar234_b2_skin.py` while keeping `s <= 9.0 m` (`Y >= −3.95 m`) bit-identical for cockpit and nose-gear compatibility:

* **P0 tail/rudder notch & P1 blunt tail end fixed:** Replaced the blunt `40 cm` aft fuselage cap and stepped rudder cut-out with a continuous sternpost (`s = 11.976 m`) and full-height watertight rudder (`z = −0.068..+2.358 m`, TE `s = 12.640 m`) whose rounded lower heel sits flush with the smoothed aft belly. Fin-tip continuity passes at `2.7 / 2.6 / 2.5 mm` across LOD0 / LOD1 / LOD2 (`check_fin_tip.py`), and `build_ar234_b2_skin.py` paints continuous RLM 76 mottling across the lower fin/rudder transition without seams.
* **P1 polygonal wingtips fixed:** Replaced pixel-extracted wing/tailplane outlines with analytic C¹-blended double-taper profiles and cosine-clustered super-elliptical wingtips / elliptical tailplane tips (`measure_planform.py`: span `14.41 m`, length `12.64 m`, area `26.9 m²` (`+1.9%` of `26.4 m²`), ripple improved from `LE 3.3 / TE 4.4 cm` to `LE 2.1 / TE 2.3 cm`).
* **Blueprint, gear, hit volumes & golden verified:** `blueprint_score.py` side `0.948` / top `0.979` / front `0.772`; `audit_gear.py PASS` (`poke=0`, `hollow_cm2=0`, `clash_door=5`, `contact_mm=0.3`); `damage.json` worst panel coverage `99%` (`TailplaneR/L` inboard flush at `|y| = 0.148 m` to cover the cruciform tailplane root up to the fin); `check_takeoffs.py --only ar234-b2` bit-identical (`1186 m`, tick `10858`, hash `BBA0EE7CC9A1D872`).
* **Spec 0136 glass-nose note audited:** Published overall length (`12.64 m`) and silhouette match (`side IoU 0.948`, `top IoU 0.979`). The note that the lower blown Perspex nose bowl extends aft to `Y = 3.60 m` (`s = 1.45 m`) vs the 3-view/NASM frame reflects the cockpit cabin bulkhead (`CABIN_TUB_END_Y = 3.620 m`, `AircraftVisual.CockpitView.cs` exterior-hide threshold `maxZ < −3.60f`) and nose-gear bay (`wheelbase 3.683 m`), so forward fuselage glazing was preserved unchanged.
