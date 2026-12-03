# 0016 — Photorealistic cockpits

**Status:** active

**Updated:** 2026-12-03

**Area:** aircraft art, rendering, tools

## Goal

Make the Spitfire LF Mk IX recognizable from the pilot's seat, with a readable
working panel and daylight materials. Use the Paris landmark art as the quality
bar and make the process repeatable for other tier-A aircraft.

## Current state

The legacy `CockpitInterior` holds a simple tub and a few live needles.
`CockpitPanel` supplies its generic instrument overlay. The LF Mk IX has a
separate hero GLB (246,485 triangles, 37 base-pass surfaces) with a 2K atlas
and short-range contact AO baked into UV2. See the [recipe](../aircraft-playbook.md#hero-cockpit)
and [sources](../art/aircraft-references.md#hero-cockpit-spec-0016).
The cockpit cutaway uses its own closed skins, pressed channels and controls,
and replaces the legacy canopy frame with a slim hood, framed front armour and
curved Perspex quarters. Small fasteners, seams and harness stitches are
geometry; the finish shader derives micro-normal detail from procedural relief.

`AircraftVisual` loads that asset on entry to cockpit view. `SpitfireCockpit`
binds the instruments, glass and reflector. Single player accepts
`--cockpit-overlay` to restore the overlay and `--legacy-cockpit` for A/B review.
Other aircraft use their existing interiors and overlays.

## Requirements and constraints

- Keep the Blender eye at `(0, -0.05, +0.72)` m and retain the canopy and
  interior node contract. Select detailed interiors only in cockpit view.
- Author geometry and PBR textures from scratch. Use the type's pilot's notes
  and dated photos for layout, never as texture inputs or shipped images.
- For the revised hero cockpit, target 150,000–300,000 triangles, 32 MiB
  resident textures and 80 base-pass draws, with a 2K–4K material atlas.
  The cockpit-view frame-time budget is +20% against the legacy cockpit.
- Drive the panel from existing simulation outputs. Do not change the flight
  model or aircraft data. Preserve the overlay for non-hero types.

## Plan

1. [x] Document the recipe and author the Spitfire interior.
2. [x] Bind the live panel and keep the overlay optional.
3. [x] Capture and measure the result.
4. [x] Refine canopy, structure, controls and materials; capture and measure
   the revised fit. Owner art acceptance remains open.

## Acceptance and verification

- At 1280×720, capture ground, straight flight, banked flight, sun ahead and
  behind, and close-ups of the panel and both sidewalls. Review downscaled
  copies and compare with a period reference in the private report only.
- Compare like-for-like render telemetry with
  `python3 tools/check_render_perf.py --max-regression-pct 20 --baseline-dir "$scratch/round2/before" "$scratch/round2/revised/straight.log"`.
  Capture both sorties with `--disable-vsync --max-fps 0 --resolution 1280x720`,
  `--air-start --camera cockpit --no-hud --bandits 0 --wingmen 0 --telemetry --screenshot-delay 20`;
  use `--legacy-cockpit` only for the baseline.
- Run `tools/cockpit_smoke_test.sh spitfire-mk9`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Run `godot --headless --path game scenes/Main.tscn -- --takeoff-test` and
  verify the unchanged 686 m reference.

**Round 1, 2026-12-03:** Reviewed the ground, straight, bank, panel,
sun-ahead/behind, and raised-eye captures. The 1280×720 Normandy A/B run
measured **0.76 → 0.83 ms** median, **322 → 334** peak frame draws and
**269.6 → 275.0 MiB** texture memory. Absolute render budgets passed;
the **+9.21%** median exceeds the comparison tool's default 5% cap.
Spitfire and legacy Bf 109 cockpit smoke, two-client network smoke, 460 unit
tests, game build, licence check and the **686 m** takeoff passed.

**Round 2, 2026-12-03:** The matched 1280×720 Normandy benchmark measures
**0.76 → 0.88 ms** median (**+15.79%**, within the +20% budget),
**328 → 350** peak frame draws and **269.6 → 275.0 MiB** peak frame texture
memory. These are whole-frame counts, not cockpit-only resources. Absolute
render budgets, Spitfire cockpit smoke, 460 unit tests, game build, licence
check and the **686 m** takeoff passed. Reviewed all requested downscaled
views. The private CH 3349 comparison is an approximate match; the photographed
cockpit shows denser fittings and more tonal variation. The panel remains
usable in backlight, but fine ticks and placards are hard to read there.

## Risks and decisions

Restored aircraft may mix equipment from different marks. Record the chosen
fit and any discrepancies. Do not imply that pressure or other readings are
simulated if the required sensor data is absent.

The selected high-back LF IX has the Mk II reflector, not the later gyro sight.
The panel uses dynamic pressure for indicated MPH (no compressibility correction),
MSL feet without a pressure setting, and gauge boost relative to standard sea-level
pressure. The DI and compass use true heading; turn uses body yaw rate and the
slip ball approximates sideslip. Fuel is estimated for the nominal 37-gallon
lower tank from the simulator's single fuel store. Oil, fuel and brake pressure
are not simulated and their instruments are marked `INOP` rather than faking data.
The extra stand-alone fuel-pressure dial is an interpretive addition to the
warning lamp shown in A.P.1565 Part V fig. 1. Dial scales are authored
approximations, not calibration data.

Diffuse sky bounce is restricted to cockpit meshes; structural shadows still
come from the sun, and the dials do not emit light.

## Remaining work

1. Close the remaining gap to the Paris landmark art bar: improve equipment
   shapes and material variation, especially in the lower cockpit and in
   backlight. No dedicated raster normal atlas has been baked for this
   revision. Obtain owner sign-off before promoting this as the visual target.
   Orchestrator review (2026-12-03, round 2 merged): clearly better than round 1 and
   than the 2D overlay, but it still reads as a well-made game cockpit, not a photo.
   The next pass should be texture-led: a baked high-to-low normal/AO atlas for the
   panel, walls and fittings, painted wear and dirt from period photos as reference
   (not traced), placard text, and the lower-cockpit equipment. Also check the
   heart-shaped dial in the close panel view against AP 1565 (no Spitfire instrument
   has that outline).
   **Owner decision 2026-12-03:** the round-2 Spitfire cockpit "looks good" and is the
   accepted bar; apply the recipe to the Bf 109 G-6, Fw 190 A-8, P-51D, P-47D and Typhoon
   before any texture-led pass.
2. Bind actual pressure readings when the flight model exposes them.
3. Apply the recipe to the Bf 109 G-6 with Revi 16B and German units.

## Changelog

- 2026-12-03 — `f6453ec` — define scope, budgets and proof.
- 2026-12-03 — `6621ee9`, `9b5b0f0` — source and model the LF IX fit, bake AO and atlas; correct panel sightlines.
- 2026-12-03 — `eacedfb` — bind live telemetry, preserve legacy overlay and add daylight glazing and collimated reticle.
- 2026-12-03 — `52481e2` and review — lift shaded instruments with local diffuse bounce; record visual and render-cost results.
- 2026-12-03 — `7da1141`, `563da6e`, `1c1fe9e` — replace the canopy frame
  in hero view, remodel the canopy and interior, and close the cutaway skins.
- 2026-12-03 — round 2 review — record locked-GPU captures and the +15.79%
  matched frame-time result; leave art acceptance open.
