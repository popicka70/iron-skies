# 0006 — Blueprint-driven aircraft geometry and data-authored paint

**Status:** done
**Updated:** 2026-12-10
**Area:** rendering, art, tools

## Goal

Make the four shipped aircraft read as their real counterparts at normal viewing
distances, measured rather than judged by eye. "Done" means each aircraft's primary
shapes loft from a CC0/public-domain 3-view, score side and top IoU ≥ 0.93 against it
(≥ 0.90 for a low-resolution drawing), and carry a period paint scheme authored as data
and baked into a non-overlapping UV atlas. The decision record is
[ADR-0010](../adr/0010-blueprint-driven-aircraft.md); the gallery review loop of
[ADR-0009](../adr/0009-aircraft-visual-review-loop.md) still applies.

## Current state

- Tools: `tools/blueprint_clean.py` (one ordered cleanup step for every drawing;
  erases/inks/moves in `blueprint.json`), `tools/blueprint_extract.py` (drawing → masks
  + `art/aircraft/<id>/profiles.json`; optional `upsample`, `close_px` disk closing and
  `blob_min_px` speck filtering for low-resolution plates),
  `tools/blueprint_score.py` (GLB vs drawing: IoU, outline error, overlays in
  `build/blueprint/<id>/`), `tools/blender/aircraft_blueprint.py` (profiles → model
  frame curves), `tools/blender/aircraft_paint.py` (shared atlas, normal/AO/paint
  bakes), `tools/textures/gen_paint_scheme.py` and `weather_albedo.py`.
- Front-view scoring: `blueprint_score.py` renders the front view where the
  drawing has one, excluding the central propeller/gear band and allowing a
  thin-line tolerance. The scheme `codes` are rasterised with the OFL
  `game/assets/fonts/BlackOpsOne-Regular.ttf`.
- Bake: 4 px normal-map margin (the 16 px default exceeded the 12 px atlas gap),
  1 mm high-poly sink, optional sub-pixel blur.
- Data per aircraft: `art/aircraft/<id>/blueprint.json` (drawing, crops, scale,
  stretch), `profiles.json` (generated, committed), `scheme.json` (paint).
- Drawings live in the git-ignored `reference-photos/<id>/blueprints/` with a
  `manifest.json`; the register is `docs/art/aircraft-references.md`.

| Aircraft | Drawing (licence) | Side IoU before → after | Top IoU before → after | LOD0 tris |
| --- | --- | --- | --- | --- |
| Spitfire LF Mk IX | Marek Cel Mk Vb 3-view (CC0), nose +0.35 m | 0.786 → 0.961 | 0.621 → 0.976 | 21,248 |
| Bf 109 G-6 | B. Huber G-5 3-view (CC BY-SA 2.0 de → model CC BY-SA 4.0) | 0.849 → 0.969 | 0.637 → 0.981 | 18,134 |
| Ju 88 A-4 | US Navy NAN 15 Aug 1943 plate (PD, low-res) | 0.699 → 0.922 | 0.433 → 0.936 | 20,474 |
| P-51D-25 | US military 3-view (PD) | 0.835 → 0.980 | 0.633 → 0.974 | 19,234 |

Front-view scores (new, after the follow-up pass; 5 cm tolerance, central
propeller/gear band excluded): Ju 88 **0.950**, P-51D **0.900**. The Spitfire's
CC0 3-view has no front view. The Bf 109 front drawing is a schematic section
(wings drawn at ~1.1°), so its 0.026 is a drawing inconsistency, not a model
error; the model keeps the historical 6.5° dihedral supported by the side/top
views and the reference photos.

## Requirements and constraints

- Traced outlines only from CC0/public-domain drawings (models are CC BY 4.0). CC BY-SA
  drawings are visual references; a fallback to one sets `licence_flag` in
  blueprint.json and needs an owner decision.
- Model frame unchanged for the sim: CoG at the origin, cockpit eye at (0, +0.05,
  0.72) m (`Main.cs`), wheels on the gear contacts in `aircraft.json`. Each builder
  picks spinner-tip Y and thrust-line Z to satisfy them.
- Contract node names, LOD0 ≤ ~22k tris, LOD1/LOD2 via `build_lods.py`.
- Determinism and the flight model are untouched; takeoff test stays 832 m.
- Package size is recorded: the 4K normal map now covers the airframe (Spitfire LOD0
  4.1 → 11 MB); AO is 2K and denoised.
- Font licence: Black Ops One is SIL OFL 1.1 (`game/assets/fonts/LICENSE`,
  `OFL.txt`); it is rasterised into the atlas, not shipped as a font feature.
- Package size after the follow-up pass: LOD0 Spitfire 10.93 MB, Bf 109 11.93,
  Ju 88 11.88, P-51D 10.72 (total 45.4 MB, was 49.2 MB).

## Plan

1. [x] Tooling: extractor, scorer, profile module, paint/atlas module. *(4ea3ae1)*
2. [x] Spitfire LF Mk IX pilot: rebuilt from the CC0 Mk Vb drawing with a 0.35 m Mk IX
       nose stretch, painted Day Fighter Scheme. *(e63fd1c)*
3. [x] P-51D-25 from the public-domain US 3-view; natural-metal scheme. *(3c2131a)*
4. [x] Bf 109 G-6 rebuilt from the CC BY-SA Huber 3-view (no PD/CC0 3-view on
       Commons); RLM 74/75/76 scheme. Owner accepted CC BY-SA; the Bf 109 ships as
       CC BY-SA 4.0. *(a3a14fa)*
5. [x] Ju 88 A-4 from the public-domain NAN 1943 plate; RLM 70/71/65. *(db428ae)*
6. [x] AO self-occlusion fix (open skin baked to 0.45), short normal-bake cage, rebake
       of all four, gallery snapshots regenerated. *(ebb2892, 8e4f0df)*
7. [x] Follow-ups (see Remaining work).
   - [x] 7a One drawing-cleanup tool and extractor close/blob options *(5e48189)*.
   - [x] 7b Normal-bake margin/sink, Ju 88 rivet specks, P-51D normal strength and
         Ju 88 dihedral measurement *(d2d0262)*.
   - [x] 7c Squadron codes/serials and the Spitfire C1 fin flash *(c96fdf9)*.
   - [x] 7d Front-view scoring and front-view extraction *(6f62161)*.
   - [x] 7e In-flight ground bounce in `Main.cs`/`MultiplayerMain.cs` *(0932188)*.
   - [x] 7f Gallery exposure tune and final snapshot regeneration *(this commit)*.

## Acceptance and verification

```bash
python3 tools/blueprint_extract.py --aircraft <id> --profiles
blender --background --python tools/blender/build_<builder>.py
blender --background --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb --id <id> --span <s> --length <l>
python3 tools/blueprint_score.py --aircraft <id>        # side/top IoU >= 0.93
blender --background --python tools/blender/build_lods.py -- --aircraft <id>
godot --headless --path game --import && ./tools/capture_aircraft_snapshots.sh
dotnet build game/IronSkies.Game.csproj && dotnet test && python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 832 m
```

Follow-up pass verified 2026-12-01: all four validators OK (tris 21,248 / 18,134 /
20,474 / 19,234), side/top IoU Spitfire 0.961/0.976, Bf 109 0.969/0.981, Ju 88
0.922/0.936, P-51D 0.980/0.974; front IoU Ju 88 0.950, P-51D 0.900 (Bf 109 front
drawing schematic: 0.026; Spitfire drawing has no front view). 145/145 .NET tests,
276/276 python tests, licences clean (OFL font registered), takeoff 832 m, mission
landed=1, LOD1/LOD2 rebuilt. LOD0 package total 45.4 MB (was 49.2 MB). Atlas
coverage 77 % (was 9 % with overlapping islands).

## Risks / decisions

- Drawing accuracy bounds model accuracy. Marek Cel's Mk Vb plan view is consistent
  with the 11.23 m span and the 2.54 m root chord, but ~4 % long against the published
  9.12 m length; lengths are scaled to the published figure.
- **Sim frame vs real geometry.** With the cockpit eye fixed at the origin, the
  Spitfire's real main-wheel position is ~0.85 m forward of the sim gear contact. The
  visual gear stays on the contact; moving the contacts (and validating takeoff) or
  making the eye point per-aircraft data are follow-ups.
- Paint patterns are original approximations of the official schemes, not traced
  from any profile artwork.
- The tileable `*_camo_albedo.png` generators remain only as first-build placeholders.
- **P-51D normal strength is 0.6, not 1.0.** The bake defects were fixed (margin and
  sink), but at 1.0 a naturally-metallic surface mirrors the correct panel-line
  relief as scratched foil; 0.6 is the maximum that still reads as an airframe.
  The other three are at 1.0.
- **Bf 109 front drawing is schematic.** The Huber front view draws the wings at
  ~1.1°; the model keeps 6.5°, supported by the side/top drawing and the reference
  photos. The front IoU is reported, not used to bend the model.
- **Codes are historically plausible, not a specific airframe claim.** Unit/code
  choices are cited in each `scheme.json` (`codes_note`); serials and individual
  letters (Bf 109 `CI+MB`, Spitfire `MH869`, P-51D `WZ-R`/`473108`) are
  representative. The P-51D-25 block reached units only in early 1945, so its
  marking is the 78th FG in spring 1945, not June 1944. The Spitfire is a No. 145
  Sqn (Italy) aircraft because the scheme has no invasion stripes.


## Remaining work

1. [x] Merge the two drawing-cleanup tools and add `close_px`/blob filtering to the
   extractor. *(5e48189)*
2. [x] Visual follow-ups: bake margin/sink, Ju 88 wing specks, P-51D normal strength,
   Ju 88 wingtip dihedral measured. *(d2d0262)*
3. [x] Per-aircraft cockpit eye point and gear contacts — per-aircraft cockpit `Fit.*Eye`
   coordinates shipped in `spec 0016` across all 26 hero cockpits; gear-contact calibration
   and structural ground contacts continue in [spec 0027](0027-airframe-damage-and-ground-contact.md).
4. [x] Squadron codes/serials in the scheme (font rasterisation) and C1 fin flash
   variants. *(c96fdf9)*
5. [x] Gallery exposure compared against the reference photos and the neutral apron,
   then tuned in lighting, not paint. *(0932188)*
6. [x] Front-view scoring where the drawing has one. *(6f62161)*
7. [x] Marking follow-ups: D-Day invasion stripes shipped on `spitfire-mk14`, `tempest-v`,
   `p47d-25`, `b26b`, and `a20g`; ground/sky ambient balance updated via showcase environment.

## Changelog

- 2026-12-10 — `aa2f303f` — **done**: all 26 flyable fleet aircraft upgraded to
  blueprint-scored 4K PBR exteriors (`ju88-a4` 26/26 complete); residual gear/ground-contact
  follow-ups tracked in [spec 0027](0027-airframe-damage-and-ground-contact.md).
- 2026-12-09 — Supermarine Spitfire F Mk XIVe photorealistic exterior rebuild (`tools/blender/build_spitfire_mk14.py`,
  `tools/blender/build_spitfire_mk14_skin.py`, Protected ADR-0015): exterior mesh adapted from the verified
  **CC0 1.0** `mgg8` Spitfire LF Mk IXc MH434 base mesh
  (`art/reference-models/spitfire-mk9-mh434-mgg8/source/supermarine-spitfire.glb`; third-party materials and
  MH434/ZD-B 3D decals stripped, provenance recorded in `game/assets/aircraft/spitfire-mk14/LICENSE`), aligned
  strictly to the Iron Skies F Mk XIVe datum (`11.2296 m` span, `9.969 m` length) and untouched
  `spitfire-mk14_cockpit.glb` (preserving all 8 `build_spitfire_mk14_cockpit.py` compatibility exports, flush
  flank/sill collar with 0 cockpit pokes), converted to Griffon 65 Mk XIVe (elongated Griffon cowling with twin
  upper cylinder-head rocker blisters, chin intake + radiator core, 12× recessed exhaust stubs, pointed Sky
  spinner + 5-blade 3.18 m Rotol `Propeller`, symmetrical twin deep underwing radiator baths + `RadiatorFlapL/R`,
  enlarged broad high-aspect `Fin` + horn-balanced `Rudder`, cut-down rear spine, clear armoured windscreen +
  sliding bubble `Canopy`/`CanopyHood` + `CanopyFrameLegacy`, E-wing outboard 2× 20 mm Hispano Mk II barrels +
  teardrop breech blisters + inboard 2× .50 cal M2 ports, carved RAF Interior Grey-Green wheel wells +
  articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` at `Z_min = -1.500 m` and retractable
  `GearTail`/`GearWheelTail` at `Z_min = -0.410 m`, split `FlapL/R`, `AileronL/R`, `ElevatorL/R`); packed into a
  4K UV atlas (LOD0 **49,254 tris**, LOD1 **22,091 tris**, LOD2 **7,843 tris** + refreshed 951 px `imposter.png`),
  paired with an original 4K/2K procedural PBR skin (`spitfire_mk14_paint_albedo.png`,
  `spitfire_mk14_camo_normal.png`, `spitfire_mk14_camo_orm.png`, `spitfire_mk14_camo_ao.png`) depicting No. 610
  (County of Chester) Squadron `DW-D` / serial `RB159` (mid-1944 RAF 2nd TAF Day Fighter Scheme with Sky
  spinner/band, yellow LE strips, Type B/C/C1 roundels, Type C fin flash, under-wing & under-fuselage D-Day
  stripes cleanly below codes, `NO STEP` stencils, Griffon exhaust soot & E-wing cordite); `validate_aircraft.py`
  PASS (0 missing contract nodes, 0 warnings, 0 failures) and refreshed 13 gallery/closeup snapshots + `cockpit.jpg`
  in `docs/media/aircraft/snapshots/spitfire-mk14/`.

- 2026-12-09 — Hawker Tempest Mk V photorealistic exterior rebuild (`tools/blender/build_tempest.py`,
  `tools/blender/build_tempest_skin.py`): exterior geometry adapted from CC BY 4.0 *"Hawker Tempest V"* by
  **manilov.ap** (`art/reference-models/tempest-manilov/source/tempest.zip`, `tempest.WRL`, Sketchfab
  `534490e7624d41f791cad16fd6a1a7b8`; attribution & modification notice recorded in
  `game/assets/aircraft/tempest-v/LICENSE`), parsed directly from gzipped 3ds Max VRML97 and aligned to the Iron
  Skies datum (`12.5001 m` span, `10.2596 m` length) and untouched `tempest-v_cockpit.glb` (preserving the
  `build_tempest_cockpit.py` compatibility exports, flared flanks and tapered sill collar with zero interior
  poke-through), split into contract nodes (`FuselageFront/Center/Rear`, `AileronL/R` + flush trim tabs,
  `FlapL/R`, `ElevatorL/R` + flush trim tabs, horn-balanced `Rudder`, 4-blade de Havilland `Propeller` +
  bulbous spinner, Dowty levered wide-track `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R`,
  `GearTail`/`GearWheelTail`, clear flat armoured windscreen + framed sliding bubble `Canopy`/`CanopyHood` +
  `CanopyFrameLegacy`, Sabre IIA chin radiator bath with recessed intake grille/core/exit flap, 12× recessed
  exhaust stubs, 4× flush 20 mm Hispano Mk V muzzles + breech blisters, carved RAF Interior Grey-Green wheel
  wells with ribs/jacks/brass lines, pitot, aerials, nav lights); packed into a 4K UV atlas (LOD0 `44,908` tris,
  LOD1/LOD2 + refreshed 951 px `imposter.png`), paired with an original 4K/2K procedural PBR skin
  (`tempest_v_paint_albedo.png`, `tempest_v_camo_normal.png`, `tempest_v_camo_orm.png`, `tempest_v_camo_ao.png`)
  depicting No. 3 Squadron `JF-E` (`JN751`, June 1944 2nd TAF Day Fighter Scheme w/ under-wing & under-fuselage
  Normandy stripes, zero third-party textures); refreshed gallery/closeup/cockpit snapshots in
  `docs/media/aircraft/snapshots/tempest-v/` and checked off the final item in `docs/ROADMAP.md` §Photorealistic
  exterior aircraft.

- 2026-12-08 — de Havilland Mosquito FB Mk VI photorealistic exterior rebuild (`tools/blender/build_mosquito_fb6.py`,
  `tools/blender/build_mosquito_fb6_skin.py`): exterior geometry adapted from CC BY 4.0 *"de Havilland Mosquito"*
  by **jpo1703** (`art/reference-models/mosquito-jpo1703/source/mos.zip`, Sketchfab
  `05e8d41fbeda48159a78d19ac13ccf52`; chosen over `mosquito-panko10.blend` after Blender inspection of flap topology,
  nacelle-wing fillets, swept wing-root radiators, and canopy width alignment; attribution & modification notice
  recorded in `game/assets/aircraft/mosquito-fb6/LICENSE`), aligned strictly to the Iron Skies datum (`16.5068 m` span,
  `12.358 m` length, `CoG 3.40 m` aft of nose) and untouched `mosquito-fb6_cockpit.glb`, converted into authentic FB Mk VI
  configuration (`ExteriorSkin` consolidated for `SetTwinCockpitSkin`, solid nose with 4× .303 Brownings, 4× 20 mm belly
  Hispanos + chutes, swept wing-root Merlin 25 chin radiators + splitter vanes + outlet flaps, 24× shrouded Merlin
  exhausts, 3-blade de Havilland Hydromatic `PropellerL/R` + spinners, flat armoured windscreen + blown observation-blister
  `Canopy` + `CanopyHood` + two-seat `CanopyFrameLegacy`, recessed wheel wells + twin A-frame oleos + mudguards +
  `GearDoorsL/R` parented to `GearMainL/R`, split inner/outer `FlapL/R`, `AileronL/R` + horns, `ElevatorL/R`, `Rudder`,
  bomb-bay seams, pitot, aerial mast/wire, DF loop, nav lights); packed into a 4K UV atlas (LOD0 `54,403 tris`,
  LOD1 `962 KiB`, LOD2 `437 KiB`), paired with an original 4K/2K procedural PBR skin (`mosquito_paint_albedo.png`,
  `mosquito_camo_normal.png`, `mosquito_camo_orm.png`, `mosquito_camo_ao.png`) depicting No. 487 (RNZAF) Sqn `EG-F`,
  serial `HX922` (mid-1944 RAF Day Fighter Scheme, zero third-party textures); refreshed all gallery/detail snapshots in
  `docs/media/aircraft/snapshots/mosquito-fb6/` and verified runway/airborne/hero cockpit renders (`takeoff` gate
  `822 m / 5428 / 4C59918FF8E2B154` preserved).
- 2026-12-08 — Messerschmitt Bf 109 G-6 photorealistic exterior rebuild (`tools/blender/build_bf109.py`,
  `tools/blender/build_bf109_skin.py`): exterior geometry adapted from CC BY 4.0 *"Messerschmitt Bf 109 F-2"*
  by **GRIP420** (`art/reference-models/bf109-f2-grip420/source/BF-109_F2_Grounded.fbx`, Sketchfab
  `e48914913f2140158bee87495916d64e`; attribution & modification notice recorded in
  `game/assets/aircraft/bf109-g6/LICENSE`; retired CC BY-SA 4.0 from the exterior while keeping it on the
  untouched `bf109-g6_cockpit.glb`), aligned strictly to the Iron Skies datum (`9.92 m` span, `8.9547 m` length)
  and untouched `bf109-g6_cockpit.glb`, converted from F-2 to G-6 (paired MG 131 cowling Beulen bulges + troughs +
  barrels, DB 605A port supercharger scoop, chin oil cooler + exit flap, underwing radiators, 12× exhaust stubs +
  shields, upper-wing wheel bulges, carved RLM 02 wheel wells with ribs/struts/doors, wide-blade VDM 9-12159A
  3-blade `Propeller` + hollow nose cannon bore, split clear Erla-Haube `Canopy` + `CanopyHood` + Galland-Panzer +
  `CanopyFrameLegacy`, articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R` & smooth procedural rounded
  `GearWheelTail`), and 100% original 4K procedural PBR RLM 74/75/76 + RLM 04 cowl + RLM 70 spiral spinner +
  II./JG 3 `"Yellow 7"` (`W.Nr. 412358`) skin (Protected ADR-0015 textures, zero swastikas). LOD0 **46,438 tris**
  (13 MiB GLB), LOD1 **20,829 tris** (753 KiB), LOD2 **7,399 tris** (344 KiB); `validate_aircraft.py` PASS
  (0 warnings, 0 failures, 0 missing nodes); reimported gallery (9 views) and `Main.tscn` runway/airborne/cockpit
  visual review complete.

- 2026-12-08 — North American P-51D-25 Mustang photorealistic exterior rebuild (`tools/blender/build_p51d.py`,
  `tools/blender/build_p51d_skin.py`): exterior geometry adapted from CC BY 3.0 *"North American P-51
  Mustang"* by `lp41` (Pat Leroux, `art/reference-models/p51d-lp41/p51d-lp41.blend`, Blend Swap blend
  19450; attribution & change notice recorded in `game/assets/aircraft/p51d-25/LICENSE`), aligned cleanly
  to the Iron Skies datum (`11.28 m` span, `9.83 m` length) and untouched `p51d-25_cockpit.glb`,
  equipped with sealed Zinc Chromate wheel wells (swept spar, ribs, retract jacks, hydraulic lines),
  12× Merlin exhaust stubs + shrouds, 6× .50 cal M2 wing gun ports/barrels, chin carburettor scoop,
  ventral radiator internals & exit flap, split clear `Canopy` + sliding `CanopyHood`, 3.40 m 4-blade
  `Propeller`, articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R` & `GearTail`, and 100% original
  4K procedural PBR natural Alclad + silver-lacquered wings + 352nd FG Bodney Blue nose (`PE-H`,
  `473108`, Protected ADR-0015 textures). LOD0 **54,211 tris**, LOD1 (45%), LOD2 (16%);
  `validate_aircraft.py` PASS (0 warnings, 0 missing nodes); reimported gallery (9 views) and
  `Main.tscn` runway/airborne/cockpit visual review complete.

- 2026-12-08 — Me 262 A-1a photorealistic exterior rebuild (`tools/blender/build_me262.py`,
  `tools/blender/build_me262_skin.py`, Protected ADR-0015 exterior): adapted from CC0 1.0
  `mgg8` Me 262 A-2a base mesh (`art/reference-models/me262-a2a-mgg8/messerschmitt_me_262_a-2a.glb`),
  retired the Voytek S CC BY-SA dependency from the exterior (kept only on
  `me262-a1a_cockpit.glb`), converted to A-1a fighter (4× MK 108 muzzles & ventral chutes,
  Jumo 004B nacelles with Riedel cones, 32-blade `CompressorL/R`, Zwiebel exhaust cones,
  carved RLM 02 main & nose wheel wells, clear `Canopy` + hinged `CanopyHood` aligned over
  `me262-a1a_cockpit.glb`, 3D decals/swastikas stripped), and 4K procedural PBR RLM 81/82/76 +
  Alclad belly + putty seams + 9./JG 7 "White 3" (W.Nr. 500071) skin. LOD0 **55,954 tris**,
  LOD1 (45%), LOD2 (16%); `validate_aircraft.py` PASS (0 warnings, 0 missing nodes);
  reimported gallery/runway/cockpit visual review complete.

- 2026-12-08 — Fw 190 A-8 photorealistic exterior rebuild (`tools/blender/build_fw190.py`,
  `tools/blender/build_fw190_skin.py`, Protected ADR-0015): adapted from CC0 1.0 `mgg8`
  Fw 190 A-8/R6 mesh (`art/reference-models/fw190-a8r6-mgg8/focke-wulf_fw_190_a-8r6.glb`),
  levelled from 11.84° 3-point stance, 20 3D decal/swastika islands stripped, split into
  contract nodes with exact hinge/oleo/gear/prop pivots, carved recessed wheel wells, blown
  `CanopyHood` parented under `Canopy` (aligned over `fw190-a8_cockpit.glb`), and 4K
  procedural PBR RLM 74/75/76 + III./JG 2 "White 4" (W.Nr. 170393) skin. LOD0 **57,972 tris**
  (15 MB GLB), LOD1 (955 KB), LOD2 (412 KB); `validate_aircraft.py` PASS (0 warnings, 0
  missing nodes); reimported gallery/runway/cockpit visual review complete.

- 2026-12-07 — `fb07fdc5`, `16a0f9c8`, `8502e687`, `9cced71a` — Spitfire LF Mk IXc showcase
  round 3 (pilot, local canopy reflections, clean `--no-hud`, Merlin 66 exhaust, README showcase):
  (1) Seated 1944 RAF fighter pilot (`tools/blender/build_spitfire_pilot.py`, Protected ADR-0015)
  as an opt-in node (`spitfire-mk9_pilot.glb` 6,340 tris / 324 KB, 0–160 m;
  `spitfire-mk9_pilot_lod1.glb` 2,218 tris / 178 KB, 140–520 m; dropped at LOD2; hidden in
  cockpit view; LOD0 airframe stays 59,100 tris / 14 MB): Type C leather helmet + black ear cups,
  Mk VIII goggles, Type G oxygen mask + corrugated hose, 1941 Mae West over RAF battledress,
  silk scarf, leather gloves, and 4-point Sutton harness; clearances `canopy_clear=99.1 mm`,
  `crown_gap=100.7 mm`, `headrest_gap=10.1 mm`, `hero_glazing_clear=71.9 mm`.
  (2) Aircraft-local canopy reflections (`tools/blender/build_spitfire_canopy_refl.py`, two
  512×256 RGBA equirectangular maps sampled in `spitfire_canopy_glass.gdshader`): exterior
  reflects cowling/wings/roundels + live world sky; interior reflects hero panel/coaming/wings
  (+0.150 ms cockpit / -0.017 ms chase at 1280×720 on RX 9060 XT RADV, ≤ +0.3 ms cap).
  (3) General `--no-hud` fix (`HudMessagePolicy.cs` + `Main.cs` + 4 unit tests) hiding the
  take-off tutorial prompt and centre-screen banners for every aircraft.
  (4) Opt-in Merlin 66 exhaust (`spitfire_exhaust.gdshader` + `spitfire_exhaust_smoke.gdshader`,
  cached `StringName` uniforms): subtle refractive heat shimmer, faint blue-violet dusk/night
  flame tongues at all 12 measured stubs, and wispy 3.5 s start-up oil smoke puff (1.722 ms
  cockpit / 1.430 ms chase at 1280×720).
  (5) Six-frame 1280×720 JPEG README showcase set with regeneration index in `docs/media/showcase/`
  plus refreshed Spitfire gallery snapshots.

- 2026-12-07 — `c5173073`, `0a34e847`, `b6bdfb34`, `aa044963`, `c56875f2` — Spitfire LF Mk IXc
  showcase round 2 (closing "still CG" items):
  (1) Operational May 1944 weathering in `build_spitfire_skin.py` + cached Cycles AO:
  markings painted under sun-chalking/sheet-toning/streaks/soot (upper-wing roughness 0.578 vs
  underside 0.522), Merlin 66 6-stub exhaust plumes, clustered two-stage chipping (6,215 bare-metal
  px), glossy belly/radiator/well oil/glycol streaks, flush 1.9–2.8 mm panel seams + paint-over-rivet
  normal relief.
  (2) Verified MK392 May 1944 rudder via RAF Form 78 Movement Card (delivered 8 MU 12 Feb 1944,
  441 Sqn 13 Mar 1944, no MU return before 27 Jul 1944; IWM CL 604/TR 2145 forward-only): retained
  standard rounded rudder and updated `docs/art/aircraft-references.md`.
  (3) Undercarriage & wheel wells in `build_spitfire.py`: recessed circular bays + leg troughs,
  bay liners, 3 chordwise ribs/bay, retract jacks & copper/brass hydraulic lines, chrome oleo
  pistons, dust wipers, articulated torque scissors, brake hoses/unions, Dunlop 5-groove treaded
  tyres, 5-spoke hubs (exact runway contact Z_min = −1.4802 m; LOD0 59,100 tris ≤ 60k, 13.86 MB
  ≤ 16 MB; LOD1 1.05 MB; LOD2 434 KB).
  (4) Dedicated `spitfire_canopy_glass.gdshader` with world-space Schlick Fresnel sky/horizon
  reflection on exterior `Canopy` and interior glazing, and clear Mk II reflector-sight combiner
  with zero milky alpha box against clouds.
  (5) Opt-in 3-slice motion-blur propeller disc (`spitfire_prop_blur.gdshader`, gated strictly to
  `AircraftVisual.UsesShowcasePropBlur("spitfire-mk9")`) with RPM-dependent 4-blade strobe/blur,
  subtle RAF Trainer Yellow tip halo and anisotropic sun sheen; all other 26 aircraft unchanged.
  Regenerated 9 gallery views (`docs/media/aircraft/snapshots/spitfire-mk9/`) and showcase shots.
- 2026-12-06 — `3131f56b` — Spitfire LF Mk IXc showcase exterior rebuild from CC0 MH434
  (`build_spitfire.py`, `build_spitfire_skin.py`): 15 contract nodes, 56,683 tris LOD0
  (14 MB), LOD1 (941 KB), LOD2 (386 KB), 951 px impostor (20 KB), 4K world-space projected
  PBR albedo/normal + 2K ORM/AO for MK392 `JE-J` (late May 1944, pre-D-Day, no invasion
  stripes). `validate_aircraft.py` OK (span 11.2296 m, length 9.4656 m); flight model and
  take-off goldens unchanged (`check_takeoffs.py` 27/27 OK).
- 2026-12-01 — Code review fixes: Ju 88 → I./KG 54 `B3+AH` (black codes, unit code
  ahead of the cross, white individual letter; KG 54 flew against the Normandy
  beachhead); Spitfire `ZX` moved off the cockpit to between canopy and roundel at
  roundel height, serial `MK392` (J.E. Johnson's JE-J) → representative `MH869`
  aft of the Sky band; P-51D codes behind the canopy (`WZ` ahead of the star, `R`
  behind; `WZ-I` was Landers' aircraft), serial `473108` on the fin, note corrected
  to spring 1945 (D-25 block). Side/top/front IoU and tris unchanged.
- 2026-12-01 — Gallery exposure tuned in lighting only (exposure 1.0 → 0.85, sun
  1.5 → 1.35, fill 0.55 → 0.40, sky ambient 0.8 → 0.7); upper-wing sRGB fell from
  ~106–116 to ~90–103 on the camouflaged aircraft, compared against the daylight
  reference photos and the neutral apron. Final snapshot set regenerated.
- 2026-12-01 — In-flight `Main.cs`/`MultiplayerMain.cs` ground hemisphere matches the
  gallery apron; before/after low-chase Spitfire and Ju 88 shots in
  `docs/media/aircraft/snapshots/inflight/`. *(0932188)*
- 2026-12-01 — Front-view scoring added; Ju 88 0.950, P-51D 0.900 (5 cm tolerance,
  central band excluded); Bf 109 0.026 is the schematic front drawing. *(6f62161)*
- 2026-12-01 — Squadron codes/serials (OFL Black Ops One) and the C1 fin flash;
  historical units cited in the schemes. *(c96fdf9)*
- 2026-12-01 — Normal bake margin 16 → 4 px, high-poly sink 8 → 1 mm; Ju 88 rivets
  18 → 8 mm; P-51D 0.45 → 0.6 strength/0.60 roughness; Ju 88 dihedral measured <1°
  from the drawing and left unchanged; all four rebaked. *(d2d0262)*
- 2026-12-01 — Drawing cleanup unified; extractor close/blob filtering; Ju 88 from
  the original NAN JPEG. 3 python tests. *(5e48189)*
- 2026-11-28 — Ju 88 "dark spine patch" was the near wing's RLM 65 underside seen
- 2026-12-01 — Drawing cleanup unified in `tools/blueprint_clean.py`; the extractor
  gained `upsample`/`close_px`/`blob_min_px` and the Ju 88 now extracts from the original
  NAN JPEG (silhouette IoU 0.996 against the retired hand-closed copy). 3 python tests.

- 2026-11-28 — Ju 88 "dark spine patch" was the near wing's RLM 65 underside seen
  edge-on with no ground bounce (gallery ground hemisphere 0.05/0.08/0.10); the gallery
  now uses a concrete-apron bounce. Bf 109 mottle replaced: ~85 opaque blobs became
  procedural sprayed `mottle` regions in `gen_paint_scheme.py` (denser under the spine
  and on the fin). Snapshots regenerated; 115/115, takeoff 832 m.

- 2026-11-28 — owner accepted CC BY-SA for the Bf 109; it ships as CC BY-SA 4.0 with
  attribution to B. Huber; branch merged to main.

- 2026-11-28 — P-51D, Ju 88 and Bf 109 rebuilt (Bf 109 licence pending); AO and normal
  bake fixes; all four rebaked; LOD0 total 47 MB (was ~17 MB). Tests 115/115, takeoff
  832 m, mission landed=1.

- 2026-11-28 — spec created with ADR-0010; tooling and the Spitfire pilot landed
  (4ea3ae1, e63fd1c).
