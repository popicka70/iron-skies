# Armoured windscreen refraction ("periscope effect")

**Status:** complete — implemented on `feature/armored-windscreen-refraction` (2026-12-10);
gunsight boreline audit and eye-datum fixes on `feature/0016-fw190-sightline-and-refraction`
(2026-12-12, §3.1)
**Owner area:** rendering, cockpit optics · spec [0016](../specs/0016-photoreal-cockpits.md)
**Code:** `src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs`,
`game/scripts/ArmoredWindscreenView.cs`, tests in
`tests/IronSkies.FlightModel.Tests/ArmoredWindscreenOpticsTests.cs`
**Tools:** `tools/measure_windscreen_geometry.py` (`--check`), `tools/capture_windscreen_refraction.sh`,
`tools/capture_gunsight_views.sh`

## Answer first

The owner's observation is physically right. The thick, steeply raked, flat bullet-resistant
panel lifts the pilot's line of sight. It does **not** bend it, and the lift is a couple of
centimetres, not more:

- A plane-parallel slab **never changes a ray's direction**. It only displaces the ray
  sideways by `d = t·sin(α−β)/cos β`. For a windscreen leaning aft, the displacement points
  **up**.
- Everything seen through the armour glass is therefore exactly what a bare eye **`d` higher**
  would see. For our fleet, `d` is **12–53 mm** (Fw 190 A-8: 23 mm; Me 262: 53 mm).
- Near objects sink, distant ones don't. The cowling ~1 m ahead of an Fw 190 pilot drops by
  **≈1.2°**, which uncovers that much more ground over the nose. A target at 200 m moves by
  **0.11 mrad (0.007°)**. Reflector-sight collimation and harmonisation are unaffected.
- Screen-space refraction cannot show this, because the cowling has already overwritten the
  terrain pixels behind it. A second "periscope" camera (`SubViewport`) is exact but costs
  **+1.05 ms GPU** even cropped to the windscreen (measured: +74% of the cockpit frame). This
  matches what DCS and IL-2 developers have said publicly.
- **Implemented:** *optical eye-point compensation*. The cockpit camera moves by the exact
  Snell's-law shift vector of the view ray through the measured `ArmourPane`. The cockpit
  interior moves by the same vector, so instruments, frames and the gunsight reticle stay
  pixel-identical while the cowling, terrain and targets are seen through the "periscope".
  The cost is a few hundred floating-point operations on the CPU and zero draw calls
  (measured Δ GPU 0.000 ± 0.005 ms, §6). A settings toggle is on by default.
- **Gunsight boreline (2026-12-12, §3.1):** all 14 fighters keep the level reticle clear.
  - The Fw 190 A-8/D-9 cowling crown grazes the boreline bare and sits 1.09° / 1.26° under
    it through the glass. It was +0.74° / +2.28° above the '+' before the eye-datum fix.
  - Every view-centre aim through the armour, level or 2° nose-down, gets the full shift.

## 1. Physics

### 1.1 Snell's law through a flat slab

Take a ray with unit direction `d̂` that meets a flat glass slab of thickness `t` and
refractive index `n`. The slab's outward unit normal `n̂` points away from the pilot, so
`d̂·n̂ = cos α > 0`.

- **Rear face (air → glass).** `sin β = sin α / n`. Inside the glass the ray bends toward the
  normal: `d̂ᵢ = d̂/n + (cos β − cos α / n)·n̂`.
- **Front face (glass → air).** This face is parallel to the rear face, so the same law applies
  in reverse and the ray leaves with direction `d̂` again. The **angular deviation is exactly
  zero**. The unit tests check this to `1e-12` with an independent vector ray trace.
- **Displacement.** The ray travels `t / cos β` inside the glass. The exit point's component
  perpendicular to `d̂` is

```
Δ = (t / cos β)·(cos β − cos α / n)·(n̂ − cos α·d̂)
|Δ| = d = t·sin α·(1 − cos α / (n·cos β)) = t·sin(α − β) / cos β
ê   = (n̂ − cos α·d̂) / sin α          (direction of the shift)
```

`ê` is the part of the outward normal perpendicular to the ray. A windscreen leaning aft has
`n̂` pointing **forward and up**, so for a forward ray `ê` points **up**. Seen through the
glass, the world is therefore exactly the world seen from `eye + d·ê`. This is the periscope
lift. The derivation and the sign are both unit-tested
(`ShiftVector_ForwardRayThroughAftRakedPane_PointsUp_PeriscopeLift`).

**Limits** (all unit-tested):

| Case | Behaviour |
|---|---|
| `t → 0`, `α → 0` (normal incidence), or `n → 1` | `d → 0` |
| `α → 90°` (grazing) | `d → t` |
| Paraxial (small `α`) | `d ≈ t·α·(1 − 1/n)` |
| As `α`, `t` or `n` increases | `d` increases monotonically |

### 1.2 Perpendicular shift versus vertical lift

`d` is measured perpendicular to the ray. For a ray at elevation `φ`, the vertical distance
between the entering and exiting lines is `Δh = d / cos φ`
(`ArmoredWindscreenOptics.VerticalLift`). For a pane leaning `θ` from vertical, a level ray
has incidence `α = θ`. A ray depressed by `φ` toward the nose has `α = θ + φ`, so the lift
**grows** over the nose:

| Incidence `α` | `d` for 38.1 mm (1½ in) | `d` for 50 mm | `d` for 90 mm | Fresnel `T` |
|---:|---:|---:|---:|---:|
| 0° | 0.0 mm | 0.0 mm | 0.0 mm | 0.918 |
| 30° | 7.6 | 9.9 | 17.9 | 0.916 |
| 45° | 12.8 | 16.8 | 30.2 | 0.903 |
| 55.5° (Fw 190 level) | 17.5 | 22.9 | 41.3 | 0.870 |
| 60° | 19.8 | 26.0 | 46.7 | 0.843 |
| 70° | 25.6 | 33.5 | 60.4 | 0.725 |

The table uses `n = 1.52`. `T` is the unpolarised two-face Fresnel transmittance with
incoherent multiple reflections and no absorption (`SlabTransmission.FresnelTransmittance`).

Two more points:

- **Stacked parallel plies add linearly.** Each ply displaces the ray without turning it, and
  the air gaps change nothing. So the Bf 109 G screen (2½ in glass plus a ¼ in Plexiglas outer
  plate) is the sum of two slab shifts.
- **Forward image shift.** The same slab also brings the image toward the pilot by
  `t·(1 − 1/n) ≈ 17 mm` for 50 mm of glass (the paraxial "apparent depth" effect). That is
  irrelevant at the cowling's ~1 m and beyond.

### 1.3 Reflector sight collimation and harmonisation: proof that aiming is untouched

The Revi 16B, the Mk II and the K-14 all project a reticle **collimated at infinity**: every
ray from the reticle reaching the eye is parallel to the sight axis. The reflector glass sits
**behind** (inside) the armour panel.

- The reticle's rays never pass through the armour glass.
- The target's rays do pass through it. They come out **parallel** to how they went in, only
  displaced by `d`.

The angle between the reticle and a target at range `R` therefore changes by `atan(d/R)`:

| Object | Range | Apparent shift (Fw 190, `d` = 23 mm) |
|---|---:|---:|
| Cowling edge | 1.04 m | 22 mrad = **1.26°** |
| Nose | 1.5 m | 15 mrad = 0.88° |
| Target | 50 m | 0.46 mrad = 0.026° |
| Target | 200 m | **0.11 mrad = 0.0066°** |
| Target | 400 m | 0.06 mrad |

A Revi ring is 60–100 mrad across and a line about 1 mrad wide, so the error at combat ranges
is two orders of magnitude below what anyone could see. The same argument covers the guns.
Harmonisation was done on the aircraft with the screen fitted, which also absorbs any residual
wedge angle `ε` between the faces (deviation `(n−1)·ε`).

In the game, the reticle is an angular pattern on the `ReflectorPane`, computed from the eye
position in the pane's local space (`cockpit_glass.gdshader`). The interior moves with the
camera, so the reticle is bit-for-bit where it was. The world target moves by `d/R`, exactly
as in the real aircraft (`CollimatedGunsight_IsUnaffectedWhileCowlingSinks`).

## 2. Historical data

Sources were audited for this study (2026-12-10). No primary source gives a rake angle, so
the rake column comes from our own cockpit models (§3). No period document gives a refractive
index. We use `n = 1.52` for soda-lime plate glass; the PVB or gelatine interlayers are
index-matched and contribute no internal refraction. Cast PMMA is `n = 1.49`.

| Type | Armour glass | Construction | Source | Confidence |
|---|---|---|---|---|
| Fw 190 A-8 | 50 mm | integral front panel (30 mm side quarters on some Sturm kits) | IPMS Stockholm, measured on the IWM A-8/R6 ([link](https://www.ipmsstockholm.se/home/focke-wulf-fw-190-a-8-in-detail-revisited)); Eduard ([link](https://info.eduard.com/en/01-07-2010/page-17)). "57 mm" appears only in game wikis | medium |
| Fw 190 D-9 | 50 mm (inferred from the A-8) | integral | as A-8 | low |
| Bf 109 G-6 | 2½ in (63.5 mm) + ¼ in Plexiglas plate with a drying cartridge in the gap | integral, double-glazed | *Tactical & Technical Trends* No. 23, 22 Apr 1943 ([link](https://lonesentry.com/articles/ttt07/me-109g.html)) | medium |
| Bf 109 K-4 | as G (unsourced) | integral (Werkschrift 2109 K-4: the front pane is the armour) | DCS K-4 manual, excerpt only | low |
| Spitfire IX / XIV | 1½ in (RAF fighter standard; unsourced for the Spitfire) | internal panel from the Mk Vc onward; earlier marks had an external screen | primary file: TNA AVIA 6/8706 (not consulted) | low |
| P-51D-25 | **1½ in** | integral flat front panel | AN 01-60JE-1, Fig. 8 "Armor Protection" ([link](https://everyspec.com/ARMY/ARMY-General/P-51D_POH_05APR1944_AN-01-60JE-4pdf_57079/)) | **high** |
| P-47D-25 | **1½ in** | integral | AN 01-65BC-1A (1945), Fig. 3 ([link](https://everyspec.com/ARMY/ARMY-General/P-47D-25--35_AIRCRAFT_PILOTS_OPERATING_INSTRUCTIONS_1945_57084/)) | **high** |
| Typhoon Ib | 1½ in (assumed, Hawker/RAF standard) | integral | unsourced | low |
| Tempest V | 1.5 in + 0.25 in = 1.75 in (44.5 mm) | integral, two layers | Ovčáčík & Susa, *Hawker Tempest* (2000), p. 3, via [Wikipedia](https://en.wikipedia.org/wiki/Hawker_Tempest) | medium |
| Me 262 A-1a | 90 mm | integral flat panel | uncited web and wiki figure | low |
| P-38J | 1½ in (assumed, USAAF standard) | built into the flat screen from J-10 onward | [Baugher](https://web.archive.org/web/20101103075208/http://joebaugher.com/usaf_fighters/p38_13.html) (layout only) | low |
| Bf 110 G-4 | 50 mm (assumed, German fighter practice) | armoured screen from the E series onward | forum citation of Mankau/Petrick | low |
| Mosquito FB VI | 1½ in (assumed) | flat bullet-proof screen instead of the bomber's V-screen | [historyofwar.org](https://www.historyofwar.org/articles/weapons_mosquito_intro.html) (layout only) | low |

**Period accounts.** No primary pilot account, AHT/Erprobungsstelle or RAE report about a
periscope effect was found, nor any period measurement. The claim lives in sim communities,
mostly about the Fw 190 "bar":

- [IL-2 forum](https://forum.il2sturmovik.com/topic/29371-fw190-windscreen-bar)
- [DCS forum](https://forum.dcs.world/topic/95403-reported-fw-190-cockpit-bar-answer-post-173/)

One DCS poster estimated about 1.5 cm, which is consistent with §1.

**Sim developers.**

- **DCS (Eagle Dynamics):** reportedly accepted the physics but said modelling it needs "two
  cameras and double rendering" ([thread](https://forum.dcs.world/topic/194615-so-about-the-bar)).
- **IL-2 Great Battles (1C):** a 2015 developer post quoted in 2022 says refraction is
  "possible, but both ways are very hurt for FPS" ([thread](https://forum.il2sturmovik.com/topic/78340-technical-challenges-connected-to-simulating-light-refraction-on-armored-windshields)).

The approach chosen here (§4.4) avoids that cost entirely.

Leads for better primary data:

- TNA AVIA 6/8706 (1940 bullet-proof windscreen)
- TNA AVIA 6/13459 (Fw 190 armour)
- The Messerschmitt Werkschriften for the Bf 109 K-4 and Me 262
- Air Ministry AP 1803/AP 2458

The thicknesses live in one table (`ArmoredWindscreenOptics.TryGetSpec`) with the confidence
recorded per row. Upgrading a value is a one-line change.

## 3. Our geometry: measured over-the-nose gain

`python3 tools/measure_windscreen_geometry.py` reads each shipped cockpit GLB's `ArmourPane`
(fitted exactly like the runtime `FitPane`) and exterior LOD0. Every angle is measured from
the hero pilot eye datum (`SpitfireCockpitMotionModel.GetHeroPilotEyeDatum`, the one table
the game uses). The tool reports:

- the pane's lean from vertical;
- the shift for a level look;
- the highest exterior occluder ahead of the eye on the centreline. Positive means above the
  level 0° gunsight boreline, i.e. the reticle centre;
- the shift along that over-nose ray, and the angle gained by the periscope.

Measured 2026-12-12, after the eye-datum fixes in §3.1:

| Type | Eye y | Glass | Rake | Level `d` | Pane dist. | Over-nose (bare) | Edge dist. | Shift there | Over-nose (through glass) | **Gain** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fw190-a8 | **0.762 m** | 50.0 mm | 55.5° | 23.0 mm | 0.63 m | −0.17° | 1.44 m | 23.1 mm | **−1.09°** | 0.92° |
| fw190-d9 (2026-12-23) | **0.783** | 50.0 | 56.1 | 23.3 | 0.573 | −0.22 | 1.37 | 23.5 | **−1.20** | 0.98 |
| bf109-g6 | 0.720 | 63.5+6.4 | 50.7 | 27.8 | 0.54 | −4.00 | 1.37 | 31.2 | −5.30 | **1.30** |
| bf109-k4 | 0.720 | 63.5+6.4 | 36.0 | 17.3 | 0.59 | −4.57 | 1.54 | 20.2 | −5.31 | 0.74 |
| spitfire-mk9 | **0.731** | 38.1 | 60.3 | 19.9 | 0.51 | −0.92 | 1.25 | 20.4 | −1.85 | 0.93 |
| spitfire-mk14 | **0.755** | 38.1 | 56.8 | 18.1 | 0.89 | −3.39 | 3.30 | 19.9 | −3.74 | 0.35 |
| p51d-25 (2026-12-27) | **0.710** | 38.1 | 60.7 | 20.2 | 0.52 | −6.08 | 2.18 | 23.6 | **−6.69** | 0.61 |
| p47d-25 | 0.400 | 38.1 | 41.9 | 11.6 | 0.79 | −6.26 | 2.69 | 14.1 | −6.56 | 0.30 |
| typhoon-1b | 0.660 | 38.1 | 52.1 | 15.9 | 0.68 | −2.05 | 0.96 | 16.8 | −3.06 | 1.01 |
| tempest-v | 0.737 | 44.4 | 52.0 | 18.4 | 0.82 | −2.78 | 1.07 | 20.0 | −3.64 | 0.86 |
| me262-a1a | **0.720** | 90.0 | 64.9 | 53.2 | 0.73 | −5.82 | 2.35 | 61.4 | −7.30 | **1.48** |
| p38j | 0.740 | 38.1 | 62.3 | 21.1 | 0.50 | −9.51 | 2.20 | 26.7 | −10.20 | 0.69 |
| bf110-g4 | 0.905 | 50.0 | 56.9 | 23.8 | 0.87 | −7.94 | 2.02 | 29.5 | −8.78 | 0.84 |
| mosquito-fb6 | 0.850 | 38.1 | 57.3 | 18.4 | 0.88 | −13.16 | 1.51 | 25.9 | −14.14 | 0.98 |

Bold eye heights changed on 2026-12-12 (§3.1). The Mosquito eye also moved 28 mm inboard
(x −0.238 → −0.210 m).

Readings:

- **Fw 190 is the case the owner described, and it is fixed.** Both Fw 190s used to fall
  through to the generic fighter eye (y 0.720 m). The cowling crown is y 0.758 m (A-8) and
  0.778 m (D-9), so it stood +1.91° / +3.82° above the boreline bare and still +0.74° /
  +2.28° above it through the glass. The '+' was aimed into solid cowling. The hero eyes now
  sit just above the crown. Bare (`--no-glass-refraction`), the crown grazes the boreline
  (−0.17° / −0.11°). Through the 50 mm glass it drops 1.09° / 1.26° under the reticle centre.
- **Why the A-8 gain fell from 1.18° to 0.92°.** The crown is flat from 1.15 m to 1.55 m
  ahead (y 0.7575–0.7577 m). Seen from eye height, the binding point is now the **far** end of
  that flat run (1.44 m), and the periscope lowers far points less (`d/L`). The D-9's shorter
  flat crown binds at 1.22 m.
- **Proportions.** The gain is largest where the glass is thick (Bf 109 G, Me 262) or the
  cowling is close (Fw 190, Typhoon). It is smallest where the pane is near-vertical (P-47D
  at 41°) or the nose is far away (P-51D, Spitfire XIV).
- **Caveat.** These angles consider the **exterior** hull only. Interior parts (coaming, sight
  body, frames) are inside the glass and do not move with the periscope. §3.1 measures them
  separately.

### 3.1 Gunsight boreline audit (2026-12-12)

The owner's Fw 190 D-9 screenshot showed the reticle '+' aimed into the cowling crown, so
the whole 14-fighter set was audited along the **level gunsight boreline**: the aircraft
−Z axis from the hero eye, where the collimated reticle is drawn (`cockpit_glass.gdshader`).
`measure_windscreen_geometry.py --check` now also reports:

- **roof** headroom straight up;
- the `ReflectorPane` centroid relative to the eye, and whether the boreline hits the glass;
- the nearest **opaque interior** part on the centreline below and above the boreline,
  inside the windscreen. This is a ray cast against the gate copy, so it names the part;
- the runtime `ComputeEyeShift` **weight** for a level aim and a −2° nose-down aim, and how
  far inside the pane border each ray passes.

It fails a fighter when any of these holds:

- the nose through the glass is less than 1° under the boreline;
- either weight is below 1;
- the boreline misses the reflector;
- an opaque part sits on the crosshair (±0.75°).

Parts inside the reticle ring only (1.375° classic, 1.72° K-14 gyro) are printed as
warnings.

**Findings at the shipped state (before this pass):**

| Type | Problem | Cause |
|---|---|---|
| fw190-a8 / d9 | '+' on the cowling: crown +1.91° / +3.82° bare, +0.74° / +2.28° through glass; −2° aim weight 0.52 / 0.60 | Generic 0.720 m eye, 38 / 58 mm under the crown; the boreline passed 45–50 mm above the pane's bottom edge, inside the 10 cm border band |
| me262-a1a | '+' drawn on the armour-glass **top frame bar** (`Armour rebate`, 0.0°); level weight 0.71 | Eye 0.747 m level with the pane's top edge (0.753 m) |
| spitfire-mk14 | Bottom armour frame 0.2° under the '+'; −2° aim **misses the pane** by 52 mm (weight 0) | Eye 0.720 m only 10 mm above the pane's bottom edge (0.710 m) |
| mosquito-fb6 | '+' on the glycol defrost tube and port windscreen mullion (0.0°); weights 0.83 | Eye x −0.238 m sat on the mullion's inner edge (−0.237 m); the tube ran up the glass |
| spitfire-mk9 | Ring bottom on the windscreen deck fairing (−1.05°); −2° aim weight 0.58 | Eye 11 mm below its own reflector centre |
| typhoon-1b / tempest-v | −2° aim weight 0.93 / 0.89 | Boreline 30–34 mm inside the pane border |

**Fixes:**

- **Fw 190 A-8 / D-9:** hero eyes (0, 0.762, 0.05) / (0, 0.780, 0.05).
  - The Revi 16 B and EZ 42 heads are lifted so the `ReflectorPane` centre is computed from
    the eye datum (0.0 mm offset).
  - The Revi rides on a pressed cradle with gussets. The EZ 42 gets a tall gyro housing on
    the original shoe, carrying the wingspan-table crash pad.
  - The headrests follow the head, staying 12 mm under the armour plate.
- **Me 262:** eye y 0.747 → 0.720, Revi head lowered with it. The top frame is now +2.2°
  above the boreline. Headroom 95 → 122 mm. Gate: 3 pre-existing failures fixed (two Revi
  parts through the skin, eye encroachment).
- **Spitfire XIV:** eye y 0.720 → 0.755, G.G.S. Mk IID head on a riser. The bottom frame is
  now −2.1° and the −2° aim passes 15 mm inside the glass.
- **Mosquito:** eye and Mk II sight 28 mm inboard (x −0.210, the pilot leaning onto the
  sight). The defrost tubes now ride on the side rebate channels. The boreline is 52 mm
  inside the pane edge.
- **Spitfire IX:** eye y 0.720 → 0.731, onto its existing reflector centre. The deck fairing
  drops to −1.8°. No GLB change.
- **Soft border band:** `ArmoredWindscreenView` now passes `FrameEdgeBlendOutsetM` (§4.4,
  step 3). The fade lies wholly outside the glass, so every view-centre ray through the
  armour gets the full shift. The default `ComputeEyeShift` band is unchanged.

**Result:** `--check` passes for all 14 fighters.

- Nose through the glass ≤ −1.09° everywhere.
- Weight **1.000** at 0° and −2° everywhere.
- Every reticle on its reflector glass.
- No opaque part on any crosshair.

The runtime log confirms it per cockpit, for example: `[cockpit] armoured windscreen
fw190-d9: rake 56.1 deg …, level-sight shift 23.3 mm, boreline weight 0 deg 1.000 / -2 deg
1.000`. A weight below 1 now raises a warning.

**Remaining ring notes (cosmetic, the crosshair is clear):**

- P-51D: solved 2026-12-27 with the eye at its real station (spec 0139). Nothing stands above
  the boreline and the K-14A scale housing starts at −4.4°, both outside the 1.72° ring.
- Tempest V and Mosquito: the sight's own projector/collimator lens shows at −1.45° /
  −1.15°.
- Fw 190 A-8 / D-9: through the glass, the far crown (−1.09° / −1.26°) is tangent to the
  bottom of the 1.375° ring. A ring fully clear of the crown would need the A-8 eye above
  0.769 m, past its 0.762 m upper bound. It would push the D-9 panel past the 25° geometry
  gate (24.8° at 0.780 m).
- A-8 headroom straight up is 213.5 mm. Its flat hood slopes down aft of the eye, so 220 mm
  and a crown ≥ 1° under the reticle are mutually exclusive at z 0.05 m. The gate's head
  clearance (nearest canopy or frame) is 350 mm.

**Proof (D-9, the owner's case):** `fw190-d9-zoom-ab.jpg` in
[`docs/media/cockpits/windscreen-refraction/`](../media/cockpits/windscreen-refraction/)
(30° zoom, look −0.02 rad).

- Refraction off (top): the green crown passes just under the '+' centre and cuts through the
  lower ring.
- Refraction on (bottom): the crown and the coastline drop about 25 px. The '+' sits on open
  sky above the horizon, with the crown tangent to the bottom of the ring.

`fw190-a8-zoom-ab.jpg` shows the same for the A-8 (grey crown). Forward, look-down and sight
detail views are in [`docs/media/cockpits/gunsight-geometry-pass/`](../media/cockpits/gunsight-geometry-pass/)
(`tools/capture_gunsight_views.sh`).

## 4. Rendering options in Godot 4.7 Forward+

### 4.1 Screen-space refraction (`hint_screen_texture`): cannot work

The armour pane is drawn in the transparent pass, after the opaque cowling has written colour
and depth. The pixels behind the cowling, which hold the terrain the periscope should reveal,
**were never rendered**. A screen-space warp can only move pixels that are already there, so
it would smear the cowling rather than look over it. The effect needs new geometry visibility
from a different viewpoint, which is a camera problem, not a post-process one.

### 4.2 Second camera: a "periscope portal" `SubViewport` on the pane

A second `Camera3D` with the same basis and projection, placed at `eye + d·ê` and rendered
into a `SubViewport`, then sampled at `SCREEN_UV` on the `ArmourPane`, is **optically exact**
for a constant `d`. Each pixel's ray keeps its direction and has its origin displaced, which is
exactly what the slab does. The game already uses this pattern for the Spitfire mirror
(192×64 at 15 Hz).

**Measured cost.** A throwaway probe (not committed) on the Fw 190 A-8 cockpit at 300 m over
Normandy, 1280×720, Radeon RX 9060 XT. Each figure is the mean of 600 frames after 240
warm-up frames, from `RenderingServer.ViewportGetMeasuredRenderTimeGpu`. Two repeats agreed
within 0.01 ms.

| Configuration | Main view GPU | Portal GPU | Total GPU |
|---|---:|---:|---:|
| baseline | 1.41 ms | — | 1.41 ms |
| full-frame portal | 1.41 ms | 1.70 ms | 3.11 ms (+121%) |
| windscreen-cropped portal (40%×40% frustum, 512×288) | 1.39 ms | 1.05 ms | **2.44 ms (+74%)** |

Cropping saves fill rate but not the per-view work, which a second camera repeats:

- culling;
- draw-call submission for terrain, far mesh, forests and structures;
- directional shadow cascades;
- volumetric-fog froxels;
- sky.

Beyond cost, a portal needs several more things to look right:

- **No double tonemapping.** The `SubViewport` output is already tonemapped, so it needs a
  linear-tonemap environment copy with `use_hdr_2d`, or the glare, exposure and AgX curves
  don't match the surrounding glass.
- **Matched TAA/FXAA history** to avoid edge shimmer at the pane border.
- **A dedicated render layer** so the portal camera skips the interior.
- **Its own fog and shadow state.**

It is the right tool only if GPU headroom ever becomes free. It would also add one effect the
chosen method lacks: the visible image step at the armour-pane border (§4.4, residual 3).

### 4.3 Moving the eye alone: wrong

Raising the cockpit camera by `d` moves the **interior** relative to the eye. The panel,
frames and reflector glass shift by `d`, the seat geometry and head box become wrong, and the
pilot sees the inside of the cockpit from a point they don't occupy. The interior must not see
the periscope.

### 4.4 Chosen: optical eye-point compensation with interior counter-shift

Per frame, in the cockpit camera code (`Main.UpdateCamera` and `MultiplayerMain`):

1. Take the eye and the view direction in the aircraft frame. They include head tracking,
   seat height and cockpit-life offsets, but not camera-shake impulses.
2. `ArmoredWindscreenView` fits the cockpit's own `ArmourPane` mesh **once per cockpit
   instance** (`ArmoredWindscreenOptics.FitPane`: area-weighted, forward-oriented face normals;
   a second pass rejects a slab's edge faces). It checks the fitted rake against the database
   and warns if they differ by more than 3°. The fit is self-correcting when a cockpit GLB is
   rebuilt.
3. `ComputeCockpitEyeShift` (runtime viewport evaluator, 2027-01-01) computes the exact
   minimum angle `ψ` from the camera gaze ray to the `ArmourPane` rectangle from the pilot's
   actual displaced eye (`AngularDistanceToPaneRad`, closed-form on the interior + 4 edges,
   continuous even when `look · normal <= 0`). While `ψ <= 25°` (`DefaultViewportFullAngleDeg`),
   it holds `Weight = 1.0` and evaluates the slab's Snell's-law shift along the forward optical
   boreline (`ShiftVector(forward, normal, spec)`), then fades `C¹`-smoothly to `0.0` by
   `ψ = 50°` (`DefaultViewportFadeEndAngleDeg`) when the pilot turns out to the side canopy,
   checks six, or looks straight up/down with the windscreen out of view. This replaces the
   earlier single-centre-pixel test (`ComputeEyeShift` with `FrameEdgeBlendOutsetM`), which
   dropped refraction — causing the cowling to jump 2–3 cm higher — whenever an off-center
   6-DOF head offset, default `-5.7°` / panel-glance pitch, or moderate ±15° forward yaw moved
   the single centre pixel off the narrow `ArmourPane` rectangle (or shrank the vertical shift
   when pitching up). Single-ray `ComputeEyeShift` remains the gunsight boreline audit tool
   (`BorelineWeight` and `measure_windscreen_geometry.py --check`, `W 0°/-2° = 1.000`).
4. The camera moves by `d·ê` and the cockpit root moves by the same vector, using the existing
   `SetCockpitPanelOffset` path that the cockpit-life vibration already uses.

What the pilot sees, compared with the exact optics:

| Element | Error |
|---|---|
| Interior, instruments, frames, reflector reticle | **0** (pixel-identical apart from shadow-texel and dither noise) |
| World through the armour pane on the view-centre ray | **0** |
| World elsewhere through the pane | The shift varies with incidence across the pane. Fw 190: ±10° from centre gives 17–30 mm against the 23 mm used. At the cowling (1 m) that is ±0.4° of image position at the pane edges; at 50 m it is under 0.01°. Head-look puts the region of interest at the centre, where the error is zero. |
| World through thin side and quarter glazing while looking forward | Seen from the shifted eye. Distant scenery: 0. Near hull parts (wing roots 2–4 m away): ≤ `d/L` ≈ 0.3–0.6°, in peripheral vision. |
| Image step at the armour-pane border | Not reproduced. Near objects should jump by `d/L` across the frame bar; the bar itself hides most of it. |

**Rejected refinement.** A depth-aware reprojection on the thin side glazing (sample the
screen at the parallax `−d·ê/z`) would remove the last two residuals for one screen copy.
Not worth the shader complexity for a sub-degree peripheral effect.

**Settings.** `Armoured glass refraction` (Launcher and in-game Settings, five locales;
`settings.cfg [game] armored_glass_refraction`, default **on**). CLI:
`--glass-refraction` / `--no-glass-refraction`.

**Fallbacks.** Without a detailed cockpit (`--legacy-cockpit`, headless, bombers) there is no
`ArmourPane` or no spec, and the offset is exactly zero. The simulation, network state and
replays are untouched: this is a render-only camera offset. Multiplayer uses the same class.

## 5. Verification

- **Unit tests:** `ArmoredWindscreenOpticsTests`, 39 cases.
  - Closed form against an independent vector Snell trace, with zero angular deviation.
  - Limits `t→0`, `α→0`, `n→1`, grazing and paraxial; monotonicity.
  - Upward periscope sign, and perpendicularity for depressed rays.
  - Collimation bound and Fresnel values.
  - Database coverage, Fw 190 ≥ 20 mm and Me 262 ≥ 35 mm lift, two-ply additivity.
  - Pane fit on single-sheet and two-face slabs; border fade continuity.
  - 2026-12-12 additions:
    - Zero outset is bit-identical to the default band.
    - With `FrameEdgeBlendOutsetM`, the weight is exactly 1 everywhere on the glass.
    - Fw 190 A-8/D-9 hero eyes keep weight 1 at 0° and −2°. The old 0.720 m datum is the
      regression case.
    - The measured cowl crown grazes the boreline bare and sits ≥ 1° under the reticle
      through the glass.
  - 2027-01-01 additions (`ComputeCockpitEyeShift` / `AngularDistanceToPaneRad`):
    - Centered forward view matches single-ray `ComputeEyeShift` bit-for-bit.
    - Off-center 6-DOF head translations (`±10 cm` X, `-7..+8 cm` Y, `-12..+6 cm` Z) and
      off-axis forward looks (`±15°` yaw/pitch) hold `Weight == 1.0` and constant periscope
      lift across representative fleet fighters (`fw190-d9`, `fw190-a8`, `spitfire-mk9`,
      `p51d-25`, `bf109-g6`, `me262-a1a`) with zero cowling jump.
    - Regression contrast on `fw190-d9` proves the old single-ray path dropped `Weight < 0.5`
      on off-center/angled forward poses while `ComputeCockpitEyeShift` holds `1.0`.
    - Smooth monotonic fade to `0.0` at 90° side, 145° rear, +75° up, and -60° down; safe
      handling of out-of-cockpit/degenerate inputs; 0 B allocated and bit-identical repeats.
- **Boreline audit:** `python3 tools/measure_windscreen_geometry.py --check` (§3.1) and the
  per-cockpit `[cockpit] armoured windscreen … boreline weight` log line.
  - Bit-identical repeat and **0 B** allocated over 2,000 iterations.
- **Matched captures:** `tools/capture_windscreen_refraction.sh` →
  [`docs/media/cockpits/windscreen-refraction/`](../media/cockpits/windscreen-refraction/).
  Each pair is identical (same spawn, delay, locked look) apart from `--no-glass-refraction`.
  `*-ab.jpg` stacks the pane region before (top) and after (bottom).
  - **Fw 190 A-8 / D-9, 30° zoom (recaptured 2026-12-12 at the new eyes):** the crown sinks
    about 25 px (≈ 1°) from cutting through the ring to tangent with its bottom. The '+' moves
    from the cowling onto open sky; the reticle and the sight are unchanged.
  - **Me 262:** largest shift (53 mm level). Recaptured 2026-12-12: the '+' is now below the
    armour-glass top frame bar instead of on it.
  - **Spitfire IX, XIV, Mosquito, P-51D:** smaller but visible nose drop. The IX, XIV and
    Mosquito were recaptured 2026-12-12 with their new eyes.
- **Frame time:** see §6.

## 6. Frame-time measurement

The shipped method was measured with a temporary probe (not committed):
`RenderingServer.ViewportGetMeasuredRenderTimeGpu/Cpu` on the main viewport and wall-clock
frame time, mean of 600 frames after 240 warm-up frames.

- Fw 190 A-8 cockpit, Normandy at 300 m, look pitch −0.05 rad, 1280×720.
- Radeon RX 9060 XT, under `flock /tmp/iron-skies-gpu.lock`.
- Three alternating pairs. The live shift read 24.9 mm with refraction on.

| Run | Refraction | GPU | Render CPU | Frame |
|---|---|---:|---:|---:|
| 1 | off | 3.206 ms | 0.674 ms | 4.160 ms |
| 1 | **on** | 3.200 ms | 0.611 ms | 4.167 ms |
| 2 | off | 3.202 ms | 0.666 ms | 4.176 ms |
| 2 | **on** | 3.201 ms | 0.630 ms | 4.164 ms |
| 3 | off | 3.731 ms¹ | 1.974 ms¹ | 4.247 ms |
| 3 | **on** | 3.206 ms | 0.692 ms | 4.170 ms |

¹ Outlier: a render-CPU spike while sibling jobs were running on the machine.

**Result: Δ GPU = 0.000 ± 0.005 ms, Δ frame = 0.00 ± 0.01 ms.** The method adds no draw call,
pass or texture; its CPU work is one ray–plane intersection and two square roots per frame.

For comparison, the `SubViewport` portal in §4.2 added **+1.05 ms** cropped and **+1.70 ms**
full-frame. That probe ran earlier the same day under different flags (cockpit life on, look
unlocked) with a 1.41 ms GPU baseline, so read its numbers as a delta against its own
baseline.

## 7. Reproduce

```bash
python3 tools/measure_windscreen_geometry.py --check    # §3 table + §3.1 boreline audit
python3 tools/measure_windscreen_geometry.py --eye fw190-a8=0,0.762,0.05 fw190-a8   # try an eye
dotnet test --filter FullyQualifiedName~ArmoredWindscreen
XDG_DATA_HOME=/tmp/is-windscreen-xdg ./tools/capture_windscreen_refraction.sh [aircraft ...]
XDG_DATA_HOME=/tmp/is-windscreen-xdg ./tools/capture_gunsight_views.sh aircraft [aircraft ...]
```
