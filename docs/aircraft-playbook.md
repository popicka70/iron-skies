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
  aircraft stays unchanged (Spitfire **612 m**; was 832 m before the 2026-12-03 gear model).
- **CC0/public-domain drawings only** for traced profiles. CC BY-SA is a visual
  reference and needs an owner decision (Bf 109 precedent); unknown licence = stop.
- **A line drawing is not a recognition silhouette.** The `solid_mask` flood fill
  needs a closed outline. Recognition cards (FM 30-30) are solid; manufacturer
  general arrangements are often thin outlines with open root/aileron/tip gaps.
  If the wing comes out hollow or rectangular, erase the annotation ink and ink
  the few drafting gaps with `value: 0` ops (see 2.2), then close the *cropped
  view* if the scan itself has a gap (`views.<name>.close_px`). A typed
  `silhouette_polygon` is not the default fix; it is a last resort for one view
  with >=150 points taken from the image. The whole-page closing is deliberately
  small because a large radius welds neighbouring views and callouts together.
- **No tail swastika** on any Luftwaffe scheme (repo rule). Generic
  Balkenkreuz only.
- **Never commit** terrain bundles, `reference-photos/`, raw reference drawings, or
  generated `osm.json`. Keep blueprints in git-ignored
  `reference-photos/aircraft/<id>/blueprints/` (or point `IRON_SKIES_REFERENCE_DIR`
  at your local reference directory) and record source URL, author, and licence in
  `art/aircraft/<id>/blueprint.json` and `docs/art/aircraft-references.md`.
- **Resource rules** (a world build may run in parallel):
  - GPU/windowed Godot: `flock /tmp/iron-skies-gpu.lock <cmd>`. Before taking the
    lock, `pgrep -fa '^godot '`; if another agent's game is running,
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
| USAAF technical orders / AN erection & maintenance manuals and pilot's flight operating instructions (e.g. AN 01-65BC-2, AN 01-65BC-1A) | Public domain (US federal work) | General-arrangement line drawings at ~100–120 px/m and the variant/dimension text; the drawing may be an earlier block (P-47B/C/D razorback for the D-25), so record the canopy/spine delta. |
| US Navy NAN / ONI recognition plates | Public domain | Low resolution; use `upsample`, `close_px`, `blob_min_px`. |
| NACA / USAAF / AAF reports | Public domain | Often side + top line drawings. |
| Wikimedia Commons file with a documented **PD / CC0** tag | PD/CC0 | Record the exact file page and the licence string. |
| Wikimedia Commons CC BY-SA / GFDL / "own work" | **Not traceable** | Visual reference only; stop and ask the owner if no PD/CC0 exists. |

Store the drawing outside Git under the canonical reference layout (mounted at
git-ignored `reference-photos/` or via `IRON_SKIES_REFERENCE_DIR`) and record its
provenance in `art/aircraft/<id>/blueprint.json`:

```
reference-photos/aircraft/<id>/blueprints/<file>.png   # git-ignored source drawing
reference-photos/aircraft/<id>/manifest.json           # provenance + licence + sha256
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
protected per ADR-0015 — `Protected (ADR-0015)` — unless a CC BY-SA drawing was accepted, which makes it CC BY-SA 4.0).

---

## 1b. Clean-room third-party donor intake (CC0 / CC BY 4.0)

When adapting a vetted third-party **CC0 1.0** or **CC BY 4.0** exterior donor mesh
(see [ADR-0077](adr/0077-ww2-global-airwar-asset-expansion.md) §2) rather than lofting
from scratch, every candidate must clear three mandatory clean-room steps before entering
`game/assets/`:

1. **Pre-import binary glTF/GLB forensic screening (before Blender opens the file):**
   - Strictly **CC0 1.0 Public Domain** or **CC BY 4.0 Attribution** only (never CC BY-SA,
     NC, ND, GPL/LGPL, or unattributed uploads).
   - Inspect the raw `.glb`/`.gltf`/`.zip` JSON chunk, node names, material names, texture
     URIs, `asset.generator`, and `asset.extras` before opening it in Blender. Immediately
     reject and log any candidate showing signatures of:
     - War Thunder / Dagor Engine rips (`vehicle#`, `dm_`, `_dmg`, `KojfDiscord`),
     - World of Warships / World of Tanks (`BigWorld`, Wargaming mesh rips),
     - NinjaRipper / 3D Ripper DX / RenderDoc captures,
     - SketchUp 3D Warehouse unauthorized re-uploads (`skp_camera_`, `edge_color*` on
       unverified accounts), or
     - FlightGear GNU GPL v2+ bundles (e.g. `helijah` uploads bundling shared FlightGear
       instrument textures).
   - Keep raw downloaded donor archives strictly outside Git (e.g. under
     `$XDG_CACHE_HOME/iron-skies/<id>/` or git-ignored `build/`).

2. **Offline `EXT_meshopt_compression` + `EXT_texture_webp` unpack for CC0 donors:**
   - Direct `.glb` donors from `airmuseums.co.uk` (`mgg8`, CC0 1.0) use
     `EXT_meshopt_compression` and `EXT_texture_webp`, which Blender 4.5 LTS cannot import
     directly without unpacking first.
   - Unpack in a git-ignored local scratch directory before Blender opens the mesh:
     ```bash
     scratch="${XDG_CACHE_HOME:-$HOME/.cache}/iron-skies/<id>"
     mkdir -p "$scratch"
     npx -y @gltf-transform/cli copy "$scratch/input.glb" "$scratch/input-unpacked.glb"
     ```
   - Immediately discard all unpacked third-party textures and images after import.

3. **Blender clean-room import hygiene & provenance logging:**
   - Reset root/object transforms (`Apply Rotation & Scale`, clear parent offsets) and
     align to the Iron Skies Blender convention (`+Y` nose, `+Z` up, `+X` starboard, origin
     at sim CoG).
   - Unconditionally strip 100% of third-party materials, images, UVs, color attributes,
     rig/camera/VRML empties, floating 3D decals (including any prohibited political
     emblems), display stands, static external ordnance, and placeholder pilot/crew meshes.
   - Level any parked three-point ground attitude back to the `0°` flight datum and verify
     measured vertex span and length against published dimensions (cross-checking against
     `art/aircraft/<id>/side_profile.toml` via `tools/check_side_profile.py`).
   - Author 100% original 4K PBR skins, hero cockpits, crew stations, and modular livery
     manifests under [ADR-0015](adr/0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`).
   - Record donor UID/URL, author, license, SHA-256 prefix, and stripped elements in
     [`art/reference-models/README.md`](../art/reference-models/README.md),
     [`docs/assets-and-licensing.md`](assets-and-licensing.md), and the per-asset `LICENSE`
     file (`python3 tools/check_licenses.py`).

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
    "input": "reference-photos/aircraft/<id>/blueprints/<file>.png",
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

**`score_hide`** (optional, top-level list of object-name prefixes) hides
declared variant protrusions that the drawing predates from the silhouette
render only, e.g. `["Radar"]` for a late radar array; the model still ships
them, the raw score is reported, and this is never used for a wing, tail,
fuselage or canopy (lesson 54).

**`blob_min_px`** drops scan specks. On a thin general arrangement the
lettering is not a speck: use `views.<name>.open_mask_px` (post-upsample px,
opens the *filled* mask so thin callouts go but the drawn outline stays) and
`views.<name>.mask_blob_min_px` (drops the remaining glyph islands), and crop to
the airframe's own extreme points so no callout sets the bounding box.

**`views.<name>.stretch`** (optional, a list) overrides the config-wide
`stretch` list for one view; an empty list means "no stretch". Two views of one
type can come from two drawings of two variants (lesson 20), so the side may
already be drawn as the target while the plan is an earlier block that still
needs its nose and aft plug inserted. The Fw 190 D-9 is the worked example: the
side is the D-9 (no stretch) and the plan is the A-3 card (`+0.85 m` ahead of the
wing, `+0.55 m` in the aft plug, both bands ending outside the wing and tailplane
chords).

**`views.<name>.mask_erase_m`** (optional) clears open-air regions that the
drawing encloses with its own lines (a twin-boom bay, a wheel well drawn as a
closed outline) after the metric resample; each box is `[x0, y0, x1, y1]` in
canonical metres. It removes internal open space only, never the silhouette;
state every box size and mirror the erases in the proof. Do not use it to hide
a wing, tail, fuselage or canopy.

**`views.<name>.fill_holes`** (default false) fills background islands that are
completely enclosed by the silhouette. A solid recognition card carries white
panel/glazing/fairing lines inside the skin; if one is closed, the flood fill
leaves it as a hole and the model (which is solid there) is penalised for a
drawing detail. It does **not** fill a white region that leaks to the outside
through a gap — seal that gap with `close_px` or a `clean` ink op first. The
He 111 side needed `close_px: 30` on the cropped view (the global 12 px could
not seal the wing-root fairing outline without welding the neighbouring plan).

### 2.2 Run

```bash
python3 tools/blueprint_clean.py --aircraft <id>
python3 tools/blueprint_extract.py --aircraft <id> --profiles
```

Inspect the three masks in `build/blueprint/<id>/<id>-{side,top,front}.png`.
They must be solid silhouettes. If the canopy/cockpit is a black hole, ink its
interior with a `polygon` `value: 0` op (do **not** use `seed_fill` if the
region connects to the outside — it will flood the page).

If a wing comes out **hollow** (a thin outline in the mask) or **rectangular**
(the root-chord band repeated outboard), the drawing's wing root/aileron gaps
are open. Try, in order:

1. `clean.ops` — erase the dimension lines, callouts, dashed retracted-wheel
   circles and propeller disc, and seal the few real drafting gaps with
   `line`/`polygon` ops at `"value": 0` (black ink). The P-47D-25 masks are
   built this way: the port wing upper root, the spinner after the blades, the
   canopy glazing and the fin/rudder balance gap are inked, then the normal
   flood fill runs. Inspect the result at native scale.
2. `views.<name>.close_px` — closing applied to the cropped view only (post-
   upsample pixels). 20–40 seals ~10–20 native px gaps; larger radii close real
   planform bays. Use it only for genuine scan gaps, not to hide a missing
   erase: close_px moves the red mask edge off the drawn line.
3. `views.<name>.silhouette_polygon` — a **last resort for one view only**. It
   must follow the drawing's outline with **at least 150 points taken from the
   image** (e.g. contour-trace a closed copy), never hand-typed from memory.
   Record in the blueprint note why the other two routes failed.

**Mask-on-source proof is mandatory.** Run
`python3 tools/blueprint_mask_on_source.py --aircraft <id>`; it writes
`build/blueprint/<id>/<id>-mask-on-source-{side,top,front}.png` (the mask edge in
red over the transformed source view) and look at them: the red edge must lie on the
drawn outline at the wing tips, tailplane, fin, cowl and belly. An IoU against a
polygon you typed yourself is self-referential and does not count.

**`exclude_regions_m` is only for a variant delta** (e.g. a razorback drawing
used to build a bubble-canopy block): cover only the changed canopy/spine band,
from the windscreen base to the fin root, above the target variant's fuselage
line, at most ~5.0 x 0.5 m. State the band size and report both the raw and the
band-excluded IoU; the band-excluded number is the acceptance figure. It is not
a way to hide a mis-modelled wing, tail or fuselage. A drawn propeller/spinner
disc is also a valid exclusion (it is not a variant delta and every other
aircraft excludes it): use a small band around each propeller centre only, applied
to both silhouettes, as on the A-20G plan (`[10.50, 4.90, 11.50, 8.55]` and
`[10.50, 9.95, 11.50, 13.65]` at 100 px/m), and report the raw and banded scores.

`blueprint_extract.py` pads the flood-fill border with **white**, never with the
surrounding page: a dimension line running through the 12 px pad otherwise seals
the seed and every background region behind it is counted as aircraft. Do not
"fix" a blocked fill by enlarging the crop without checking that pad.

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
- The generic eye is near the origin in `Main.cs`, not a loft datum. On a
  CoG-centred airframe, measure the eye under the canopy and set it separately.
  `Blueprint.dz` shifts the drawing's profile frame onto the thrust line:
  hand-written anchors taken from `profiles.json` must add `BP.dz` (the P-47
  builder's `_pz`).
- The visual wheels must sit on the `aircraft.json` gear contacts. If you move
  a wheel radius, update the contact `z` to match the wheel bottom.
- Contract nodes (validate will fail without them): `Propeller` (or
  `PropellerL/R`), `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`,
  `GearMainL/R`, `GearTail`, `Canopy` (tier A), `CockpitInterior` (tier A),
  `DamageSmokeAnchor`, `FuselageCenter`.
- Ailerons (and other trailing-edge surfaces cut from a wing): build them with
  `hinged_surface.rebuild_trailing_surface()` from the uncut wing, put the
  printed hinge axis into the runtime kinematics, and run
  `tools/blender/audit_control_surfaces.py` (lesson 72).

**Fast shape loop:** `AIRCRAFT_FAST=1 blender --background --threads 6 --python-exit-code 1
--python tools/blender/build_<id>.py` skips the atlas and bakes. Score the unbaked GLB,
then do one full build at the end. The fast GLB has no UVs and fails the
validator — that is expected.

### 2.4 Score and validate

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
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

Name propeller blade and tip meshes with `Blades` in the name, separately
from the spinner. The scorer excludes blade position, not the spinner; a
singular `Blade` name leaves the parked propeller in the scored silhouette.

**Variant deltas:** when the only PD drawing is an earlier block whose canopy,
spine or engine is different, do not bend the target variant back to it. Build
the delta from the published variant arrangement and add
`views.side.exclude_regions_m: [[x0, y0, x1, y1]]` (drawing-mask metres from the
top-left) to exclude the changed band from the airframe IoU; report the raw and
band-excluded numbers and say which one is the acceptance figure. The same
mechanism is a last resort for a front view drawn with the wrong wing slope;
prefer reporting it as not used.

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
   air force). USAAF: squadron code **ahead of** the star, individual letter
   **behind** it. Luftwaffe codes read **left-to-right on both sides** (the
   Verbandskennzeichen and the individual/Staffel letters are not mirrored
   nose-first): the Geschwader code sits left of the cross, the
   individual+Staffel right, so the code is forward on the port side and aft on
   the starboard side. USAAF/RAF codes put the unit code forward on both sides.
4. The serial/Werknummer is on the correct surface and readable: **fin** for a
   Luftwaffe Werknummer, **rear fuselage aft of the roundel** for an RAF serial
   (period photographs: IWM CH 20598 shows 320 Sqn Mitchell II FR209's serial
   there), fin or rear fuselage for a USAAF serial as the type's photographs
   show. A serial on a tapered fin is easily clipped by the fin outline; check
   the complete string on both sides.
5. No tail swastika; generic Balkenkreuz only.
6. The mottle is sprayed, not ~85 opaque blobs (use `type: "mottle"`).
7. The underside is not a dark spine patch: check the lower cowl/wing in a
   low chase view.
8. Zoomed crops of both sides and the fin before committing.
9. **Invasion stripes** (June 1944) are five 18 in bands on the fuselage and
   both wing surfaces, part of the scheme data, not a decal. Put them where the
   unit/date had them relative to the codes and insignia; wing bands are
   chordwise. Ninth Air Force fighter-bombers in June 1944 carried them around
   the rear fuselage between the codes and the tailplane leading edge, and
   chordwise on the upper/lower wings inboard of the national insignia; check a
   period photo of the unit before choosing.
10. **US star-and-bar**: blue disc, white five-point star and white bars with
    blue borders, on the fuselage sides and upper/lower wings. Each bar is one
    star radius long and half a radius high (plus a thin blue outline). A square,
    a bare disc, or detached white squares are not a star-and-bar; the P-47D-25
    first pass shipped exactly that defect.

---

## 4. LODs, damage, impostor (column 4)

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/build_lods.py -- --aircraft <id>
```

This writes `_lod1.glb` (45 %) and `_lod2.glb` (16 %), material-less; the runtime
reuses the LOD0 materials. LOD1/LOD2 drop the cockpit.

**Impostor:** a side silhouette with transparent background, 951×951, grey
RGB (110,110,110), with the propeller and without the undercarriage. Write it with
`python3 tools/make_imposter.py --aircraft <id>` after every change of shape. `AircraftVisual` uses
the texture width and the aircraft length (`length / (width * 0.88)`) for the
billboard size.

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
authorities, travel times, `structuralHealth`. With de-icing equipment and a source for it:
`"iceProtection": { "wingBoots": true, "propellerFluid": true }` (spec 0087).

Model-frame mapping for weapons/gear:

```
sim body (+X forward, +Y right, +Z down)  <-  Blender (+Y nose, +X right, +Z up)
sim.x = blender.y,  sim.y = blender.x,  sim.z = -blender.z
```

Gear contacts are `[x forward, y right, z down]`; the visual wheels must sit on
them. Keep the model origin at the CoG for new airframes and derive the engine
arms, contacts and other body-frame positions there. For Tier A with column 7
deferred, set the fallback eye separately in
`SpitfireCockpitMotionModel.GetPilotEyeDatum` (Me 262 and Mosquito).
Some older Tier A models use the fixed eye as their visual datum (the P-47's eye
is ~2 m aft of the CoG); document and test any such frame-specific compromise.
Check the ground angle and takeoff trace, not just the silhouette.

### 5.2 Aero table

Write a generator (`tools/gen_<id>_aero.py`) that prints `alpha,cl,cd,cm` for
−10…30°. Shape `CL(α)` from the wing (AR, section, CLmax); shape `CD(α)` as a
physical polar `CD0 + CL²/(π e AR)` plus a separation rise; `Cm(α)` linear with
the static margin. The table overrides the linear keys, so the generator is the
source of truth. Do **not** copy another aircraft's table.

### 5.3 Power curve

Use published power by altitude. Piston engines can specify `superchargerGears`
and an optional, altitude/time-limited `takeoffPowerW`. There is no independent
climb-rating curve: match the documented boost, RPM and supercharger gear in
comparisons, and record any power scaling or other compromises in `validation.md`.
The separate over-boost timer only engages above 55 inHg; a lower manifold
pressure does not by itself enable a distinct emergency rating.

### 5.4 `validation.md`

Table: variant, wing area, span, length, weights, engine ratings, propeller,
max speed by altitude, climb by altitude, ceiling, stall, turn. Then a
**measured vs published** table with `±3 %` speed, `±5 %` climb, `±5 %` stall
(and turn noted), every estimated coefficient marked as an estimate. Add the
takeoff-test distance and the published figure. Add sources and known gaps.

For optional fuel tanks, cite the loading diagram and selector schedule, state the
loaded reference CoG, and mark estimated stations and feed simplifications. Keep
calibrated non-fuel load in `fixedPayloadKg`. For high-speed and stall gains, distinguish
measured onset from fitted derivatives; for ground effect and tail propwash, use
[NACA 265](https://ntrs.nasa.gov/citations/19930091333) and the
[NACA slipstream experiments](https://ntrs.nasa.gov/citations/19930091767) as
qualitative checks, not sources of per-type gains. The
[spec 0012 data tables](specs/0012-flight-model-realism.md#data-pass-evidence)
record the historical sources and the values fitted to this simulator.

Add a `tests/IronSkies.FlightModel.Tests/<Type>DataTests.cs` with the same
equilibrium-speed / excess-power-climb / stall / turn helpers as
`Fw190DataTests.cs`, so the numbers are regression-checked. Add the aircraft to
the `MultiEngineTests` golden-trajectory theory with a freshly measured hash if
it is single-engine (this locks the byte-compatible single-engine path).

---

## 6. Weapons (column 6)

For simulated recoil, cite ammunition tables such as
[TM 9-1990](https://archive.org/details/tm-9-1990-small-arms-ammunition-1942)
and [TM 9-1901](https://archive.org/details/Tm9-1901) for the representative
projectile mass. Label gas multipliers as estimates unless measured for the mount.

Use the existing `weapons` format: `name`, `muzzleVelocity`, `rpm`, `ammo`,
`damage`, `dispersion`, `muzzle` (sim body coordinates). Take muzzle positions
from the model. Published values:

- MG 131 13 mm: 750 m/s, 900 rpm unsynchronised (~850 synchronised), 475 rpg.
- MG 151/20 20 mm: 790–805 m/s, 700–750 rpm unsynchronised (~600
  synchronised), 250 rpg inboard / 140 rpg outboard.
- .50 M2 Browning (USAAF): 865–880 m/s, 750–850 rpm, 425 rpg on a P-47D
  (400 rpg on the P-51D), damage 4 on the existing P-51D scale. Eight guns in
  the P-47's wings, four per side.
- Keep the damage scale of the existing Bf 109/MG 151 (10), MG 131 (3) and
  P-51D .50 (4).

Record the synchronized-rate reduction as an estimate in `validation.md`.

---

## 7. Cockpit (column 7, tier A only)

The 3D cockpit comes from the builder (panel, seat, harness, control column,
Revi 16 B for Luftwaffe types, head armour). Check `game/scripts/CockpitPanel.cs`:
if it has no per-aircraft unit selection, the 2D overlay stays in MPH/FT for
every aircraft — say so in `validation.md` rather than pretending otherwise.
The `Canopy` and `CockpitInterior` nodes must exist and the interior is hidden in
exterior views by `AircraftVisual`.

### Hero cockpit

1. Choose one production fit. Register the pilot's notes (part and figure)
   and each period photo used in `docs/art/aircraft-references.md`. Record
   conflicting restoration details rather than combining them. Use the fixed
   Blender eye `(0, -0.05, +0.72)` m and the existing exterior as a fit jig.
2. Model the bulkhead silhouette, isolated flying panel, individual bezels and
   glazing, windscreen and armour, sight body, seat and harness, column, pedals,
   quadrant, trim and sidewall structure. Place the origins of the needles and
   compass/gyro cards at their pivots (Blender local +Z is needle-up). Batch
   static opaque meshes by material; keep moving parts and transparent layers
   separate. Export `<id>_cockpit.glb` in `model/`; retain the existing
   `CockpitInterior` and `Canopy` contract for legacy aircraft and exterior LODs.
   The hero asset is instantiated only when it is needed in cockpit view.
3. Make an original 2K–4K atlas with gauge lettering/ticks at the same angles
   used in code; reserve margins for mip filtering. Bake surface relief and
   contact AO in Blender where warranted, or use original procedural material
   finish in Godot (paint chips, crackle black, bakelite, satin and polished
   metal). References are never texture inputs or exported. Register the
   authored output in `docs/assets-and-licensing.md`. A close-view hero fit can
   use 150k–300k triangles for visible mechanical detail, with ≤32 MiB
   resident textures, ≤80 base-pass cockpit draws and ≤20% frame-time cost
   against the old cockpit in matched sorties. Measure rather than inferring
   from the GLB filesize.
4. Bind only the existing sim outputs. Document any conversion or proxy
   (IAS, magnetic/true heading, slip, fuel tank sequencing). Park gauges
   marked `INOP` rather than inventing unsupported telemetry. Check the pilot
   view in shade without lighting the dials by emission. A reflector sight's
   reticle is angular, clipped by the physical reflector aperture, not painted
   on the glass. It follows the aircraft axis, not the world horizon in a bank.
5. Reimport and capture the pilot eye on the ground, in straight and banked
   flight, and with the sun ahead and behind. Include close-ups of the panel
   and both sidewalls at 1280×720. Check that the wing and terrain are not
   visible through opaque skin where the legacy centre fuselage is hidden,
   looking aft as well as through the bottom of the windscreen (lesson 73).
   Review images downscaled to ≤1200 px and compare privately with the period
   source. Compare matched `--telemetry` sorties using
   `tools/check_render_perf.py --max-regression-pct 20 --baseline-dir ...`;
   `--legacy-cockpit` restores the old model and `--cockpit-overlay` opts into
   the 2D overlay with the hero model.
6. Run the geometric gate after the final GLB export:
   ```bash
   flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
     --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- \
     --aircraft <id>
   ```
   It assembles the cockpit and LOD0 in the same identity frame as
   `AircraftVisual`, uses a canopy-surface BVH, and checks glazing, frame
   sections, authored-part support, exterior-viewpoint skin visibility, pilot
   clearance/view and optional symmetry. The builder export records
   `_PART_ID` and `<id>_cockpit_parts.json` for the gate, then strips
   `_PART_ID` from the shipped player GLB (the game never reads it and it
   costs ~7 % of the file); the gate reads the gate-only copy under
   `build/cockpit_parts/`, cross-checked to describe exactly the same
   POSITION/index geometry as the shipped GLB. `tools/check_cockpit_parts.py`
   proves the shipped GLB carries no `_PART_ID` and hashes identically on
   position/index geometry. Review
   the pilot/top/side diagnostics, at most 20 ranked 560×420 crops and JSON at
   `build/cockpit_geometry/<id>.json`. A cockpit merges only with 0 authored-part
   failures or a physical exception documented in
   `art/aircraft/<id>/cockpit_geometry.toml`; do not whitelist a measurement to
   hide an unresolved defect. `tools/check_all_cockpits.sh` is the fleet-wide
   local/CI-style run. `check_cockpit_fit.py` remains the compatibility entry
   point for the D-9/K-4 citations.

Spitfire LF Mk IX source: `tools/blender/build_spitfire_cockpit.py`. Generate
with Pillow and Blender, then reimport:

```bash
scratch="$HOME/.cache/iron-skies/cockpits"
mkdir -p "$scratch"
python3 tools/blender/spitfire_dial_atlas.py "$scratch/dials.png"
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python-exit-code 1 --python tools/blender/build_spitfire_cockpit.py -- \
  --atlas "$scratch/dials.png"
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
```

Without `--atlas` the builder draws the dials itself, which is how `tools/workflow/loop.py` runs it.

The Tempest V is the second worked example: `tools/blender/build_tempest_cockpit.py`
and `tools/blender/tempest_dial_atlas.py` reuse the Spitfire panel/sidewall
recipe with a Gyro Gunsight Mk II and a 150 imp gal fuel dial, and
`game/scripts/TempestCockpit.cs` implements the shared `IHeroCockpit`
interface (`HeroCockpit.cs`). `AircraftVisual` loads the type's cockpit GLB
only in cockpit view; the 2D overlay is off while a hero cockpit is active.
The first pass is a geometry/material level match, not the photoreal texture
pass: `validation.md` records the later AO/normal/wear work.

For the Bf 109 G-6, run `python3 tools/blender/fighter_dial_atlas.py bf109-g6
"$scratch/dials.png"` and use `tools/blender/build_bf109_cockpit.py` in the
same Blender command. Its hood uses the exterior profile and keeps the
existing Erla bows in `ExteriorStatic`, with new inner seals and armour in
the cockpit GLB. No exterior export is needed. The K-4 starts from that fit
(`build_bf109_k4_cockpit.py`); its bows sample the exterior canopy ring at 19
points and the windscreen-armour corners take the ring z, which is the
difference between the G-6's 11 cm-floating flat trapezoid and the K-4's
4.8 mm frame gate (lesson 54).

---

## 8. Integration + snapshots (column 8)

Add the id everywhere the other aircraft are listed. The current integration
surface:

| File | Change |
| --- | --- |
| `game/scripts/Gallery.cs` | `AircraftInfo` list |
| `game/scripts/Launcher.cs` | `OptionButton` item + `SetItemMetadata` + `AircraftIndex` |
| `game/scripts/Main.cs` | Check `EnemyAircraftFor` (Allied types default to Bf 109 G-6); set any tint override |
| `game/scripts/SpitfireCockpitMotionModel.cs` | The only pilot-eye table. Add the hero eye to `GetHeroPilotEyeDatum` and any legacy eye to `GetPilotEyeDatum`; `Main`, `MultiplayerMain` and `FighterCockpit` read it. Mirror the hero eye in `cockpit_card_audit.py`, `measure_windscreen_geometry.py` (armoured-windscreen fighters) and `cockpit_geometry.toml` `eye_m`; `tests/python/test_hero_eye_datum.py` fails on drift. Centre the `ReflectorPane` on the eye and run `measure_windscreen_geometry.py --check` |
| `game/scripts/AircraftVisual.cs` | impostor length, prop-disc radius |
| `game/scripts/DamageDecals.cs` | damage anchors |
| `tools/blender/build_lods.py` | `AIRCRAFT` tuple |
| `tools/blender/validate_aircraft.py` | `REQUIRED_NODES` |
| `game/export_presets.cfg` | In every preset, include `aircraft.json`, `aero.csv`, and any `loadouts.json` or `gunners.json` |
| `game/assets/aircraft/<id>/aero.csv.import` | Use `importer="keep"` so `FileAccess` can read the raw polar in exports |
| `docs/assets-and-licensing.md` | model bundle row |
| `docs/art/aircraft-references.md` | drawing/provenance row + measured dimensions |
| `docs/specs/0011-aircraft-roster.md` | Aircraft row's Notes (orchestrator ticks) |
| `README.md` | hero art image if the other types have one |
| tests | data tests + golden trajectory |

Then:

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test
python3 -m unittest discover -s tests/python
python3 tools/check_licenses.py
export XDG_DATA_HOME="$PWD/build/gates/xdg"   # never the settings of the owner
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --takeoff-test          # 612 m
godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft <id>
```

**Godot reimport is mandatory** before any in-engine check: a plain
`godot --path game` serves cached GLBs from `game/.godot/imported/`. The
import also generates the packed texture PNGs and `.import` files for the new
GLB. For a new aircraft run `python3 tools/aircraft_texture_import.py` and import
again: Godot's default is lossless and uses four times the video memory (spec 0114).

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
   split the planform and the wing chord is ~half the true value. This happens on
   solid recognition cards too, not only thin line drawings: the Typhoon card's
   starboard flap/aileron and tailplane elevator white lines split the runs, and
   `close_px: 8` (at `upsample: 3`) was needed before the planform chord and the
   tailplane TE were right. Start at 8–12 post-upsample pixels and inspect the
   starboard *and* port sides; the two sides of a scan are not equally clean.
3. **The canopy often reads as background.** Ink the glazing interior with a
   `polygon` op; `seed_fill` leaks if the region touches the outside.
4. **Post-upsample crop coordinates.** The extractor upsamples first; native
   coordinates must be multiplied.
5. **`planform` ranges are model Y**, not stations aft of the nose. Convert
   with `nose_y - s` or the wing chord comes out as a sliver.
6. **The CoG and cockpit eye are separate datums.** Centre new airframes on
   the CoG regardless of tier. Locate the eye from the canopy stations and
   verify it in the engine; do not shift the airframe to fit the generic eye.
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
    `reference-photos/`, and no raw reference drawings committed in the repo.
15. **Line drawings need a different recipe from recognition cards.** The P-47
    sheet is a thin general arrangement: the flood fill hollows the wing unless
    the dimension/callout ink and the dashed wheel circles are erased and the
    few real drafting gaps are inked with `"value": 0` line/polygon ops. Do not
    replace the drawing with a hand-typed polygon; if a contour trace is the
    only way, use >=150 points read off the image and write the mask-on-source
    proof. Check the masks at native scale before trusting the IoU.
16. **Top views are not always nose-up.** The P-47 sheet is nose-DOWN: rotate
    `+90`, not `-90`. Look at where the spinner and the tailplane are before
    setting `rotate`.
17. **The drawing may be the wrong block.** A razorback sheet is still the best
    PD source for a D-25; build the bubble/cut-down spine from the target
    arrangement, exclude the variant band and say so. Do not trace a CC BY-SA
    profile to get the canopy.
18. **Do not use the tier-A cockpit workaround for tier B.** A tier-A aircraft
     can use the fixed cockpit eye as its visual frame and therefore needs gear
     contacts re-derived for that anchor, with the real-CoG offset documented.
     Tier B has no cockpit: put the origin at the real CoG and place every
     engine, gear contact, damage anchor and other body-frame position at its
     measured drawing station. Moving the tier-B model's visual gear to make the
     old cockpit-based arms pass support tests hides the frame error and makes
     the aircraft pivot around the wrong point in flight. Verify the new arms
     with `GearSupportTests`, the static stance and `--takeoff-test`.
19. **A visible-line 3-view is not a plan silhouette.** A thin general
    arrangement draws only visible edges: the wing-root fairing and some nacelle
    outlines disappear from the plan, so the model's honest top silhouette (which
    includes them) can never match. The C-47's NASA side view is a good side
    elevation. Its plan *does* draw both nacelles, so a visible-line plan is not
    automatically unusable: **trace the wing leading/trailing edges directly and
    put the nacelles on the drawing's axes before declaring the plan dishonest**
    (the first C-47 pass hand-set the wing and put the nacelles at ±4.35 m
    instead of the drawing's ±2.85 m, which produced an 18 % top-IoU gap that was
    wrongly blamed on a missing nacelle). Recognition cards are solid but often
    stylise the planform: the 1954 FM 30-30 C-47 card is cut at the page edge and
    has a near-constant-chord wing that disagrees with the published wing area,
    so do not bend the wing to it either. Report the honest numbers.
20. **Two drawings can be better than one, if each view records its source.**
    `views.<name>.source` overrides the config's source per view, so the side
    can come from a general arrangement and the plan/front from a solid card.
    Commit each file with its own `.LICENSE`, state which view uses which, and
    never mix a clean-op list for one source into another source's views.
21. **Fuselage curves outside their `windows` follow the raw mask.** The
    top-view half-width at a wing or tailplane station is the *span*, the
    side-view top aft of the fin leading edge is the *fin*, and the belly picks
    up ground lines and leader ink. The first P-47 pass windowed only a few
    stations, so the rear fuselage became a 5 m × 3.5 m balloon that read as a
    "dome" tail, and two lobes hung under the belly; the IoU barely noticed
    because the extra area was inside the tailplane/fin silhouette. Window
    `HALF_WIDTH` over the whole fuselage and `TOP`/`BOTTOM` wherever the mask
    is not the fuselage, give anchors every ~1 m, and check the part bounding
    boxes (fuselage width ≈ published, not the span) and a **rear** snapshot —
    a side and a top view hide this. **Window boundaries matter:** the raw
    half-width sample just outside a wing/tailplane window can still be the
    span, and the pchip then overshoots inside the window (the Typhoon's first
    pass reached 0.66 m half-width, 1.32 m wide, from a window that ended at the
    planform edge). End the window a few tenths of a metre *past* the planform
    and put an anchor at the boundary. Do not window the **cabin roof** as if it
    were a wing/nacelle: on the C-47 the side mask's top between the windscreen
    and the fin is the fuselage roof, and windowing it with low hand anchors
    dropped the roof 0.3-0.5 m (visible as a red band in the side overlay).
22. **A two-view sheet can leak one view into another's crop.** The C-47's
    NASA plan crop reached the front view's port wing tip, and the flood fill
    counted that 0.8 x 0.2 m sliver as aircraft at the plan's nose. Erase the
    adjacent view's ink with a `clean.ops` rect (or stop the crop short) and
    look at the mask-on-source image at the crop edges; a small blue/red sliver
    far from the airframe is a crop leak, not a shape error. Likewise, an
    open tail-cone outline needs its interior inked (`value: 0` polygon) like a
    glazing or wheel disc, or the mask stops short of the tail point.
23. **Check the side drawing's attitude before lofting.** A side elevation is
    often drawn in the type's three-point ground attitude, not on the fuselage
    datum. Lofting it as if the page horizontal were the body x-axis builds the
    whole aircraft pitched: the fin top ends up below the cabin roof and the
    model cruises nose-high. Measure the fuselage datum on the drawing (the C-47
    cabin-window row was 9.6° above the horizontal ground line; the cabin roof
    was 10.7°), then set `views.side.rotate_deg` to de-rotate the view about its
    own centre before the metric resample (white fill; absent key = unchanged).
    Re-anchor the top/bottom/width, wing, nacelle and tailplane Z from the
    de-rotated view — the ground line and wheels are then tilted, which is
    expected. With a level airframe, set the sim origin at the real CoG (as the
    Ju 88 does) so the main wheels are ahead of it and the taildragger stance is
    stable; a cockpit-eye origin on a long-nose type puts the main gear behind
    the CoG and the aircraft tips onto its nose.


24. **A thin sheet's callouts set the mask bounding box, not the airframe.** The
   extractor trims the mask to the ink extent: a dimension line, letter, or
   leader that lies outside the aircraft then shrinks the aircraft inside the
   frame and costs IoU everywhere (the B-26 plan scored 0.817 this way — the
   17.73 m frame held a 17.5 m airframe plus text). Crop to the aircraft's own
   extreme points, and remove lettering with `views.<name>.open_mask_px`
   (opens the *filled* mask; eroding the ink also eats the drawing's thin
   outline, which on the B-26 opened the port wing) plus
   `views.<name>.mask_blob_min_px` (lettering glyphs are separate 4-connected
   islands). Check the mask's first and last ink row/column are the wing tip,
   nose and tail, not a callout.
25. **Two views of one sheet can disagree; measure the same stations in both.**
   The AN 01-35E-2 B-26 sheet's plan puts the wing ~4 m and the fin ~2 m
   further aft than its own side elevation, so it cannot be one airframe at one
   scale. Before tracing a plan, check the wing leading edge, wing trailing
   edge and tailplane against the side elevation: if they disagree, the view
   that agrees with the printed dimensions is the one to trust (for the B-26
   the FM 30-30 card plan agreed with the side view, so the card was used for
   the plan and the AN sheet for the side). Record the disagreement.
26. **The proof must run the extractor's preprocessing, not a copy of it.** The
   B-26 proof applied `open_px` while `extract_views` silently dropped the key,
   so the proof showed a clean mask and the extracted mask was different. When
   a per-view key is added, pass it in the extractor, assert it in a unit test,
   and re-run the proof; also make the proof rotate a 90-degree `rotate` the
   same way the extractor does (it was the mirror image, which a symmetric plan
   hides but a port/starboard fault would not).
27. **A side projection paints through the airframe.** The side view is
   two-dimensional in (y, z), so a fuselage star, bar or code also lands on
   every wing-root, nacelle or tail face at the same (y, z). On the B-26 the
   star-and-bar's forward bar and the PN code appeared as white/silver streaks
   over the nacelle shoulder. A `|x|` cutoff cannot separate the wing root from
   the fuselage (they overlap in x), so tag the fuselage and fin with a
   bake-time mesh attribute (`paint_side`) and let every other face take the
   plan-view base colour split at the NG demarcation; the scheme opts in with
   `side_outboard.attribute`. Also measure the **flat side band** between the
   nacelle top and the shoulder before choosing a code height: on the B-26 it
   is only 0.23 m, so the first 0.50 m pass lost its top to the shoulder and
   its foot to the nacelle. Use the largest height that fits and move the
   national insignia aft of the wing trailing edge, not over the wing root.
28. **A runway bounce is not a takeoff validation.** Check the tick-level bank,
   airspeed, vertical speed and wheel clearances, not just the first reported
   15 m AGL. Reconstruct prior-tick strut motion and split normal, tyre, aero
   and engine moments before changing gear geometry. Use a flat drop/roll to
   isolate the model and repeat the real runway test for terrain effects.
   See [ground contact](architecture/flight-model.md#6-ground-contact).


28. **Internal arrangement detail is not the same as an open outline.** The
    B-17G rework first rejected the B-17F T.O. 01-20EF-2 general arrangement as
    a "cutaway" and fell back to the 1950 FM 30-30 card. That was the wrong
    call: the card is a halftone photograph-like silhouette whose white star
    and codes punch holes in the mask (the side mask lost the fin and
    tailplane and scored 0.543). The T.O. sheet is a **dimensioned general
    arrangement with internal detail**, but its outer skin line is continuous
    on all three views, so it is the better mask source (side 0.939, plan
    0.954 after the rebuild). What makes a sheet unusable is not cutaway
    detail *inside* the skin; it is (a) a **halftone/photo fill** with white
    markings punched through the silhouette, (b) **open skin lines** where the
    flood fill escapes through a hatch, door or wheel well, and (c) views that
    disagree with each other or with the printed dimensions. Treat the
    internal cutaways as holes: ink each one solid *inside its own drawn
    outline* (cockpit, engine bay, waist window, tailplane section), and
    re-ink the belly/skin line where the cutaway leaves it open. Do not type a
    `silhouette_polygon`. Check the flood-fill result on the mask-on-source at
    native scale before believing an IoU.

29. **A recognition-card side is often vertically compressed.** The B-17G
    card's drawn fin-top-to-belly height is 3.5 m; the published height is
    5.82 m. The extractor uses `sy = span_m / height_px` for a non-front view
    when `span_m` is present, and `sy = sx` otherwise. Set
    `views.<side>.span_m` to the published height (6.42 m here, including the
    turrets below the belly) to restore the vertical scale; the mask then
    scores against the model at the right aspect ratio. Record the correction:
    it is a card stylisation, not a shape edit.

30. **A card's own views can still disagree; measure the wing station in
    both.** The B-17G card's side puts the wing LE at s ≈ 8.8 m and its plan
    at s ≈ 10.5 m (a 1.7 m disagreement). A model cannot match both at 0.93.
    Build to the side (the primary elevation) and report both IoUs; do not
    slide the plan's wing and call the shifted mask the drawing. The same rule
    applies when a high-resolution sheet's plan disagrees with its side (the
    B-26 AN sheet): record the disagreement and use the view that agrees with
    the printed dimensions.

31. **Four engines need four prop contract nodes and a four-RPM visual.** Name
    them `PropellerL1`, `PropellerR1`, `PropellerL2`, `PropellerR2` and extend
    `AircraftVisual` (node list, `UpdateEngines` rpm3, prop-disc radius,
    impostor length). The `engines[]` array order must match the node order,
    because the visual maps index to node. Do not reuse `PropellerL`/`R` for
    two of the four and leave the outers static.

32. **Scheme `ppm` is the raster resolution, not the atlas size.** The shipped
    schemes use 100–150 ppm; 1024 ppm on a 22 m aircraft allocates a
    23k × 6k canvas and the paint generator is OOM-killed (SIGKILL 9) inside
    the Blender bake. Match the existing types.

33. **Revert terrain `.import` files after any Godot import.** The import
    touches `game/assets/terrain/*.import`; they are not part of an aircraft
    change. `git checkout --` them before the commit and keep the generated
    aircraft `.import` files.

34. **A thin protrusion the drawing does not carry shifts the score's global
    alignment.** `blueprint_score.py` aligns each view by one translation for
    the whole silhouette. The Lancaster's four tail-gun barrels stuck 0.45 m
    past the drawn tail cone; the model's bbox grew from 21.13 to 21.59 m and
    the best alignment moved 0.22 m aft, which put the whole wing chord in the
    red/blue and cost ~6 top-IoU points (0.897) even though the wing matched.
    Keep gun barrels, pitots and aerials inside the drawn envelope (or accept
    that the score is measuring the protrusion, not the airframe), and check
    the reported `offset_m` before blaming the shape.

35. **The vertical compression of a recognition card applies to every view.**
    The Lancaster card's side and front elevations are both squashed by the
    same factor (~0.68): its front view is 4.42 m tall for a 6.25 m aircraft.
    Measure the *published height against the drawn ground line* once and use
    it for `views.side.span_m` and the front-view report. Do not "restore" the
    side by the wheel diameter alone: on this card the main wheels are retracted
    and the only ground reference is the tail wheel. A white hinge/panel line
    that reaches the page border can also open the flood fill through the rear
    fuselage; `close_px` 8 was not enough and 14 sealed it (side IoU 0.761 →
    0.916 before the shape fixes).

36. **Twin fins and four nacelles need explicit contract/geometry notes.**
    The `Rudder` contract node is one object; for a twin-fin type make it an
    empty at the mean hinge and parent `RudderL`/`RudderR` to it, and add both
    meshes to `REQUIRED_NODES` beside `Rudder`. On a dihedral wing the two
    nacelle pairs do not share a z: place the inner pair on the flat centre
    section and the outer pair on the raised panel (the Lancaster's outers sit
    0.42 m higher at 7°), or the outer engines float below the wing in the front
    view. Four props use `PropellerL1/R1/L2/R2` in the same order as
    `engines[]` (lesson 31).

37. **Re-check the source overlay after every mask cleanup change.** Dimension
    and extension lines can seal a real region against the aircraft and look
    like a valid flood-fill outline. On the B-17G T.O. sheet, the diagonal
    19'-1" leader closed a wedge above the concave dorsal fillet, while the
    top extension line flattened the rounded fin cap; the resulting 0.940 IoU
    was inflated because the leaked mask and model matched the same wedge.
    Erase those drafting lines, ink the intended outline interior if internal
    detail leaves it open, and inspect `mask-on-source` plus the tail/cap
    overlay before accepting a score. Repeat the check on the plan for
    extension lines that can close bays or move tips. The B-26B AN side showed
    the same defect more subtly: its 258.134 in cap extension and 64.041 in
    leaders formed a small trapezoid above the fin, with extra nose/cabin
    callout stubs that changed the mask edge. Restore only short arcs of the
    drawn cap after the erase; do not fill a broad hand-authored polygon.

38. **Aircraft take-off tests use the shared scripted pilot, not a fixed
    control trace.** `Control/TakeoffPilot.cs` is engine-free, deterministic and
    allocation-free: it advances throttle over four seconds, holds the initial
    heading with rudder, levels the wings with aileron, eases a tail-dragger's
    tail up, and rate-limits rotation. The tricycle branch detects a steerable,
    unbraked wheel ahead of the braked mains from the gear definition, ramps at
    `takeoff.rotateSpeedMs` to `takeoffPitchDeg`, derives an 8° body rotation
    when the pitch key is absent, and selects published `takeoffFlaps` only.
    A scalar brake model cannot provide differential braking; steerable-wheel
    rudder is therefore the low-speed directional authority. Use the pilot in
    `--takeoff-test` and in aircraft-validation unit tests. Keep a fixed-input
    test only when the fixed input is the subject, such as first-contact
    torque transmission; the gear-support roll test uses the pilot so real
    propeller torque cannot invalidate an unrelated fixed-input trace.
    This fixes the pilot limitation, not the aero: do not tune
    `cmElevatorPerRad`, move the mains, or inflate power to hide a post-rotation
    low-speed-lift or thrust gap. Column decisions need the published
    weight/flap/speed/run stated together.

39. **A stencil font's O can read as Q at gallery distance.** Black Ops One
    (the shared code font) cuts a vertical slot through the top and bottom of
    its O; at 0.5 m cap height on a fuselage the lower slot reads as a Q tail.
    Close the glyph with a same-colour outline (`"outline": "<same colour>"`,
    `"outline_m": 0.02` for a 0.5 m code, 0.01 m for a 0.16 m serial) or use a
    closed-O font. Check the O on **both** sides: the port view is mirrored, and
    a panel-line groove crossing the lower-right of the O can look like a Q even
    when the albedo glyph is closed — move the code clear of the max-breadth
    panel line (the B-25J's NO sits at z +0.55 m, above the z +0.22 m groove).

40. **RAF serials go on the rear fuselage, not the fins.** A tapered fin clips
    the string and the fin already carries the flash. Put the serial aft of the
    roundel and ahead of (or below) the tailplane leading edge, at 6–8 in
    (0.15–0.20 m) cap height, in the colour the photographs show; on the B-25J
    the individual letter sits between the roundel and the serial, so check the
    horizontal fit before choosing the font size. Cite the photograph in
    `codes_note` (IWM CH 20598 for 320 Sqn Mitchells).


41. **A solid card still leaks through its own white panel lines.** The He 111
    FM 30-30 side view is a solid ink silhouette, but the wing-root fairing is
    drawn as a thin white oval that opens to the background at its lower edge;
    the flood fill ate the oval and the model's solid fairing was scored as
    model-only over the hole. Per-view `close_px` (30 post-upsample px on the
    side crop, not the whole page) sealed it; `fill_holes` handles genuinely
    enclosed white detail but cannot help a leak. Check the mask-on-source for
    white notches inside the skin, and keep the global closing small so
    neighbouring views never weld.
42. **A dimensioned general arrangement is the better mask source once its
    drafting lines are treated as the enemy, not its internal detail.** The
    A-20G rework first rejected the AN 01-40AL-2 sheet for the A-20A card
    (0.813/0.837) because the flood fill left holes in the lower fuselage. The
    holes were not the cutaway detail: they were dimension/extension lines
    that **sealed pockets of outside air** into the mask (the 112 in and
    111.40 lines above the rear fuselage; the 100.23 M.A.C. line and its two
    drop lines over the wing root; the plan's 183.77/368.96 lines between the
    fuselage and the starboard nacelle) plus erases that clipped the outline
    (the plan's 22.96 chord text band started 4 px above the trailing edge and
    cut it, hollowing the outer wing; the nose-tip page frame line touched the
    drawn nose; the port wing's 4 11/16 leader arrowhead left a 1 px channel
    into the wing). Trace the AN sheet, erase the outside drafting ink and
    inspect the pocket edges at native scale, then seal only the real scan
    breaks with a drawn line. **Erasing an object that crosses the skin is the
    other trap:** the main-wheel rect and the prop disc each sealed the
    nacelle/cowl front in the drawing, so removing them opened the body; keep
    the erase below the belly/inside the cowl, or re-ink the cowl mouth.
    `open_mask_px` is not a general cleaner either: at 9+ it severed the
    tailplane from the fuselage and `mask_blob_min_px` then dropped the whole
    tail, which reads as a shape failure (0.92 -> 0.74) with no visible leak.
    A plan's halftone scan bands and the 30 %-dark page smudges must be erased
    as rectangles before the fill. Re-loft **all** the vertical stations from
    the new sheet: the card-based anchors were 0.6-0.8 m too low at the roof
    and belly, and the nacelle profile ran to s 10.4 while `NACELLE_REAR_S`
    was 8.05, so the loft folded and put a 2 m nacelle tail where the drawing
    has none. With the fuselage/wing/fin re-lofted and the nacelle truncated,
    the AN masks took the A-20G from 0.813/0.837 to **0.934/0.924**; the
    plan's nacelle fronts include the propeller/spinner disc, so an
    `exclude_regions_m` band over each disc (applied to mask and render alike)
    brought the top to **0.936** (do not ink the wing-root fairing the
    visible-line plan omits, and do not keep the card). Record the drawing's fin-to-ground height when
    it disagrees with the published figure: the AN sheet is 5.74 m against
    the 5.36 m published, a 4 % scan scale note; do not compress the drawing
    to the published height.

43. **The multi-object UV pack can collapse the atlas to a strip.** Blender
    4.5.17's `bpy.ops.uv.pack_islands` after a multi-object `smart_project`
    packed every Tempest island into an 18 %-wide column; the 4K albedo was
    black outside the strip and the painted model vanished. Per-object
    `smart_project` followed by a deterministic grid (4 columns x 3 rows,
    margin 0.004) gave every mesh a full cell and the bake covered the atlas.
    Check `ExteriorStatic` UV bounds (they should span most of 0..1) and look
    at the albedo before capturing; a mostly black atlas is a pack failure,
    not a paint failure. The bake projects by world position, so the cell
    layout only costs resolution.
44. **A thin antenna mast in the side mask is not the fuselage top.** The
    Tempest card's mast column at s 6.3 m reached 0.3 m above the spine; the
    `FUSELAGE_TOP` curve took it as a station and lofted a 0.3 m spike into
    the rear fuselage (part bbox z +0.87 at s 5.9, and a visible hump). Window
    the mast station (6.15-6.55 m) and model the mast as a separate cylinder.
    The same applies to pitot/vent columns in the bottom curve: window the
    under-wing vent and keep it as a thin separate part inside the drawn
    envelope; a 0.12 m over-long vent shifted the whole side alignment.
45. **A plan's cannon barrels can set the wing leading edge.** The Tempest
    card's wing run at the gun stations is the wing plus the short Hispano
    barrels; `BP.planform` picks the longest run, so the LE at |x| 2.6-2.9 m
    came out about 0.2 m ahead of the neighbouring stations and the top
    overlay showed a model-only blue strip along the whole LE. Check the LE
    at two stations either side of each gun, and either drop the merged
    barrel run or cap `y_max` below the barrel tip; keep the barrels as
    separate detail. A low-resolution card can still pass the gate with the
    strip, but report it rather than calling the LE perfect.

46. **A recognition card's plan can be short in one axis, not only compressed in
    height.** The FM 30-30 Spitfire XIV card's side and front elevations are
    honest (2.38–2.44 m fin-top-to-belly), but its plan is 220 px long against a
    266 px span: at the printed 11.23 m span the plan implies 9.29 m, 7.6 %
    short of the printed 9.96 m. Set `views.top.length_m` to the published length
    (the extractor stretches the mask along that axis) and record the
    correction, exactly as a vertically compressed side uses `span_m`. Do not
    shrink the model to the short plan: the wing chord and every longitudinal
    station come out 7 % small and the fuselage/wing overlap moves.
47. **The deterministic UV grid does not repair a collapsed `smart_project`.**
    Lesson 43's per-object grid assumes `smart_project` gives each object a
    full 0..1 box. On a many-island mesh (the consolidated `ExteriorStatic`
    with panel lines, rivets and the airframe) Blender 4.5.17 packed the islands
    into a **0.6 %-wide strip**, and the grid then placed that strip in a cell:
    the 4K albedo was 96 % black and the model rendered unpainted. Normalise
    each object's UV bounds to 0..1 **before** the grid placement
    (`u' = (u-min)/(max-min)`), then check that the non-black fraction of the
    albedo is ~0.5–0.7, not < 0.1. The grid only chooses the cell; it does not
    choose the scale.
48. **Drawing-frame z anchors need `BP.dz`, not the thrust-line z.** Anchors
    copied from `profiles.json` are in the drawing's own z frame (the view
    centre line). The model frame is `z_model = z_drawing + BP.dz` (the P-47
    builder's `_pz`). Writing `THRUST_Z - 0.90` instead of `BP.dz - 0.90` when
    the spinner centre is not exactly on the thrust line dropped the XIV's
    whole belly 0.315 m, which the top view and the numbers barely noticed but
    the side overlay and every rear view showed. The same trap applies to hand
    anchors for the wing root, tailplane and fin.
49. **Treat a drawn extended landing gear like the propeller disc.** Recognition
    cards often draw the aircraft in a level attitude with the main gear down
    (the Spitfire XIV card shows the wheel, leg and open door below the belly).
    The silhouette score renders the model gear-up and every other type is
    scored that way, so erase the hanging wheel/leg/door below the belly with a
    `clean.ops` rect, state it in the blueprint note, and keep the erase below
    the fuselage/wing skin so the belly outline stays the drawn line. Do not
    window the belly to hide the gear: the belly mask is also the fuselage
    anchor source. **A fixed-gear type is the exception:** the Ju 52/3m's
    unspatted main gear and tailwheel are part of the aircraft in flight and
    in the drawing, so `blueprint.json` sets `"show_gear": true`,
    `blueprint_extract.py` records it and `blueprint_score.py` passes
    `--show-gear` to the silhouette render. Do not erase a fixed wheel from
    the mask; the side score would then be measured against an aircraft with
    its legs cut off.
50. **A card can disagree with its own photograph; build to the drawing.** The
    Spitfire XIV card's side silhouette draws a low domed hood on a cut-down
    spine, while the photograph printed on the same card is the early
    high-back XIV. The drawing is the shape authority (it is what the IoU
    scores), so build the silhouette it draws and record the photograph
    disagreement in `validation.md`; do not add a variant band for a canopy
    the mask already matches. Only when the drawing really is the other
    variant (the P-47D razorback sheet) do you build the delta and exclude its
    band.
51. **Paint national markings in the scheme, not as 3-D discs, for a new type.**
    The older Mk IX builder put 3-D roundel discs on the skin. A new type that
    derives from it should drop those and paint the roundels, stripes and
    serial from `scheme.json` (with `paint_side` so the 2-D side projection does
    not also paint the tailplane, lesson 27). Otherwise the discs and the
    painted markings double up, and the discs cannot carry a Type B/C
    hierarchy or a masked serial panel.

52. **A three-view can omit a whole surface.** The Huber Fw 190 D-9 sheet's plan
    view draws **no horizontal tailplane at all**: the fuselage tapers to the tail
    cone, the fin is a thin centreline strip, and the tailplane appears only as a
    separate side detail elsewhere on the page. A top mask built from it can never
    reach 0.93 for a model that has a tailplane (the missed tailplane area is
    ~2.5 m² of a ~28 m² plan — about 0.03 IoU), and inking a tailplane onto the
    mask is exactly the hand-authored silhouette the rules forbid. Check the plan
    for every flying surface *before* committing to it as a source: look at the
    tail station at native scale and count the surfaces. When one is missing, use
    a second drawing for that view (lesson 20) — here the public-domain FM 30-30
    A-3 card, whose wing and tailplane are unchanged on the D-9 — and record both
    sources per view.
53. **Keep a `stretch` band clear of the surfaces whose chord is already right.**
    `apply_stretch` inserts length uniformly inside its band, so a band that
    starts at the wing trailing edge also stretches the wing-root fairing (the
    plan's longest run at that station) and the chord grows with the fuselage:
    the D-9's first plan used `[4.00, 6.60]` and produced a 2.53 m root chord
    against the A-8's 2.33 m. End the forward band at the wing-root leading edge
    and start the aft band aft of the fairing's trailing edge (`[0.08, 1.55]` and
    `[4.62, 6.60]` here). Rebuild the planform area from `profiles.json` after
    every change: the D-9's final drawn planform is 19.5 m² against the published
    18.30 m² (+6.5 %, the card's ink is ~1.5 px thick on each edge at 52 px/m);
    report that number rather than bending the wing to the published area — the
    aero table uses 18.30 m².
54. **A flat canopy trapezoid floats off a curved exterior hood.** The K-4
    cockpit first reused the G-6 four-corner windscreen/hood panes; the roof
    corners sat 11 cm above the LOD0 canopy surface because the exterior is a
    curved ring, not a flat roof. Sample the exterior `canopy_ring` at the bow
    station (19 points, the same count as the exterior loft) for the cockpit
    bows and sill rails, and take the windscreen armour corners' z from the
    ring at their x. Keep the cockpit bow stations on the exterior loft's ring
    stations, or the interpolated surface reads 10+ mm even when the ring is
    sampled correctly. Measure with a BVH against the exterior canopy
    *surface*, not vertex-to-vertex, and report the max; a vertex KD-tree reads
    cm because the exterior mesh is coarse. `tools/blender/check_cockpit_fit.py`
    does this gate. The revised K-4 (Erla panelled hood) max is **2.50 mm**.
55. **A drawn control-surface gap can split a fin/rudder mask.** The K-4 side
    view draws the rudder as a separate outline; the flood fill left a white
    hinge gap and the model (a continuous fin/rudder) scored blue there.
    `views.side.close_px 8` sealed only that view and took side IoU from 0.925
    to 0.935. Check the mask-on-source at the hinge and keep per-view closing.
56. **The fin builder's hinge filter can truncate a tall fin.** `build_fin`
    keeps only side rows whose trailing edge is aft of `RUDDER_HINGE_S+0.05`.
    On the K-4 the top rows (TE 8.39-8.55 m) vanished behind a hinge at 8.50 m;
    the fin top was 8 cm low and the fin cap was red in the overlay. Put the
    hinge forward of the top trailing edge (8.30 m here) and check the fin bbox
    and the rendered height, not only the side IoU.
57. **A take-off test inherits the user's `start_location`; override it per run.**
    The first K-4 run started at `capital-paris` (shared Godot user settings left
    by another lane) and drove across the apron. `Main.cs` already accepts
    `--start-location <id>` (`ReadUserOption("--start-location")`), and the
    take-off corridor itself is forced to the airfield; pass
    `--start-location airfield` on the run and check `[start] airfield` in the
    log. Do not edit, restore or commit the shared `settings.cfg`.
58. **Filter the gallery batch to the type under review.** After a forced import,
    use `--gallery-aircraft <id> --gallery-shot-all <dir>` for that aircraft's
    nine standard views; the fleet batch is only the default when no id is
    supplied. Use `--gallery-view <view> --gallery-shot <png>` (with the same
    id) for targeted views and explicit camera overrides. Rebuild the C#
    assembly after changing `Gallery.cs`.
59. **A mirrored index pair can read as an X-brace.** The K-4 cockpit's quarter
    panes paired the starboard foot with the port sill (and the port outer with
    the starboard ring); the two base channels crossed behind the windscreen and
    read as a structural X that does not exist. Pair each pane's sill and outer
    point on its own side. The same pass removes the five-bar G-6 hoops from the
    exterior (the Erla hood is clear between the windscreen bow and the rear
    bow). The fuselage "X" had two causes: the 225/315° lower-side longitudinal
    lines rise across the rear taper, and the full-span wing lines run through
    the fuselage so the port/starboard dihedral slopes bake onto its side.
    Remove or omit the fuselage lines (the K-4 ships none), stop the wing span
    lines at the root, and keep the normal-bake cage short (2 cm / 3 cm here).

54. **A variant protrusion the drawing predates can be declared out of the
    silhouette score.** The Bf 110 G-4's FuG 220 SN-2 array extends 0.95 m ahead
    of the 1943 C-1 nose; left in the model bbox it shifts the whole airframe by
    about half that and costs the side/top score while hiding nothing about the
    airframe. Model it as a separate object (a `Radar` empty with mesh children)
    and add `"score_hide": ["Radar"]` to `blueprint.json`. The extractor copies
    the list into the score record, `render_silhouette.py --hide-name` hides the
    named object and its children, and the report must give **both** the raw
    with-protrusion score and the airframe score. This is the same principle as
    the drawn-propeller-disc exclusion: the drawing is the airframe authority, not
    a veto on a documented later fit. Never use it to hide a wing, tail, fuselage
    or canopy.
55. **One published performance anchor can be at a different weight from
    another.** The Bf 110 G-4 clean-speed figure is quoted at the normal fighter
    load, while the 11 m/s initial climb is at the 9,390 kg night-fighter
    operational weight; comparing both with one data-set mass silently fails the
    climb gate. State the mass on every row of the measured-vs-published table
    (the Ju 88 precedent uses a 12,500 kg test mass above its shipped 10,100 kg),
    keep the shipped `aircraft.json` mass separate, and give the climb test its
    documented mass. The take-off test still uses the shipped mass.

54. **A visible-line side elevation can flood-fill as a hollow shell.** The ONI
    Ju 52/3m side view looked solid in a thumbnail, but its mask was only the
    ink outline: the profile returned three or four runs per station and the
    mask area was **30.2 m²** for an aircraft whose solid side is **43.5 m²**.
    The red mask-on-source edge follows the *inner* boundary of a hollow mask
    too, so a quick look at the edge is not enough. Check an interior pixel
    (mid-fuselage at z≈0) and the mask area against the bbox; if hollow, the
    drawn outline has a drafting gap. A per-view `close_px` on the cropped view
    seals it (36 post-upsample px at `upsample: 3` on the Ju 52 side), while the
    same radius on the whole page would weld neighbouring views. The side IoU
    went 0.507 → 0.942 after the fill; no typed `silhouette_polygon` and no
    hand-inked interior were needed.

55. **A passing silhouette does not validate sections or skin relief.** Check
    the fuselage cross-section and wing thickness against references, then
    inspect the front, rear and three-quarter views from a fresh import. At
    gallery distance the Ju 52's 40 mm corrugation may cover only one pixel in
    a resized preview. Review both the full framing and crops from the original
    render. Two different pitches in the normal and albedo can make large
    moiré bands; keep fine relief in one source on each panel, using the
    existing loft for raised flutes where the bake does not read. Count those
    triangles before generating LODs. Check that fitted doors carry the same
    paint projection as the fuselage, and that aft serials clear the belly in
    both side crops.

60. **Measure GLB extents from transformed vertices, not transformed local
    bounding boxes.** A joined trim mesh can inherit a rotated object frame
    from a small original part. Its local bounding box then encloses empty
    space that extends past the aircraft when rotated into world space. On the
    B-24J the box reported 23.76 m for an approximately 20.48 m model. Compare
    the validator's vertex bounds with the silhouette dimensions before
    changing the loft to fit a suspect bounding-box warning.

61. **A jet has no propeller; name the compressor, skip the disc, and give a
    tier-B cockpit an eye.** The contract `PropellerL/R` nodes can hold the two
    compressor faces (a small disc at the intake) so `AircraftVisual` still finds
    a spinner, but the translucent propeller disc must not be built: add the id to
    the `JetAircraft` set in `AircraftVisual.cs` (`BuildPropDisc` returns early).
    A tier-B model's origin is the CoG, so the shared `(0, -0.05, +0.72)` cockpit
    eye lands metres aft of a nose cockpit; add a per-id fallback eye to
    `SpitfireCockpitMotionModel.GetPilotEyeDatum` (the Ar 234 B-2 is `(0, 0.55, -3.55)`) and build a simple dark tub
    (floor, walls, bulkhead, panel, seat) under a `CockpitInterior` empty so the
    glazed-nose view is not a see-through void. The first jet (Ar 234 B-2,
    W2-13) also added the per-engine S3 data parameters
    `jetThrustAltitudeExponent` (default 1.0), `jetRamThrustSlope` (0.5) and
    `jetFlameoutThrottleRatePerSec` (0.1); the defaults are byte-identical, and
    the Ar 234 uses 0.70 / 0.5 / 0.5 so the 0.35/s keyboard throttle ramp does
    not flame out while a slam still does. The single σ^0.70 fit matches the
    6,000 m speed (−0.1 %) and the sea-level climb (+3.9 %) but over-predicts the
    0.5 m/s ceiling by ~1,650 m; a two-point speed + ceiling fit is still needed
    (see `game/assets/aircraft/ar234-b2/validation.md`).
62. **A clean rect that removes ink moves the side view's vertical frame.**
    `solid_mask` trims to the ink bbox and the profiles are measured from that
    bbox centre, so erasing a drawn store from the bottom of the side view moves
    the centre down and shifts every raw `top`/`bottom`/`z` value (0.21 m on the
    Ar 234 after removing the bomb). Hand anchors measured on the pre-clean frame
    then sit 0.21 m too high while the raw samples move, and the curve is a blend
    of two frames. Either re-measure every anchor from the cleaned profiles, or
    keep a `z_old(raw) = z(raw + ZSHIFT)` wrapper that maps the old-frame anchors
    to the same physical point; check a part bounding box and the fin top against
    the published height after the clean, not just the IoU.
63. **A drawn external store is not the airframe.** The Ar 234 B-2 sheet draws an
    under-nacelle bomb and rack and a centreline store. A bare-airframe LOD0
    (stores are runtime S5 objects) must not include them, so erase the drawn
    store below the nacelle with a documented `clean` rect (2.97 x 0.84 m here)
    exactly as lesson 49 erases an extended wheel; do not keep the store in the
    mask and model it, or the bomb doubles with the runtime loadout. The front
    view's drawn extended nose wheel is erased the same way (the score renders
    gear-up). Record the rect, its size and both silhouettes.

64. **A single jet altitude exponent cannot fit both the 6 km speed and the
    ceiling; add the curvature parameter.** The Ar 234's σ^0.70 fit the 6,000 m
    speed but over-predicted the 0.5 m/s ceiling by ~1,650 m (lesson 61).
    `jetThrustAltitudeCurvature` c makes the exponent `k + c·(1 − σ)`; the
    default 0 keeps the single exponent byte-identical (the Ar 234 take-off
    hash `311F34BFFDD72841` and the fixture tests unchanged), while k ≈ 0.375 /
    c ≈ 0.75 fits the Me 262's 830 km/h at sea level, 860 km/h at 6,000 m and
    the 11,450 m ceiling. The effective exponent is ~0.72 at 6 km and ~0.97 at
    the ceiling, so it stays in the measured 0.7–0.8 band where it matters.
    Fit the sea-level speed with the ram slope (0.444 here), then k/c with the
    6 km speed and the ceiling; do not lower the wing drag to chase the ceiling
    (it breaks the speed). Add a fixture test for c = 0 and a data test for the
    fitted type.
65. **A solid card's panel frame is not the airframe.** The Army-Navy Journal
    page has a black border around the whole recognition panel. A crop that
    includes it leaves a full-height line in the mask, sets the metric bounding
    box and shrinks the aircraft in the final resample (the Me 262 top mask
    first came out 7.56 m long with 3 m of empty margin before the frame was
    cropped out). Crop 2–3 px inside the frame, or erase the frame in a
    per-view clean source, and check that the mask's first and last ink
    row/column are the wing tip, nose and tail, not the frame — the same test
    as the callout version in lesson 24.
66. **A tier-A airframe with the hero cockpit deferred needs a visible
    fallback panel, not just a tub.** The Me 262's canopy is glass over a
    closed metal fuselage top, so a dark tub under the skin is invisible from
    the cockpit eye: the first shot showed the brown nose and no panel. Put the
    simple panel and a coaming above the metal top (model z 0.30–0.46 here),
    keep the origin at the real CoG with a per-id `Main.cs` eye, and look at the
    shot; keep the `Canopy`/`CockpitInterior` contract for the later hero fit.
    This is the tier-B fallback with the contract nodes, not a tier-A hero
    frame.

67. **A recognition card can be too stylised to be the shape authority; measure the
    drawing itself against the published angles first.** The Me 262 A-1a was first
    lofted from a public-domain *army-navy recognition* panel and scored 0.932/0.936 -
    and still read as a straight, constant-chord plank, because the card itself draws a
    ~15 deg outer leading edge (0.92 m over 3.4 m; 9 deg root-to-tip), short nacelle
    pods and a rectangular tailplane against the published 18.5 deg, 3.9 m nacelle with
    a 1.5 m forward lip and tapered 3.8 m tail. **A high IoU against a bad drawing is
    not acceptance.** Before lofting, measure on the mask: outer leading-edge sweep,
    trailing-edge sweep, root/tip chord, nacelle length and forward lip, tailplane span
    and taper, and the drawn span/length ratio; compare each with the published figures
    (Radinger & Schick 1996; the Kookaburra technical manual dimensions table). If two
    or more disagree by more than a few percent, find another drawing - a recorded
    CC BY-SA general arrangement (ADR-0010 exception, as for the Bf 109 G-6 and Ar 234)
    beats an honest model of a dishonest drawing. Record the measured numbers and the
    licence search (what was checked and rejected) in `aircraft-references.md` and the
    sibling `.LICENSE`.
68. **A `Curve` anchor at a station that still has a raw sample is silently ignored
    when the raw value is larger.** `aircraft_blueprint.Curve` sorts `(y, value)` pairs,
    so an anchor written at the same y as a retained raw sample competes by value, not
    by intent: `(3.85, 0.03)` followed by `(3.85, 0.138)` keeps 0.138. That is why the
    Me 262's nose half-width stayed at the smoothed mask value instead of the hand
    anchor. Put anchors **inside** a `windows` range (the window removes the raw samples)
    or at a station with no raw sample; when an anchor and a sample disagree, check the
    curve's own `ys`/`vs` tail, not just the final IoU.

69. **An open bay enclosed by the outline is not aircraft.** A twin-boom plan
    draws the wing, booms and tailplane as a closed ring, so the real open space
    between them is an enclosed background island: the flood fill counts it as
    aircraft and no `fill_holes`/`open_mask` setting can tell it from a real
    surface. The P-38F plan also crosses the bay with two construction lines,
    splitting it into pockets. Add `views.<name>.mask_erase_m`: a list of
    `[x0, y0, x1, y1]` boxes in canonical metres, applied **after the metric
    resample** (before it the mask is still at the drawing's pixel scale; the
    first P-38 pass multiplied metres by 100 against a 224 px/m raster and
    erased nothing). It removes only the open bay, never the silhouette; state
    each box size, apply the same erases in `blueprint_mask_on_source.py`
    (lesson 26) and add a unit test. The mask-on-source proof must show the
    saved bay, not the pre-erase one.
70. **Mix drawing-frame and model-frame z in one builder and a part floats.**
    The P-38 boom profile was written in model z, but the spinner, blades,
    exhausts and gear top were written as `z(raw)` (+0.31 m); the spinner sat
    0.31 m above the boom and the model height grew to 4.30 m. Use one frame
    wrapper for every station and check the part bounding boxes (spinner z,
    wheel bottom, fin top) against the published height, not only the side IoU.
71. **An accurate drawing can still be the wrong *view* for a sub-part.** The
    P-38F plan's tailplane is drawn as a thin outline with its interior open to
    the bay, and its boom/tail planform is ~8 % smaller than the published
    arrangement; the solid model then scored 0.815 top even with the bay
    erased. A high side IoU (0.936) did not excuse the top; the round-3 fix
    cleaned the authentic PD P-38L GA plan and re-lofted to both views, passing
    at 0.935 top / 0.972 side. Do not shrink the real tailplane to a sketch.

72. **An aileron turns about one straight hinge: build it with
    `hinged_surface.py`, check it with `audit_control_surfaces.py`.** The pilot
    report "the ailerons have the wrong shape" (Spitfire, P-38, Mustang) came from
    four different defects the fleet audit found: (a) `_bisect_split` hinge planes
    with a mirrored sweep sign (left normal `(-k, 1, 0)` where the trailing edge
    needs `(+k, 1, 0)`) cut the Tempest, Typhoon and Mosquito ailerons *and* flaps
    into full-chord wedges running out to a point; (b) the P-38J aileron was a
    6-point shell laid 4 mm over an uncut wing, so the wing skin poked through at
    neutral and its trailing edge stayed behind when the aileron moved; (c) source
    meshes cut at a constant fraction of a curved chord (MH434 Spitfire: leading
    edge bowed 73 mm over 2.28 m, then collapse-decimated to 14 %, 93 non-manifold
    edges) or as a plain slab with flat slanted cut faces and subsurf-rounded
    corners (lp41 P-51D); (d) runtime hinge axes ahead of the leading edge, skewed
    up to 1.7° or 40–80 mm above the nose on 18 types. Rules: one straight hinge
    line per surface; the nose is a round arc centred on the axis; the static skins
    end one gap (8 mm) ahead of the axis and the notch is closed (cove liner, spar,
    end ribs) so a deflected surface never shows a hollow wing; the node origin
    lies on the axis and the runtime `H(axis)` is the builder's fitted axis with
    pivot 0. `rebuild_trailing_surface()` does all of this from the *uncut* wing
    (plus the old surface) envelope; pass `line_is_axis` when the drawing gives the
    hinge/gap line, `envelope_min_nz` + `te_fit_degree` when the source has slanted
    cut faces or rounded corners. Run
    `blender -b --python-exit-code 1 --python tools/blender/audit_control_surfaces.py -- [--aircraft id]`
    after every wing change: `overlay` must be 0, `hinge_bow_mm` small, the runtime
    axis 0..r mm behind the leading edge (`axis_le_mm`) with `axis_z_mm` near 0;
    for a type whose geometry is fine it prints the fitted `suggest_H` to copy into
    `FleetExteriorKinematicsModel.cs`.
73. **The exterior skin is single-sided: seen from the seat its inside is a hole.**
    Since 2026-12-23 cockpit view keeps `FuselageCenter` visible and draws the back
    faces of every hull mesh as dark primer (`AircraftVisual.HullLiner.cs`), and
    `SetCentreSectionTrim` drops exterior parts that point into the cockpit (tub,
    seat bulkheads, welded windscreen frames). The liner closes slits; it does not
    replace the interior, so still build the closures below, and never leave an
    exterior sill higher than the glazing's bottom edge (it walls in the lower
    canopy). Check with `--cockpit-audit <dir>` (21 views to ±145° with lean; the
    `-gaps` images paint hull back faces magenta). On a razorback (Spitfire LF IX: crown
    z ≈ 0.91 m, eye 0.72 m) the eye is inside the turtle-deck section, so looking
    aft it sees only the inside of the open `FuselageRear` cut: the whole rear
    fuselage vanished and fin, tailplane and tailwheel floated over the terrain.
    The windscreen glass also ends 3 cm below the forward deck crown, so its
    bottom strip looked into the open `FuselageFront` cut. The geometry gate
    passed both. Rule: for every hidden exterior span, the cockpit builder ray-casts
    the exterior fuselage sections and builds solid closures: a closed fairing from
    the windscreen foot into the front cut, an inner decking skin from the hood's
    rear bow into the rear cut, and a closing bulkhead at the rear cut. Inset
    3.8 mm, but taper the inset to ≈0.3 mm where the eye grazes the crown; a full
    inset leaves a slit into the open cut. See "Fuselage closures" in
    `build_spitfire_cockpit.py`. Verify with an eye render that paints back faces
    red over a magenta sky, forward and aft, at seat 0.58/0.72/0.86 m and ±12 cm
    head offsets: any magenta or red where skin should be is a hole. On a type
    whose cockpit materials are double-sided (F XIVe), paint only *exterior* back
    faces red, or cockpit back faces drown the signal. The XIVe added two more
    traps. First, the lowest seat puts the eye below a cut-down spine crown: it
    then sees under the deck past any bulkhead that stops short of the deck or
    the skin, so close the whole section at the cut. Second, 13 deck points or
    5° polar samples leave chords that sag several millimetres under a tight
    shoulder: sample the closing plate at 1°, and let it straddle the cut.
    See `build_spitfire_mk14_cockpit.py` §3b.
74. **A dimension line touching a rounded cap flattens the mask and a
    separate flat rudder plate reads as clipped.** On the B-17G the 19'-1"
    horizontal extension line merged with the fin cap and survived the 4 px
    mask opening as a 1.1 m flat top; the builder then hand-typed fin stations
    from that leak and built a narrow constant-hinge rudder plate. Erase the
    extension ink right back to the drawn cap arc (trim/erase ops in
    `blueprint.json`, re-checked on `blueprint_mask_on_source`), loft the
    fixed fin and rudder from `profiles.json` as one continuous airfoil split
    at the drawing's slanted hinge line, keep the fixed cap overhang above the
    rudder top seam, close the top raster row on an elliptical dome instead
    of a flat cap, and update the skin curves plus
    `FleetExteriorKinematicsModel` `H(axis)` to the same hinge slope (B-17G
    lesson 74, 2026-12-16: side IoU 0.932 -> 0.957, fin markings moved forward
    of the hinge).

---

## 10. References

- [spec 0006 — blueprint-driven aircraft](specs/0006-blueprint-driven-aircraft.md)
- [spec 0011 — aircraft roster](specs/0011-aircraft-roster.md)
- [ADR-0010 — blueprint geometry / data paint](adr/0010-blueprint-driven-aircraft.md)
- [ADR-0012 — multi-engine propulsion](adr/0012-multi-engine-propulsion.md)
- [ADR-0015 — open code, protected assets](adr/0015-open-code-protected-assets.md)
- [ADR-0077 — phased WW2 global airwar asset expansion](adr/0077-ww2-global-airwar-asset-expansion.md)
- [aircraft reference register](art/aircraft-references.md)
- [assets and licensing](assets-and-licensing.md)
- [structures playbook](structures-playbook.md) — the same working style for world
  structures.
