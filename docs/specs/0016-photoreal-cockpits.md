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
separate hero GLB (39,203 triangles, 32 base-pass surfaces) with a 2K atlas
and short-range contact AO baked into UV2. See the [recipe](../aircraft-playbook.md#hero-cockpit)
and [sources](../art/aircraft-references.md#hero-cockpit-spec-0016).

`AircraftVisual` loads that asset on entry to cockpit view. `SpitfireCockpit`
binds the instruments, glass and reflector. Single player accepts
`--cockpit-overlay` to restore the overlay and `--legacy-cockpit` for A/B review.
Other aircraft use their existing interiors and overlays.

## Requirements and constraints

- Keep the Blender eye at `(0, -0.05, +0.72)` m and retain the canopy and
  interior node contract. Select detailed interiors only in cockpit view.
- Author geometry and PBR textures from scratch. Use the type's pilot's notes
  and dated photos for layout, never as texture inputs or shipped images.
- Target at most 60,000 triangles, 32 MiB resident textures and 80 draws for
  the cockpit, with a 2K–4K material atlas. Report measured cost.
- Drive the panel from existing simulation outputs. Do not change the flight
  model or aircraft data. Preserve the overlay for non-hero types.

## Plan

1. [x] Document the recipe and author the Spitfire interior.
2. [x] Bind the live panel and keep the overlay optional.
3. [ ] **In progress:** Capture and measure the result; consider Bf 109 G-6 after Spitfire acceptance.

## Acceptance and verification

- At 1280×720, capture ground, straight flight, banked flight, sun ahead and
  behind, and close panel views. Review downscaled copies and compare with a
  period reference in the private report only.
- Compare like-for-like render telemetry with
  `python3 tools/check_render_perf.py --baseline-dir "$scratch/final/before" "$scratch/final/after/straight.log"`.
  Capture both sorties with `--disable-vsync --max-fps 0 --resolution 1280x720`,
  `--air-start --camera cockpit --no-hud --bandits 0 --wingmen 0 --telemetry --screenshot-delay 20`;
  use `--legacy-cockpit` only for the baseline.
- Run `tools/cockpit_smoke_test.sh spitfire-mk9`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Run `godot --headless --path game scenes/Main.tscn -- --takeoff-test` and
  verify the unchanged 686 m reference.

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

## Remaining work

Complete visual and performance review before applying the recipe to a Bf 109 G-6.
Bind real pressure readings when the flight model exposes them.

## Changelog

- 2026-12-03 — `f6453ec` — define scope, budgets and proof.
- 2026-12-03 — `6621ee9`, `9b5b0f0` — source and model the LF IX fit, bake AO and atlas; correct panel sightlines.
- 2026-12-03 — cockpit runtime — bind live telemetry; preserve legacy overlay and add collimated glazing.
