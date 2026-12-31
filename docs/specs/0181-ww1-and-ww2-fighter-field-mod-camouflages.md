# Spec 0181 — WW1 & WW2 Fighter Field-Mod Camouflages and Procedural Shader Patterns

- **Status:** done
- **Date:** 2026-12-31
- **Related ADR:** [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)
- **Builds on:** [Spec 0179](0179-fleet-wide-modular-camouflages-markings-and-immatriculation.md), [Spec 0180](0180-livery-historical-combination-filtering.md)
- **Scope:** `game/assets/shaders/airframe_livery_camo.gdshaderinc` + `airframe_pbr_core.gdshaderinc`, `AircraftLiveryRuntime.cs`, `tools/textures/{fleet_livery_camos,fleet_livery_rules,build_fleet_liveries}.py`, all WW1 & WW2 fighter `livery.json` manifests, unit/Python tests, visual Gallery captures, and L2 wiki docs.

## Problem

Under Spec 0180's default historical combination filter, two gaps stood out:
1. **WW1 fighters (`fokker-dr1`, `albatros-dva`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`)** were rich in real-world Jasta, Escadrille, RNAS, and RFC field-modified camouflages (printed 5-colour *Flugzeugstoff* polygon lozenge, Fokker hand-brushed olive streaking over clear-doped linen, bold ace candy/zebra stripes, contrast noses/tails, varnished birch plywood hulls, and RNAS Red/Blue/Black Flight schemes), yet currently share WW2 shader patterns (`usaaf_solid`/`vvs_wave`) with only 6–10 historically valid options per type.
2. **Several WW2 fighters** dropped to narrow historical selections after anachronistic family schemes were filtered out (e.g. `p47b` = 3, `spitfire-mk2a` = 6, `p39q` = 6, `me163-b1a` = 6, `fw190-d9` = 7, `me262-a1a` = 7, `typhoon-1b` = 7, `tempest-v` = 7, `i16` = 7, `yak3` = 8), missing iconic WW2 field-mod paintwork such as 1940 Battle of Britain split black/white undersides, JV 44 *Papagei Staffel* red-and-white striped undersides, 78th/357th FG & JG 1 checkered cowlings, 1942–43 ETO white recognition bands, field-stripped mixed Alclad/Olive Drab, and late-war Luftwaffe replacement-panel patchwork.

## Goals & Non-Negotiable Invariants

1. **Dedicated zero-VRAM GPU procedural patterns (`airframe_livery_camo.gdshaderinc`):**
   - Extract procedural camouflage synthesis out of `airframe_pbr_core.gdshaderinc` into `game/assets/shaders/airframe_livery_camo.gdshaderinc` (keeping all files well below the 1,200-line cap, ADR-0015 Protected, zero new texture memory or download bloat).
   - Add 4 dedicated historical patterns (`livery_camo_pattern = 10..13`):
     - `10 = ww1_lozenge`: true jittered Voronoi polygon 5-colour *Flugzeugstoff* mosaic (upper daytime/dark + pastel undersurface lozenge).
     - `11 = ww1_streaked`: authentic Fokker longitudinal brush-streaked olive/brown over warm clear-doped linen with turquoise undersurfaces.
     - `12 = ww1_dazzle_stripes`: crisp ace/Jasta & RFC dazzle / candy / zebra stripes across wings and/or fuselage (angle and frequency controlled via `mottleStrength`).
     - `13 = ww2_field_bicolor`: late-war field-mod replacement-panel patchwork & stripped-Alclad / olive-drab transition schemes.
   - Add 5 dedicated historical field-mod `extraTrim` overlays (`7..11`):
     - `7 = jv44-belly`: JV 44 *Papagei Staffel* crimson-red belly with crisp white longitudinal Flak-recognition stripes.
     - `8 = checker-nose`: crisp alternating checkerboard cowling/nose band (78th/357th FG, JG 1 *Oesau*, 2nd TAF, RNAS/Jasta field mods).
     - `9 = ww1-bicolor-tail`: bold contrast cowling + rear fuselage/empennage trim (Jasta 18 Raben, Jasta 15 Berthold, Jasta 12 Tutschek, Jasta 11 Lothar, RNAS Black/Red/Blue Flights, 56th FG).
     - `10 = plywood-hull`: satin varnished honey-birch Albatros plywood fuselage with longitudinal wood grain and panel bands while keeping lozenge/mauve wings.
     - `11 = bob-black-white-belly`: 1940 Battle of Britain RAF Fighter Command split Night-Black port / Off-White starboard underside.
2. **Rich historical coverage for every WW1 & WW2 fighter:**
   - Every WW1 fighter (`fokker-dr1`, `albatros-dva`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`) gets **12–17** historically valid camouflages including authentic field mods.
   - Every WW2 fighter (`spitfire-mk2a/9/14`, `hurricane-mk2b`, `typhoon-1b`, `tempest-v`, `mosquito-fb6`, `p51d-25`, `p47d-25`, `p47b`, `p38j`, `p39q`, `fw190-a8/d9`, `bf110-g4`, `me262-a1a`, `me163-b1a`, `hs129`, `yak1/3/9`, `la5fn`, `la7`, `i16`) gets **>= 10** historically valid camouflages (keeping Bf 109 bespoke 2048² PNGs intact).
3. **Zero regressions on Spec 0180 invariants & visual QA:**
   - All 52/52 aircraft pass Spec 0180 zero-dead-end, default-validity, and zero-orphan checks.
   - Visually inspect Gallery renders of the new shader patterns (Fokker Dr.I streaked + candy-stripe, Albatros D.Va plywood + 5-colour lozenge, Sopwith Triplane Red Flight / Camel dazzle, Fw 190 D-9 JV 44 belly, Spitfire Mk IIa BoB black/white belly, P-47B checkered nose) before merging.

## Implementation Checklist

- [x] Reserve Spec 0181 and create `feature/0181-ww1-ww2-fighter-field-mod-camos` branch.
- [x] Extract `game/assets/shaders/airframe_livery_camo.gdshaderinc` and implement patterns `10..13` + `extraTrim` `7..12` (incl. multi-wing upper-center-section isolation), updating `AircraftLiveryRuntime.cs`.
- [x] Split `tools/textures/fleet_livery_camos.py` out of `build_fleet_liveries.py`, expand WW1 (`12–17` historical camos each) & WW2 (`>= 10` historical camos each, incl. Bf 109 F-2/G-6/K-4 field mods) fighter camouflages and Spec 0180 rules in `fleet_livery_rules.py`, and regenerate all 52 `livery.json` manifests.
- [x] Update `tests/python/test_livery_assets.py` & `AircraftLiveryTests.cs` for new patterns/trims and minimum historical camo counts on WW1 & WW2 fighters.
- [x] Reimport, build, and visually verify 8 Gallery captures (Fokker Dr.I streaked & Udet *LO!* candy-stripe, Albatros D.Va plywood + 5-colour lozenge, Sopwith Triplane RNAS Red Flight, Sopwith Camel zebra dazzle, Fw 190 D-9 JV 44 belly, Spitfire Mk IIa BoB black/white belly, P-47B checkered cowl; caught & fixed multi-wing upper center-section bleed).
- [x] Register `airframe_livery_camo.gdshaderinc` in `docs/assets-and-licensing.md`, update `docs/wiki/aircraft-pipeline.md`, run full 15-check `tools/run_gates.sh`, merge PR, and rebuild `main`.
