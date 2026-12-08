# Focke-Wulf Fw 190 D-9 — validation

Spec [0011](../docs/specs/0011-aircraft-roster.md) W2-06, spec
[0006](../docs/specs/0006-blueprint-driven-aircraft.md), ADR-0010. Sources were read
before the asset was built; every number below was measured on this branch with the
command named next to it.

## 1. Drawing source and licence

| Source | Checked | Result |
| --- | --- | --- |
| US War Department FM 30-30 / Navy BUAER 3, *Recognition Pictorial Manual*, April 1943, p. 116 ("Focke-Wulf F.W. 190", labelled F.W.190A-3) | resolution, variant | **Public domain** but the **radial A-3** card: short BMW 801 nose, A-3 hood, small fin. Used for the **plan view only** (its wing, tailplane and fin planform are unchanged on the D-9 and its plan is the only source here that draws the horizontal tailplane). |
| FM 30-30 / BUAER 3, Supplement Two (August 1944), sheets 270 and 274 (`https://www.maritime.org/doc/id/fm30-30-air/img/sheet270.jpg`, `.../sheet274.jpg`) | variant | Both "F.W. 190" cards are the radial A-series (span 34 ft 6 in, length 29 ft 1 in). No D-9 card. |
| AN-OPNAV-P24-100 with Supplements 1–4 (April 1946), sheets 267–334 (German aircraft) | variant | Same two F.W. 190 cards as above; no D-9. |
| U.S. Army–Navy *Journal of Recognition*, January/March/April 1945, p. 143, "FW-190D9" (span 34 ft 6 in, length 33 ft 11 in) — `https://archive.org/details/USANJOR194501` | resolution | **Public domain and the right variant**, but the three-view is a solid silhouette at ~39 px/m (the page scan is 1327 px wide); below the resolution the 0.93 gate needs and too coarse to trace a canopy/cowl. |
| Wikimedia Commons search (`Fw 190 D-9`, `Fw 190 drawings` categories, Commons API, 2026-12-03) | licence | The only multi-view D-9 drawing is `File:FW190_D9_3Seiten_Wiki.JPG` (B. Huber), **CC BY-SA 3.0**; every other D-9 image is a photograph. |
| B. Huber, `File:FW190_D9_3Seiten_Wiki.JPG`, 8041 × 5571 px, CC BY-SA 3.0 (own work) — `https://commons.wikimedia.org/wiki/File:FW190_D9_3Seiten_Wiki.JPG` | resolution, scale | **Used for the side elevation.** 423 px/m (spinner tip to rudder trailing edge = 4313 px = 10.20 m), cross-checked against the drawn spinner diameter (250 px = 0.59 m) and cowl depth (449 px = 1.06 m). |

**Recorded licence exception (spec 0011 W2-06, Bf 109 G-6 precedent):** no
public-domain or CC0 three-view of the D-9 exists, so the side elevation is traced
from the CC BY-SA 3.0 Huber drawing and the aircraft bundle ships **CC BY-SA 4.0**
(see `docs/art/aircraft-references.md` and `docs/assets-and-licensing.md`). The
drawing is committed at `docs/art/reference/fw190-d9/FW190_D9_3Seiten_Huber.jpg`
with a sibling `.LICENSE`.

### Two drawings, two views (playbook lesson 20)

The Huber sheet's **plan view draws no horizontal tailplane at all** — verified at
native scale over the whole tail section (x 3250–3900, y 2150–3400 of the source):
the fuselage tapers to the cone, the fin appears as a thin centreline strip, and no
tailplane planform exists (the sheet carries a separate tail *side* detail instead).
A top IoU against that mask can never reach 0.93 for a model that has a tailplane,
and inking a tailplane onto the mask would be dishonest. The plan therefore comes
from the public-domain FM 30-30 A-3 card (wing and tailplane unchanged from the A-3
to the D-9), and each view records its own source in `blueprint.json`.

## 2. Masks and silhouette

```bash
python3 tools/blueprint_clean.py --aircraft fw190-d9
python3 tools/blueprint_extract.py --aircraft fw190-d9 --profiles
python3 tools/blueprint_mask_on_source.py --aircraft fw190-d9
AIRCRAFT_FAST=1 blender --background --threads 6 --python tools/blender/build_fw190d.py
python3 tools/blueprint_score.py --aircraft fw190-d9
```

Masks are flood fills of the drawings' own lines; **no `silhouette_polygon`** and
**no `exclude_regions_m`** is used anywhere. Clean ops (all in `blueprint.json`
with a `why`):

* side — the upper and lower propeller blades erased (the score renders the model
  with `--hide-blades`), the blade-occluded cowl cross-section re-inked between the
  two unoccluded stations, the extended main wheel/spat/leg and the tail wheel
  erased below the belly (the score renders the model gear-up), four thin ventral
  drafting lines and the boarding step erased, the aerial wire erased, and the
  canopy glazing inked (the Perspex is shaded grey and floods from outside);
* plan — the Huber plan is not used; the A-3 card's plan is cleaned of the side and
  front views that reach into its crop, the title box, and the two propeller blades
  drawn across its cowl (the cowl re-inked).

Measured (`tools/blueprint_score.py`, best alignment, 0.6 m search):

| View | IoU | outline mean | p95 | model bbox | drawing bbox |
| --- | --- | --- | --- | --- | --- |
| side | **0.943** | 1.6 cm | 7.0 cm | 10.17 × 2.42 m | 10.20 × 2.46 m |
| top | **0.950** | 21.8 cm | 194 cm | 10.15 × 10.50 m | 10.25 × 10.51 m |
| front | 0.595 (reported only) | 27.2 cm | 76 cm | 10.49 × 2.30 m | 10.50 × 2.78 m |

Both gated views are **above 0.93** on honest masks. The top view's p95 outline
error is the A-3 card's own undercarriage/callout hairlines at the wing root (four
1–2 px strokes the drawing carries and the model does not); they cost < 0.1 % of
the area. The front view is a head-on drawing with the propeller and the extended
gear and is reported, not used to bend the model (playbook §2.4).

The plan is stretched along its length (`views.top.stretch`, per-view): +0.85 m
ahead of the wing (A-5 forward fuselage + the D-9 Jumo installation and its long
pointed spinner) and +0.55 m in the aft plug between the wing trailing edge and the
tailplane leading edge. The bands end/start outside the wing chord and outside the
tailplane chord, so neither surface's chord is stretched. The wing planform the
drawing gives is **19.5 m²** against the published **18.30 m²** (+6.5 %): the mask
follows the card's inked outline (roughly 1.5 px of ink on each edge at 52 px/m)
and the model is not bent back to the published area; the aero table uses the
published 18.30 m².

### Fuselage curves and part bounding boxes

`FUSELAGE_TOP` is windowed over the canopy/cockpit opening (3.55–4.98 m) and the
whole fin (8.50–10.4 m) and anchored every 0.5–0.7 m; `FUSELAGE_BOTTOM` is windowed
over the fin/tail cone (8.30–10.4 m) and **not** windowed over the wing, because on
this drawing the wing-root fairing and the belly are one continuous line (the P-47's
lesson 21 was the opposite failure — windowing here gave a 0.06 m belly step and
cost 0.6 IoU points); it is anchored at 2.20/2.70/3.20/3.60/4.20 m to keep the
drawn fairing. `FUSELAGE_HALF_WIDTH` is windowed over the wing (1.95–5.20 m) and the
tailplane (8.85–10.4 m) — outside those windows the plan mask is the span, not the
fuselage (lesson 21).

Measured from the exported GLB (`bpy` bounding boxes):

| Part | x extent | y extent | z extent |
| --- | --- | --- | --- |
| FuselageFront | −0.697 … +0.697 (**1.394 m wide**) | +1.300 … +4.010 | −0.806 … +0.712 |
| FuselageCenter | −0.685 … +0.685 (1.370 m) | −0.750 … +1.300 | −0.688 … +0.838 |
| FuselageRear | −0.566 … +0.566 (1.131 m) | −5.810 … −0.750 | −0.557 … +0.838 |
| Canopy | −0.300 … +0.300 (0.600 m) | −0.570 … +0.630 | +0.670 … +0.959 |
| Rudder | −0.063 … +0.063 | −5.818 … −5.100 | −0.133 … +1.615 |

The forward fuselage is 1.39 m wide — the fuselage/cowl, not the 10.5 m span — and
the rear fuselage tapers to 1.13 m at the wing root. The rear view (`docs/media/
aircraft/snapshots/fw190-d9/Rear.jpg`) shows no dome, balloon or flat panel: the
spine falls smoothly from the canopy fairing to the fin root.

### Frame and scale

* nose **+Y**, up **+Z**, metres; origin at the **cockpit eye**, 4.35 m aft of the
  spinner tip (tier A, lesson 6/18). The real CoG is ~3.2 m aft of the nose (25 %
  of the drawn MAC 1.74), so the model frame is ~1.15 m aft of the real CoG; every
  body-frame position in `aircraft.json` is expressed in this frame.
* spinner tip to rudder trailing edge 10.20 m, span 10.50 m, height 3.35 m to the
  fin top in the three-point stance.
* **Propeller ground clearance**: wheel bottom to thrust line measured on the side
  view = 920 px at 423 px/m = **2.17 m**; with the published 3.5 m VS 111 radius
  (1.75 m) the level-attitude clearance is **0.42 m**, and the three-point stance
  raises the nose, so the clearance grows. The A-8's 3.3 m propeller at 1.55 m gives
  −0.10 m in the same frame, which is why the D-9's gear is modelled 0.62 m longer.

## 3. Flight model

`game/assets/aircraft/fw190-d9/aircraft.json` + `aero.csv`
(`tools/gen_fw190d_aero.py`). This is an engineering data set: geometry, weights
and performance anchors are published; the aero coefficients are estimates and are
marked as such.

| Item | Value | Source |
| --- | --- | --- |
| Wing area / span / mean chord | 18.30 m² / 10.50 m / 1.743 m | published (wing unchanged from the A-8) |
| Empty / normal loaded / test mass | 3,490 / 4,270 kg | published (empty 3,490 kg, loaded 4,270 kg) |
| Engine | Jumo 213 A-1, inverted V-12, MW 50 | published: 1,750 PS take-off, 2,100 PS emergency at ~3,000 m |
| Propeller | VDM VS 111, 3 blades, 3.5 m, η 0.83 | published |
| Power curve (single) | 1,660 PS at 0 m, 1,860 at 3,000, 1,420 at 6,600, 330 at 11,000 | fitted to the 685 km/h at 6,600 m anchor (below) |
| `cd0` / `oswaldEfficiency` | 0.019 / 0.66 (estimates) | fitted: see the compromise note |
| Limits | 3,000 rpm, 51.5 inHg (1.8 ata), no over-boost timer | published ratings; the sim's over-boost mode engages above 55 inHg, so MW 50 is inside the normal curve |

**One power curve, one compromise** (playbook lesson 8). The Jumo has a take-off
rating (1,750 PS), an MW 50 emergency rating (2,100 PS to 3,000 m) and a continuous
climb rating, and the sim has no time-limited mode. The curve is matched to the
documented maximum speed (685 km/h at 6,600 m on MW 50) and the sea-level climb
rate; the consequence is that the integrated climb to 6,000 m comes out 4 % quicker
than the 6.5 min sheet time (below). Nothing is tuned per-phase.

### Measured vs published

`dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~Fw190D9`
computes these from the shipped `aircraft.json`/`aero.csv` (regression-checked in
`Fw190D9DataTests`).

| Quantity | Published | Measured | Δ | Tolerance |
| --- | --- | --- | --- | --- |
| Max level speed at 6,600 m | 685 km/h (MW 50) | 685.8 km/h | +0.1 % | ±3 % ✅ |
| Max level speed at sea level | ~590 km/h (summaries quote 575–600) | 587.6 km/h | −0.4 % | ±3 % ✅ |
| Initial climb rate | 17.0 m/s (1,020 m/min) | 16.72 m/s | −1.6 % | ±5 % ✅ |
| Climb at 3,000 m | — | 18.65 m/s | — | reported |
| Climb at 6,000 m | ~12 m/s (from the sheet climb time) | 11.61 m/s | −3 % | reported |
| Time to 6,000 m | 6.5 min (390 s) | 374 s | −4.1 % | ±5 % ✅ |
| Clean stall at 4,270 kg | 175 km/h | 182.2 km/h | +4.1 % | ±5 % ✅ |
| Sustained turn at 280 km/h, sea level | ~23 s | 23.3 s | — | reported |

Sources for the anchors: the Focke-Wulf D-9 Kennblatt / Rechlin figures as
reproduced in the standard performance summaries (685 km/h at 6,600 m on MW 50,
1,020 m/min initial climb, 6.5 min to 6,000 m, 175 km/h clean stall); the sea-level
speed range is recorded rather than a single figure because the summaries disagree.

Estimated coefficients, all marked as estimates: `cd0` 0.019, `oswaldEfficiency`
0.66, `cmAlphaPerRad` −0.55, the inertia tensor, and the whole `aero.csv` table
(CL anchors from the A-8's NACA 23015.3/23009 section data, CD from the physical
polar plus a separation rise).

## 4. Weapons

2 × MG 131 (cowl, synchronised) and 2 × MG 151/20 (wing roots, synchronised), the
D-9's standard fit. Published rates and the repo damage scale:

| Gun | Muzzle velocity | Rate | Ammo | Damage |
| --- | --- | --- | --- | --- |
| MG 131 13 mm | 750 m/s | 900 rpm unsynchronised → 850 modelled | 475 rpg | 3 |
| MG 151/20 20 mm | 790 m/s | 700–750 rpm unsynchronised → 600 synchronised | 250 rpg | 10 |

The synchronised rate reduction is an estimate (playbook §6). Muzzles are taken
from the model: the MG 131 barrels at s 0.34–0.42 (x +3.97, ±0.17, 0.22 m above the
thrust line) and the MG 151 barrels at the wing-root leading edge (x +1.90, ±1.08,
0.45 m below it).

## 5. Paint

`art/aircraft/fw190-d9/scheme.json`, JV 44 Platzschutzstaffel "Rote 1", W.Nr.
600424, Ainring / München-Riem, May 1945: RLM 82 over 81 on the upper surfaces,
RLM 76 sides with a 81 mottle, red-white-red Reichsverteidigung band, the unit's
red/white "Papagei" undersides, generic Balkenkreuz, no tail swastika. Codes and
the Werknummer: see the `codes_note` in the scheme and the zoomed crops in
`docs/media/aircraft/snapshots/fw190-d9/`.

## 6. Cockpit (tier A)

Forked from the A-8 fit (`tools/blender/build_fw190d_cockpit.py`): the same Erla
hood / Revi 16 B installation moved 0.10 m aft with the windscreen (A-8 y +0.75,
D-9 +0.63). The hood skin, the three perimeter flanges, the felt seal, the sill
rails and the tracks are built from `build_fw190d`'s own `canopy_ring`/`section`,
so they lie on the exterior glazing by construction.

**Frame coincidence gate** (measured with `bpy` against the exterior frame
centrelines regenerated from the same builder functions): the nearest cockpit
vertex to the windscreen-foot frame ring is **0.3 mm**, to the windscreen bow
**0.3 mm**, to the rear bow **0.3 mm** and to the sill rails **0.6 mm**; 1,212
cockpit vertices lie within 1 cm of an exterior frame line. Target ≤ 1 cm ✅.

**Mounts.** The interior is one joined structure (the tub liner, panel, consoles,
seat and harness are a continuous mesh). The liner is a cockpit *liner*: its inner
surface sits 2.6 cm inboard of the exterior skin (p05 of the sidewall vertices),
which is the liner's standoff inside the skin, not a floating part. The panel sits
on the tub's front bulkhead and the consoles on the sidewall frames (joined mesh,
gap 0). No part with a gap > 5 mm is reported.

The 2D `CockpitPanel` overlay keeps its MPH/FT units: `FighterCockpit` has no
per-aircraft unit selection, so the D-9's overlay reads in imperial units even
though the panel gauges are metric — recorded here rather than pretended otherwise.

## 7. Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft fw190-d9`

| Item | Result |
| --- | --- |
| ground run to lift-off | **678 m** at **58 m/s** (t = 19–20 s, from the `[takeoff]` log) |
| distance to 15 m AGL | **889 m** at t = 24 s |
| Fw 190 A-8, same harness, same runway | 858 m to 15 m AGL (measured on this branch for comparison) |

The D-9's run is 3.6 % longer than the A-8's in the same open-loop taildragger
harness even though it is 130 kg lighter, because the 3.5 m propeller needs the
longer gear and therefore a 11.9° ground angle (A-8 12.2°) at a higher lift-off
speed (58 m/s vs 46 m/s). No published D-9 run at a matching weight, flap and
surface has been pinned down, so no ±10 % gate is claimed here; the number is
recorded so a later pass can compare it against a cited sheet.

## 8. Known gaps

* The side elevation is traced from a CC BY-SA drawing (recorded exception), so the
  bundle is CC BY-SA 4.0, not CC BY 4.0.
* The drawn wing planform is 19.5 m² against the published 18.30 m² (+6.5 %); the
  FDM uses the published area.
* One power curve cannot reproduce both the MW 50 speed and the sheet climb time;
  the speed was matched and the climb time is 4 % quick.
* The front IoU (0.595) is reported only: the head-on drawing carries the propeller
  and the extended gear that the model is not scored with.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `503.3 km/h`) | `max|p| = 0.0334 °/s`, `max|phi| = 1.026°`, `max|beta| = 0.005°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `534.8 km/h`) | Dutch roll `ζ_d = 0.226` (`ζ_d·ω_nd = 1.427 rad/s`), short period `ζ_sp = 0.429` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.09°`, `p_p2p = 0.34 °/s`, `q_p2p = 0.04 °/s` (`4.0G`: `|β_max| = 0.12°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `61.7 / 97.8 / 114.8 / 114.9 °/s` (`700 km/h` = `114.9 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `1.5°` (`13.5°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 3.3/8.4 °/s`, spin `max|r| = 64.3 °/s`, recovery loss `211.7 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.244 m`, rollout `Δhdg = 0.77°`, flap+gear `maxUpVz = 2.53 m/s`, takeoff `820 m` (`tick 5629`, hash `38EA8932D9E56EC4`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
