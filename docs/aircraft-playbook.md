# Aircraft playbook — building a new type

**Audience:** an agent or contributor adding one aircraft to the roster.
**Read first:** `AGENTS.md`, spec [0006](specs/0006-blueprint-driven-aircraft.md),
spec [0011](specs/0011-aircraft-roster.md), ADR-0010, ADR-0012, and the worked
example (`spitfire-mk9`, `bf109-g6`, `ju88-a4`, `p51d-25`). This playbook is the
recipe; the specs are the contract.

The Fw 190 A-8 (`fw190-a8`) is the reference for a new single-engine fighter:
`tools/blender/build_fw190.py`, `art/aircraft/fw190-a8/`,
`game/assets/aircraft/fw190-a8/`.

---

## 0. Non-negotiable rules

- **One aircraft per branch/commit series.** Eight columns, one commit per column:
  1 drawing + licence, 2 blueprint loft, 3 paint, 4 LODs/damage, 5 FDM data,
  6 weapons, 7 cockpit, 8 integration + snapshots.
- **Do not weaken determinism or physics.** No `System.Math` transcendentals,
  `float`, FMA or parallelism in the sim step. The takeoff test of existing
  aircraft stays **832 m**.
- **CC0/public-domain drawings only** for traced profiles. CC BY-SA is a visual
  reference and needs an owner decision (Bf 109 precedent); unknown licence = stop.
- **No tail swastika** on any Luftwaffe scheme (repo rule). Generic
  Balkenkreuz only.
- **Never commit** terrain bundles, `reference-photos/`, or generated `osm.json`.
  The one exception is a single drawing file whose licence you have recorded
  (this repo keeps it in `docs/art/reference/<id>/` with a sibling `LICENSE`).
- **Resource rules** (a world build may run in parallel):
  - GPU/windowed Godot: `flock /tmp/iron-skies-gpu.lock <cmd>`. Before taking the
    lock, `pgrep -fa "godot.*europe-1944"`; if another agent's game is running,
    wait/poll. Never kill another process.
  - Blender: `--threads 6`, one Blender at a time, keep RAM under ~12 GB.
  - Never run `build_structures.py`; never write through `game/assets/terrain/`,
    `theatres/`, `tools/mapgen/` or `reference-photos/`.
  - Scratch: `~/.cache/iron-skies/<id>/`; downloads in their own empty directory;
    open downloaded images with PIL only.

---

## 1. Choose and record a drawing (column 1)

### 1.1 What counts

A 3-view (side + top, ideally front) with **solid or closeable outlines** at
≥ ~50 px/m. Recognised public-domain sources:

| Source | Licence | Notes |
| --- | --- | --- |
| US War Department FM 30-30 / Navy BUAER recognition cards | Public domain (US federal work) | Solid silhouettes, 3 views; the Fw 190 card is April 1943, F.W.190A-3. Ideal. |
| US Navy NAN / ONI recognition plates | Public domain | Low resolution; use `upsample`, `close_px`, `blob_min_px`. |
| NACA / USAAF / AAF reports | Public domain | Often side + top line drawings. |
| Wikimedia Commons file with a documented **PD / CC0** tag | PD/CC0 | Record the exact file page and the licence string. |
| Wikimedia Commons CC BY-SA / GFDL / "own work" | **Not traceable** | Visual reference only; stop and ask the owner if no PD/CC0 exists. |

The drawing file is committed only when its licence is recorded:

```
docs/art/reference/<id>/<file>.png        # the single source image
docs/art/reference/<id>/<file>.LICENSE    # licence statement + URL + retrieval
```

For the Fw 190, the source is page 116 of
<https://www.ibiblio.org/hyperwar/NHC/NewPDFs/USN/ONI%20Recognition%20Manuals%20and%20other%20material/ONI%20FM%2030-30.Recognition.Pictorial.Manual.Aircraft.pdf>
(US War Department FM 30-30 / Navy BUAER 3, April 1943). It is public domain.

### 1.2 Record it

In `docs/art/aircraft-references.md` add:

- the source URL and the licence string,
- what the drawing is (variant, date, view),
- the published dimensions used for scale,
- the delta between the drawing's variant and the target variant (e.g. A-3 →
  A-8: +0.15 m forward fuselage, ETC 501 rack, MW 50, canopy).

In `docs/assets-and-licensing.md` add the model bundle row (in-house geometry,
CC BY 4.0 unless a CC BY-SA drawing was accepted).

---

## 2. Blueprint loft (column 2)

### 2.1 Config

`art/aircraft/<id>/blueprint.json`:

```json
{
  "source": "build/blueprint-src/<id>/<clean>.png",
  "source_url": "...",
  "author": "...",
  "license": "Public domain",
  "note": "variant, stretch reason, view orientation",
  "threshold": 150,
  "upsample": 3,
  "close_px": 12,
  "blob_min_px": 40,
  "clean": {
    "input": "docs/art/reference/<id>/<file>.png",
    "ops": [
      {"polygon": [[x, y], ...], "value": 0,
       "why": "ink a glazing/opening interior that the flood fill would treat as background"},
      {"rect": [x0, y0, x1, y1], "why": "erase a propeller blade, ground line or neighbouring view"}
    ]
  },
  "views": {
    "side": {"crop": [x0, y0, x1, y1], "flip_x": true, "length_m": 8.85},
    "top":  {"crop": [...], "rotate": -90, "length_m": 8.85, "span_m": 10.51},
    "front": {"crop": [...], "span_m": 10.51, "tolerance_m": 0.05}
  },
  "stretch": [{"from_m": 0.45, "to_m": 2.00, "add_m": 0.15,
               "why": "A-5+ forward fuselage lengthening"}]
}
```

**Crop coordinates are in post-upsample pixels.** `rasterise()` upsamples the
whole page first, then crops. Multiply native coordinates by `upsample`.

**Orientation:** side view nose-right (`flip_x` if the drawing is nose-left).
Plan view must end up nose-right with span vertical. If the drawing is nose-up,
`rotate: -90` (clockwise) makes nose-right. The extractor writes profiles in
that canonical frame.

**Scale:** `length_m` is the *drawing's* length (the variant on the card). Apply
`stretch` for the target variant so the final length equals the published
figure. The extractor scales the crop to `length_m` first, then inserts
`add_m`.

**`close_px`** seals thin interior detail lines (canopy frames, control-surface
hinges) so the flood fill sees a solid silhouette. Without it the wing planform
is split at the flap/aileron hinge and the recorded chord is ~half the true
chord. Start at 10–12 post-upsample px; increase if the mask still has holes,
decrease if adjacent views merge.

**`blob_min_px`** drops scan specks.

### 2.2 Run

```bash
python3 tools/blueprint_clean.py --aircraft <id>
python3 tools/blueprint_extract.py --aircraft <id> --profiles
```

Inspect the three masks in `build/blueprint/<id>/<id>-{side,top,front}.png`.
They must be solid silhouettes. If the canopy/cockpit is a black hole, ink its
interior with a `polygon` `value: 0` op (do **not** use `seed_fill` if the
region connects to the outside — it will flood the page).

### 2.3 Build

Copy the nearest worked builder (`build_fw190.py` for a radial single, or
`build_bf109.py`) and change:

- `SPAN`, `LENGTH`, `SPINNER_TIP_Y`, `THRUST_Z`;
- `Blueprint("<id>", nose_y=..., thrust_z=...)`;
- the station constants (`WINDSCREEN_S`, `CANOPY_REAR_S`, `FIN_LE_S`,
  `RUDDER_HINGE_S`, `FUSELAGE_END_S`);
- the `windows`/`anchors` in `FUSELAGE_TOP/BOTTOM/HALF_WIDTH`;
- the wing/tail planform ranges (`BP.planform(y_min=..., y_max=...)` uses
  **model Y**, i.e. `nose_y - s`; get the range from the drawing's wing LE/TE);
- the detail set (cowl, exhausts, gear, rack, guns, antenna);
- `REQUIRED_NODES` in `tools/blender/validate_aircraft.py`;
- the `AIRCRAFT` tuple in `tools/blender/build_lods.py`.

Frame rules:

- Blender: **+Y nose, +Z up**, metres, origin at the sim CoG.
- The fixed cockpit eye is `(0, +0.05, 0.72)` m in `Main.cs`. Choose
  `SPINNER_TIP_Y` so the eye sits under the canopy; choose `THRUST_Z` so the
  canopy top is ~0.2–0.3 m above the eye.
- The visual wheels must sit on the `aircraft.json` gear contacts. If you move
  a wheel radius, update the contact `z` to match the wheel bottom.
- Contract nodes (validate will fail without them): `Propeller` (or
  `PropellerL/R`), `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`,
  `GearMainL/R`, `GearTail`, `Canopy` (tier A), `CockpitInterior` (tier A),
  `DamageSmokeAnchor`, `FuselageCenter`.

**Fast shape loop:** `AIRCRAFT_FAST=1 blender --background --threads 6 --python
tools/blender/build_<id>.py` skips the atlas and bakes. Score the unbaked GLB,
then do one full build at the end. The fast GLB has no UVs and fails the
validator — that is expected.

### 2.4 Score and validate

```bash
blender --background --threads 6 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --id <id> --span <span> --length <length>
python3 tools/blueprint_score.py --aircraft <id>
```

Acceptance: **side IoU ≥ 0.93 and top IoU ≥ 0.93** (≥ 0.90 for a genuinely
low-resolution drawing), no systematic overlay offset, LOD0 ≤ 22k tris
(single engine), and the validator OK (contract nodes, UVs, span/length,
origin inside the bounds). Report the front IoU where the drawing has a front
view; a schematic/almost-flat front view is reported, not used to bend the
model (Bf 109 precedent).

Read the overlays (`build/blueprint/<id>/<id>-overlay-{side,top}.png`), not
just the numbers. Common fixes:

| Symptom | Likely cause |
| --- | --- |
| Blue blob at the canopy | glazing interior was background in the drawing; ink it with a `polygon` op |
| Wing chord too small | hinge line split the planform; add/increase `close_px` |
| Whole model short/long | wrong `length_m` or stretch; check the drawing variant |
| Canopy too peaked/steep | `CANOPY_TOP` window/anchors, or the canopy ring exponent |
| Tailplane/fin offset | `TAIL_Z`, `RUDDER_HINGE_S`, or the fin `spine` test |

---

## 3. Paint scheme as data (column 3)

`art/aircraft/<id>/scheme.json` is a set of smooth/soft vector shapes in
**model metres** (`u = x` for plan, `u = y` for side; `v = y` for plan, `v = z`
for side). `tools/textures/gen_paint_scheme.py` rasterises it;
`aircraft_paint.py` projects it onto the airframe and bakes the atlas.

Rules:

- **Historical, not invented.** Use the period scheme (e.g. RLM 74/75/76 for a
  1944 Luftwaffe day fighter) and cite the unit/date in `codes_note`.
- **Unit codes are plausible, not a specific airframe claim.** Record the
  Geschwader/Gruppe/Staffel, the individual number, the Gruppe symbol and a
  representative Werknummer/serial. No Geschwader code if the period practice
  omitted it.
- **Codes at fuselage centre height**, never over the canopy or the wing root.
  Order from both sides: for Luftwaffe, number ahead of the cross and the
  Gruppe bar aft (or per the cited practice).
- **Port side must read correctly.** The scheme `codes` use `"mirror": true`
  for the port view. Check a zoomed snapshot of both sides.
- **No tail swastika.**
- Yellow cowl/band only if the chosen unit/date is documented with it; if not,
  omit it and say why in `codes_note`.
- `bake_paint` runs `weather()` after the bake; do not hand-paint wear.

### Paint review checklist (from spec 0006's changelog)

1. Codes are at the fuselage centre height, not over the canopy/wing root.
2. Codes read correctly from **both** sides (mirror the port text).
3. The order is right (squadron code ahead of / behind the insignia per the
   air force).
4. The serial/Werknummer is on the correct surface (fin for Luftwaffe) and
   readable.
5. No tail swastika; generic Balkenkreuz only.
6. The mottle is sprayed, not ~85 opaque blobs (use `type: "mottle"`).
7. The underside is not a dark spine patch: check the lower cowl/wing in a
   low chase view.
8. Zoomed crops of both sides and the fin before committing.

---

## 4. LODs, damage, impostor (column 4)

```bash
blender --background --threads 6 --python tools/blender/build_lods.py -- --aircraft <id>
```

This writes `_lod1.glb` (45 %) and `_lod2.glb` (16 %), material-less; the runtime
reuses the LOD0 materials. LOD1/LOD2 drop the cockpit.

**Impostor:** a side silhouette with transparent background, ~950×950, grey
RGB (110,110,110). Render the side silhouette with the propeller
(`render_silhouette.py`, no `--hide-blades`), crop to alpha, scale to ~880 px,
pad square. `AircraftVisual` uses the texture width and the aircraft length
(`length / (width * 0.88)`) for the billboard size.

**Damage:** add an entry to `game/scripts/DamageDecals.cs` with 8–10 anchors
in Godot coordinates (`+X` right, `+Y` up, `-Z` forward): forward fuselage
sides, mid fuselage, aft fuselage, upper wings. Sizes 0.14–0.20 m. The decals
are presentation-only; the FDM damage zones come from `aircraft.json`'s
`structuralHealth` and the shared `DamageModel`.

**Length/prop switches:** add the id to `AircraftVisual.cs` (impostor length,
prop disc radius).

---

## 5. FDM data + `validation.md` (column 5)

### 5.1 `aircraft.json`

Use the published geometry/weights and a single engine (no `engines` array for a
single). Keep the loader keys identical to the shipped types. Typical fields:
mass, wing area/span/mean chord, `cl0`/`clAlphaPerRad`/…/`cnR`, inertia,
`maxStaticThrustN`, `fuelBurnKgPerSecondAtFullThrottle`,
`propellerEfficiency`, RPM/manifold/thermal limits, gear legs, weapons, trim
authorities, travel times, `structuralHealth`.

Model-frame mapping for weapons/gear:

```
sim body (+X forward, +Y right, +Z down)  <-  Blender (+Y nose, +X right, +Z up)
sim.x = blender.y,  sim.y = blender.x,  sim.z = -blender.z
```

Gear contacts are `[x forward, y right, z down]`; the visual wheels must sit on
them.

### 5.2 Aero table

Write a generator (`tools/gen_<id>_aero.py`) that prints `alpha,cl,cd,cm` for
−10…30°. Shape `CL(α)` from the wing (AR, section, CLmax); shape `CD(α)` as a
physical polar `CD0 + CL²/(π e AR)` plus a separation rise; `Cm(α)` linear with
the static margin. The table overrides the linear keys, so the generator is the
source of truth. Do **not** copy another aircraft's table.

### 5.3 Power curve

Use published power by altitude. One curve is often a compromise: the sim has
no separate take-off/climb/combat rating and its over-boost timer only engages
above 55 inHg. Pick the curve that matches the documented speed/climb for the
same rating, and record the compromise in `validation.md`. For a take-off/emergency
rating below 55 inHg (e.g. BMW 801 1.42 ata = 42 inHg, C3 1.65 ata = 48.7 inHg),
the C3 increase is **not** modelled.

### 5.4 `validation.md`

Table: variant, wing area, span, length, weights, engine ratings, propeller,
max speed by altitude, climb by altitude, ceiling, stall, turn. Then a
**measured vs published** table with `±3 %` speed, `±5 %` climb, `±5 %` stall
(and turn noted), every estimated coefficient marked as an estimate. Add the
takeoff-test distance and the published figure. Add sources and known gaps.

Add a `tests/IronSkies.FlightModel.Tests/<Type>DataTests.cs` with the same
equilibrium-speed / excess-power-climb / stall / turn helpers as
`Fw190DataTests.cs`, so the numbers are regression-checked. Add the aircraft to
the `MultiEngineTests` golden-trajectory theory with a freshly measured hash if
it is single-engine (this locks the byte-compatible single-engine path).

---

## 6. Weapons (column 6)

Use the existing `weapons` format: `name`, `muzzleVelocity`, `rpm`, `ammo`,
`damage`, `dispersion`, `muzzle` (sim body coordinates). Take muzzle positions
from the model. Published values:

- MG 131 13 mm: 750 m/s, 900 rpm unsynchronised (~850 synchronised), 475 rpg.
- MG 151/20 20 mm: 790–805 m/s, 700–750 rpm unsynchronised (~600
  synchronised), 250 rpg inboard / 140 rpg outboard.
- Keep the damage scale of the existing Bf 109/MG 151 (10) and MG 131 (3).

Record the synchronized-rate reduction as an estimate in `validation.md`.

---

## 7. Cockpit (column 7, tier A only)

The 3D cockpit comes from the builder (panel, seat, harness, control column,
Revi 16 B for Luftwaffe types, head armour). Check `game/scripts/CockpitPanel.cs`:
if it has no per-aircraft unit selection, the 2D overlay stays in MPH/FT for
every aircraft — say so in `validation.md` rather than pretending otherwise.
The `Canopy` and `CockpitInterior` nodes must exist and the interior is hidden in
exterior views by `AircraftVisual`.

---

## 8. Integration + snapshots (column 8)

Add the id everywhere the other aircraft are listed. The current integration
surface:

| File | Change |
| --- | --- |
| `game/scripts/Gallery.cs` | `AircraftInfo` list |
| `game/scripts/Launcher.cs` | `OptionButton` item + `SetItemMetadata` + `AircraftIndex` |
| `game/scripts/Main.cs` | AI opponent selection (`EnemyAircraftFor`) and any tint switch |
| `game/scripts/AircraftVisual.cs` | impostor length, prop-disc radius |
| `game/scripts/DamageDecals.cs` | damage anchors |
| `tools/blender/build_lods.py` | `AIRCRAFT` tuple |
| `tools/blender/validate_aircraft.py` | `REQUIRED_NODES` |
| `game/export_presets.cfg` | `include_filter` entries for `aircraft.json`/`aero.csv` |
| `docs/assets-and-licensing.md` | model bundle row |
| `docs/art/aircraft-references.md` | drawing/provenance row + measured dimensions |
| `docs/specs/0011-aircraft-roster.md` | W1-xx Notes (orchestrator ticks) |
| `README.md` | hero art image if the other types have one |
| tests | data tests + golden trajectory |

Then:

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test
python3 -m unittest discover -s tests/python
python3 tools/check_licenses.py
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --takeoff-test          # 832 m
godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft <id>
```

**Godot reimport is mandatory** before any in-engine check: a plain
`godot --path game` serves cached GLBs from `game/.godot/imported/`. The
import also generates the packed texture PNGs and `.import` files for the new
GLB.

Snapshots (GPU lock required):

```bash
flock /tmp/iron-skies-gpu.lock ./tools/capture_aircraft_snapshots.sh
```

This reimports and writes `docs/media/aircraft/snapshots/<id>/<view>.jpg` for
every aircraft × nine views. Open each new image and describe what you see;
fix obvious problems (stale import, wrong gear pose, mirrored codes, missing
prop, black underside). In-flight review shots (air start, chase + cockpit)
go to the tracked snapshot paths (`docs/media/aircraft/snapshots/inflight/`).

Record the package size: LOD0 GLB, textures, total. A single-engine LOD0 is
~9–12 MB; the Fw 190 is **10.9 MB** (LOD0 GLB) with ~10 MB of packed textures,
and the `game/assets/aircraft/fw190-a8/` directory (masters + extracted copies)
is **31 MB**.

---

## 9. Lessons (from the four shipped types, spec 0006, and the Fw 190)

1. **The drawing is the bottleneck.** A solid-silhouette recognition card is
   better than a beautiful but CC BY-SA profile. FM 30-30 is a gold mine.
2. **`close_px` is not cosmetic.** Without it the control-surface hinge lines
   split the planform and the wing chord is ~half the true value.
3. **The canopy often reads as background.** Ink the glazing interior with a
   `polygon` op; `seed_fill` leaks if the region touches the outside.
4. **Post-upsample crop coordinates.** The extractor upsamples first; native
   coordinates must be multiplied.
5. **`planform` ranges are model Y**, not stations aft of the nose. Convert
   with `nose_y - s` or the wing chord comes out as a sliver.
6. **The cockpit eye point drives the frame.** Pick `SPINNER_TIP_Y` from the
   windscreen/canopy stations, not from the real CoG. The sim origin is a
   visual anchor; the real CoG offset is documented, not bent into the shape.
7. **Wheel radius must match the gear contact.** A 2 cm mismatch shows as
   floating/sunk wheels and breaks the takeoff stance.
8. **One power curve cannot do everything.** Match the published speed/climb
   for the same rating, and write down the compromise. Do not invent a second
   physics mode.
9. **The simple polar needs a physical induced-drag term.** Under-modelling
   `CL²/(πeAR)` makes the model climb 50 % too well at altitude. Tune `e` (and
   record it as an estimate), not the CLmax, to fix climb.
10. **Codes:** centre height, both sides mirrored correctly, no swastika. The
    port side is where mirrored text and reversed order hide.
11. **Reimport before looking.** The stale-import defect cost a full review
    cycle on the four hero models; the capture script reimports itself.
12. **Take the GPU lock.** A parallel world build is real; `flock` and
    `pgrep` are cheap, a corrupted render is not.
13. **Record the size.** LOD0 + masters + `.import` files add up; the atlas
    bake and 4K normal map dominate.
14. **Leave the tree clean.** No scratch downloads, no `build/`, no
    `reference-photos/`; the drawing only if licensed and registered.

---

## 10. References

- [spec 0006 — blueprint-driven aircraft](specs/0006-blueprint-driven-aircraft.md)
- [spec 0011 — aircraft roster](specs/0011-aircraft-roster.md)
- [ADR-0010 — blueprint geometry / data paint](adr/0010-blueprint-driven-aircraft.md)
- [ADR-0012 — multi-engine propulsion](adr/0012-multi-engine-propulsion.md)
- [aircraft reference register](art/aircraft-references.md)
- [assets and licensing](assets-and-licensing.md)
- [structures playbook](structures-playbook.md) — the same working style for world
  structures.
