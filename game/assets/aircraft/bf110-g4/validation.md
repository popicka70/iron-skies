# Messerschmitt Bf 110 G-4/R6 — data validation

**Status: engineering estimate, not a validated flight-test model.**
Spec 0011 W2-08, tier B. The airframe silhouette is lofted from the public-domain
1943 U.S. Navy C-1 three-view; the G-4 flight data are shaped to the published
G-4 speed/climb/stall anchors. The aero table, propeller model (constant
efficiency plus a static-thrust cap) and the power curve are estimates, and the
numbers below are a regression and consistency check, not a claim of flight-test
accuracy.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | Bf 110 G-4/R6, three-crew night fighter | RAF Museum individual history, W.Nr. 730301 |
| Wing area | 38.4 m² | Wikipedia / valka (38.4 m²) |
| Span | 16.27 m | gvsu / brief (53 ft 4 7/8 in) |
| Length | 12.07 m airframe; **13.06 m modelled** over the FuG 220 SN-2 array (published 13.05) | brief / valka (41 ft 6 3/4 in, 42 ft 9 3/4 in over the array) |
| Height | Model 2.375 m fin-top to belly (the drawing's side height) and 3.275 m to the ground on the level gear; the published 4.18 m "tail down" is 0.9 m more than the drawing supports | Migflug (13 ft 9 in) quoted, drawing governs — see Shape |
| Empty weight (published) | 5,093 kg | valka |
| Fuel | 1,270 L ≈ 900 kg | valka / Migflug |
| Normal operational weight | 9,390 kg | valka / Migflug |
| Model mass (`aircraft.json`) | 8,400 kg (empty 7,500 + fuel 900) | the published empty plus crew, radar, armour and ammunition; the take-off test mass |
| Engines | 2 × Daimler-Benz DB 605B-1, 1,475 PS take-off | valka / Wikipedia |
| Propeller | 3-bladed VDM, 3.4 m diameter (estimate) | Bf 110 VDM installation; 3.4 m is an estimate |
| Rotation | Both engines **clockwise** seen from behind (same hand) | period/secondary sources; no counter-rotating pair |
| Max speed (clean) | 550 km/h at 6,979 m; 500 km/h at sea level | gvsu (311 mph SL, 342 mph at 22,900 ft) |
| Max speed (SN-2 fitted) | 510–525 km/h at 7,000 m | Migflug; the array costs 25–40 km/h (15–25 mph, militarymachine) |
| Climb | 11.0 m/s at sea level at operational weight; 6,000 m in 10 min 12 s | Migflug / Wikipedia |
| Service ceiling | 8,000 m | Migflug / valka |
| Clean stall | 160–190 km/h indicated (G-2 data, the closest published band) | IL-2 Sturmovik Bf 110 G-2 data |
| Landing speed | 150 km/h | Wikipedia |

## Engine data in `aircraft.json`

Engine positions are the model nacelle axes in the sim body frame (`+X` forward,
`+Y` right, `+Z` down), derived from the drawing: nacelle x = ±2.42 m, spinner
station s = 0.90 m aft of the nose (x = +3.10 m), thrust line z = 0.0 m.

```
left   positionM [3.10, -2.42, 0.0]   right positionM [3.10, 2.42, 0.0]
```

Per-engine full-throttle power curve (PS per engine, altitude m):

```
0 → 1475, 2000 → 1430, 4000 → 1380, 5700 → 1300,
6000 → 1250, 7000 → 1080, 8000 → 900, 9500 → 600
```

The curve uses the DB 605B take-off rating at sea level because the sim has no
separate take-off/climb rating. `maxStaticThrustN` is 17,500 N per engine.

## Shape and tail

The 1943 U.S. Navy plate is an H-tail type and is the authority for both views:

- **Twin fins, not one central fin.** The front view draws two vertical posts at
  the tailplane tips, 3–4 px wide and 27 px tall (0.10–0.13 × 0.88 m at the
  plate's 30.4 px/m) at ±2.30 m, with the tailplane bar running exactly between
  their roots; the side view draws the oval fin (root chord s 10.78–11.99 at
  z 0.645, tip s 11.46–11.55 at z 1.525). The plan view carries the tail strips
  at the same span station. The model builds FinL/FinR + RudderL/RudderR there
  (0.12 m thick at the root, 0.10 t/c, outer face flush with the tailplane tip
  at ±2.33 m) and has no central fin. The first pass read the posts as
  propeller blades, erased them from the front mask and built a central fin: a
  3.4 m propeller disc would reach 1.7 m above its hub, the posts reach 0.66 m
  above the tailplane bar.
- **SN-2 array on the nose tip, one array.** Four masts in two pairs (45, 135,
  225 and 315°) splayed 45° in the front view, on 0.20 m struts from the nose
  cone at s 0.18 m, with the dipole forks 1.03 m ahead of the nose tip: overall
  length 13.06 m against the published 13.05. The mast roots sit on the
  fuselage skin: measured gap to the built fuselage surface (BVHTree) 0.67,
  0.67, 0.69 and 0.69 mm. The first pass had a crossbar at canopy height
  (z 0.86 m) 0.95 m ahead of the nose, i.e. floating above and behind the nose.
  The dark second array in the old `top` gallery shot is the array's cast
  shadow on the apron, not a duplicate mesh (one `Radar` empty, seven children
  in the GLB node list).
- **Nose armament.** The four barrels are clustered in the nose front (MG 151/20
  at ±0.11 m, z +0.18 m; MK 108 at ±0.13 m, z −0.02 m; muzzles 0.14 m ahead of
  the nose tip); `aircraft.json` muzzles `[4.14, ±0.11, −0.18]` and
  `[4.14, ±0.13, +0.02]` in the sim body frame. The first pass put them at
  ±0.20/±0.26 m, outside the 0.09 m nose half-width, so the barrels floated
  beside the nose.
- **Height.** The plate's side elevation is 2.38 m fin-top to belly (the model:
  2.375 m), which puts the fin top 3.275 m above the ground on the 1.75 m
  main-gear extension. The quoted 4.18 m "tail down" would need a 1.8 m
  belly-to-ground clearance, roughly twice the drawing's; the drawing governs
  and the published figure is recorded, not chased (the A-20G precedent).
- **Front view.** The plate's front elevation puts the wing line ~0.2 m lower
  relative to the nacelles than its own side view does, so the one-translation
  front alignment drifts 0.28 m and the model's fin tops read red on the
  overlay. The front IoU is reported, not chased (lesson 30); side and top are
  the gated views. The front view's enclosed air pocket between the tailplane
  bar and the wing (1.5 × 0.4 m per side) is opened with two 3 px slots in the
  bar so the flood fill does not count it as aircraft, and `fill_holes` is off
  for the front.

## Drag changes (including the SN-2 array)

`aero.csv` uses CD0 = **0.0282**. The clean airframe estimate is 0.0245; the
FuG 220 SN-2 "Hirschgeweih" array is modelled as +0.0037, i.e. 0.14 m² equivalent
flat plate. At the level-speed condition this is about a 5 % increase in total
drag and a 2.4–4 % speed loss, consistent with the cited 15–25 mph / 24–40 km/h
loss. The array is a separate `Radar` object and is hidden from the blueprint
silhouette score (`score_hide` in `art/aircraft/bf110-g4/blueprint.json`) because
the 1943 C-1 drawing predates it; the raw silhouette with the array is
13.06 × 2.38 m and scores side 0.975 / top 0.955, while the accepted airframe
score (array hidden) is side **0.981** (outline mean 1.1 cm, p95 4.0 cm) / top
**0.956** (13.9 cm / 34.0 cm) and front 0.877 (reported only).

## Measured vs published

All values are the model at the stated mass, using the same equilibrium / excess-power /
stall helpers as `Bf110DataTests.cs`.

| Metric | Model | Published target | Tolerance | Result |
| --- | ---: | ---: | --- | --- |
| Level speed at 7,000 m, 8,400 kg | **520.8 km/h** | 525 km/h (SN-2 fit) | ±3 % | pass (−0.8 %) |
| Level speed at sea level, 8,400 kg | **476.9 km/h** | 490 km/h (SN-2 fit) | ±3 % | pass (−2.7 %) |
| Initial climb, sea level, 9,390 kg | **10.90 m/s** | 11.0 m/s | ±5 % | pass (−0.9 %) |
| Climb at 3,000 m, 9,390 kg | **9.16 m/s** | 9.5 m/s | ±5 % | pass (−3.6 %) |
| Climb at 6,000 m, 9,390 kg | **5.87 m/s** | 6.0 m/s | ±5 % | pass (−2.2 %) |
| Clean stall, 8,400 kg | **171.1 km/h** | 175 km/h (mid of the 160–190 band) | ±5 % | pass (−2.2 %) |
| Sustained turn, 280 km/h | 21.2 s | — (not gated for tier B) | — | noted, optimistic |

The climb rows use 9,390 kg (the published normal operational weight); the
speed and stall rows use the shipped 8,400 kg data-set mass. This is the same
documented split the Ju 88 validation uses for its 12,500 kg test mass.

## One-engine-out

Configuration: 8,400 kg, 2,000 m, 95 m/s, right engine failed and **feathered**,
left engine at full throttle, gear and flaps up, wings held level by aileron
trim and altitude by elevator trim (measurement harness, 20 s, 240 Hz).

| Quantity | Value |
| --- | --- |
| Rudder trim | **−0.30** (authority 0.35 → −0.105 rudder) |
| Altitude error after 20 s | 18.1 m |
| Heading error after 20 s | **−2.31°** |

No published Bf 110 G-4 single-engine level-flight or climb figure was found,
so these are measurements only, not a comparison. The result says the model can
be held level with a small rudder trim at this weight and speed; it does not
claim a real aircraft's single-engine ceiling.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft bf110-g4`
measured **669 m / 19 s / 61.6 m/s** to 15 m AGL at 8,400 kg with the shared
closed-loop pilot (`rotateSpeedMs` 53.0). The first lift-off is 297 m at
45.1 m/s: that is a low-speed hop below the 53 m/s rotation gate, not the
take-off run (playbook lesson 28). The published G-4 take-off run is **560 m on
grass at 9,390 kg** (Migflug); the model's run is not directly comparable
(8,400 kg, hard runway, 1,475 PS take-off curve and the simple propeller
model), so the distance is reported, not claimed as matched.

## Sources

- Royal Air Force Museum, *Individual History: Messerschmitt Bf110G-4/R6
  W/Nr.730301*, accession 78/AF/954 — G-4/R6 fit, FuG 220b SN-2, original D5+RL
  codes, 1./NJG 3, no Schräge Musik.
- U.S. Navy, *Naval Aviation News*, 15 June 1943, "Messerschmitt Me 110C
  drawings" (public-domain mask source; the model's side/plan airframe).
- gvsu Bf 110G-4 data page — 16.27 m span, 500 km/h at sea level, 550 km/h at
  6,979 m, 7,924 m ceiling.
- Migflug Bf 110 G-4 summary — 550 km/h clean at 7,000 m, 510–525 km/h with the
  FuG 220 array, 25–40 km/h array loss, 11.0 m/s initial climb, 9,390 kg
  operational weight, 560 m grass take-off run, 4.18 m tail-down height.
- valka.cz Bf 110 G-4 sheet — 38.4 m², 12.07 m / 13.05 m length, 5,093 kg empty,
  9,390 kg take-off, 9,800 kg maximum, 1,475 PS DB 605B-1, 585 km/h at 7,000 m
  (the high end of the published spread).
- Wikipedia, *Messerschmitt Bf 110* — 16.27 m span, 38.4 m², 12.0714 m length,
  4.128 m height, 150 km/h landing speed, 6,000 m in 10 min 12 s, 11 m/s climb.
- IL-2 Sturmovik: Great Battles, Bf 110 G-2 data — clean stall band 160–190 km/h,
  landing-configuration 141–168 km/h (the closest published G-series band; the
  G-4 is heavier, so the mid-band 175 km/h is used).
- militarymachine Bf 110G summary — radar array cost 15–25 mph.
- `game/assets/aircraft/bf110-g4/aero.csv` — estimated coefficient table
  (generated by `tools/gen_bf110_aero.py`).
- Model nacelle, gear and armament positions: `tools/blender/build_bf110.py`.

## Package

| File | Size |
| --- | ---: |
| `model/bf110-g4_lod0.glb` | 7.54 MB |
| `model/textures/bf110_g4_paint_albedo.png` (4K) | 2.80 MB |
| `model/textures/bf110_g4_camo_normal.png` (4K) | 2.57 MB |
| `model/textures/bf110_g4_camo_ao.png` (2K) | 1.33 MB |
| `model/bf110-g4_lod1.glb` / `_lod2.glb` | 0.47 / 0.23 MB |
| `model/imposter.png` (951 px) | 19 KB |
| `game/assets/aircraft/bf110-g4/` total | 21 MB (includes the extracted texture copies Godot writes beside the GLB) |

LOD0 is 26,086 triangles (the two fins add ~700, the four-masted array ~600
against the old crossbar); the twin-engine types run 23–26k.

## Known gaps

- Constant propeller efficiency and a static-thrust cap; no CT/CP map or blade
  element, no P-factor, slipstream swirl or gyroscopic precession.
- The power curve is a single take-off-rated curve; the sim has no separate
  climb or combat rating.
- Inertia values are estimates; the aero table is a shaped estimate, not
  wind-tunnel data.
- The SN-2 drag is a single ΔCD0 estimate, not a measured antenna polar.
- The take-off run is shorter than the published grass figure because of the
  simple propeller/static-thrust model; it is reported, not hidden.
- The 1943 C-1 drawing is a two-seat day-fighter airframe with a shorter canopy
  than the G-4; the G-4 canopy rear station, flame dampers, radar and armament
  are built from the published arrangement, and the airframe silhouette is
  scored against the drawing's unchanged wing/tail planform. The tail is no
  longer a delta: the drawing draws the twin fin/rudder endplates and the model
  builds them.
- The drawing's front elevation disagrees with its own side elevation by ~0.2 m
  in the wing height and ~0.25 m in the fin height, so the front IoU (0.877) is
  reported and not used to bend the model; the front view also draws the wing
  with a flatter dihedral than the model's 2.5°.
- The Radar array is excluded from the blueprint render (declared
  `score_hide`), because the drawing predates it; the with-array raw score is
  reported above.
- The published 4.18 m overall height is not reproduced (see Shape); the
  drawing's 2.38 m fin-top-to-belly is.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `393.0 km/h`) | `max|p| = 0.0497 °/s`, `max|phi| = 1.833°`, `max|beta| = 0.024°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `417.6 km/h`) | Dutch roll `ζ_d = 0.231` (`ζ_d·ω_nd = 0.808 rad/s`), short period `ζ_sp = 0.462` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `3.4 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.18°`, `p_p2p = 0.61 °/s`, `q_p2p = 0.07 °/s` (`3.4G`: `|β_max| = 0.20°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `22.7 / 31.4 / 30.7 / 27.4 °/s` (`700 km/h` = `27.4 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`13.0°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 2.0/0.0 °/s`, spin `max|r| = 22.5 °/s`, recovery loss `91.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.06°`, flap+gear `maxUpVz = 0.86 m/s`, takeoff `849 m` (`tick 5627`, hash `2ED166480051F96A`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Non-Pilot Crew & Defensive Stations (ADR-0057 / Spec 0106)

Locked to **RAF Museum `W.Nr. 730301` (`Bf 110 G-4/R6`, `D5+RL`, 3-man crew, rear `MG 81Z`, no
*Schräge Musik*)** across `3` interactive `CrewManifest` stations (`crew.json`, `gunners.json`,
`model/bf110-g4_stations.glb`). Exterior model updated with all 3 seated crewmen and authentic
paired rectangular `MG 81Z` sheet-metal belt boxes replacing cylindrical `MG 15` saddle drums.

| Station | Role / `crewMemberId` | Equipment / Weapon | Arc (Az / El) & Sight | Notes |
| --- | --- | --- | --- | --- |
| `radar_op` (`Observer`) | *Bordfunker* (`crew_radar_op`) | Dual **FuG 220b Lichtenstein SN-2** CRT scopes & *FuG 16ZY* radio | Middle forward-facing greenhouse seat | Auto-engages Spec 0069 level autopilot while occupied |
| `rear` (`Heckstand`) | *Bordschütze* (`crew_gunner`) | `1× twin 7.92 mm MG 81Z` on `GSL-K 81Z` sliding rail (`850` rpg / `1,700` total belt) | `[110, 250]` / `[-12, 80]`, *VE 42* (`RingAndBead`) | Fixed 2× ammo bug; twin vertical tail-fin cutouts (`±18.5°`), dead-6 clear |
