# 0188 — WW1 3D Weapons, Selectable Collimators/Iron Sights, Optional Nieuport Vickers & Authentic Windscreens

**Status:** done
**Updated:** 2027-01-01
**Area:** aircraft art, cockpit, combat, flight-model, shaders, UI, gallery, settings, localization, tools, tests, docs
**Related ADR:** [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md), [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)
**Research Evidence:** [`docs/research/ww1-weapons-sights-and-material-realism.md`](../research/ww1-weapons-sights-and-material-realism.md)

## Goal

Replace the low-poly donor machine guns, misaligned/opaque donor sights, and clipping 3-panel brass box windscreens across all five Wave 1 WW1 fighters (`fokker-dr1`, `albatros-dva`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`) with hero ADR-0015 procedural 3D WW1 weapons and gunsights, authentic low non-clipping WW1 mica/Triplex flyscreens, an **optional fuselage Vickers Mk I / overwing Lewis Mk II loadout system on `nieuport-17`**, and **per-aircraft selectable optical tube / iron gunsights** across Single Player Aircraft Setup, Gallery, live 3D preview, and in-flight exterior/cockpit views.

## Scope & Architecture

### 1. Shared ADR-0015 3D WW1 Weapons, Sights & Flyscreen Kit (`tools/blender/ww1_weapons_kit.py`, `upgrade_ww1_weapons_and_sights.py`)
- Operates non-destructively on the shipped `art/aircraft/<id>/<id>.blend` files, keeping 100% of painted 4K `airframe` meshes, UVs, AO/ORM/normal maps, rotary engines, control surfaces, and gear bit-identical while stripping donor low-poly guns, donor opaque Aldis tubes, Nieuport's empty donor overwing rail, and clipping brass box windscreens.
- **Hero procedural weapons (zero extra texture bloat, multi-material PBR routed through Spec 0186 `airframe_pbr_core.gdshaderinc`):**
  - `build_lmg0815` (`fokker-dr1`, `albatros-dva`): 92.5 mm OD slotted air-cooled jacket with solid collars & open longitudinal cooling slots exposing inner blued barrel, muzzle booster cone, stepped Maxim receiver, ribbed hinged top cover, fusee box, machined brass feedway + feed/ejection chutes, extended *Durchladehebel* cocking handle, stitched rear *Stoßpolster* leather crash pad, and ammo counter dial.
  - `build_vickers_aero` (`nieuport-17` fluted, `sopwith-triplane` fluted + Hazelton, `sopwith-camel` twin Class C 3×9 louvred + Hazelton + C.C. hydraulic gear + sculpted varnished mahogany humped breech fairing with forward cutouts & stitched leather rear lip).
  - `build_lewis_foster` (`nieuport-17` overwing): stripped-radiator aero barrel + underslung gas tube, corrugated 97-round double-layer pan drum (235 × 72 mm) with brass spindle, spade grip + Bowden cable, curved Foster I-beam rail clamped cleanly to upper wing clearing the propeller disc, Norman Vane + rear ring sight.
- **Harmonized selectable 3D gunsights (aligned to exact pilot eye `Z_sight == eye_blender.z` and `125 m` boresight):**
  - Hollow open-ended thin-walled optical tubes (`SightOpticalTube`, matte-black interior baffles, sun shields, rubber brow pad, mounting brackets) paired with hero cockpit `ReflectorPane` circular exit-pupil aperture (`cockpit_glass.gdshader` `ww1_tube_style = 1 Aldis / 2 Oigee / 3 Chrétien`): dark etched ink infinity-collimated reticle (no amber glow), exit-pupil eyebox vignetting, subtle optical glass Fresnel, and `canopy_oil` rotary oil coupling.
  - Fine-wire 3D parallax spider Ring-and-Bead / *Kreiskorn* sights (`SightIronRing`), offset backup iron sights paired with optical tubes (`SightIronBackup`), and clean open iron blade-and-notch (`SightIronMinimal`).
- **Authentic low non-clipping WW1 mica/Triplex flyscreens:** moved cleanly aft of gun breeches (`>= 25 mm` clearance) with sleek historical height and semicircular optical-tube saddle clearance on Sopwith Camel & Triplane; synced identically between exterior `Canopy`/`CanopyFrameLegacy`, hero cockpits (`build_<id>_cockpit.py`), and `art/aircraft/<id>/cockpit_geometry.toml`.

### 2. Optional Nieuport 17 Vickers / Lewis Armament (`LoadoutDefinition` + `nieuport-17/loadouts.json`)
- Extend `LoadoutDefinition`, `LoadoutLoader`, `StoreSystem`, `WeaponSystem`, `AircraftSimulator`, and `SinglePlayerAircraftSummaryModel` with opt-in `ReplaceFixedWeapons` (default `false`) and `ReplacedFixedMassKg` (default `0.0`), leaving all 53 other aircraft bit-identical.
- Author `game/assets/aircraft/nieuport-17/loadouts.json`:
  - Default (`""`): Synchronized `7.7 mm Vickers Mk I` (`400 rds`, clean upper wing, no Lewis rail).
  - `lewis-overwing` (`replaceFixedWeapons: true`, `replacedFixedMassKg: 19.5`): Overwing `.303 Lewis Mk II Aero` on Foster rail (`388 rds`, `entente-303-lewis-ww1`), **fuselage Vickers removed** (`OptionalVickersGun` hidden, `OptionalLewisFoster` shown, muzzle flashes & tracers from overwing barrel).
  - `vickers+lewis` (`replaceFixedWeapons: false`): Dual-gun N2474 fit (both fuselage Vickers AND overwing Lewis on Foster rail).

### 3. Selectable Gunsights Model, Settings, UI, Gallery & 29-Locale Parity
- Pure engine-free `src/IronSkies.FlightModel/Aircraft/AircraftGunsightModel.cs` defining historically available sight options per WW1 aircraft:
  - `fokker-dr1` / `albatros-dva`: `kreiskorn` (default), `oigee-1x`, `iron-post`
  - `nieuport-17`: `ring-bead` (default), `chretien-1x`, `iron-post`
  - `sopwith-triplane` / `sopwith-camel`: `aldis-1x` (default), `ring-bead`, `iron-post`
- Add `OptionalVickersGun`, `OptionalLewisFoster`, `SightOpticalTube`, `SightIronRing`, `SightIronBackup`, `SightIronMinimal` to `HullSkinModel.ContractNodes` so `MergeStaticSurfaces()` preserves live toggling across LOD0–2.
- Persist per-aircraft selection in `GameSettings` (`[gunsight]`), add CLI `--gunsight` / `--gallery-gunsight` / `--gallery-loadout`, wire live toggling in `AircraftVisual`, `FighterCockpit`, Single Player Aircraft Setup UI, `AircraftPreviewViewport`, `Gallery`, and `Main`, and localize all new strings across all 29 locale files (`game/assets/locale/*.json`).

## Plan

1. [x] Author `tools/blender/ww1_weapons_kit.py` and `tools/blender/upgrade_ww1_weapons_and_sights.py`, rebuild all 5 WW1 exteriors (LOD0–2), hero cockpits, and `cockpit_geometry.toml`, and reimport via `godot --headless --path game --import`.
2. [x] Extend `LoadoutDefinition` / `LoadoutLoader` / `WeaponSystem` / `StoreSystem` / `AircraftSimulator` / `SinglePlayerAircraftSummaryModel` and create `game/assets/aircraft/nieuport-17/loadouts.json`.
3. [x] Create `AircraftGunsightModel.cs`, extend `cockpit_glass.gdshader` (`ww1_tube_style` + `canopy_oil`), wire `HullSkinModel`, `GameSettings`, `AircraftVisual`, `FighterCockpit`, `Launcher.SinglePlayerAircraftUi`, `AircraftPreviewViewport`, `Gallery`, `Main`, and all 29 locales.
4. [x] Add unit tests (`AircraftGunsightModelTests`, Nieuport optional-Vickers loadout tests, `HullSkinModel` tests), visually verify all 5 aircraft across exterior, hero cockpit, every sight mode, and all 3 Nieuport weapon loadouts, run full 15-check `./tools/run_gates.sh`, update docs/wiki, merge PR, and rebuild `main`.

## Acceptance Criteria

- All 5 WW1 fighters pass `check_cockpit_geometry.py --strict-controls` (`0` defects), `check_gun_placement.py`, `check_side_profile.py`, `check_normal_maps.py`, `check_damage_data.py`, and `test_aircraft_model_integrity.py`.
- Nieuport 17 can fly Vickers-only, Lewis-only (with fuselage Vickers physically & ballistically removed), or Vickers + Lewis dual-gun, reflected live in 3D preview, Gallery, exterior, cockpit, mass, and muzzle/tracer origin.
- Every WW1 fighter lets the player select between its historically available collimator/optical tube and iron sights, reflected live in preview, Gallery, exterior, and look-through hero cockpit view.
- Full 15-check `./tools/run_gates.sh` passes (`GATE PASSED`), all 29 locales stay in sync, and zero WW2 aircraft regress.
