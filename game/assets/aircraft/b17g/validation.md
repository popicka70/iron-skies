# B-17G Flying Fortress — validation

**Variant:** Boeing B-17G-30-BO, serial 42-31909 "Nine-O-Nine", 323rd Bomb
Squadron / 91st Bomb Group, 8th Air Force, June 1944, in its 1944 ETO
combat-modified **Cheyenne tail turret** and **staggered enclosed K-6 waist
window** configuration (ADR-0047 / Spec 0096, matching the exterior loft in
`tools/blender/build_b17g.py` and the 10 non-pilot stations in
`b17g_stations.glb`). Four Wright R-1820-97 Cyclones, Bendix Model D remote
chin turret (N-6A sight), Sperry A-1A upper turret (K-3 gyro sight), Sperry
A-2 ball turret (K-4 gyro sight), Cheyenne tail turret (N-8 sight), staggered
K-6 waist mounts, K-5 cheek and radio-room mounts, and Norden M-9 glazed nose,
no invasion stripes.

## Geometry and weights

| Item | Value | Source |
| --- | --- | --- |
| Span | 31.62 m (103 ft 9 in) | SAC 1949; T.O. 01-20EF-2 prints 103'-9.36" |
| Length | 22.78 m (74 ft 9 in) with the standard tail turret | T.O. 01-20EF-2 prints 74'-8.90"; the 74 ft 4 in figure is the later Cheyenne-tail length |
| Height (three-point) | 5.82 m (19 ft 1 in) to the fin top | SAC 1949; T.O. 01-20EF-2 prints 19'-1" |
| Wing area | 131.9 m² (1,420 ft²) | SAC 1949 |
| Aspect ratio | 7.58 | SAC 1949 |
| MAC | 4.51 m (177.5 in) | SAC 1949 |
| MAC leading edge / assumed normal CoG | s 5.07 m / s 6.20 m (25 % MAC) | T.O. 01-20EF-2; 25 % is an explicit assumption because the committed SAC extract does not include a weight-and-balance chart |
| Empty / fuel / test mass | 16,400 / 8,600 / 25,000 kg | published empty 36,135 lb; the 55,000 lb test weight is below the 67,860 lb SAC take-off weight |
| Maximum take-off | 29,710 kg (65,500 lb) | published |
| Engines | 4 × R-1820-97, 1,200 hp take-off, turbosupercharged | SAC 1949 |
| Propellers | Hamilton Standard 3-blade, 3.53 m (11 ft 7 in) | published |
| Three-point ground angle | 6.5° nose-high | B. Schiff, "Flying the Fort", AOPA Pilot, June 2012; EAA B-17 flight training manual |

## Performance

Published anchors are the USAF Air Materiel Command *Standard Aircraft
Characteristics: B-17G*, 27 April 1949 (67,860 lb take-off weight, 89.0 kn
power-off stall, 3,780 ft ground run, 630 ft/min initial climb) and the
contemporary 287 mph at 25,000 ft figure. The flight model is evaluated at
25,000 kg (55,116 lb), the test weight used by the data tests; the SAC weight
is quoted where the published figure is weight-specific.

| Quantity | Model | Published | Delta | Note |
| --- | --- | --- | --- | --- |
| Max level speed at 7,620 m (25,000 ft) | 458.3 km/h (284.8 mph) | 462 km/h (287 mph) | −0.8 % | within ±3 %; CD0 0.023 / e 0.82 are estimates fitted to this anchor |
| Initial climb at sea level, 25,000 kg, 90 m/s | 4.43 m/s (872 ft/min) | 630 ft/min (3.20 m/s) at 67,860 lb | +38 % at the lighter weight | at 30,780 kg the same model gives ≈3.2 m/s (630 ft/min); the weight scaling accounts for the difference |
| Power-off stall, 25,000 kg | 149.9 km/h | 89.0 kn (164.9 km/h) at 30,780 kg; 148.6 km/h scaled to 25,000 kg | +0.9 % | CLmax 1.75 is an estimate calibrated to the SAC stall |
| Take-off ground run, 25,000 kg | 1,178 m | 3,780 ft (1,152 m) at 30,780 kg | +2.3 % vs the heavier published run | the shared power/propeller model is conservative; the lighter test weight should be shorter than the published heavy run |
| Service ceiling | not claimed | 35,600 ft | — | the turbo power curve is a fit, not a measured schedule |
| One engine out (right inner), 20 t, 105 m/s | finite; heading drift within 30° over 20 s | — | — | neutral rudder trim; the simple test autopilot does not hold heading |
| Two engines out on the same side (left inner + left outer), 20 t, 115 m/s | finite; heading drift within 70° over 20 s | — | — | records bounded behaviour; no two-engine ceiling is claimed |

## Aero and power model

`tools/gen_b17g_aero.py` writes `aero.csv` from a NACA 0018/0010 wing at
AR 7.58: CL0 0.20, CLα 4.60/rad, CLmax 1.75 at 15°, CD0 0.023, e 0.82,
Cmα −0.52/rad. The four engines use one turbo power curve per engine:
1,200 hp to 3,000 m, 1,150 hp at 5,000 m, 1,000 hp at 7,620 m, then falling to
500 hp at 11,000 m and 150 hp at 13,000 m. The curve is a **fit** to the
published speed and climb; the sim has no separate take-off/military/war-
emergency ratings, and no turbo overshoot or critical-altitude detail.
`maxStaticThrustN` 13,500 per engine, propeller efficiency 0.80, fuel burn
0.28 kg/s per engine at full throttle are estimates.

## CoG frame and derived positions

The T.O. 01-20EF-2 side view prints MAC **177.5 in (4.5085 m)**. Its MAC
leading-edge dimension locates that chord at station **s = 5.07 m** aft of the
nose. Using an explicitly assumed normal CoG at **25 % MAC** gives
`5.07 + 0.25 × 4.5085 = 6.20 m`, so the Blender/sim origin is the 6.20 m
station. The 25 % value is an engineering assumption for this build, not a
claim from the clipped SAC page.

| Item | Rejected 10.50 m frame | Correct 6.20 m frame |
| --- | --- | --- |
| inner engines | `[+6.90, ±3.22, 0.52]` | `[+2.60, ±3.22, 0.52]` |
| outer engines | `[+6.68, ±6.72, 0.44]` | `[+2.38, ±6.72, 0.44]` |
| main contacts | `[+1.00, ±3.22, 3.75]` at drawing s 9.50 | `[+0.10, ±3.22, 3.75]` at drawing s 6.10 |
| tail contact | `[-10.50, 0, 2.40]` | `[-14.80, 0, 2.05]` |
| fin full width | 1.079 m | 0.356 m |

The main-wheel station is 0.20 m forward of the drawing's approximate s 6.30 m
centre, keeping the mains statically ahead of the assumed CoG while retaining
the drawn inboard-nacelle station. Defensive turret/barrel geometry is derived
from `_y(station)` and therefore moves with the new frame; there are no fixed
pilot-weapon muzzle anchors. Damage anchors shift by +4.30 m in Godot
`-Z-forward` coordinates.

The inertia values (`Ixx/Iyy/Izz = 300,000/800,000/900,000 kg m²`) were
already estimates about the aircraft CoG; they did not depend on the rejected
origin and are unchanged.

## Gear and stance

Main contacts `[+0.55, ±3.22, 3.156]` m (sim body, z down) and tail
`[−10.93, 0, 2.471]` in `aircraft.json` give a pinned **3.4°** ground line
(`audit_gear.py`: `contact_mm = 0.3`, track `6.44 m`, wheelbase `11.48 m`,
`poke = 0`, `clash_wheel = 0`, `clash_leg = 0`, main tyres 26.1 % exposed when
stowed, tail tyre 33.8 % exposed). The published Boeing B-17G three-point ground
attitude is **6.5°** (`6° 33'` on T.O. 01-20EF-2); the `3.4°` contact coordinates
remain pinned by `B17gDataTests` and `takeoff_goldens.json` (1,178 m, tick 9355,
hash `766824DA44653274`). In the 2026-12-27 Spec 0138 pass, the wing root
(`WING_ROOT_Z = -1.29 m`, `4.5°` dihedral from centerline) and four nacelles
(`NACELLE_Z = -1.16 / -0.89 m`) were lowered to true T.O. 01-20EF-2 height
(removing the previous 0.9 m fuselage drop below the wing) and `gear.toml` was
re-rigged cleanly into the lowered inner nacelles and raised straight rear keel
while keeping exact pinned wheel-down ground contacts.

**Nose-over margin (spec 0027 landing physics, 2026-12-10).** The mains sit at
`x = +0.55` m ahead of CoG, giving a **14.7°** nose-over angle, a **6.2 %**
static tail share, and 0.26 g to nose over, in line with the fleet heavies and
typical 5–8 % B-17G tailwheel loading. Static compression is within the
`GearSupportTests` 75 % limit; full throttle rolls the aircraft in under 10 s.
The visual mains retract forward into the inboard nacelles and the tailwheel
retracts into the rear fuselage belly.

## Known gaps

- **Drawing & Spec 0138 shape pass (2026-12-27).** The primary 3-view masks are
  traced from the T.O. 01-20EF-2 page-2 general arrangement (`22.78 × 6.53 m`
  side including the Sperry ball turret, `22.78 × 31.63 m` plan) and cross-checked
  with `tools/overlay_drawing.py` against two independent B-17G sheets
  (`b17g-FM30-30-1950-p153.png` and `b17g-SAC-1949-page2.jpg`) plus flight photos.
  The 2026-12-27 pass fixed the blueprint mask bugs (removing the +0.28 m side
  canopy roof overshoot, extending the side crop to keep the ball turret, and
  fixing the clipped plan crop and starboard LE seal line) and rebuilt the B-17G
  exterior anchored to the locked flight-deck roof (`z = +0.635 m` for
  `b17g_cockpit.glb`): blunt blown-Perspex B-17G nose dome with forward Bendix
  chin turret; true low-wing root (`z = -1.29 m`, `4.5°` dihedral) and nacelles
  (`-1.16 / -0.89 m`) eliminating the 0.9 m wing-to-fuselage offset; straight
  `8° 9'` LE / straight TE wing planform (`135.2 m²`, `+2.5 %` vs `131.9 m²`,
  ripple LE `2.4 cm`, TE `2.2 cm`, L/R `2.5 cm`) with C¹ elliptical wing and
  tailplane tips; flat `-2.00 m` mid-belly and razor-straight rear keel to
  `-1.14 m`; full 44-in (`r = 0.52 m`) Sperry ball turret at `s = 11.35 m`
  hanging `0.62 m` below the belly; taller S-curved fin (`+3.98 m` apex, rudder
  seam `+3.645 m`, bottom `+0.115 m`, `check_fin_tip.py` `0.7 / 0.4 mm` on
  LOD0/1); horizontal tailplane lowered from `+0.75 m` to true `-0.35 m`; and
  Cheyenne tail turret raised inline (`z = -0.47 m`); Sperry A-1A dorsal turret
  aligned at `s = 5.55 m` (`top` pivot `[0.65, 0.0, -0.82]`). All 10 crew stations
  (`b17g_stations.glb`, `gunners.json`, `crew.json`, `bombing.json`), 4K PBR skin
  (`b17g_paint_albedo/normal/orm/ao.png`), hit volumes (`damage.json`, 99 % worst
  coverage), and impostor were rebuilt to match.
  Measured model vs drawings: T.O. 01-20EF-2 **side IoU 0.940, top 0.953** (top
  outline mean `22.9 cm`, p95 `73.0 cm`; front `0.410` reported only due to
  propeller discs/gear down); independent **FM 30-30** top `0.918`, side `0.899`
  free / `0.881` scale-locked; independent **SAC 1949** top `0.949`, side `0.803`
  free / `0.788` scale-locked. LOD0 is **58,045 tris** (incl. 10,298 gear/wells);
  `validate_aircraft.py`, `audit_gear.py`, `check_normal_maps.py` (`curl +1.00`),
  `check_gun_arcs.py` (0/4,621 hits), `check_crew_stations.py`, `--gunner-test`
  (`rounds=676 hits=0 deterministic`), and
  `check_takeoffs.py` (`1,178 m`, tick `9355`, `766824DA44653274`) all pass.
- **Wing and nacelle stations.** The card pass put the wing root at s 8.8-13.7
  and the nacelles at ±2.72/±8.10 m. The T.O. plan measures the root chord
  s 4.55-10.62, the LE sweepback 8.2 deg and the trailing edge swept 5 deg
  forward; the printed nacelle axes are 21'-1.52" (6.44 m) for the inner pair
  and 11'-5.82" (3.50 m) to the outers, i.e. ±3.22/±6.72 m, with the outer
  pair 0.5 m further aft. The rebuilt model follows those stations.
- **Fin and rudder (reworked 2026-12-16).** The T.O. front view does not
  dimension the fin thickness, so the loft keeps the explicit 0.18–0.36 m
  airfoil section and `profiles.json` supplies the side outline (S-curved
  dorsal fillet into the rounded cap; z top ~3.74 m including the elliptical
  cap closure above the 3.72 m top profile row). The earlier rudder was a
  narrow flat plate on a constant s = 21.00 hinge with a flat top; it did not
  match the drawing and read as clipped. The fixed fin now follows the drawn
  cap and stops at the slanted hinge line `s = 20.2324 + 0.07019 z`; the
  fixed cap overhangs the rudder top seam at z = 3.34 m, the rudder is the aft
  part of the same continuous airfoil with a rounded nose on the hinge line
  (apex `s_hinge + 4 mm`, bottom edge z = 0.12 m, 8 mm physical gap), and the
  trim-tab outline (z 0.13–1.23 m) is in the skin bake. The runtime hinge in
  `FleetExteriorKinematicsModel` follows the same slope
  (`H(0, 1, 0.07019)` with the `Rudder` node origin on the axis).
  `build_b17g_skin.py` reads the same profiles for camo, de-icer and panel
  bands; the 91st BG Triangle-A and yellow 231909 serial were moved 0.4 m
  forward onto the fixed fin so the gap no longer cuts them. The old
  10.100 x 3.640 m fin / 7.833 x 3.400 m rudder station numbers are retired.
  LOD0 is **50,108 tris** (was 48,968); the validator, contract nodes,
  span/length and take-off golden are unchanged.
- **Defensive armament & non-pilot stations (ADR-0047 / Spec 0096):**
  `gunners.json` and `crew.json` define all 9 defensive mounts (13 × `.50 AN/M2`
  with SAC combat ammo loads 300–600 rpg, T.O. 11-45C-1 / AN 11-45G-1 slew
  rates, Sperry K-3/K-4 `computingSight: true` on `top`/`ball`, non-computing
  N-6A on `chin`, N-8 on `tail`, outboard `cheek_l`/`cheek_r` arcs, `radio`
  vertical-fin interrupter, and dual-role `bombardier` crew linkage across
  `bombardier` + `chin` + `cheek_r`). First-person 3D interiors for all 10
  non-pilot stations live in `model/b17g_stations.glb`. Fixed pilot `weapons`
  remains empty (no pilot-fired guns).
- **No AI bomber mission.** Tier B AI/formation work waits for S4.
- **Take-off** uses the shared propeller/thrust model; the measured run is
  conservative (see above).
- The 2D cockpit panel stays imperial for every aircraft; tier B has no
  cockpit camera, so this does not apply.

## In-engine visual review

The nine GPU-locked gallery views plus retracted-gear views were regenerated
after a forced Godot `--import` on 2026-12-27. Side, front, rear, top, and
3/4 views confirm the blunt blown-Perspex B-17G nose with forward Bendix chin
turret, low-wing alignment flush with the `-2.00 m` belly and inner nacelles,
razor-straight rear belly keel, full 44-in Sperry ball turret hanging clear
below the belly, tall S-curved vertical fin with `Triangle-A` and `231909`
forward of the slanted rudder hinge, horizontal tailplane seated inline through
the rear fuselage below the rudder, raised Cheyenne tail turret, smooth
elliptical wing and tailplane tips, crisp non-mirrored `OR`/`R` codes and
`NINE-O-NINE` + 36-bomb nose tally, and partially exposed main tyres when
retracted.

## Sources

- USAF Air Materiel Command, *Standard Aircraft Characteristics: B-17G Flying
  Fortress*, Wright Field, 27 April 1949.
- US Army Air Forces, T.O. 01-20EF-2, page 2, B-17F general arrangement (PD).
- US Departments of the Army, Navy and Air Force, FM 30-30 / OPNAV 32P-1200 /
  AFM 50-40, June 1954, p. 153, B-17G recognition card (PD).
- B. Schiff, "Flying the Fort", AOPA Pilot, June 2012 (6.5° ground angle);
  EAA B-17 flight training manual (three-point attitude).
- IWM American Air Museum record for 42-31909; *The B-17 Flying Fortress
  Story* (Freeman) via b17flyingfortress.de; 91st BG association marking
  notes. See `docs/art/aircraft-references.md` for the full source register.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `328.4 km/h`) | `max|p| = 0.0037 °/s`, `max|phi| = 0.182°`, `max|beta| = 0.003°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `348.9 km/h`) | Dutch roll `ζ_d = 0.243` (`ζ_d·ω_nd = 0.592 rad/s`), short period `ζ_sp = 0.617` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`2.0 G` / `2.1 G` coord, `2.0 G` uncoord) | `3G` coord `|β_max| = 0.43°`, `p_p2p = 0.30 °/s`, `q_p2p = 0.07 °/s` (`2.1G`: `|β_max| = 0.43°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `13.7 / 17.1 / 15.4 / 13.1 °/s` (`700 km/h` = `13.1 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.6°` (`12.4°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 0.7/0.0 °/s`, spin `max|r| = 15.5 °/s`, recovery loss `84.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.07°`, flap+gear `maxUpVz = 0.55 m/s`, takeoff `1175 m` (`tick 9095`, hash `87DA0CF7A7A98780`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
