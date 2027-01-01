# 0186 — WW1 Material Realism, Doped-Linen Optics & Camouflage Shader Overhaul

**Status:** done
**Updated:** 2027-01-01
**Area:** shaders, rendering, aircraft art, livery, flight-model, tools, tests, docs
**Related ADR:** [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md), [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)
**Research Evidence:** [`docs/research/ww1-weapons-sights-and-material-realism.md`](../research/ww1-weapons-sights-and-material-realism.md)

## Goal

Eliminate the uniform "plastic toy" appearance across all five Wave 1 World War I fighters (`fokker-dr1`, `albatros-dva`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`) without inflating VRAM or download size by fixing procedural livery material preservation, adding physically-based doped-linen subsurface backlighting & rib-tape optics, upgrading WW1 procedural camouflage patterns to historical scales and chemistries, and adding procedural wood, laminated-propeller, leather, and wheel-cover finishes for WW1 exterior hardware.

## Problem Summary (Audited on `main`)

1. Default procedural liveries (`livery_camo_pattern > 0`) overwrite baked 4K albedo, clamp `raw_metal <= 0.06` (erasing bare spun-aluminum cowlings on `sopwith-camel`, `sopwith-triplane`, and `nieuport-17`), and flatten 82% of baked ORM roughness to `0.70`, while `FullFabricBiplane.RoughnessMin = 0.58` prevents bare aluminum, varnished wood, and wet castor oil from gleaming even on `original-baked`.
2. WW2 shader patterns are misapplied to WW1 fabric: `usaaf_solid` (`demarc = -0.10`) paints Camel/Triplane fuselage flanks cream-white instead of PC10 olive; `bare_metal` stamps `72×95 cm` WW2 Alclad metal squares across Nieuport 17 doped-linen wings; Albatros `plywood-hull` bleeds wing camo across the fuselage spine and sky-blue onto the forward metal nose cowling.
3. `ww1_lozenge` Voronoi cells (`~50 cm`) are 3× too large and lack `1.36 m` chordwise bolt seams and `42 mm` rib tapes (*Rippenbänder*); `ww1_streaked` renders blurry 20 cm bands instead of `20°` wing / vertical fuselage stiff dry-brush streaks.
4. `airframe_pbr_core.gdshaderinc` runs WW2 rectangular sheet-metal `panel_cell` tiling on WW1 fabric, lacks doped-linen backlit translucency revealing internal wooden ribs/spars, suppresses rib-tape satin vs. bay matte roughness contrast, and skips WW1 propellers, spruce struts, leather coaming, and wheel covers (`ExteriorSurfaceRole.Excluded`).

## Plan

1. [x] Author Spec 0186 and add `Ww1DopedFabricScout` profile + WW1 exterior hardware roles (`LaminatedWoodProp`, `VarnishedWood`, `WornLeather`, `FabricWheelCover`) in `AircraftMaterialFinishModel.cs` (leaving all 49 WW2 aircraft 100% unchanged).
2. [x] Upgrade `game/assets/shaders/airframe_livery_camo.gdshaderinc` and `game/assets/shaders/airframe_pbr_core.gdshaderinc`:
   - Preserve bare spun-aluminum cowlings, painted sheet-metal cowl wear, and Camel mahogany cheeks from baked ORM under procedural WW1 liveries.
   - Add dedicated patterns `14 = ww1_doped_linen` (full PC10 flank wrap, hand-brushed pigment breakup, clear linen undersides) and `15 = ww1_aluminum_dope` (satin pearlescent silver fabric, zero Alclad squares), plus `13 = ww1-white-rudder` trim.
   - Upgrade `10 = ww1_lozenge` (`14–19 cm` polygons, `1.36 m` chordwise bolts, `42 mm` salmon/blue/lozenge rib tapes, Methuen-calibrated 5-colour palettes), `11 = ww1_streaked` (`20°` wing / near-vertical fuselage stiff dry-brush bristle strokes), and `10/12 = plywood-hull` (spine protection, Albatros grey-green metal nose, multi-panel scarf-jointed honey birch veneer with satin spar varnish).
   - Add WW1 doped-linen `BACKLIGHT` subsurface translucency with analytical wooden rib/spar/bracing silhouette, rib-tape satin vs. valley matte contrast, airflow-streaked rotary castor oil (`R ≈ 0.20`), and `material_mode = 4..7` procedural finishes (laminated mahogany propeller + brass tips, spruce/mahogany wood grain, pebbled leather coaming, pleated linen wheel covers).
3. [x] Update `AircraftLiveryRuntime.cs`, `tools/textures/fleet_livery_camos.py`, regenerate all WW1 `livery.json` manifests, and update `tests/python/test_livery_assets.py` & `tests/IronSkies.FlightModel.Tests/{AircraftMaterialFinishModelTests,AircraftLiveryTests}.cs`.
4. [x] Visually verify all 5 WW1 aircraft across midday and backlit golden-hour Gallery captures (comparing before/after on default, lozenge, streaked, aluminum-dope, and PC10 schemes), run `tools/run_gates.sh --changed origin/main`, merge PR, and rebuild `main`.

## Acceptance Criteria

- Zero VRAM or texture download increase; `airframe_pbr_core.gdshaderinc` and `airframe_livery_camo.gdshaderinc` stay strictly `<= 1,200` lines with Protected ADR-0015 headers.
- All 49 WW2 aircraft render identically (`is_ww1 == false`, 4-arg `ClassifyExteriorMaterial` unchanged).
- All 5 WW1 fighters visually show crisp material separation (doped-linen wings with backlit rib translucency, spun bare-aluminum cowlings, multi-panel varnished birch plywood on Albatros D.Va, fine 5-colour lozenge with rib tapes, dry-brushed Fokker streaking, laminated propellers, grained spruce struts, pebbled leather coaming, and glossy rotary castor-oil trails).
- All C# unit tests, Python livery/doc/license/size checks, and `tools/run_gates.sh` pass (`GATE PASSED`).
