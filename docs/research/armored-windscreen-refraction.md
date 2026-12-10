# Armoured windscreen refraction ("periscope effect")

**Status:** complete — implemented on `feature/armored-windscreen-refraction` (2026-12-10)
**Owner area:** rendering, cockpit optics · spec [0016](../specs/0016-photoreal-cockpits.md)
**Code:** `src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs`,
`game/scripts/ArmoredWindscreenView.cs`, tests in
`tests/IronSkies.FlightModel.Tests/ArmoredWindscreenOpticsTests.cs`
**Tools:** `tools/measure_windscreen_geometry.py`, `tools/capture_windscreen_refraction.sh`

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
(fitted exactly like the runtime `FitPane`) and exterior LOD0. It reports:

- the pane's lean from vertical;
- the shift for a level look;
- the highest exterior occluder ahead of the eye on the centreline (positive = above the
  horizon);
- the shift along that over-nose ray, and the angle gained by the periscope.

| Type | Glass | Rake | Level `d` | Pane dist. | Over-nose (bare) | Edge dist. | Shift there | Over-nose (through glass) | **Gain** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fw190-a8 | 50.0 mm | 55.5° | 23.0 mm | 0.63 m | +1.91° | 1.04 m | 21.7 mm | +0.74° | **1.18°** |
| fw190-d9 | 50.0 | 58.0 | 24.6 | 0.44 | +3.82 | 0.82 | 22.1 | +2.28 | **1.54** |
| bf109-g6 | 63.5+6.4 | 50.7 | 27.8 | 0.54 | −4.00 | 1.37 | 31.2 | −5.30 | **1.30** |
| bf109-k4 | 63.5+6.4 | 36.0 | 17.3 | 0.59 | −4.57 | 1.54 | 20.2 | −5.31 | 0.74 |
| spitfire-mk9 | 38.1 | 60.3 | 19.9 | 0.51 | −0.41 | 1.25 | 20.2 | −1.34 | 0.92 |
| spitfire-mk14 | 38.1 | 56.8 | 18.1 | 0.89 | −2.73 | 3.01 | 19.5 | −3.11 | 0.37 |
| p51d-25 | 38.1 | 60.4 | 20.0 | 1.37 | −5.06 | 2.88 | 22.8 | −5.52 | 0.45 |
| p47d-25 | 38.1 | 41.9 | 11.6 | 0.90 | −7.77 | 2.80 | 14.7 | −8.07 | 0.30 |
| typhoon-1b | 38.1 | 52.1 | 15.9 | 0.68 | −2.05 | 0.96 | 16.8 | −3.06 | 1.01 |
| tempest-v | 44.4 | 52.0 | 18.4 | 0.82 | −2.78 | 1.07 | 20.0 | −3.64 | 0.86 |
| me262-a1a | 90.0 | 64.9 | 53.2 | 0.74 | −6.48 | 2.35 | 62.4 | −7.85 | **1.38** |
| p38j | 38.1 | 62.8 | 21.3 | 0.50 | −9.51 | 2.20 | 27.0 | −10.21 | 0.70 |
| bf110-g4 | 50.0 | 56.9 | 23.8 | 0.87 | −7.94 | 2.02 | 29.5 | −8.78 | 0.84 |
| mosquito-fb6 | 38.1 | 57.3 | 18.4 | 0.89 | −13.51 | 1.30 | 26.1 | −14.61 | 1.09 |

Readings:

- **Fw 190 is the case the owner described.** With the default fighter eye datum (0.720 m),
  the Fw 190's cowling top 1 m ahead (y 0.755 m) sits **above the bare eye's horizon**. The
  periscope pulls it from +1.9° to +0.7°, about a 60% reduction of the blocked band above
  the horizon. The D-9's longer nose behaves the same.
- **Proportions.** The gain is largest where the glass is thick (Bf 109 G, Me 262) or the
  cowling is close (Fw 190, Typhoon). It is smallest where the pane is near-vertical (P-47D
  at 41°) or the nose is far away (P-51D, Spitfire XIV).
- **Caveat.** These angles consider the **exterior** hull only. In some cockpits the interior
  coaming or the sight's base is the binding occluder for part of the field. The periscope
  cannot help there: those parts are inside the glass, and the game keeps them exactly where
  they were. The Fw 190 captures show both: the MG 131 bulges sink below the coaming, while
  the coaming itself stays put.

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
3. `ComputeEyeShift` intersects the **view-centre ray** with the pane rectangle and computes
   the exact Snell's-law shift vector `d·ê` for that ray. It weights the result with a smooth
   10 cm band centred on the pane border, so looking left, right or up through thin glazing
   returns smoothly to the bare eye.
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

- **Unit tests:** `ArmoredWindscreenOpticsTests`, 22 cases.
  - Closed form against an independent vector Snell trace, with zero angular deviation.
  - Limits `t→0`, `α→0`, `n→1`, grazing and paraxial; monotonicity.
  - Upward periscope sign, and perpendicularity for depressed rays.
  - Collimation bound and Fresnel values.
  - Database coverage, Fw 190 ≥ 20 mm and Me 262 ≥ 35 mm lift, two-ply additivity.
  - Pane fit on single-sheet and two-face slabs; border fade continuity.
  - Bit-identical repeat and **0 B** allocated over 2,000 iterations.
- **Matched captures:** `tools/capture_windscreen_refraction.sh` →
  [`docs/media/cockpits/windscreen-refraction/`](../media/cockpits/windscreen-refraction/).
  Each pair is identical (same spawn, delay, locked look) apart from `--no-glass-refraction`.
  `*-ab.jpg` stacks the pane region before (top) and after (bottom).
  - **Fw 190 A-8, 30° zoom:** cowling bulges and prop arc sink 25 px ≈ 1.04° (cross-correlated
    per column); the horizon band opens over the nose; reticle and Revi unchanged.
  - **Me 262:** largest shift (53 mm level).
  - **Spitfire IX, P-51D:** smaller but visible nose drop.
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
python3 tools/measure_windscreen_geometry.py            # §3 table
dotnet test --filter FullyQualifiedName~ArmoredWindscreen
XDG_DATA_HOME=/tmp/is-windscreen-xdg ./tools/capture_windscreen_refraction.sh [aircraft ...]
```
