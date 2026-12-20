# WW2 Bomber Crew Positions, Bombardier Stations, and Control Handoff

**Scope:** Coordinate-grounded engineering reference for Iron Skies WW2 multi-crew bombing stations, optical nose geometry, bombardier control hardware, pilot-to-bombardier handoff doctrine, solo-player camera/autopilot ergonomics, and multiplayer shared-crew design hooks across the entire 27-aircraft fleet (`12` multi-crew/bomber types, `13` single-seat/twin-seat fighter-bombers, and `2` unarmed types).

**Branch baseline:** `feature/0061-ww2-bombing` at `6ebed93a` (read-only audit of airframe GLBs, Blender builders, C# visual/camera contracts, `aircraft.json`, `gunners.json`, and `loadouts.json`). No code or asset files are modified by this document.

**Historical honesty convention:** Every station clearly distinguishes between (a) verified repo mesh/code values, (b) primary-manual / handbook data, and (c) engineering estimates or unmodelled geometry gaps. Solid-nose variants (`a20g`, `mosquito-fb6`), single-seat jet bombing (`ar234-b2`), the opaque chin on `b24j_lod0.glb`, and the transport-derived `ju52-3m` are documented truthfully as modelled rather than assuming fictional glass noses.

---

## 1. Coordinate Frame Contract & Repo Audit

### 1.1 Exact Axis Mapping

Iron Skies uses four right-handed coordinate frames (all metres, aircraft origin at centre of gravity / simulation body origin for aircraft-local frames):

| Frame | Forward (Nose) | Right (Starboard) | Up | Down | Conversion from Body `(bx, by, bz)` | Source (Verified) |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **Blender authoring** | `+Y` | `+X` | `+Z` | `-Z` | `(by, bx, -bz)` | [`tools/blender/aircraft_common.py`](../../../tools/blender/aircraft_common.py) L6–L8 |
| **Iron Skies Body (sim)** | `+X` | `+Y` | `-Z` | `+Z` | `(bx, by, bz)` | [`game/scripts/SimBridge.cs`](../../../game/scripts/SimBridge.cs) L27–L37 |
| **Godot local (aircraft node)** | `-Z` | `+X` | `+Y` | `-Y` | `(by, -bz, -bx)` | [`game/scripts/FleetContrailFx.cs`](../../../game/scripts/FleetContrailFx.cs) L148–L149; [`FleetExhaustAndPropModel.cs`](../../../game/scripts/FleetExhaustAndPropModel.cs) L187–L188 |
| **Simulation World (ENU)** | — | `+X` East | `+Z` Up | `-Z` | rotated by `orientation` | [`game/scripts/SimBridge.cs`](../../../game/scripts/SimBridge.cs) L8–L25 |

Inverse conversions (exact, no sign ambiguity):

```text
Godot (gx, gy, gz)   -> Body    (bx, by, bz)   = (-gz,  gx, -gy)
Body  (bx, by, bz)   -> Godot   (gx, gy, gz)   = ( by, -bz, -bx)
Blender (lx, ly, lz) -> Body    (bx, by, bz)   = ( ly,  lx, -lz)
Blender (lx, ly, lz) -> Godot   (gx, gy, gz)   = ( lx,  lz, -ly)
```

Pitch angle sign convention for look direction vectors:
- In **Body frame** (`+Z` down): `pitch_deg = -asin(look_body.Z)`. Looking downward at `35°` below the datum gives `look_body = (+0.819, 0, +0.574)`.
- In **Godot local** (`+Y` up, `-Z` forward): `look_godot = (0, -0.574, -0.819)`.

### 1.2 Verified Existing Eye Datums, Bomb-Bay Cameras & Nose Gunner Pivots

The table below collects every already-shipped anchor for the 12 bomber directories so bombardier cameras, eyepiece views, and bomb-bay transitions share one consistent spatial datum.

| Aircraft ID | Pilot Eye — Body `(X, Y, Z)` m | Pilot Eye — Godot `(X, Y, Z)` m | GLB Nose Span — Godot `Z` `[tip..aft]` m | GLB Overall Len m | `ExteriorOpticalGlass` Node? | `BombBayVisual` Spec? | `gunners.json` Nose Pivot (Body m) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `b17g` | `(+2.250, -0.420, -0.345)` | `(-0.420, +0.345, -2.250)` | `[-6.18 .. +15.62]` | `21.81` | **Yes** (`Z=-6.16`) | **Yes** (`Clamshell`) | `chin: [+4.4, 0.0, +1.3]` |
| `b24j` | `(+3.400, -0.410, -1.080)` | `(-0.410, +1.080, -3.400)` | `[-7.42 .. +12.07]` | `19.49` | No (opaque chin) | **Yes** (`RollUp`) | `nose: [+7.04, 0.0, -0.19]` |
| `lancaster-b1` | `(+3.860, -0.340, -1.620)` | `(-0.340, +1.620, -3.860)` | `[-7.17 .. +12.91]` | `20.08` | **Yes** (`Z=-7.01`) | **Yes** (`Clamshell`) | `nose: [+6.0, 0.0, 0.0]` |
| `halifax-b3` | `(+4.300, -0.300, -1.120)` | `(-0.300, +1.120, -4.300)` | `[-8.20 .. +12.62]` | `20.82` | **Yes** (`Z=-7.77`) | **Yes** (`Clamshell`) | `nose: [+7.71, 0.0, +0.31]` |
| `b25j` | `(+2.550, -0.270, -1.135)` | `(-0.270, +1.135, -2.550)` | `[-5.69 .. +9.75]` | `15.44` | Merged (`ExteriorGlassClear`) | No | `nose: [+4.7, 0.0, 0.0]` |
| `b26b` | `(+1.750, -0.270, -1.145)` | `(-0.270, +1.145, -1.750)` | `[-6.68 .. +10.85]` | `17.53` | Merged (`ExteriorGlassClear`) | No | `nose: [+6.1, 0.0, 0.0]` |
| `he111-h16` | `(+2.260, -0.285, -0.715)` | `(-0.285, +0.715, -2.260)` | `[-4.49 .. +11.57]` | `16.06` | **Yes** (`Z=-3.89`) | No | `nose: [+3.8, 0.0, 0.0]` |
| `ju88-a4` | `(+2.080, -0.220, -1.955)` | `(-0.220, +1.955, -2.080)` | `[-3.98 .. +9.72]` | `13.70` | No (in `ExteriorGlass`) | No | `nose: [+4.7, 0.0, 0.0]` |
| `ar234-b2` | `(+3.500,  0.000, -0.220)` | `( 0.000, +0.220, -3.500)` | `[-5.05 .. +7.58]` | `12.62` | No (frameless dome) | No | None (unarmed) |
| `a20g` | `(+1.520,  0.000, -1.120)` | `( 0.000, +1.120, -1.520)` | `[-5.34 .. +9.27]` | `14.61` | Solid nose (`NoseCameraLens`) | No | None (`6` fixed guns) |
| `mosquito-fb6` | `(+0.905, -0.238, -0.850)` | `(-0.238, +0.850, -0.905)` | `[-3.51 .. +8.82]` | `12.33` | Solid nose | No | None (`8` fixed guns) |
| `ju52-3m` | `(+2.160, -0.310, -1.290)` | `(-0.310, +1.290, -2.160)` | `[-4.12 .. +13.88]` | `18.00` | Windshield only | No | None (`dorsal` only) |

Sources: pilot eye datums from [`game/scripts/SpitfireCockpitMotionModel.cs`](../../../game/scripts/SpitfireCockpitMotionModel.cs) L604–L617; GLB node bounds extracted directly from `game/assets/aircraft/<id>/model/<id>_lod0.glb`; bomb-bay specs from [`game/scripts/BombBayVisual.cs`](../../../game/scripts/BombBayVisual.cs) L34–L88; nose mounts from `game/assets/aircraft/<id>/gunners.json`.

Existing `BombBayVisual.cs` bounds & camera poses (converted to Body frame for cross-checking against bombardier stations):

| Aircraft ID | Bay Body `X` `[aft..fwd]` m | Bay `Y` `[-hw..+hw]` m | Bay Body `Z` `[top..bot]` m | Bay Cam — Body `(X, Y, Z)` m | Bay Cam — Godot `(X, Y, Z)` m | Look — Body `(X, Y, Z)` m | FOV | Style |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `b17g` | `[-2.55, +1.55]` | `[-0.72, +0.72]` | `[+0.60, +2.18]` | `(+1.32, +0.12, +1.28)` | `(+0.12, -1.28, -1.32)` | `(-0.90, 0.00, +3.50)` | `64°` | `Clamshell` |
| `b24j` | `[-3.80, +0.65]` | `[-0.84, +0.84]` | `[+0.38, +1.78]` | `(+0.42, +0.12, +1.02)` | `(+0.12, -1.02, -0.42)` | `(-1.55, 0.00, +3.40)` | `64°` | `RollUp` |
| `lancaster-b1` | `[-3.55, +3.15]` | `[-0.68, +0.68]` | `[+0.18, +1.42]` | `(+2.75,  0.00, +0.78)` | `( 0.00, -0.78, -2.75)` | `(-0.55, 0.00, +3.20)` | `66°` | `Clamshell` |
| `halifax-b3` | `[-3.50, +3.30]` | `[-0.68, +0.68]` | `[+0.20, +1.40]` | `(+2.85,  0.00, +0.78)` | `( 0.00, -0.78, -2.85)` | `(-0.45, 0.00, +3.25)` | `66°` | `Clamshell` |

*Note on `BombBayVisual` coverage:* `AircraftVisual.BombBay.cs` L54–L63 hides the procedural bomb bay whenever `_cockpitView` is true (`if (!_supportsBombBay || _cockpitView)`), and only the four heavy bombers above are registered in `BombBayVisual.Specs`. Adding animated bays for `b25j`, `b26b`, `he111-h16`, `ju88-a4`, `a20g`, `mosquito-fb6`, and `ju52-3m` is Phase 3+ work (see ordnance research doc).

### 1.3 Repo Coordinate & Geometry Audit Findings (Bugs / Gaps Found)

1. **Bug in `GunnerVisual.cs` L145 (fore/aft sign inversion):**
   [`game/scripts/GunnerVisual.cs`](../../../game/scripts/GunnerVisual.cs) L144–L145 converts `gunners.json` body-frame pivots via:
   ```csharp
   Vector3 local = new((float)pivot.Y, (float)-pivot.Z, (float)pivot.X);
   ```
   Every other converter in the repository ([`FleetContrailFx.cs`](../../../game/scripts/FleetContrailFx.cs) L149, [`FleetExhaustAndPropModel.cs`](../../../game/scripts/FleetExhaustAndPropModel.cs) L188, and [`SimBridge.cs`](../../../game/scripts/SimBridge.cs) L31–L37) uses **`(float)-pivot.X`** because Godot forward is **`-Z`**. Consequently, defensive muzzle flashes currently render mirrored fore/aft relative to the actual turret mounts (e.g., B-17G chin flashes at tail and tail flashes at nose). Fix separately in code; do not copy line 145.
2. **Stale `ju88-a4` nose gunner pivot:** `game/assets/aircraft/ju88-a4/gunners.json` sets `"nose": [4.7, 0.0, 0.0]`, which sits **0.72 m ahead** of the `ju88-a4_lod0.glb` nose tip (`Body X = +3.98 m`). Actual nose glazing ends at `Body X = +3.98 m` (`NOSE_Y = 4.00 m` in `build_ju88.py`).
3. **Opaque / missing chin window on `b24j_lod0.glb`:** Unlike `b17g`, `lancaster-b1`, `halifax-b3`, and `he111-h16`, `build_b24j.py` builds the Consolidated A-6B nose power turret (`Body X[+6.66..+7.42], Z[-0.72..+0.34]`) with **no carved lower chin optical flat** (`ExteriorSkin` is opaque down to `Body Z = +1.32`). A bombardier free-look nose camera needs either a carved `BombSightOpticalPane` in `build_b24j.py` or a cutaway/eyepiece sight shader pass.
4. **Missing interior bombardier cockpit GLBs:** None of the 12 bombers has a dedicated high-detail `*_bombardier.glb` interior yet; `*_cockpit.glb` covers only the pilot flight deck (`CabinShadowCanopy`/`CabinShadowPanel`), except `ar234-b2_cockpit.glb` which already exposes the **Lotfe 7K** optical barrel, gyro housing, brass setting drums, and eyepiece lens right between the pilot's legs (`Body X=+3.97..+4.08`). Exterior `*_lod0.glb` meshes do contain simplified bombardier interiors (floors, cushions, Norden/Mk XIV/Lotfe silhouettes) inside `b17g`, `lancaster-b1`, `halifax-b3`, `b25j`, `b26b`, `he111-h16`, and `ju88-a4`.
5. **Mislabelled `a20g` `ExteriorGlassClear`:** The tiny 8 cm pane in `a20g_lod0.glb` (`Godot Z = -5.31..-5.29`, `Y = +0.11..+0.19`) is the **gun-camera lens** (`NoseCameraLens` in `build_a20g.py` L1595), not a bombsight window.

---

## 2. Bombardier / Bomb-Aimer Station Table (All 12 Multi-Crew / Bomber Types)

All recommended **free-look station eye positions** were validated numerically against `*_lod0.glb` node cross-sections (`ExteriorGlass` / `ExteriorGlassClear` / `ExteriorSkin` / `ExteriorStatic`) to sit strictly inside the nose envelope with `>= 0.05 m` clearance to walls, roofs, and floor. Two camera views are distinguished:
- **Station Free-Look Eye:** Sitting/kneeling/prone inside the nose compartment with framing visible (`55°–68°` vertical FOV).
- **Eyepiece / Sight Optical Datum:** Aligned to the primary bombsight optical flat (narrow stabilized `13°–35°` FOV in the bombsight mode; exact reticle optics live in `bombsights-and-optics.md`).

| Aircraft ID | Crew Role & Posture | Modelled Nose Type | Rec. Eye — Body `(X, Y, Z)` m | Rec. Eye — Godot `(X, Y, Z)` m | Default Look Dir (Body) / Pitch | Optical Flat — Body `(X, Y, Z)` m | Framing Style | Sight / Free-Look FOV | Nose-Gun Proximity |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :---: | :--- |
| **`b17g`** | Bombardier (seated on fold-down stool / kneeling pad behind Norden) | Glazed blown Perspex dome + flat apex pane | `(+5.30, 0.00, +0.92)` | `(0.00, -0.92, -5.30)` | `(+0.82, 0, +0.57)` / `-35°` | `(+6.14, 0.00, +1.13)` (apex circular, `r≈0.17 m`) | Frameless dome, aft collar + 4 slim ribs + cheek windows | `13°`* / `62°` | Bendix chin turret (`2×.50`) below floor (`Z>+2.0`); cheek `.50`s aft-outboard (`X=+4.42, Y=±0.8..1.0`) |
| **`b24j`** | Bombardier (kneeling stool / crouched below A-6B turret) | Turreted nose — **opaque chin in GLB (gap)** | `(+6.65, 0.00, +0.92)` | `(0.00, -0.92, -6.65)` | `(+0.78, 0, +0.63)` / `-39°` | `(+7.15, 0.00, +1.08)` *(target chin flat)* | Heavy turret collar above; rectangular lower chin flat | `13°`* / `58°` | A-6B nose turret (`2×.50`) overhead (`Z<+0.34`, `0.58 m` clear above eye) |
| **`lancaster-b1`** | Air Bomber (prone on chest cushion beneath FN.5 turret) | Lower blown Perspex blister + tilted oval flat | `(+6.45, 0.00, +0.78)` | `(0.00, -0.78, -6.45)` | `(+0.74, 0, +0.67)` / `-42°` | `(+7.01, 0.00, +1.04)` (tilted `~47°` fwd-down) | Smooth blown blister + base collar; deck plate overhead | `20°` / `64°` | FN.5 nose turret (`2×.303`) directly overhead on divider deck (`Z≈+0.10`) |
| **`halifax-b3`** | Air Bomber (prone on cushion behind lower nose chin pane) | Blown Perspex frameless-style blister + chin quad | `(+7.45, 0.00, +0.42)` | `(0.00, -0.42, -7.45)` | `(+0.73, 0, +0.68)` / `-43°` | `(+7.77, 0.00, +0.84)` (lower chin flat quad) | Minimal 2-seam blown Perspex cone + collar | `20°` / `64°` | Single `.303` Vickers K in nose ball socket (`Body +7.71, 0, +0.31`) directly ahead/slightly lower |
| **`b25j`** | Bombardier (seated/kneeling on pad ahead of crawl tunnel) | Multi-pane glazed Plexiglas nose + apex circle | `(+4.75, 0.00, -0.08)` | `(0.00, +0.08, -4.75)` | `(+0.82, 0, +0.57)` / `-35°` | `(+5.57, 0.00, +0.10)` (low front circular, `r≈0.12 m`) | 3 circumferential bows + 6 converging ribs | `13°`* / `62°` | Flexible `.50` M2 ball mount at nose tip (`s=0.14..0.86`, `Body +4.85..+5.57`) |
| **`b26b`** | Bombardier (kneeling/seated in compact nose bowl) | Compact glazed Plexiglas nose + tip circular flat | `(+6.15, 0.00, -0.06)` | `(0.00, +0.06, -6.15)` | `(+0.82, 0, +0.57)` / `-35°` | `(+6.65, 0.00, -0.02)` (apex circular, `r≈0.11 m`) | Mid bow + 4 converging ribs (short `0.90 m` nose) | `13°`* / `60°` | Flexible `.50` M2 ball mount exiting nose tip (`s=0.10..0.62`, tight clearance!) |
| **`he111-h16`** | *Beobachter / Bombenschütze* (prone on starboard cushion) | Stepless *Bugkanzel* multi-pane glazed nose | `(+3.72, +0.22, +0.12)` | `(+0.22, -0.12, -3.72)` | `(+0.50, 0, +0.87)` / `-60°` | `(+3.88, +0.20, +0.76)` (stbd lower flat, `n=(+0.34,+0.18,+0.92)`) | Iconic faceted *Bugkanzel* greenhouse (7 ribs + nose cap) | `18°` / `64°` | Offset **port** Kugellafette MG FF/MG 15 (`Y=-0.22 m`) opposite starboard bombsight |
| **`ju88-a4`** | *Beobachter / Bombenschütze* (prone/kneeling in nose beetle-eye) | Glazed *Steilkanzel* "beetle-eye" nose cone | `(+3.45, +0.02, -1.08)` | `(+0.02, +1.08, -3.45)` | `(+0.57, 0, +0.82)` / `-55°` | `(+3.72, +0.02, -0.64)` *(est. lower flat; unsplit)* | Multi-facet beetle-eye glass (`0.78 m` long) | `18°` / `60°` | Hand-held nose MG 81 (`7.92 mm`) in forward right/centre glazing (note `gunners.json` stale `X=+4.7`) |
| **`ar234-b2`** | **Single-seat Pilot** (leans down over folded yoke into Lotfe 7K) | Frameless 360° blown Perspex pressurized nose | `(+3.95, 0.00, +0.05)` *(Lotfe lean)* | `(0.00, -0.05, -3.95)` | `(+0.45, 0, +0.89)` / `-63°` | `(+4.08, 0.00, +0.56)` (Lotfe lower objective lens) | Frameless blown Perspex dome; main bow at `s=1.45` | `18°` / `66°` | **None** (unarmed bomber; `RF 2C` at `Body +3.64, +0.14, -0.39` is a **rearward-looking** lookout/rear-gun periscope only) |
| **`a20g`** | **Pilot-aimed** (no bombardier; solid-nose A-20G-20-DO) | **Solid 6-gun attack nose** (gun camera only) | `(+1.52, 0.00, -1.12)` *(pilot eye)* | `(0.00, +1.12, -1.52)` | `(+0.98, 0, +0.17)` / `-10°` | *None* (`NoseCameraLens` at `+5.30, 0, +0.06` only) | Conventional fighter/attack armoured windscreen | N/A / `60°` | `6×.50` fixed cheek guns in nose; pilot fires & drops |
| **`mosquito-fb6`** | **Pilot-aimed** (no nose aimer; Navigator beside pilot aft) | **Solid FB Mk VI nose** (`4×.303` + `4×20 mm`) | `(+0.905, -0.238, -0.850)` *(pilot eye)* | `(-0.238, +0.850, -0.905)` | `(+0.98, 0, +0.17)` / `-10°` | *None* (solid plywood nose fairing) | Flat armoured twin-seat fighter-bomber windscreen | N/A / `60°` | `4×.303` nose + `4×20 mm` belly cannons; pilot drops |
| **`ju52-3m`** | *Bombenschütze* (kneeling/prone at ventral *Bodenluke*) | Solid nose engine (`BMW 132`); **floor hatch only** | `(+0.60, 0.00, +0.55)` *(cabin hatch est.)* | `(0.00, -0.55, -0.60)` | `(+0.34, 0, +0.94)` / `-70°` | `(+0.80, 0.00, +0.95)` *(target belly hatch)* | Open/glazed belly cutout (no nose view; engine ahead) | `35°` / `55°` | None forward (dorsal MG 15 at `Body -1.1, 0, -1.75` only) |

*\*Norden M-9 `13°` sight FOV is `[SECONDARY / unconfirmed — confirm vs AN 11-30-69]`; recommended playtest viewport is `18°–22°` `[ESTIMATE]` (matching `bombsights-and-optics.md`).*

*Validation note:* Recommended eye positions for `b17g`, `b24j`, `lancaster-b1`, `halifax-b3`, `b25j`, `b26b`, `he111-h16`, `ju88-a4`, `ar234-b2`, `a20g`, and `ju52-3m` were checked directly against `*_lod0.glb` vertex cross-sections (all `inside=True`). `mosquito-fb6` reuses the already-validated hero pilot eye datum from `SpitfireCockpitMotionModel.cs`.

---

### 2.1 Detailed Per-Aircraft Station & Control Hardware Notes

#### USAAF Heavy Bombers

##### `b17g` — Boeing B-17G Flying Fortress
- **GLB / Blender anchors verified:** `build_b17g.py` L437–L508 (`COG_S = 6.197 m`, `NOSE_GLASS_S = 1.42 m`). `BombardierMat` at `Body (+4.98, 0.00, +1.46)`, `NordenSightHead` at `(+5.64, 0.00, +1.00)`, `OpticalPanel` at `(+6.14, 0.00, +1.13)`, `NoseRearBulkhead` at `(+4.45, 0.00, +1.11)`, side consoles `NoseConsoleL/R` at `Y=±0.52`. Chin turret barrels sit below `Body Z=+2.04 m`.
- **Posture & ergonomics:** The bombardier sits on a fold-down stool (or kneels forward on the leather pad during final track) with the Norden M-9/M-9B pedestal between his knees, right in front of the `r≈0.17 m` circular optical flat. The navigator sits just aft on the port side (`s≈1.8–2.6 m`).
- **Control equipment:**
  - **Norden M-9 / M-9B** tachometric sight + gyro stabilizer base (clutch engage toggle, turn/course knob, rate/index drums, amber/neutral filters).
  - **Bomb release / intervalometer panel:** Type **B-2** or **B-3 / B-3A** electromechanical intervalometer (single / train switch, spacing dial in feet/groundspeed or `0.25–1.5 s` interval) + rack-selection toggle box (left/right forward & aft bay stations).
  - **Bomb-bay door control:** Hydraulic/electrical door lever & open/closed indicator lamp on bombardier's console (pilot also has overhead **Bomb Bay / Salvo** switches and port **Emergency Bomb Release**, verified in `build_b17g_cockpit.py` L2236–L2240 & L2401).
  - **Fuze / arming toggle:** Safe / Armed toggles (nose & tail arming wires held by solenoid — `ARMED` pulls arming wire on release so fuze vane spins; `SAFE` drops unarmed for jettison).
  - **PDI & autopilot:** Drives the pilot's **Pilot Direction Indicator (PDI)** needle and the **Minneapolis-Honeywell C-1 AFCE** autopilot (rudder/aileron/elevator servos). Pilot cockpit also carries an amber **`BomberCallLamp`** (`build_b17g_cockpit.py` L2145).
  - **Interphone:** Station jackbox (`PILOT / NAV / BOMB / TOP TURRET`, verified on `Interphone` placard L231) + throat mic / oxygen A-12 demand regulator.
  - **Nose gun proximity:** Bendix chin turret (`2×.50 M2`) is remotely sighted/fired by the bombardier via a K-series computing sight handle mounted aft-above the Norden pedestal; hand-held cheek `.50` guns sit aft-outboard at `s=1.54..2.06`. In bombing mode the chin turret stows downward/clear of the optical flat.

##### `b24j` — Consolidated B-24J Liberator
- **GLB / Blender anchors verified:** `build_b24j.py` L1401–L1410 (`COG_S = 7.85 m`). The Consolidated **A-6B powered nose turret** fills `Body X[+6.66..+7.42], Z[-0.72..+0.34]`, leaving the lower chin `Body X[+6.60..+7.25], Z[+0.34..+1.32]`. **Model gap:** `ExteriorSkin` covers the chin opaquely — no `ExteriorOpticalGlass` pane is cut yet.
- **Posture & ergonomics:** Late-model B-24J moved the bombardier **underneath** the A-6B turret into a cramped chin compartment. The bombardier kneels/crouches on a kneeling stool facing forward toward a recessed flat optical pane. The cockpit already models the unobstructed upper-centre **`PDI`** and **`C-1` autopilot** (`build_b24j_cockpit.py` L163, L2038; `docs/research/cockpit-reference-research/b24j.md` L38).
- **Control equipment:** Norden M-9/M-9B on lower chin mount; **B-2 / B-3A** intervalometer & dual-bay (`FWD / AFT`, `LEFT / RIGHT`) rack selector switches (matching B-24J's twin bays with corrugated upward-retracting **roll-up doors**); electric bomb-bay door motor switch (with manual crank backup); Safe/Armed nose & tail fuze toggles; **C-1 autopilot** engage/steering link + pilot **PDI**; interphone (`PILOT / CO-PILOT / NAV / BOMB / MARTIN TURRET`, verified L239).
- **Nose gun proximity:** Unlike B-17G's separate chin guns below the bombardier, the B-24J's **A-6B twin `.50` turret** sits **directly above** the bombardier's head (`~0.58 m` clearance above recommended eye `Z=+0.92`). Historically the bombardier often doubled as nose gunner before the IP, climbing down into the chin well only for the bomb run.

#### RAF Heavy Bombers

##### `lancaster-b1` — Avro Lancaster B.I
- **GLB / Blender anchors verified:** `build_lancaster_b1.py` L529–L582 (`COG_S = 7.1895 m`). `BombAimerCushion` at `Body (+6.17, 0.00, +1.16)`, `BombsightHead` at `(+6.69, 0.00, +0.88)`, `BombAimerOpticalPane` tilted forward-down at `(+7.01, 0.00, +1.04)` (normal `(+0.68, 0, +0.73)` in Body frame — i.e., `47°` below horizontal). Divider deck (`NoseTurretDeck`) sits at `Body Z=+0.10 m` separating the lower blister from the FN.5 turret above. Starboard crawlway hatch from flight deck is modelled (`build_lancaster_b1_cockpit.py` L1525–L1527).
- **Posture & ergonomics:** The Air Bomber crawls forward down the starboard passage past the pilot seat and **lies prone** on the padded chest cushion inside the blown Perspex nose blister, peering forward-down through the distortion-free optical flat into the **Mk XIV** vector bombsight sighting head.
- **Control equipment:**
  - **RAF Mk XIV bombsight** sighting head in nose + **Mk XIV Computer** box mounted aft-port in the navigator/bomb-aimer compartment (inputs: TAS, height/QFE, wind speed/direction, bomb terminal velocity). Note: **SABS** (Stabilized Automatic Bomb Sight) replaced Mk XIV on select precision squadrons (e.g., Tallboy runs).
  - **16-way Bomb Selector Switchbox (Stores Ref. `5D/656`):** Bakelite/metal switch panel mounted on starboard nose wall, one toggle per bomb station (plus safety-wired *"Important: Remove Only For Jettison"* guard bar).
  - **Type VII Bomb Release Timer Distributor (`5D/1065`):** 32-way electromechanical distributor regulating stick spacing & C.G.-preserving drop sequence (alongside pre-selector timing dial / stick-length dial).
  - **Master switch, fusing & jettison:** Live/Safe master arming switch, nose/tail fusing switches (selecting electric fuzing circuits), red guarded **bomb jettison** button (mirrored on pilot panel, `build_lancaster_b1_cockpit.py` L2344–L2345).
  - **Bomb-door control:** Hydraulic bomb-door selector lever (`OPEN / SHUT` + indicator lamps; mirrored on pilot right/radio strip, L229, L2461).
  - **PDI & intercom:** Mk XIV sight sends lateral azimuth errors to the **Pilot's Direction Indicator (PDI)** on the pilot's dashboard (Lancaster lacked a Norden-coupled autopilot clutch for bomb runs — pilot flew the PDI needle manually while listening to bomb-aimer intercom calls). Standard RAF intercom toggle + **Camera** photoflash trigger synced to release button.
  - **Nose gun proximity:** Powered **FN.5 twin `.303` nose turret** sits directly overhead; bomb aimer operated the FN.5 turret during ingress/egress and slid back down onto the prone mattress approaching the target.

##### `halifax-b3` — Handley Page Halifax B.III
- **GLB / Blender anchors verified:** `build_halifax_b3.py` L404–L455 (`COG_S = 8.20 m`). `BombAimerCushion` at `Body (+7.48, 0.00, +0.76)`, `BombsightHead` at `(+7.82, 0.00, +0.52)`, `BombAimerOpticalPane` recessed flat quad on lower chin centroid `Body (+7.77, 0.00, +0.84)`.
- **Posture & ergonomics:** Frameless-style blown Perspex B.III nose (replacing the earlier heavy-framed nose turret). Air Bomber lies **prone** on the leather chest cushion behind the flat lower chin pane, directly below the flexible Vickers K gun.
- **Control equipment:** Essentially identical RAF Bomber Command suite to Lancaster: **Mk XIV** bombsight head + computer; **16-way Bomb Selector Switchbox (`5D/656`)** & **Type VII Distributor (`5D/1065`)** (configured for **both** the 22 ft fuselage bay **and 6 wing bomb cells** — 3 per inner wing); Master Live/Safe & fusing switches; hydraulic bomb-door selector (pilot panel carries bomb-doors warning lights, bomb-firing switch, bomb-jettison handle, and *"bomb steering indicator"* / PDI per AP 1719C Fig. 1, cited in `docs/research/cockpit-reference-research/halifax-b3.md` L18); RAF intercom + camera trigger.
- **Nose gun proximity:** Single hand-held **`.303` Vickers K** with top pan magazine in a ball socket (`Body +7.71, 0.00, +0.31`) sits directly **above and slightly forward** of the Mk XIV sight head — bomb aimer shifts between crouching at the Vickers K and lying prone over the optical flat.

#### USAAF Medium Bombers

##### `b25j` — North American B-25J Mitchell
- **GLB / Blender anchors verified:** `build_b25j.py` L735–L815 (`COG_S = 5.71 m`, `NOSE_GLASS_S = 2.00 m`). `BombardierPad` at `s=1.38` (`Body X=+4.33 m`), `NordenPost` at `s=0.68` (`Body X=+5.03 m`), `OpticalPanel` at `s=0.14` (`Body X=+5.57 m`), `NoseRearBulkhead` at `s=1.985` (`Body X=+3.72 m`). *GLB note:* `OpticalPanel` is merged into `ExteriorGlassClear`, so it renders transparently already without a separate node name.
- **Posture & ergonomics:** Generous `2.0 m` long glazed Plexiglas nose reached via a low crawl tunnel under the flight deck. Bombardier **kneels or sits crouched** on the leather pad (`s=1.38`), facing the Norden M-9 behind the circular nose flat. *(Note: the pilot flight deck in `tools/blender/build_b25j_cockpit.py` L155/L2060/L2143–L2186 separately mounts a `Type N-3B/N-3C` optical reflector sight, wire ring sight, and `PDI` gauge alongside the glazed Norden nose built in `build_b25j.py`. Historical note: strafer solid-nose B-25J-1/NC field conversions existed with 8×.50 nose guns, but Iron Skies models the glazed-nose bomber variant.)*
- **Control equipment:** **Norden M-9** bombsight (linked to **Minneapolis-Honeywell C-1** autopilot on lead/medium-altitude ships, or uncoupled with PDI/intercom on late tactical low-level drops); **B-2 / B-3A** intervalometer + **bomb selector** (single/train/salvo, mid-bay horizontal shackles); electric/hydraulic bomb-bay door switch (pilot also carries override); Safe/Armed nose/tail arming toggles; interphone + pilot release override switch (used for skip/low-level runs).
- **Nose gun proximity:** Flexible **`.50` M2 Browning** in a nose ball mount runs right along centerline (`s=0.14..0.86`, above the optical flat); tight vertical clearance requires stowing/tilting the gun upward or aside when peering through the Norden eyepiece.

##### `b26b` — Martin B-26B Marauder
- **GLB / Blender anchors verified:** `build_b26b.py` L784–L855 (`SPINNER_TIP_Y = 6.70 m`, `NOSE_GLASS_S = 0.90 m`). `BombardierPad` at `s=0.68` (`Body X=+6.02 m`), `NordenPost` at `s=0.38` (`Body X=+6.32 m`), `OpticalPanel` at `s=0.055` (`Body X=+6.65 m`), `NoseRearBulkhead` at `s=0.885` (`Body X=+5.82 m`).
- **Posture & ergonomics:** Notably **shorter, tighter glazed nose cone** (`0.90 m` glass vs `2.00 m` on B-25J) reflecting the Marauder's streamlined circular fuselage. Bombardier kneels/crouches close behind the nose tip (`Eye Body X=+6.15`, only `0.50 m` aft of apex pane).
- **Control equipment:** **Norden M-9** bombsight (paired with **C-1 autopilot** or PDI indicator depending on squadron modification — early/medium-alt B-26B tactical runs often flew `10,000–12,000 ft` formation drops on the lead ship's Norden); **B-2 / B-3A** intervalometer & dual-bay selector (fore/aft internal bays); hydraulic bomb-bay door lever & warning lights; Safe/Armed nose/tail switches; interphone (`PILOT / BOMB`).
- **Nose gun proximity:** Very cramped nose shares space with the flexible **`.50` M2 Browning** exiting right at `s=0.02..0.62`, slightly **below** centerline mid-height (`mid_g - 0.10`), immediately beside/below the Norden pedestal. Gun must be pinned/elevated clear for level sight tracking.

#### Luftwaffe Medium Bombers & Jet Bomber

##### `he111-h16` — Heinkel He 111 H-16
- **GLB / Blender anchors verified:** `build_he111.py` L571–L580 & L747–L785 (`COG_S = 4.805 m`, `NOSE_GLASS_END_S = 2.04 m`). **Asymmetric starboard bombardier / port nose gun layout!** `LotfeOpticsHead` at `Body (+3.90, +0.22, +0.26)`, `LotfeEyepiece` at `(+3.82, +0.22, +0.18)`, `LotfeLowerLens` at `(+3.90, +0.22, +0.60)`, `BombSightOpticalPane` at `(+3.88, +0.20, +0.76)` (starboard lower flat tilted slightly outboard-forward-down).
- **Posture & ergonomics:** The iconic stepless *Bugkanzel* places the pilot seated slightly left (`Y=-0.285`), while the *Beobachter / Bombenschütze* **lies prone on a starboard mattress cushion** (`Y=+0.22`), his chin directly above the **Lotfe 7** column and starboard lower optical pane — right beside and slightly ahead/below the pilot's right elbow.
- **Control equipment:**
  - **Lotfe 7 (7C/7D)** gyro-stabilized tachometric sight (*Mark unverified for exact H-16 sub-variant; see `docs/research/cockpit-reference-research/he111-h16.md` L27 & L38*).
  - ***Zünderschaltkasten* `ZSK 244`** (fuze arming switchbox: `Aus` / Safe, `o.V.` instant, `m.V.` delay, `Sturz`/`Wagerecht` dive/level mode selection).
  - ***Reihenabwurfautomat* `RAB 14d`** (serial drop intervalometer regulating stick spacing across the **8-cell vertical `ESAC 250/IX` internal bay** and/or external ventral `PVC 1006` racks).
  - **Bomb-bay trapdoor lever** (manual/electrical release of belly trap doors for vertical internal bays) & **emergency jettison** (*Notwurf*).
  - **Autopilot / course steering:** Teil 9A references the **Siemens *Kurssteuerung* `K 4ü`** / *Fernkurskreisel* `LKu 4` (with **`Kurssteuerung`** warning lamp on the pilot's lower apron, verified in `he111-h16.md` L38); *Patin* directional gyro / *Patin Dreirudersteuerung (PDS)* appears on related Luftwaffe installations. Coupled to Lotfe 7 for fine azimuth steering on level runs.
  - **Intercom:** *Bordsprechanlage* (*EiV* throat mic) — though pilot and bombardier sit within arm's reach in the shared *Bugkanzel*.
- **Nose gun proximity:** The spherical *Kugellafette* nose mount (MG FF / MG 15 / MG 131 depending on fit; `gunners.json` models `1×MG 15`) is offset to **port (`Y=-0.22 m`)**, cleanly separated from the starboard Lotfe 7 station (`Y=+0.22 m`).

##### `ju88-a4` — Junkers Ju 88 A-4
- **GLB / Blender anchors verified:** `build_ju88.py` L844–L875 (`NOSE_Y = 4.00 m`, `NOSE_GLASS_S = 0.78 m`). `ExtNoseCushion` at `Body (+3.45, 0.00, -0.78)`, `ExtLotfeBody` at `(+3.64, +0.02, -0.94)`, `ExtLotfeTube` at `(+3.66, +0.02, -1.07)`, pilot's `ExtStuviBody` (**Stuvi 5B**) on port windscreen coaming at `(+2.58, -0.21, -1.65)`. *(Note: Ju 88's fuselage datum sits below the raised dorsal *Steilkanzel*, so cabin `Body Z` values are negative/upward.)*
- **Posture & ergonomics:** Dual-mode bomber. For **level bombing**, the *Bombenschütze* crouches/lies forward in the cramped `0.78 m` glazed "beetle-eye" nose over the **Lotfe 7C/7D** (exact mark provisional per `docs/research/cockpit-reference-research/ju88-a4.md` L21 & L39). For **dive bombing**, the **pilot** operates the attack directly using the **Stuvi 5B** dive sight on the left windscreen coaming.
- **Control equipment:**
  - **Lotfe 7C / 7D** (nose floor/console mount for horizontal runs) **+ Stuvi 5B** (*Sturzrichtvisier 5B*, pilot station for 45°–70° dives).
  - **`ZSK 244`** fuze control box (`o.V.` / `m.V.`, dive vs level fuzing) + **`RAB 14c/d`** *Reihenabwurfautomat* (selective / stick release across internal `DSAC` vertical SC 50 bays and **4 underwing `PVC 1006` racks**).
  - **Bomb-bay doors** (internal ventral bay door lever) + **underwing slatted dive brakes** (*Sturzflugbremsklappen*) + ***Sturzflugautomatik*** pull-out trim/altitude contact switch (contact altimeter *Kontakt-Höhenmesser* + pull-out buzzer).
  - **Autopilot:** *Patin* / Siemens *Kurssteuerung* directional steering coupled to Lotfe 7 on level runs; *Führer-Tochterkompass* on pilot panel.
  - **Intercom:** *Bordsprechanlage* (pilot, *Beobachter* beside/slightly right, dorsal *B-Stand*, ventral *Bola*).
- **Nose gun proximity:** Flexible **MG 81** (`7.92 mm`) mounted in the upper/right nose glazing shares the tight beetle-eye dome; fix `gunners.json` stale `pivot: [4.7, 0.0, 0.0]` (`0.72 m` outside nose!) to `~[+3.90, +0.20, -1.00]` in a future pass.

##### `ar234-b2` — Arado Ar 234 B-2 *Blitz*
- **GLB / Blender anchors verified:** `build_ar234_b2.py` L256–L310 (`COG_S = 5.05 m`) and `build_ar234_cockpit.py` L1422–L1465 & L1625–L1650! This is the **only bomber in Iron Skies whose hero cockpit GLB already models the bombsight in full detail**:
  - `Lotfe 7K` floor flange/lower objective lens at `Body (+4.08, 0.00, +0.56)` (`Godot (0.00, -0.56, -4.08)`).
  - `Lotfe 7K` gyro housing & brass setting drums at `Body (+4.07, 0.00, +0.255)`.
  - `Lotfe 7K` eyepiece lens at `Body (+3.97, 0.00, +0.153)` (`Godot (0.00, -0.153, -3.97)`).
  - `RF 2C` roof-mounted periscope/rearview sight starboard at `Body (+3.64, +0.145, -0.39)`.
  - Red bomb-release thumb button (`ASK 234 / SWA 10B`) on left control horn (`Body +3.69, +0.106, +0.147` — verify horn side in builder; script puts bezel at `X=+0.106`, doc notes left horn per Teil 9A!).
- **Posture & ergonomics:** **Single-seat jet bomber — NO dedicated bombardier.** On a level run, the pilot engages the autopilot, **swings/folds the control column yoke aside**, and leans forward-down `0.45 m` from the pilot eye datum (`Body +3.50, 0.00, -0.22`) into the Lotfe 7K rubber brow rest (`Body +3.95, 0.00, +0.05`). For shallow/steep glide-dive attacks (no internal bay — all external `ETC 503/504`), the pilot uses the **`BZA 1` / `PV 1B`** forward sighting reference (`RF 2C` is strictly a **rearward-looking** lookout / rear-gun periscope, not a forward bombing optic).
- **Control equipment:** **Lotfe 7K** tachometric floor column (level runs, auto-release contacts + manual override); **RF 2C** periscope (rear-hemisphere lookout & rear-gun sighting only); **`BZA 1` / `PV 1B`** forward glide/dive sight reference; **`ZSK 244`** fuze box (safe/instant/delay); **No internal bomb-bay doors** (`loadouts.json`: `3×SC 500`, `2×SC 500`, `1×SC 1000` external under nacelle/belly); **Patin 3-axis autopilot** (*Dreirudersteuerung* PDS, optional fit per Teil 9A — essential for single-pilot Lotfe runs); contact altimeter + Bosch warning horn for low-level attacks; mechanical emergency jettison lever above right console.
- **Nose gun proximity:** None (`guns=0`; unarmed in Iron Skies).

#### Solid-Nose Attack Aircraft & Auxiliary Bomber

##### `a20g` — Douglas A-20G-20-DO Havoc
- **GLB / Blender anchors verified:** `build_a20g.py` L102 (`NOSE_GLASS_S = 0.0`) & L1541–L1596 (`COG_S = 5.36 m`). Solid metal nose houses **6 staggered `.50` M2 guns** in recessed cheek troughs plus `NoseCameraLens` at `Body (+5.30, 0.00, +0.06)`.
- **Historical honesty:** **NO bombardier station exists on the A-20G-20-DO.** The glazed-nose bombardier variants were the **A-20J / A-20K** (lead-ship Norden bombers in formation), whereas Iron Skies explicitly models the solid-nose gunship/attack **A-20G**. Pilot sits alone in the forward cockpit (`Eye Body +1.52, 0.00, -1.12`) and executes low-level, masthead, skip, or shallow-glide drops directly.
- **Control equipment (pilot cockpit):** Electric **bomb-bay door switch** + bay lights (mid-fuselage internal bay: `4×500 lb` or `4×500 lb + 4×250 lb`); **bomb selector / intervalometer** panel (single / train / salvo); Safe/Armed nose/tail fuzing toggle; **control-stick bomb release button** + emergency mechanical salvo lever; pilot cockpit gunsight (no Norden / no C-1 autopilot handoff). Note: rear gunner mans the aft Martin 250CE dorsal turret separately.

##### `mosquito-fb6` — de Havilland Mosquito FB Mk VI
- **GLB / Blender anchors verified:** `build_mosquito_fb6.py` L674–L720 (`COG_S = 3.40 m`). Solid wooden nose housing `4×.303` Browning guns (`Body X=+3.05..+3.52`) and `4×20 mm` Hispano belly cannons (`Body X=+1.48..+2.10`).
- **Historical honesty:** **NO glazed nose / NO prone bomb-aimer station on the FB Mk VI.** Glazed-nose Mk XIV bombing was limited to the bomber variants (**B Mk IV / IX / XVI / PR**). In the **FB Mk VI**, the **pilot** aims all bombs (`4×500 lb` bay+wings, `4×500 lb SAP`, or `8×RP-3`) visually through the front windscreen/reflector sight during low-level, glide, or shallow-dive runs. The **navigator** sits slightly aft on the pilot's right (side-by-side offset) handling radio, Gee/navigation, and ancillary bomb-arming/fusing switches.
- **Control equipment (pilot + navigator side-by-side):** Control-column bomb-release button (plus **4-switch bomb selector** & **fusing master/nose-tail switches** on cockpit panel per AP 2019E); rear bomb-bay door lever (bay holds `2×500 lb` behind 20 mm cannon bay); **RP-3 rocket selector** (pair/salvo firing panel when rockets loaded); no bombsight, no PDI, no autopilot bombing link.

##### `ju52-3m` — Junkers Ju 52/3m g4e/g7e
- **GLB / Blender anchors verified:** `build_ju52.py` (`COG_S = 5.00 m`, `LENGTH = 18.90 m`). The centre **BMW 132** radial engine cowling fills the entire nose (`Body X=+2.9..+4.12 m`). Cockpit windshield starts at `Body X=+2.88 m`. No *Bodenluke* cutout is currently carved in the belly of `ju52-3m_lod0.glb`.
- **Historical honesty:** Converted transport / *Behelfsbomber* (Spanish Civil War & early WW2). **NO nose bombardier compartment.** The *Bombenschütze* operated inside the mid-fuselage cargo cabin **kneeling/prone at the *Bodenluke* ventral floor hatch** between/ahead of the three vertical **`DSAC 250`** internal bomb magazines (Iron Skies loadout: `10×SC 50` in vertical nose-up/down chutes).
- **Control equipment:** Mechanical **Goerz `GV 219d`** optical drift/angle bombsight (*Fl. 52375-1*, simple timing/depression sight calibrated to a 100 m ground baseline — no gyro, no auto-release, no autopilot link!); manual mechanical **DSAC 250** pull-handle / electric single-or-salvo release box; bomb-chute hatch cover; **Fuze Safe/Armed** switch (pilot/bombardier); verbal/hand-signal or basic intercom guidance to pilot seated forward (`Eye Body +2.16, -0.31, -1.29`). Note dorsal MG 15 open cupola sits aft at `Body (-1.1, 0, -1.75)`.

---

### 2.2 Remaining 15 Fleet Aircraft (Fighter-Bombers & Unarmed Types)

For the remaining 15 directories in `game/assets/aircraft/`, **no separate bombardier station exists**. In the 13 bomb-capable fighters/heavy-fighters, the **pilot doubles as bomber operator** using cockpit reflector/gyro gunsights, stick-mounted release buttons, and simple wing/belly rack selector panels (`Safe/Armed`, `Single/Salvo`, `Nose/Tail` delay).

| Aircraft ID | Type / Crew | `loadouts.json` Ordnance Options | Bombing Operator & Sighting Note |
| :--- | :--- | :--- | :--- |
| `p47d-25` | Single-seat fighter-bomber | `2×500lb+108gal`, `10×HVAR`, `2×1000lb+1×500lb`, `1×108gal` | Pilot drops via stick button + wing/belly selector & cockpit reflector sight |
| `p51d-25` | Single-seat fighter-bomber | `2×75gal`, `2×108gal`, `2×500lb`, `2×1000lb`, `6×HVAR` | Pilot drops via stick button + cockpit K-14/reflector sight |
| `p38j` | Single-seat twin-boom FB | `2×1000lb`, `2×150gal`, `2×500lb`, `10×HVAR` | Pilot drops (*note: droop-snoot glass-nose lead P-38J variants existed historically, not modelled*) |
| `typhoon-1b` | Single-seat ground-attack | `2×1000lb`, `8×RP3`, `2×500lb`, `2×45gal` | Pilot drops/fires via cockpit sight + rocket/bomb selector box |
| `tempest-v` | Single-seat fighter-bomber | `2×45gal`, `2×500lb`, `2×1000lb`, `8×RP3` | Pilot drops/fires via cockpit gyro/reflector sight |
| `spitfire-mk9` | Single-seat fighter-bomber | `1×500lb`, `1×500lb+2×250lb`, `1×45/90gal-slipper` | Pilot drops via belly/wing rack release & reflector sight *(repo quirk: `1x45gal-slipper` loads `tank-45imp`; `tank-30imp-slipper` sits unused in `stores.json`)* |
| `spitfire-mk14` | Single-seat fighter-bomber | `1×500lb`, `1×500lb+2×250lb`, `1×45/90gal-slipper` | Pilot drops via belly/wing rack release & G.G.S. Mk IID *(same `tank-45imp` vs unused `tank-30imp-slipper` quirk)* |
| `bf109-g6` | Single-seat *Jabo* | `1×300l-tank`, `1×sc250`, `4×sc50`, `2×wgr21` | Pilot uses **`ZSK 244`** (*o.V./m.V.*) + Revi 16B & stick release |
| `bf109-k4` | Single-seat *Jabo* | `1×300l-tank`, `1×sc250`, `1×sc500` | Pilot uses **`ZSK 244`** + Revi 16B & stick release |
| `bf110-g4` | 2-seat heavy/night fighter | `2×300l-tank`, `2×sc250`, `2×sc500`, `4×wgr21` | **Pilot** drops bombs via fuselage `ETC 500` racks (wing `ETC 503` for tanks) + `ZSK 244` + Revi; rear crewman is gunner/radar operator only (`MG 81Z`) |
| `fw190-a8` | Single-seat *Jabo* | `1×300l-tank`, `1×sc250`, `1×sc500`, `2×wgr21` | Pilot uses **`ZSK 244`** + Revi 16B & `KG 13` stick button |
| `fw190-d9` | Single-seat *Jabo* | `1×300l-tank`, `1×sc250`, `1×sc500` | Pilot uses **`ZSK 244`** + Revi 16B/EZ 42 & stick button |
| `me262-a1a` | Single-seat *Sturmvogel* | `24×r4m`, `2×sc250` | Pilot uses Revi 16B + `ZSK 244` / `Revi` depression (*no bombsight*) |
| **`c47`** | Unarmed transport (2 pilots) | `[]` (empty) | **Non-bomber:** no bombing station, bay, or release controls |
| **`p47b`** | Unarmed/early test fighter | `[]` (empty) | **Non-bomber:** no bomb loadouts configured |

---

## 3. Pilot-to-Bombardier Control Handoff Procedures ("I've Got the Ship")

Authentic multi-crew bombing relies on crisp, deterministic authority transfer between pilot and bombardier. Below are the three national doctrinal sequences (plus Ju 88 dive, Ar 234 single-seat, and Ju 52 auxiliary variations).

### 3.1 USAAF Level Bombing — `b17g`, `b24j` (+ formation `b25j`, `b26b`)

**System:** **Norden M-9 / M-9B** tachometric sight + **Minneapolis-Honeywell C-1** electric autopilot (AFCE) + **B-2 / B-3A** intervalometer.

```text
[IP Approach] Pilot flies level, trimmed, constant IAS & heading.
      │
      ├─► 1. Pilot: "Coming up on the IP — engage C-1."
      │      Engages C-1 autopilot master & trim indicator balanced (zero servo load).
      ├─► 2. Bombardier: flips Bomb-Bay Door Switch -> OPEN;
      │      sets Fuel/Bay/Station toggles, flips Fuze switches -> ARMED,
      │      dials B-2/B-3A Intervalometer (SINGLE / TRAIN + spacing).
      ├─► 3. Bombardier turns C-1 Bombardier Clutch ON, looks through Norden eyepiece,
      │      tracks target & calls: "I've got the ship!" (amber Bomber Call lamp / intercom).
      │      • From this moment the Norden stabilizer directly commands C-1 rudder/aileron
      │        (small bank/heading slews via turn knob) and drives the pilot's PDI needle.
      │      • Pilot monitors airspeed, altitude, manifold pressure, C-1 servo balance, & flak.
      │      • Formation wingmen ignore their sights and drop on Lead's bay-door/smoke/release cue.
      ├─► 4. Auto-release: sight hairline converges on computed drop index -> electrical
      │      contact fires intervalometer pulse train (alternating port/stbd, fore/aft for CoG).
      │      (Manual toggle override available if contact fails or on low-level skip runs.)
      ├─► 5. Bombardier waits for last rack-clear light -> calls: "Bombs away!"
      │      Turns C-1 clutch OFF -> "You've got the ship!" (or pilot presses C-1 override/disconnect).
      └─► 6. Bombardier flips Bomb-Bay Doors -> CLOSED, Fuze switches -> SAFE (if any hung bombs).
             Pilot resumes manual evasive maneuvering off target.
```

*Low-level / tactical exception (`b25j`, `b26b`):* On masthead, skip, or shallow-glide runs, the Norden/C-1 clutch is **not** engaged. Bombardier arms fuzes (`4–5 s` or `8–11 s` tail delay!) and opens bay doors; **pilot** steers visually and triggers release via control-wheel button.

### 3.2 RAF Bomber Command — `lancaster-b1`, `halifax-b3`

**System:** **Mk XIV** vector bombsight + **PDI (Pilot's Direction Indicator)** + **16-way Selector `5D/656`** + **Type VII Distributor `5D/1065`**. **No Norden-coupled autopilot turn knob** — steering stays in the **pilot's hands** via verbal talk-on and PDI needle!

```text
[Target Run-in, ~3–5 min out] Pilot holds steady speed & height on main instruments.
      │
      ├─► 1. Bomb Aimer: moves prone onto nose cushion, enters height (QFE), TAS, wind
      │      vector & bomb terminal velocity into Mk XIV computer.
      ├─► 2. Bomb Aimer: calls "Bomb doors open" -> pulls hydraulic door lever;
      │      checks bomb-bay lights, sets 5D/656 station switches, Type VII stick spacing,
      │      flips Master Switch -> LIVE and Fusing -> NOSE/TAIL ON.
      ├─► 3. Steering talk-on (intercom + PDI needle deflection):
      │      • Sight head sends electrical L/R error directly to pilot's PDI dial.
      │      • Bomb Aimer talks pilot smoothly onto track:
      │        "Left... left... steady... right slightly... steady — hold it!"
      │      • Pilot keeps PDI vertical needle centred with gentle rudder/aileron inputs,
      │        suppressing bank/slip until wings are dead level.
      ├─► 4. Release: Bomb Aimer depresses thumb release button when target crosses graticule.
      │      (Type VII Distributor fires sequence; photoflash cartridge fires automatically.)
      ├─► 5. Bomb Aimer calls: "Bombs gone! Hold steady for the photo!"
      │      (Aircraft maintains straight/level flight during flash delay / photo exposure.)
      └─► 6. Bomb Aimer switches Master -> SAFE, closes bomb doors ("Doors closed"),
             calls "Clear to weave!" -> Pilot breaks away off target.
```

### 3.3 Luftwaffe Level, Dive, Jet & Auxiliary Procedures

#### A. Level Run — `he111-h16`, `ju88-a4`
**System:** **Lotfe 7C/7D** + **Siemens *Kurssteuerung* `K 4ü`** (`he111-h16`) / ***Patin* directional gyro / *PDS*** (`ju88-a4`, `ar234-b2`) + **`ZSK 244`** + **`RAB 14c/d`**.
1. Pilot trims aircraft level at briefed TAS and altitude, engages autopilot (`K 4ü` on `he111-h16` / *Patin* heading hold on `ju88-a4`), monitors engines.
2. *Bombenschütze* (starboard prone in He 111; nose beetle-eye in Ju 88) flips bomb-bay trapdoors open, sets `ZSK 244` (`Wagerecht`, `o.V.` / `m.V.`), dials `RAB 14` interval (*Reihenabwurf* spacing in metres or tenths of seconds).
3. *Bombenschütze* tracks target in Lotfe 7, adjusts *Abdrift* (drift) and *Vorhalt* (trail/rate), and feeds fine steering directly to the autopilot (*Kurssteuerung* coupled) while calling *"Anflug!"* / *"Auf Kurs!"*.
4. Release triggers automatically when Lotfe prism index hits zero (or manual release override). *Bombenschütze* watches rack drop lamps extinguish, calls *"Bomben raus!"* / *"Alle raus!"*, disengages Lotfe steering, closes bay doors, switches `ZSK 244` back to `Aus`.

#### B. Dive-Bombing Run — `ju88-a4` (Pilot-Operated)
**System:** **Stuvi 5B** dive sight + underwing slatted **dive brakes** (*Sturzflugbremsklappen*) + ***Sturzflugautomatik***.
1. Approaching target, pilot selects dive-mode on `ZSK 244` (`Sturz`, `m.V.`/`o.V.`), sets target height/pull-out altitude on contact altimeter (*Kontakt-Höhenmesser*), sets wind & target angle on **Stuvi 5B**.
2. Pilot closes oil/coolant radiators, props high/dive setting, rolls over into `45°–70°` dive, and **deploys underwing dive brakes** (limiting speed to `~450–500 km/h` IAS).
3. Pilot aligns target in **Stuvi 5B** reticle; *Beobachter* calls altitude checks if needed.
4. Reaching preset release altitude (buzzer/lamp cue), pilot hits stick release button -> external inner-wing `PVC 1006` racks (mounted aft of the propeller discs; no swing-crutch *Auswerfgabel* needed) release bombs -> ***Sturzflugautomatik*** automatically retracts dive brakes and shifts elevator trim tab nose-up to execute G-limited pull-out recovery (protecting pilot against greyout/blackout).
5. Pilot cancels automatic trim override once level, opens radiators, exits dive.

#### C. Single-Seat High-Speed Jet Run — `ar234-b2`
**System:** **Patin 3-axis autopilot** (*PDS*) + **Lotfe 7K** floor column (+ **RF 2C** rearward-looking periscope for rear-hemisphere lookout).
1. **Level run:** Pilot trims straight-and-level at high cruise speed (`~650–740 km/h` TAS), engages **Patin 3-axis autopilot** to lock heading, bank, and altitude, sets `ZSK 244` armed & drop mode.
2. Pilot **swings/folds control column yoke clear**, leans forward-down from `Body (+3.50, 0, -0.22)` into **Lotfe 7K** brow rest `(+3.95, 0, +0.05)`, rotates Lotfe drift/course knob (commanding Patin yaw/roll), matches groundspeed rate.
3. Lotfe 7K triggers **automatic release** (or pilot hits ASK 234/SWA 10B button / emergency release above right console).
4. Pilot returns upright, unfolds yoke, disengages Patin autopilot, accelerates away.
5. **Shallow/glide dive alternative:** Autopilot off; pilot stays upright, uses **`BZA 1` / `PV 1B`** forward sighting reference (not rearward `RF 2C`), pulls up immediately after stick release (note low-level Bosch contact-altimeter horn!).

#### D. Auxiliary Bomber Run — `ju52-3m`
**System:** **Goerz `GV 219d`** mechanical sight + vertical **`DSAC 250`** magazines + verbal intercom.
1. Pilot flies straight, level, slow (`~180–220 km/h`). No autopilot coupling.
2. *Bombenschütze* opens *Bodenluke*, measures groundspeed/drift via GV 219d grid marks, calls coarse compass heading corrections to pilot, arms DSAC chutes.
3. Manual drop-lever pull on target crossing -> calls *"Bomben raus!"* -> closes hatch.

---

## 4. Solo-Player Ergonomics, Camera UX & Multiplayer Hooks

### 4.1 Station-Switching Camera Flow

```mermaid
flowchart LR
    P["Pilot Flight Deck\n(SpitfireCockpitMotionModel)"] <-->|"Station key\n(e.g. Shift+B / cycle)"| N["Bombardier Compartment\n(Free-Look Nose View)"]
    N <-->|"Sight zoom key\n(Eyepiece toggle)"| S["Bombsight Eyepiece\n(Stabilized 13–20° FOV + Reticle)"]
    P <-->|"Bay view key\n(--camera bombbay)"| B["Bomb Bay View\n(BombBayVisual cutaway)"]
    N <-->|"Bay view key"| B
```

Per-aircraft station availability matrix (honouring actual airframes — **never fabricate glass noses**):

| Airframe Class | Examples | Pilot Deck | Nose Free-Look | Bombsight Eyepiece | Bomb-Bay View | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Glazed-nose multi-crew** | `b17g`, `lancaster-b1`, `halifax-b3`, `b25j`, `b26b`, `he111-h16`, `ju88-a4` | Yes | Yes | Yes (Norden / Mk XIV / Lotfe) | Yes (3 done; 4 pending) | Full 4-view flow; `ju88-a4` also supports pilot-side `Stuvi 5B` dive view |
| **Turreted opaque chin** | `b24j` | Yes | Needs chin cutout | Yes (Norden chin sight) | Yes (`RollUp` done) | Eyepiece sight works via shader/camera ahead of chin until GLB cutout lands |
| **Single-seat jet w/ Lotfe** | `ar234-b2` | Yes | Lotfe lean pose (`+3.95, 0, +0.05`) | Yes (`Lotfe 7K` + optional `RF 2C` rear) | No (external racks) | Smoothly slides pilot head down and stows yoke mesh during sight mode |
| **Floor-hatch auxiliary** | `ju52-3m` | Yes | Belly hatch view *(needs cutout)* | Yes (`GV 219d` nadir grid) | Future (`DSAC 250`) | No nose view (radial engine fills nose) |
| **Solid-nose attack / FB** | `a20g`, `mosquito-fb6` | Yes | **No** (solid guns nose) | **No** (gunsight only) | Future (`a20g`/`mosquito`) | Pilot aims via cockpit reflector sight; bay view optional |
| **Fighter-bombers (13)** | `p47d-25`..`me262-a1a` | Yes | **No** | **No** (gunsight + depression) | **No** (external racks) | Pilot only; station-switch key is a clean no-op / cycles ordnance check |

### 4.2 Autopilot-Assisted Solo Play (Authentic Without Losing 6-DOF Fidelity)

Switching to the bombardier seat in a single-player sim fails if the aircraft immediately drifts off altitude or enters a spiral dive. Rather than freezing physics or faking rails, Iron Skies should drive **actual control surfaces** through an authentic flight-model **Bomb-Run Autopilot** controller inside `IronSkies.FlightModel` (deterministic `double` + `DeterministicMath`, zero allocations):

- **USAAF (`b17g`, `b24j`, `b25j`, `b26b`) — C-1 AFCE Clutch Mode:** When the player enters the bombardier/sight view and engages the clutch, a simulated PID controller holds barometric altitude, wings-level bank, and yaw-stabilized heading, feeding real elevator/aileron/rudder commands (`±trim` / limited authority). Steering the Norden turn knob updates the autopilot's target heading rate (`±~3°/s`), faithfully reproducing *"I've got the ship"* and animating the pilot's **PDI** needle.
- **Luftwaffe (`he111-h16`, `ju88-a4`, `ar234-b2`) — *Kurssteuerung* `K 4ü` / *Patin* Mode:** Same deterministic controller architecture using German limits (note `ar234-b2` Patin 3-axis autopilot keeps high-Mach jet trim rock steady while the player leans into `Lotfe 7K`).
- **RAF (`lancaster-b1`, `halifax-b3`) — "Virtual Pilot Follows PDI" Mode:** Historically, the pilot flew manually watching the PDI needle. In solo play, switching to the Air Bomber station hands flight controls to a lightly damped **AI pilot** that obeys the Mk XIV **PDI needle** with realistic human lag (`~0.6–1.2 s` response time, small bank overshoot) and responds to bomb-aimer audio/HUD callouts (`"Bomb doors open"`, `"Left/Right/Steady"`, `"Bombs gone!"`). In pilot view, the roles invert: an AI Air Bomber can feed the player's PDI needle!
- **Safety invariant:** Player switching back to the pilot seat, moving stick/rudder past a breakout threshold (`> ~15%` deflection), or hitting Autopilot Disconnect immediately returns manual authority (never traps the player in a dive or flak box).
- **Camera UX:** Smooth `0.25–0.35 s` cut/ease (skip to instant cut inside `eyepiece` toggle if desired for precision). Keep a **compact, period-authentic HUD strip** (bay doors state, Safe/Armed, intervalometer spacing, remaining bombs, heading/IAS/AGL tape) visible in sight mode without modern arcade ground markers.

### 4.3 Multiplayer Future Hook (Shared Multi-Crew Aircraft)

Even though Phase 1–3 targets solo play first, data structures should avoid blocking future shared-crew multiplayer (`NetworkServer.cs`):

1. **Seat ownership tokens (per aircraft entity):**
   - `PilotSeat` (primary flight controls, throttles, flaps, gear, autopilot master, manual salvo override)
   - `BombardierSeat` (bomb-bay door lever, fuze Safe/Armed, intervalometer/distributor config, bombsight aim/drift inputs, clutch/PDI request, release trigger)
   - `GunnerSeats[]` (future mapping to `gunners.json` mounts)
2. **Authority & arbitration in `NetworkServer.cs`:**
   - Server owns canonical bomb-bay door fraction, arming state, remaining store ordinals, and C-1/Patin clutch lock.
   - When `BombardierSeat` engages C-1 clutch, **PilotSeat retains breakout override authority** (large stick deflection or disconnect switch revokes clutch immediately — mirroring real aircraft safety switches).
   - For RAF PDI talk-on, `BombardierSeat` streams quantized `pdiErrorDeg` (`int8` or `int16`) to `PilotSeat`'s cockpit instrument and optional intercom voice/callout event IDs (`DoorsOpen`, `Left`, `Right`, `Steady`, `BombsGone`).
3. **Replication & determinism:**
   - Only compact discrete commands (`SetBayDoors`, `SetFuzeArmed`, `SetIntervalometer`, `SetSightState`, `RequestRelease`) cross the wire; actual release timing and store kinematics step deterministically at the server fixed tick (`AircraftSimulator.Step`), preventing duplicate or desynced drops.
   - **Disconnect fallback:** If the bombardier disconnects mid-run, server keeps doors/fuzes unchanged, disengages clutch after timeout, and restores `PilotSeat` full control (or AI bombardier option). If the pilot disconnects, server engages level-hold autopilot / safe handoff rather than crashing the bombardier's aircraft.

---

## 5. Primary Sources & Repository References

### 5.1 Primary WW2 Manuals & Historical Technical References

*Note: Local copies of several primary manuals are held in git-ignored `reference-photos/cockpit-research/` (never committed, per `AGENTS.md` / ADR-0015). Manual titles below match verified dossiers in `docs/research/cockpit-reference-research/`.*

| Nation / Type | Primary Source / Manual | Key Systems Verified | Status in Repo Research |
| :--- | :--- | :--- | :--- |
| USAAF `b17g` | *AN 01-20EF-1: Pilot's Flight Operating Instructions for B-17F and G* (1 Oct 1943); *AAF Manual 50-13: Pilot Training Manual for the B-17* (1945) | Split panel, AFCE/C-1 autopilot, Bomber Call lamp, emergency bomb release, bomb-bay switches | Held locally (`cockpit-reference-research/b17g.md`) |
| USAAF `b24j` | *B-24D Operating Manual* (1943 fallback); *AN 01-5EE-1* (B-24J — **unobtained**); Consolidated EW.126 / GA p. ix | C-1 autopilot, PDI, A-6B nose turret station; D->J delta open | B-24D held locally (`b24j.md`); `AN 01-5EE-1` open |
| USAAF `b25j` | *AN 01-60GE-1: Pilot's Flight Operating Instructions, B-25J* (1944); *AAF B-25 Pilot Training Manual* (1945) | Nose compartment & cockpit controls, fuel/bay panels | Held locally (`b25j.md`) |
| USAAF `b26b` | *AN 01-35E-2* (Erection & Maintenance series, referenced in `build_b26b.py` L94) | Station elevations, compact `0.90 m` glazed nose | Referenced in builder; full bombardier manual open |
| USAAF `a20g` | *AN 01-40AL-1: Pilot's Flight Operating Instructions, A-20G* (1943) | Solid 6-gun nose interior arrangement (Figs. 18/19) | Held locally (`a20g.md`) |
| USAAF Ordnance | *Type B-2 / B-3 / B-3A Control Bomb Release (Intervalometer)* (J.P. Seeburg / P.R. Mallory & Co. / Central Scientific); *TM 9-1980* / T.O. 11-30 series | Electromechanical train interval timing & Norden C-1 coupling | Open reference / Spec 0054 L24 |
| RAF `lancaster-b1` | *AP 2062A* (Lancaster Pilot's Notes, cited in `build_lancaster_b1_cockpit.py` L2212); *AP 1730* (Air Bomber / Bombing Equipment series) | Prone nose blister, crawlway, Mk XIV, `5D/656` 16-way selector, `5D/1065` Type VII distributor | Cited in builder & open Air Ministry refs |
| RAF `halifax-b3` | *AP 1719C: Pilot's and Flight Engineer's Notes, Halifax III & VII*; *AP 1480A* (cited in `gunners.json`) | Bomb steering indicator (PDI), bomb doors warning, bomb jettison, Vickers K nose | AP 1719C held locally (`halifax-b3.md`) |
| RAF `mosquito-fb6` | *AP 2019E: Pilot's Notes, Mosquito FB Mk VI* | Solid-nose FB layout, pilot centre/port/stbd controls | Held locally (`mosquito-fb6.md`) |
| Luftwaffe `he111-h16` | *D.(Luft)T. 2111 H-16 Flugzeug-Handbuch, Teil 9A Allgemeine Ausrüstung* (1943) | *Bugkanzel*, *Kurssteuerung* `K 4ü`, *Fernkurskreisel*, Lotfe 7 (mark open), `ZSK 244`, `RAB 14d` | Held locally (`he111-h16.md`) |
| Luftwaffe `ju88-a4` | *Ju 88 A-4 Flugzeug-Handbuch* (Teil 1 structure; Teil 9A **unobtained**); *Stuvi 5B* / *Sturzflugautomatik* references | Beetle-eye nose, Lotfe 7C/7D (provisional), Stuvi 5B, dive brakes, *Sturzflugautomatik* | Teil 1 / refs (`ju88-a4.md`); Teil 9A open |
| Luftwaffe `ar234-b2` | *Ar 234 B-2 Flugzeug-Handbuch, Teil 0–10* (Dec 1944); *Bedienungskarte* (Oct 1944) | Single-seat Lotfe 7K floor column, RF 2C periscope, ASK 234/SWA 10B button, Patin 3-axis autopilot, contact altimeter | Held locally (`ar234-b2.md`) |
| Luftwaffe `ju52-3m` | *Ju 52/3m Betriebsanleitung* (1939); *Goerz GV 219d (Fl. 52375-1)* notes | Transport-derived cabin, vertical `DSAC 250` magazines, *Bodenluke* hatch | Betriebsanleitung held locally (`ju52-3m.md`) |

### 5.2 Iron Skies Repository Files Cited

- Frame & camera contracts: [`game/scripts/SimBridge.cs`](../../../game/scripts/SimBridge.cs) (L8–L37), [`game/scripts/FleetContrailFx.cs`](../../../game/scripts/FleetContrailFx.cs) (L148–L149), [`game/scripts/FleetExhaustAndPropModel.cs`](../../../game/scripts/FleetExhaustAndPropModel.cs) (L187–L188), [`game/scripts/SpitfireCockpitMotionModel.cs`](../../../game/scripts/SpitfireCockpitMotionModel.cs) (L575–L645), [`game/scripts/BombBayVisual.cs`](../../../game/scripts/BombBayVisual.cs) (L34–L88), [`game/scripts/AircraftVisual.BombBay.cs`](../../../game/scripts/AircraftVisual.BombBay.cs) (L31–L168), [`game/scripts/GunnerVisual.cs`](../../../game/scripts/GunnerVisual.cs) (L144–L145 — sign bug noted).
- Blender authoring conventions & nose stations: [`tools/blender/aircraft_common.py`](../../../tools/blender/aircraft_common.py) (L6–L8), `build_b17g.py` (L437–L508), `build_b24j.py` (L1400–L1410), `build_lancaster_b1.py` (L529–L582), `build_halifax_b3.py` (L404–L455), `build_b25j.py` (L735–L815), `build_b26b.py` (L784–L855), `build_he111.py` (L571–L580, L747–L785), `build_ju88.py` (L844–L875), `build_ar234_b2.py` (L256–L310), `build_ar234_cockpit.py` (L1422–L1465, L1625–L1650), `build_a20g.py` (L1541–L1596), `build_mosquito_fb6.py` (L674–L720), `build_ju52.py`.
- Data & wiki: `game/assets/aircraft/<id>/{aircraft.json,gunners.json,loadouts.json}`, `game/assets/aircraft/<id>/model/<id>_{lod0,cockpit}.glb`, [`docs/specs/0054-train-bombing-bombbay-and-promo-set.md`](../../specs/0054-train-bombing-bombbay-and-promo-set.md), [`docs/wiki/cockpits-and-optics.md`](../../wiki/cockpits-and-optics.md), [`docs/research/cockpit-reference-research/`](../cockpit-reference-research/).

### 5.3 Verified Values vs. Estimates Summary

- **Verified from repo GLBs & scripts:** All coordinate-frame transforms, pilot eye datums, `BombBayVisual` bounds/cameras, `gunners.json` mounts, `loadouts.json` inventories, optical-pane centroids (`b17g`, `lancaster-b1`, `halifax-b3`, `he111-h16`), Lotfe 7K/RF 2C coordinates (`ar234-b2`), solid-nose guns/camera (`a20g`, `mosquito-fb6`), and containment checks (`inside=True`) for recommended station eyes.
- **Estimated / pending art or manual confirmation:** Recommended free-look eye offsets for unmodelled chin/hatch stations (`b24j` chin window cutout, `ju52-3m` *Bodenluke* cutout), exact `ju88-a4` optical pane sub-mesh, exact `he111-h16` / `ju88-a4` Lotfe 7 sub-mark (`7C` vs `7D`), `b24j` `AN 01-5EE-1` manual delta, `b26b` bombardier-compartment handbook plates, and `ar234-b2` left-vs-right control-horn placement of the `ASK 234` thumb button (`build_ar234_cockpit.py` L1422–L1423 places it at `+0.106` starboard vs Teil 9A text noting left horn — verify in cockpit build pass).
