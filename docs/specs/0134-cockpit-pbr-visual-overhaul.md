# 0134 — Fleet-Wide Cockpit PBR Materials, Optical Glass & Self-Shadowing

**Status:** done
**Updated:** 2026-12-26
**Area:** rendering, cockpit art, shaders, lighting

> **Related:** [Spec 0080](0080-aircraft-and-cockpit-materials.md) (cockpit material classes & canopy optics),
> [Spec 0056](0056-cockpit-geometry-and-visual-accuracy.md), [ADR-0040](../adr/0040-photoreal-rendering-architecture.md).

## Goal

Address the community visual-fidelity feedback from Discussion `#1` (`#20770047`) across all 47 flyable hero cockpits without geometry changes or frame-budget regression:
1. Replace flat plastic/clay lighting on PBR-textured cockpits (`cockpit_rigid_pbr.gdshaderinc` / `CockpitRigidView.cs`) with true PBR ambient occlusion, cabin-enclosure hemisphere shadowing, subtle used-aircraft patina, curvature bevel metallic wear, crevice grime, and tactile leather grain.
2. Upgrade all 44 fleet cockpits using `cockpit_passive_glass.gdshader` from flat `unshaded` tint to physically shaded dielectric Schlick Fresnel canopy, armoured windscreen, and instrument cover glazing (`GaugeGlazing`) with live atmosphere coupling and sun-facing fine Perspex micro-scratches.
3. Enable real directional self-shadowing (`CockpitStructure.CastShadow = On`) across `FighterCockpit` and `TempestCockpit` (matching `SpitfireCockpit` and `SpitfireMk14Cockpit`) and restore subtle sky-bounce specular sheen on interior bezels and metal fittings.

## Root Causes Identified

- **`CockpitRigidView.cs` & `cockpit_rigid_pbr.gdshaderinc`:** `IsPlainPbr` rejected `AOEnabled` and `cockpit_rigid_pbr.gdshaderinc` never wrote `AO` or `AO_LIGHT_AFFECT` (ignoring both baked `COLOR_0` vertex ContactAO and glTF ORM red-channel micro-AO on 44/47 cockpits), letting unoccluded outdoor sky-dome IBL flood crevices and lower tubs.
- **`cockpit_passive_glass.gdshader`:** Rendered `unshaded` flat tint across `HoodPane`, `ArmourPane`, `QuarterPanes`, and `GaugeGlazing` on 44/47 cockpits, leaving canopies invisible and instrument dials flat matte without cover-glass reflections.
- **Disabled structural shadows & zero specular bounce:** `FighterCockpit` and `TempestCockpit` set `structure.CastShadow = Off`, preventing canopy mullions, windscreen bows, glare shields, and gunsights from casting real directional sunlight shadows across the instrument panel despite `GraphicsQualityApplier.FitFirstShadowCascade` already dedicating a sharp first shadow cascade to the cockpit.

## Changes Implemented

1. **`game/scripts/CockpitRigidView.cs` & `game/assets/shaders/cockpit_rigid_pbr.gdshaderinc`:**
   - Allow `AOEnabled` in `IsPlainPbr` and pass `HAS_AO_TEX` / `HAS_ORM_AO` (glTF ORM red-channel micro-AO, zero extra texture fetches) and `COCKPIT_SURFACE` (excluding dial atlases, placards, needles, lamps, optics, and transparent decals so text stays razor-sharp).
   - Output true PBR `AO` (`[0.20..1.0]`, `AO_LIGHT_AFFECT = 0.56`) combining expanded ContactAO, ORM micro-AO, and cabin-enclosure height/hemisphere occlusion; add continuous 3D oil patina, curvature-bevel bare-aluminum wear on painted/metallic frames, hydraulic crevice grime, and `1.18×` crisp normal-map depth.
2. **`game/assets/shaders/cockpit_passive_glass.gdshader`, `spitfire_canopy_glass.gdshader`, `FighterCockpit.cs`, `SpitfireMk14Cockpit.cs`, `TempestCockpit.cs`:**
   - Upgraded `cockpit_passive_glass.gdshader` to shaded dielectric Schlick Fresnel optics (`glass_mode`: `0` Perspex canopy with sun-facing wipe micro-scratches & faint seal perimeter haze, `1` thick laminated green-cyan armoured windscreen with chamfered optical edge, `2` ultra-clear glossy `GaugeGlazing` cover glass) while preserving full rain/frost/cloud-mist FX.
   - Added zero-allocation revision-tracked `SkyAtmosphereApplier.ApplyToCanopyMaterial` syncing across `FighterCockpit`, `SpitfireMk14Cockpit`, and `TempestCockpit`, plus sun-facing micro-scratches on `spitfire_canopy_glass.gdshader`.
3. **`game/assets/shaders/cockpit_finish.gdshader`, `spitfire_cockpit_finish.gdshader`, `FighterCockpit.cs`, `TempestCockpit.cs`, `SpitfireCockpit.cs`:**
   - Deepened contact AO (`0.24` / `0.20` floor, `AO_LIGHT_AFFECT = 0.55` / `0.62`) + cabin-enclosure height attenuation, added mid-scale tactile leather pebble/crease normal relief on crash pads and grips, enabled `structure.CastShadow = On` on `FighterCockpit` & `TempestCockpit`, and enabled soft `LightSpecular = 0.24` on `AddSkyBounce`.

## Verification

- Before/after pilot-eye GPU captures (`1280×720`, midday & sun-angled `--heading 135`) inspected visually on `hurricane-mk2b`, `bf109-g6`, and `spitfire-mk9`: verified real canopy-frame directional shadows across panels, glossy `GaugeGlazing` reflections, crisp dial legibility, tactile leather crash-pad relief, and zero shadow acne or shader errors.
- `tools/cockpit_smoke_test.sh` passed on `hurricane-mk2b`, `bf109-g6`, `spitfire-mk9`, `spitfire-mk14`, and `tempest-v`.
- `tools/run_gates.sh --changed origin/main` + `alloc` check green with zero allocations and `FILE SIZES OK`.

## Changelog

- 2026-12-26 — Implemented fleet-wide cockpit PBR, optical glazing, and directional self-shadowing overhaul across all 47 hero cockpits.
