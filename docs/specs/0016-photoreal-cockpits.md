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
2. [ ] **In progress:** Bind the live panel, keep the overlay optional, and review daylight glazing.
3. [ ] Capture and measure the result; consider Bf 109 G-6 after Spitfire acceptance.

## Acceptance and verification

- At 1280×720, capture ground, straight flight, banked flight, sun ahead and
  behind, and close panel views. Review downscaled copies and compare with a
  period reference in the private report only.
- Compare like-for-like render telemetry before and after with
  `python3 tools/check_render_perf.py`.
- Run `tools/cockpit_smoke_test.sh spitfire-mk9`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Run `godot --headless --path game scenes/Main.tscn -- --takeoff-test` and
  verify the unchanged 686 m reference.

## Risks and decisions

Restored aircraft may mix equipment from different marks. Record the chosen
fit and any discrepancies. Do not imply that pressure or other readings are
simulated if the required sensor data is absent.

## Remaining work

Establish the Spitfire reference fit and measured baseline, then build and
review the model and panel before extending the process to another type.

## Changelog

- 2026-12-03 — `f6453ec` — define scope, budgets and proof.
- 2026-12-03 — cockpit art — source the LF Mk IX fit and ship original cockpit geometry and atlas.
