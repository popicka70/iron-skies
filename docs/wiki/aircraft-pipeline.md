---
updated: 2026-12-25
covers:
  - "art/aircraft/**"
  - "tools/blueprint_score.py"
  - "tools/capture_aircraft_snapshots.sh"
  - "tools/audit_german_fighters_controls.py"
  - "tools/blender/build_*aircraft*.py"
  - "tools/blender/audit_control_surfaces.py"
  - "game/scripts/AircraftVisual*.cs"
  - "game/scripts/FleetExteriorKinematicsModel*.cs"
  - "game/scripts/Ordnance*.cs"
  - "game/scripts/StoreVisual*.cs"
  - "game/scripts/BombBayVisual*.cs"
  - "game/scripts/Gallery*.cs"
  - "tests/python/test_aircraft_model_integrity.py"
  - "docs/aircraft-playbook.md"
related_adrs:
  - "0009"
  - "0010"
  - "0012"
  - "0015"
  - "0030"
related_specs:
  - "0006"
  - "0011"
  - "0061"
  - "0115"
---

# Aircraft Geometry, Paint & Review Pipeline

Compact L2 guide for aircraft lofting, paint schemes, LODs, and gallery snapshot verification. **Read [`docs/aircraft-playbook.md`](../aircraft-playbook.md) for the full recipe.**

## Non-Negotiable Invariants

- **Data-driven lofts & paint (ADR-0010):** Aircraft primary shapes loft from PD/CC0 3-view drawings (`art/aircraft/<id>/blueprint.json` -> `profiles.json`), gated by `tools/blueprint_score.py` (side/top IoU `>= 0.93`). Markings, camo, and squadron codes live in data (`scheme.json`), never hardcoded silhouettes.
- **Mandatory reimport before visual claims (ADR-0009):** After any GLB rebuild, run `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` before capturing Gallery screenshots (`./tools/capture_aircraft_snapshots.sh`).
- **ADR-0015 asset boundary:** All project-original models, textures, sounds, and single-asset builder scripts (`tools/blender/**/build_*.py`) are all-rights-reserved (`LICENSE-ASSETS.md`). Never label new art CC BY, never feed share-alike/NC/ND assets, and never commit `reference-photos/`.

## Owner Feedback & Lessons Learned

- **Discard cartoonish source silhouettes:** Owner rejected old exaggerated/bubble-canopy `tempest-v` imagery in favor of verified 3-view blueprints and accurate 3D geometry.
- **Control-surface & spinner proportionality:** Verify ailerons, canopies, gear doors, and spinners against 3D views (Gallery multi-angle captures) — several early fighters (`spitfire`, `p38j`, `p51d`) needed re-measured aileron chords and canopy rails.
- **Mask flood-fill traps (`docs/agent-orchestration.md`):** Always inspect regenerated masks-on-source overlays, not just final IoU numbers; blueprint dimension lines touching outlines can leak into masks and fool naive IoU checks.
- **Fin/rudder continuity (B-17G, 2026-12-16):** Build the fixed fin and rudder from the digitised outline as one continuous airfoil split at the drawing's slanted hinge; keep the cap overhang seam, close the top raster row with a dome, update the skin curves and `FleetExteriorKinematicsModel` hinge axis together, and keep fin markings forward of the gap. Erase cap extension lines back to the drawn arc before trusting the mask (side IoU 0.932 -> 0.957).
- **FuselageFront cockpit cut-line alignment (P-47B, 2026-12-20):** Keep `FuselageFront` extending aft to the windscreen bow arch (`FUSELAGE_CUT_FRONT_Y`) so the rear cut rim of `FuselageFront` is never exposed ahead of the windscreen corners (cockpit view keeps `FuselageCenter` visible, minus the parts `SetCentreSectionTrim` drops).
- **Procedural PBR ordnance, persistent racks & 11 bomb bays (Spec 0061, Spec 0115, ADR-0015, ADR-0030):** `OrdnanceMeshBuilder.cs`, `OrdnanceRackBuilder.cs` (persistent `_persistentRacksRoot` keeps pylons/rails/combs out of `_released[]` so released stores tumble clean), and `OrdnanceTextureFactory.cs` (`256×512` anti-aliased procedural PBR, `24` schemes) render all `45` stores (incl. Soviet `fab-50sv`..`fab-500sv` ring-tail bombs and `rs-82`/`rs-132` rockets on `ro82-rail`/`ro132-rail`) with zero external downloads or GLB re-bakes. `BombBayVisual.cs`/`.Variants.cs` drive all `11` internal bays (`Clamshell`/`RollUp`/`VerticalCells`/`WingCells`, `b17g` `#707068` / `b24j` `#bfc5c8`), `StoreVisual.BombBay.cs` removes the `|Y| > 0.90` filter (exposing Halifax's 6 wing cells + `vertical-nose-up` cells), and `AircraftVisual.BombBay.cs` drives `ju88-a4` perforated slatted dive brakes. All external station mount points (`PVC 1006`, `ETC 504/503`, `WGr 21`, `RP-3`, `HVAR`, `R4M`, `RO-82`/`RO-132`, `DER-21`/`VVS`) and bay cutaways must be measured from exact `*_lod0.glb` vertex slices, never eyeballed.
- **Variant-accurate armoured windscreens (P-47B & P-47D-25, 2026-12-20):** Match each variant's real framing from reference photos — P-47D-25 bubble-top uses an arch-topped integral flat pane inside a continuous horseshoe bow (`41.9°` rake), whereas P-47B razorback mounts a flat rectangular internal armour slab (`36.6°` rake, declared via `internal_objects = ["ArmourPane"]` and `internal_mounts` in `cockpit_geometry.toml`) behind a curved wrap-around outer windscreen and curved upper brow. Always inspect from pilot-eye perspective so raked windscreen mullions/rebates taper gently inward rather than flaring outward.
- **Wave 3B shared libraries, control-surface bisection & cockpit/vessel traps (2026-12-21):**
  - **Exact plane bisection & zero-pivot hinges:** Never cut swept/tapered control surfaces with raw `slice_by_predicate()` + bbox `mx.y` pivots. Use `bmesh.ops.bisect_plane` + `tools/blender/hinged_surface.py:rebuild_trailing_surface` (keeping port/starboard static wings split during bisection), seal wing coves + circular hinge noses, place moving origins directly on the straight hinge axis (`Pivot = Vec3F.Zero`), and paste the measured Godot axes into `FleetExteriorKinematicsModel.cs` (including swept `FlapLeft/FlapRight` axes, elevon pitch+roll mixing, and Ho 229 wingtip `DragRudderUpper/LowerL/R` clamshell split). Keep all animated nodes (`DragRudder*`, `WindscreenFrame`, `CanopyHood*`) in `AircraftVisual.ContractNodes` so `MergeStaticSurfaces()` never merges them away.
  - **Hide exterior canopy nodes in fleet hero cockpit view:** `AircraftVisual.CockpitView.SetCockpitView` must hide exterior `CanopyHood`, `CanopyHoodGlass`, `CanopyHoodFrame`, `WindscreenFrame`, `WindscreenGlass`, `RearCanopyFrame`, and `RearCanopyGlass` whenever `HasActiveHeroCockpit` is true (restoring them in exterior view) so sibling exterior arches never double-glaze or intrude into hero cockpits.
  - **Outward normals, unified UVMap & double-walled shells:** Verify outward face winding on procedural vessels (`build_destroyer_v_class.py`), deduplicate strictly-contained inner shells of double-walled imported canopies/airframes by outward-normal scoring so `cockpit_geometry/mesh.py:inside()` mod-2 parity stays odd and LOD0 triangle budgets stay lean, unify `uv_layers[0].name = "UVMap"` across imported + procedural meshes in `pack_shared_uv_atlas()` so `join_objects()` in `bake_buffers_and_ao()` never drops procedural control surfaces onto a second unbaked UV layer, and assign box/smart UVs to procedural `bmesh` parts before `validate_aircraft.py`.
  - **Physical windscreen rake & `check_licenses.py` wording:** Measure `ArmourPane` lean in Godot coordinates as `atan2(dz, dy)` (`[30°, 70°]`) and sync `ArmoredWindscreenOptics.cs` + `tools/measure_windscreen_geometry.py` (`GLASS` + `EYES`/`NON_ARMORED_EYES`). In combined-provenance `LICENSE` files, match `hurricane-mk2b/LICENSE` wording (`Creative Commons Attribution 4.0`, without `"International"` so `declares_plain_cc_by()` does not reject Protected ADR-0015 sections).
  - **Tracked vs untracked `.uid` cleanup after `godot --import`:** Revert `game/default_bus_layout.tres` and remove **only** untracked `*.uid` files (`git status --porcelain | awk '/^\?\? .*\.uid$/{print $2}' | xargs -r rm -f`); some `.uid` files under `game/scripts/` and `game/assets/shaders/` are tracked.
  - **Equilibrium & static-part checks:** Include `cdRadiator` when matching drag polar equilibrium tests, and inspect gallery snapshots to confirm static radial engine cylinders are not swept into spinning `PropBlades*` and static bomb-bay door panels are stripped where `BombBayVisual` animates doors.
  - **New `aero.csv.import` must use `importer="keep"`:** Fresh `godot --import` defaults `aero.csv` to `importer="csv_translation"`, which breaks raw reads in exported builds and fails `test_export_presets.py`. Copy the 7-line `importer="keep"` stub from `p47b/aero.csv.import`.
- **Single-source fleet gun & turret placement (`tools/check_gun_placement.py`, ADR-0045 / Spec 0091):** Author all fixed muzzles (`muzzle`, optional `visualMuzzles`, `chute`, `synchronized`) in `aircraft.json` and defensive mounts (`pivot`, `barrelLengthM`, `barrelLateralOffsetsM`, `retractNode`) in `gunners.json` directly from measured `*_lod0.glb` geometry (`body = (-g.Z, g.X, -g.Y)`, `+Z` DOWN); never add hardcoded C# muzzle tables, keep unsynchronized wing guns outboard of `R_prop + 0.05 m`, and run `python3 tools/check_gun_placement.py` (wired into `run_gates.sh` `python` tier). When shifting `ExteriorHardware` gun ports on already-baked aircraft (`p51d-25`, `spitfire-mk14`), use `--shift-gun-ports-from-blend` to preserve shipped 4K UV atlases before rebuilding LOD1/LOD2.
- **Fleet 33-aircraft 3D audit invariants (2026-12-24):**
  - **Stale Godot extracted sidecar PNG trap (`gltf/embedded_image_handling=1`):** Rebuilding `*_lod0.glb` without `godot --headless --path game --import` leaves stale `model/<id>_lod0_*.png` sidecars that scramble UVs/markings in-game. The import rewrites each sidecar whose md5 differs from the one in its `.png.import`, so **do not delete the PNGs**: one deleted while its md5 still matches is never restored, and the scene silently embeds that texture uncompressed. To force it, set that md5 to `0` and remove `game/.godot/imported/<id>_lod0.glb-*` (touching the GLB is not enough). `tests/python/test_aircraft_model_integrity.py` guards missing sidecars, `REQUIRED_NODES` and sidecar-vs-GLB sync. Always guard `atlas_unwrap()` under `AIRCRAFT_FAST=1` so fast passes never overwrite baked UVs.
  - **Skin and refine stage (spec 0119):** `airframe` materials are back-face culled in game, so inside-out skin is a hole that Blender does not show: run `python3 tools/check_airframe_skin.py --aircraft <id>`. Aircraft whose donor mesh is gone are changed by `refine_<id>.py` on the frozen `<id>_base.blend` (never re-saved). Bake AO only with the source parts hidden: a merged proxy lying on its visible sources bakes a marbled pattern into the map (`wave3_builder_lib.bake_buffers_and_ao` does this now).
  - **Closing holes (spec 0119):** `tools/blender/skin_closure.py -- <id>` repairs the shipped `.blend` and exports LOD0; run `build_lods.py` and a reimport after it, and add the aircraft to `LIMITS_CM2`. Builders call `close_skin()` right before they save. It turns inside-out shells round and backs open sheets with a reversed twin; both take their paint from the skin next to them, because paint baked on inverted normals is the wrong side's. `Fuselage*` shells are never turned: the pilot sees their other side. **A scan of 0 is not proof:** faces too narrow for the 80 px/m scan left torn edges, so look at every repaired patch and at the cockpit views in the game. Some shipped `.blend` files name textures in a deleted worktree and export untextured; the tool repairs the path.
  - **UV and skin traps (spec 0119):** Unpainted faces inside a painted object keep full-atlas UVs and overwrite other parts' paint: make them their own object. A recess that runs smoothly into the outer skin can share its UV island. Never decimate a skin after subdividing it; it tears at openings. After moving a canopy, check that the skin opening reaches the sill. Look at gear in mid-transit with `--seed-gear-flaps --demo-controls 0,0,0,0.6,0,0.5`. Keep `part_tag` in one attribute domain on every painted object: the bake joins them, and one that differs loses its tag without an error (a whole wing came out in the wrong paint, spec 0120). A donor mesh can hide lumps under custom normals: carry these through a warp (`remember_shading` in `refine_yak1.py`), do not clear them.
  - **Planform check (spec 0120):** Span and length can match while chords do not. Compare the area of the model's wing outline with `wingAreaM2`, and the fuselage width with a front view, before accepting a donor mesh (`yak1`: 18.8 against 17.15 m², 0.98 against 0.86 m).
  - **Changed gear contacts:** run `tools/check_takeoffs.py --only <id>`. A tricycle whose nose contact is lower stands nose-up (body `+Z` is down); set `takeoffPitchDeg` when ground pitch + 8° is too much. After any change of shape run `tools/make_imposter.py --aircraft <id>`.
  - **Builder geometry traps:** Apply transforms (`transform_apply`) in `consolidate()` across LOD0–2 to prevent Gallery rotated-AABB float; pass `loft(..., closed=False)` for open-arch glazing (`he111-h16`); rotate radial cowl flaps/gills around Blender Y `(0, ±ang, 0)`, never Z; enforce outward per-island winding (`signed_vol > 0`) on closed/donor shells; and telescope upper gear oleo pistons strictly inside wing dampers when adjusting static squat so struts never poke through upper wing skins.
  - **Gallery & fixed-gear runtime invariants:** `Gallery.Bounds.cs` computes visible-LOD0 vertex bounds (excluding hidden subtrees, LOD1/2, `PropDisc_*`, `CockpitInterior`, helpers) seated flush on `PadTopElevationMeters = +0.12 m`; `AircraftVisual` respects per-leg `retractable: false` from `aircraft.json` (`ju52-3m` mains/tail, `c47` tailwheel) across gear retraction and wheel spin, and `AircraftVisual.BombBay.cs` cuts split-fuselage `FuselageCenter`/`FuselageRear` skins (`wellington-bx`).
- **Hit volumes come from `damage.json`, not from the mesh:** without it `AirframeHitboxLayout.FromDefinition` uses one formula for all, which misses most wings and tailplanes (spec 0121). After a change of shape of an aircraft that has the file (`yak1`), run `tools/blender/build_hit_volumes.py -- --aircraft <id> --write`; `--report` shows the coverage. Bullet holes and break stubs are sampled from the skin at load (`SkinAnchorModel`, `FitStubToSkin`): no tables. Scale decals with `ScaledLocal`, or they stretch along the fuselage.
- **Main leg that carries its door (`yak1`):** `FoldingDoorSpec` in `FleetExteriorKinematicsModel.Gear.cs` and `FOLD_*` in the builder hold the same numbers; the builder presses the doors flat in the stowed pose. Check from above that nothing comes through the wing before the leg is hidden.
- **Undercarriage retraction, `GearStowed*` bay contract & German tailwheels (2026-12-25):** `FleetExteriorKinematicsModel.Gear.cs` drives directional retraction (`SwingOutwardUp` Bf 109, `SwingInwardUp` Fw 190/Me 262/Ho 229, `SwingAft` Bf 110 + K-4/Me 262/Ho 229 third leg, `SemiRetractUp` Fw 190 A-8 `+0.16 m` / D-9 `+0.50 m` keeping the lower tyre visibly protruding, `JettisonDolly` Me 163), while `GalleryShowcaseModel.HasFixedTailwheel` keeps fixed tailwheels extended in flight (`c47`, `bf109-f2`, `bf109-g6`, `bf110-g4`, `hs129`, `i16`, `yak1`; visual only, the physics leg still retracts). Optional `GearStowedL`/`GearStowedR`/`GearStowedTail` nodes (protected in `AircraftVisual.ContractNodes` and mapped in `AircraftVisual.DamageFracture.cs`, hidden at `gear > 0.04` and shown at `gear <= 0.04` across LOD0–2; mechanically required on all 8 bay-bearing German fighters by `tools/audit_german_fighters_controls.py`) let builders fill carved wheel bays in flight (stowed tyres/struts in open Bf 109 F-2/G-6 wells or flush doors on K-4/Fw 190/Bf 110/Me 262/Ho 229) without upper-wing poke-through. `RadiatorSpec.RightHinge` mirrors dihedralled port radiator axes onto `RadiatorFlapR` (all 3 Bf 109 variants use zero-pivot `RadiatorFlapL/R`). `tools/blender/audit_control_surfaces.py` checks `--surface Aileron`, `Elevator`, and `Flap` against `FleetExteriorKinematicsModel.cs`.

## Key Entry Points

- Full L3 playbook: [`docs/aircraft-playbook.md`](../aircraft-playbook.md)
- Blueprint scorer & snapshots: `tools/blueprint_score.py`, `tools/capture_aircraft_snapshots.sh`
- Procedural ordnance, racks & bays: `game/scripts/{OrdnanceMeshBuilder,OrdnanceRackBuilder,OrdnanceTextureFactory,StoreVisual,StoreVisual.BombBay,BombBayVisual,BombBayVisual.Variants,AircraftVisual.BombBay}.cs`
- Asset metadata & licences: [`docs/assets-and-licensing.md`](../assets-and-licensing.md), `tools/check_licenses.py`

## Verification

- `python3 tools/blueprint_score.py <aircraft_id>` (`IoU >= 0.93`)
- `godot --headless --path game --import && ./tools/capture_aircraft_snapshots.sh`
- `python3 -m unittest tests/python/test_aircraft_model_integrity.py`
- `python3 tools/check_licenses.py` and `./tools/run_gates.sh --quick`.
