# Avro Lancaster B.I — flight-model data and validation

**Type:** `lancaster-b1` (tier B, AI-flown heavy bomber).
**Frame:** body `+X` forward, `+Y` right, `+Z` down, origin at the sim CoG
(Blender `+Y` nose, `+Z` up, origin at the CoG). Engine, gear, turret and body
stations are derived from the drawing in that frame; the origin is at a stated
30 % MAC (see `docs/art/aircraft-references.md`).

## Variant and geometry

| Item | Value | Source / status |
| --- | --- | --- |
| Variant | Lancaster B.I, four Merlin XX/22/24 | — |
| Wing span | 31.09 m (102 ft 0 in) | published |
| Length | 21.18 m (69 ft 6 in) | published |
| Wing area | 120.5 m² (1,297 ft² gross) | published; the drawing's net area is 111.9 m² (1,205 ft²) |
| Mean chord | 3.88 m (3.765 m geometric MAC) | computed from the traced plan |
| Aspect ratio | 8.02 | computed |
| Airfoil | NACA 23018 root → 23012 tip | published |
| Empty weight | 16,738 kg (36,900 lb) | published |
| Test / gross mass | 29,484 kg (65,000 lb) | published gross; `emptyMassKg` + `fuelMassKg` |
| Maximum take-off | 30,844 kg (68,000 lb); 31,751 kg (70,000 lb) overload | published |
| Engines | 4 × Rolls-Royce Merlin 24, 1,610 hp take-off | published; `engines[]` |
| Propellers | 3-blade de Havilland Hydromatic, 3.96 m (13 ft 0 in) | published |
| Turbo/supercharger | two-speed, single-stage; the curve's break at 4,500 m is the FS change | estimate |
| Gear | taildragger; main legs under the inner nacelles at s 6.75, tail wheel at s 17.75 | drawing |
| Turrets | FN5 nose, FN50 mid-upper, FN20 tail (Nash & Thompson) | published; no pilot-fired guns |

## Measured vs published

All figures at 29,484 kg unless noted. Model values are the `LancasterB1DataTests`
helpers (equilibrium speed, excess-power climb, stall from the aero table).

| Quantity | Published | Model | Δ | Status |
| --- | ---: | ---: | ---: | --- |
| Max speed at 3,505 m (11,500 ft) | 462 km/h (287 mph) | 458 km/h (284.6 mph) | −0.8 % | within ±3 % |
| Max speed at 4,572 m (15,000 ft) | 443 km/h (275 mph) | 453 km/h (281.5 mph) | +2.4 % | reported |
| Max speed at 5,913 m (19,400 ft) | 419 km/h (260 mph) | 419 km/h (260.5 mph) | +0.2 % | reported |
| Climb at 2,804 m (9,200 ft), 90 m/s | 3.66 m/s (720 ft/min at 63,000 lb; 3.55 at 65,000 lb) | 3.67 m/s | +3.4 % | within ±5 % |
| Clean stall, 29,484 kg | 169 km/h (105 mph at 65,000 lb) | 168 km/h | −0.6 % | within ±5 % |
| Service ceiling | 7,010 m (23,000 ft) | ≈6,900 m | −1.6 % | reported |
| Cruise at 4,572 m | 322 km/h (200 mph) | not fixed by the sim (no cruise power detent) | — | gap |
| Take-off to 50 ft | 1,420 m (1,550 yd) at mean weight (~60,000 lb) | 1,218 m to 15 m AGL at 65,000 lb (harness) | — | see below |
| Three-point stance | not published as an angle | 4.4° nose-high (design); 3.0–6.5° band in `LancasterB1_SettlesOnItsGearNoseUp` | — | stated |

Sources: late-B.I speed/ceiling/stall figures from the Lancaster Archive
(`lanc_dims_weight.htm`, quoting the production performance data) and the
A&AEE Lancaster I climb/level-speed report (JB127, wwiiaircraftperformance.org);
720 ft/min at 63,000 lb / 9,200 ft from the published summary; take-off to
50 ft 1,420 m at mean weight from the same archive page.

## The power curve is a compromise

The sim has one engine curve and no separate take-off / climb / combat ratings.
The table above is matched with a curve that gives **1,200 hp at sea level**
falling to 1,080 hp at 3,500 m and 900 hp at 5,900 m, i.e. a **max-continuous
class** curve rather than the 1,610 hp take-off rating. Consequences:

- The static thrust cap (`maxStaticThrustN` 24,000 N per engine) is an estimate
  from momentum theory for a 3.96 m prop at take-off power (the ideal actuator
  disc gives ~35 kN; 24 kN is a 0.7 factor). It sets the take-off run; the
  cruise/climb numbers use the power curve, so the two do not fight.
- The 1,610 hp take-off rating is not modelled as a separate power mode; the
  take-off run is therefore a thrust-cap calibration, not a power validation.
- The published sea-level speed (245 mph) is an early B.I figure at a different
  rating; the model's 273 mph at sea level follows the late-B.I curve and is not
  used as a gate.

## Aero table

`tools/gen_lancaster_b1_aero.py` writes `aero.csv` (α −10…30°). `CL(α)` is
linear at 4.55/rad to 15°, then blends to a flat-plate value; `CD(α)` is
`CD0 + CL²/(πeAR)` plus a post-stall rise; `Cm(α)` is linear with a −0.55/rad
static margin. **Estimated:** `CD0` 0.018, `e` 0.70, `CLmax` 1.80, the inertia
(380/950/1,050 t·m²) and the tail-volume coefficients. `e` was tuned down from
0.80 to 0.70 to fit the published climb without breaking the top speed (the
induced-drag term matters at the climb CL of 0.64; playbook lesson 9).

## Engines, asymmetric thrust and feathering

`engines[]` order is `left-inner`, `right-inner`, `left-outer`, `right-outer`;
the visual contract nodes are `PropellerL1/R1/L2/R2` in the same order. Positions
are the drawing's nacelle axes and spinner stations in the CoG frame. Inner
engines rotate clockwise seen from behind, outer counter-clockwise (the
Lancaster's handed Merlins). One engine feathered and two engines out on the
same side are covered by `LancasterB1DataTests` (bounded, finite, no claim of a
two-engine ceiling). Windmilling/feather drag coefficients are the ADR-0012
estimates.

## Gear, stance and takeoff

- Main contacts `[+0.44, ±3.50, +2.54]` in sim body axes (x forward, y right,
  z down), tail `[−10.56, 0, +1.70]`. Main legs 420 kN/m, 0.50 m travel;
  tail 150 kN/m, 0.35 m. Static compression 0.33 m main / 0.08 m tail, inside
  the `GearSupportTests` 75 % limit.
- Three-point stance: the main contact is 2.54 m below the datum at s 6.75 and
  the tail 1.70 m at s 17.75 (wheelbase 11.0 m), so the airframe sits
  `atan(0.84 / 11.0) = 4.4°` nose-high. No published three-point angle was
  found; the value is computed from the model gear and checked by
  `LancasterB1_SettlesOnItsGearNoseUp` (3.0–6.5°).
- `--takeoff-test --aircraft lancaster-b1`: **success at 1,218 m (31 s,
  63.2 m/s)** with `takeoff.rotateSpeedMs` 51.8 m/s (1.15 × the 45 m/s
  take-off-flap stall). Published 1,420 m to 50 ft at mean weight; the model's
  test mass is 65,000 lb and the harness measures 15 m AGL, so the shorter run
  is partly the different criterion and partly the conservative static-thrust
  model used by the other types.

## Weapons

None in column 6: the Lancaster has no pilot-fired guns (all ten .303 are in
the FN5/FN50/FN20 turrets) and the bomb load is S5. `weapons` stays empty; the
data test asserts it, so column 6 does not silently gain a fixed gun.

## Known gaps

- One power curve (max-continuous class); the 1,610 hp take-off rating and the
  FS/MF gear change are folded into a single altitude curve.
- No separate cruise power detent; cruise speed is quoted, not regressed.
- The static-thrust cap is an estimate; take-off distance is sensitive to it.
- No turrets/gunners (S2) and no bombs (S5), so the mass includes a fuel/load
  ballast rather than an actual bomb load.
- Propeller maps, P-factor and slipstream are out of scope (ADR-0012).

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `351.1 km/h`) | `max|p| = 0.0031 °/s`, `max|phi| = 0.178°`, `max|beta| = 0.003°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `373.1 km/h`) | Dutch roll `ζ_d = 0.245` (`ζ_d·ω_nd = 0.582 rad/s`), short period `ζ_sp = 0.549` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`1.8 G` / `1.9 G` coord, `1.8 G` uncoord) | `3G` coord `|β_max| = 0.53°`, `p_p2p = 0.37 °/s`, `q_p2p = 0.06 °/s` (`1.9G`: `|β_max| = 0.53°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `13.7 / 17.2 / 15.5 / 13.1 °/s` (`700 km/h` = `13.1 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.5°` (`12.5°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 0.6/0.0 °/s`, spin `max|r| = 14.8 °/s`, recovery loss `114.6 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.07°`, flap+gear `maxUpVz = 0.65 m/s`, takeoff `1179 m` (`tick 7587`, hash `F3D8D137F954C83A`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Spec 0101 Non-Pilot Crew Stations & Turrets (ADR-0052)

- **Playable `CrewManifest` (`crew.json` + `gunners.json` + `bombing.json`):** 5 playable stations (`pilot`, `bombardier`, `nose`, `mid_upper`, `tail`) with dual-role `crewMemberId = "air_bomber"` linking `bombardier` (prone nose blister, RAF Mk XIV / SABS Mk II) and `nose` (FN.5 overhead cupola).
- **Mid-1944 `R5868` Defensive Turrets (`gunners.json`):**
  - `nose` (Frazer-Nash FN.5, 2× `.303 Browning Mk II`, `1,150 rpm`, `1,000 rpg` / `2,000` total, `[-95, 95]` az, `[-45, 60]` el, `45/40°/s`, `computingSight = false` Mk II/IIIA reflector, aft-high fairing cutout).
  - `mid_upper` (Frazer-Nash FN.50, 2× `.303`, `1,150 rpm`, `1,000 rpg` / `2,000` total, `[-180, 180]` az, `[0, 85]` el, `40/35°/s`, `computingSight = false`, `startAzimuthDeg = 180`, 36-point `profileCamMinElDeg` elevation lift cam + twin oval fin `[-0.673, ±0.730, -0.116]` `12°`, forward cockpit `[1.000, 0.0, -0.011]` `12°`, and downward fuselage cutouts).
  - `tail` (Frazer-Nash FN.20, 4× `.303`, `1,150 rpm`, `2,500 rpg` / `10,000` total, `[90, 270]` az, `[-45, 60]` el, `35/35°/s`, `computingSight = false` Mk III reflector, tailplane edge cutouts).
- **3D Assets:**
  - `lancaster-b1_stations.glb` (`tools/blender/build_lancaster_b1_stations.py`, Protected ADR-0015): `19,492` tris, `991.4 KB` (`<= 4.5 MB`), 4 hero interior stations (FN.5, FN.50 w/ mechanical interrupter cam rim, FN.20 w/ removed central night-ops viewing slot & curved steel servo ammo tracks, unobstructed prone Mk XIV/SABS nose blister); `check_crew_stations.py` **0 missing nodes, 0 raycast obstructions**.
  - Exterior `lancaster-b1_lod0/1/2.glb` (`56,673` tris LOD0, `10,254` in gear/wells): articulated `ExteriorTurretYaw/Pitch_{nose,mid_upper,tail}` and `ExteriorHideCap_{nose,mid_upper,tail,bombardier}` preserving exact 4K airframe UV atlas and unstretched bounds (`31.08 × 21.17 × 4.21 m` gear-up).

## Spec 0138 Bomber Shape Review & Spec 0136 Inner-Nacelle Gear Rework

- **Root cause (`art/aircraft/lancaster-b1/blueprint.json`):** The FM 30-30 April 1943 recognition card's side view had been scaled to `views.side.span_m = 5.21 m` (confusing three-point gear-down height with clean gear-up height), over-stretching the fuselage spine, greenhouse canopy, mid-upper turret, and twin oval fins by ~20–27% vertically. Setting `views.side.span_m = 4.40 m` matches the card's own unstretched front silhouette (`4.405 m`) and independent 3-view drawings (`4.30 m`).
- **Exterior shape fixes (`tools/blender/build_lancaster_b1.py`, `build_lancaster_b1_skin.py`):**
  - **Twin oval fins & rudders:** Lowered fin tops `1.15 m` (`+3.73 -> +2.58 m`) into true unstretched 17-station Avro Lancaster super-ovals (`Z = -0.98..+2.58 m`, height `3.56 m` vs `3.54 m` front drawing; `RUDDER_HINGE_S = 18.62 m`) with rounded top and bottom tips, zero hinge notch, and synced Type C fin flashes / antenna wires.
  - **Canopy, spine, and turrets:** Lowered dorsal spine (`+1.51 -> +1.33 m`), stepped multi-pane greenhouse canopy (`+1.815 -> +1.640 m`, `-0.175 m`), FN.50 mid-upper turret (`+2.46 -> +1.86 m` with streamlined base fairing), and rear spine / FN.20 tail turret (`+1.15 -> +0.76 m`).
  - **Rounded bomb-aimer nose:** Replaced the old square wall at `s = 0.95` and loose floating glass sphere with a continuous tangent-matched `NoseLowerFairing` (`s = 1.46..0.55`), rounded upper cheek bevel around the FN.5 nose turret + iconic central teardrop aft fairing, flush side bomb-aimer windows, and flush blown Perspex hemisphere `BombAimerBlister` (`s = 0.55..0.02`) with inset oval `BombAimerOpticalPane`.
  - **Deepened inboard nacelles & native bay doors (Spec 0136):** Deepened `NacelleL1/R1` (`Z_bot = -1.45 m`, canoe aft fairing to `s = 10.26 m`) so the retracted `1.60 m` main tyre stows inside the real nacelle skin, replacing 70 manual bulged door/fairing plates in `gear.toml` with 2 native skin-cut clamshell doors (`GearDoorIn`, `GearDoorOut`, `open = 76°`).
- **Cockpit & crew station refit (`build_lancaster_b1_cockpit.py`, `build_lancaster_b1_stations.py`, `cockpit_geometry.toml`, `gunners/crew/bombing.json`, and 3 eye-datum rows):** Shifted cockpit & pilot eye datum `-0.175 m` (`Z = 1.620 -> 1.445 m`) in lockstep with the lowered canopy; aligned `nose`/`mid_upper`/`bombardier` pivots and added tight symmetric inner-propeller fire-interrupter cones on `mid_upper`.
- **Verified metrics:**
  - `measure_planform.py`: `span 31.09, length 21.16, area 118.6 (-1.6%), sweep 4.9, tail 10.28, ripple LE 2.4 TE 2.4 L/R 2.5 cm`.
  - `blueprint_score.py` (FM 30-30 corrected `views.side.span_m = 4.40`): `side IoU 0.875` (`21.17×4.21` vs `21.18×4.40`; FM 30-30 side card has compressed fuselage depth and a scan tear across the wing root), `top IoU 0.952`, `front IoU 0.840` (up from `0.827`, mean `16.6 cm`).
  - `overlay_drawing.py` (independent 3-view, measure-only): `front` blue excess `2.79 -> 1.52 m²`, `mk1_level_side` blue `4.83 -> 1.20 m²` (`0.806 -> 0.828`), `mk2_level_side` blue `4.81 -> 1.21 m²` (`0.841 -> 0.861`).
  - `audit_gear.py`: **PASS** (`poke=0, side=0, clash_wheel=0, clash_leg=0, clash_door=0, bay_out=0, bay_top_cm2=0 [was 97], hollow_cm2=0, open_cm2=0, contact_mm=0.2`).
  - `check_cockpit_geometry.py --strict-controls`: **ALL 8 PASS** (`glazing_fit 4.50 mm`, `frames_hug_glass 8.66 mm`, `skin_penetration 0`, `0` authored-part defects, `0` free bar ends, `131` cards / `0` problems).
  - `check_airframe_skin.py`: `ok` (`0` patches > 80 cm²); `check_normal_maps.py`: `ok` (exterior `+1.00` + all 7 cockpit maps `+0.99..+1.00`); `aircraft_texture_import.py --check`: `0` wrong.
  - `check_gun_placement` / `check_gun_arcs` (`nose 0/840`, `mid_upper 0/1263`, `tail 0/810`) / `check_station_arcs` (`0%` blocked across all 3 turrets) / `check_crew_stations`: all OK.
  - `build_hit_volumes.py`: `worst 99%` (`body 0.88`); `check_takeoffs.py --only lancaster-b1`: `1175 m, tick 7727, hash 936CE21B320C1F3D OK` (bit-identical).
