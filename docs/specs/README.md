# Specifications

This directory is the **living plan** for active work.

**Project goal:** a free, open-source, photorealistic WW2 combat flight simulator for
Linux and Windows, with single-player and authoritative multiplayer, engineering-grade
6-DOF flight dynamics, and persistent maps generated from real, openly licensed geodata.
The 4,000 km terrain workstream is complete:
[`0001-continental-terrain.md`](0001-continental-terrain.md) is **done**. The aircraft
art pass in [`0002-aircraft-art-pass.md`](0002-aircraft-art-pass.md) and the hero
aircraft pass in [`0003-hero-aircraft-pass.md`](0003-hero-aircraft-pass.md) are **done**.
The in-game aircraft gallery
([`0004-aircraft-gallery.md`](0004-aircraft-gallery.md)) is **done**; the follow-on
accuracy review is [`0005-aircraft-visual-differences.md`](0005-aircraft-visual-differences.md),
superseded by the measured approach in
[`0006-blueprint-driven-aircraft.md`](0006-blueprint-driven-aircraft.md) (ADR-0010).
The product goal and scope are
in [`../SPEC.md`](../SPEC.md); the milestone backlog is in
[`../ROADMAP.md`](../ROADMAP.md). A spec is not a design document: it records what is
being changed now, how it will be verified, and what remains.

Read [`../../AGENTS.md`](../../AGENTS.md) first for the workflow and rules.

## Convention

- **One spec per workstream.** File name: `NNNN-kebab-case.md`, numbers sequential.
  Never reuse a number; never overwrite a completed spec with a new workstream.
- **Status:** `proposed` (not started), `active` (in progress), `blocked` (waiting on a
  decision or external data), `done` (acceptance met), `superseded` (replaced by a newer
  spec; link it).
- **Length:** 1–3 pages. Link to architecture, ADRs, and plans instead of copying them.
- **Update in place** as work proceeds: checkboxes, status, changelog, remaining work.
  Do not create a new doc for each session or idea.
- **Every step is a commit and a push** on a feature branch; the spec lists the steps.
- **Completed specs remain** as history. New work gets the next number.
- **Older `docs/plan-*.md` files are implementation logs**, not current plans. Their
  headers point at the spec that superseded them.

## Template

```markdown
# NNNN — Title

**Status:** proposed | active | blocked | done | superseded by NNNN
**Updated:** YYYY-MM-DD
**Area:** terrain | flight-model | net | rendering | tools | docs

## Goal

What “done” means and why it matters. One short paragraph.

## Current state

What exists today, with paths and measured numbers.

## Requirements and constraints

Budgets, licences, compatibility, determinism, package size, performance.

## Plan

1. [ ] Step one — one commit.
2. [ ] Step two — one commit.
3. [ ] Step three — one commit.

## Acceptance and verification

Exact commands and expected output. Include the smoke tests that must stay green.

## Risks and decisions

Known trade-offs. Link ADRs. Record why alternatives were rejected.

## Remaining work

Ordered next steps for the next session. Keep this honest; it is the resume point.

## Changelog

- YYYY-MM-DD — commit — one line.
```

## Index

| Spec | Status | Area | Summary |
| --- | --- | --- | --- |
| [0001 — Continental terrain detail](0001-continental-terrain.md) | **done** | terrain | Full continental 120 m/30 m imagery — final completion 2,043 tiles / 281.8 MiB, 0 checker issues — plus async I/O, floating origin, streamed OSM, packaging, telemetry. |
| [0002 — Aircraft art pass](0002-aircraft-art-pass.md) | **done** | rendering, art, tools | Reference-locked silhouettes, PBR detail, cockpits, damage, authored LODs and the P-51D; the external human sign-off is the only open process item. |
| [0003 — Hero aircraft pass](0003-hero-aircraft-pass.md) | **done** | rendering, art | Per-aircraft geometry/detail pass against reference photos, LODs rebuilt; fleet re-verified at close (take-off 832 m, mission `landed=1`, net smoke test). |
| [0004 — Aircraft gallery](0004-aircraft-gallery.md) | **done** | rendering, tools, UI | In-game viewer for all aircraft, RMB orbit, predefined views, snapshots, chase-camera fixes; the capture script reimports GLBs first after the stale-import-cache lesson. |
| [0005 — Aircraft accuracy round 2](0005-aircraft-visual-differences.md) | **superseded by 0006** | rendering, art | Evidence-based difference list from the gallery snapshots; its primary-shape items are now handled by measured blueprint lofts. |
| [0006 — Blueprint-driven aircraft](0006-blueprint-driven-aircraft.md) | **done** | rendering, art, tools | All 26 flyable fleet aircraft upgraded to blueprint-scored 4K PBR exteriors (`aa2f303f`), data-authored paint schemes, and squadron codes/serials. |
| [0007 — Chase camera orbit](0007-chase-camera-orbit.md) | **done** | rendering, input | Rigid chase-camera orbit at a constant radius, centred on the aircraft CoG, with front views reachable and right-drag unbounded yaw. |
| [0008 — Export aero data](0008-export-aero-data.md) | **done** | packaging, flight-model data | The aircraft `aero.csv` tables are packed verbatim in exports instead of the CSV importer dropping them; the exported take-off is identical to the editor (832 m). |
| [0009 — World structures: Normandy slice](0009-world-structures-normandy.md) | **done** | terrain, rendering, tools, art | 1940s settlements, railways, bridges, dams and landmarks on `normandy-1944` (`2427c419`), instanced archetypes, engine-free obstacle queries, GC pause audit, and runtime network polish. |
| [0010 — World structures across Europe](0010-europe-structures.md) | **active** | tools, terrain, rendering, packaging | Tier A/B continental regions built across Europe (`R01–R33`); ongoing landmark model polish waves. Recipes in [`../structures-playbook.md`](../structures-playbook.md). |
| [0011 — Aircraft roster](0011-aircraft-roster.md) | **active** | flight-model, rendering, art, tools | Waves 1 & 2 (all 26 flyable types + 3D hero cockpits + 4K PBR exteriors) shipped; Wave 3 (12 Eastern Front & Mediterranean types) and Tier C statics remain. |
| [0013 — Formation AI and bomber stream](0013-formation-ai.md) | **done** | flight-model (AI) | System S4 of spec 0011: combat box and bomber stream, station keeping, succession, headless formation test; per-aircraft tuning lives in `formations.json` type profiles. |
| [0012 — Flight-model realism pass](0012-flight-model-realism.md) | **done** | flight-model | Wind/Dryden turbulence, adverse yaw, propeller gyroscopics, fuel-dependent inertia, propwash/ground effect, weapon recoil, 2-D aero tables, two-speed superchargers and η(J). |
| [0014 — Water and rivers](0014-water-and-rivers.md) | **done** | terrain, rendering, tools, packaging | Connected, bank-bounded regional waterway packs, 40–60 km `--globe` cockpit continuity, 0 seam mismatches across all 5 corridors, and coastal surf/whitecap/wake polish. |
| [0015 — View range grows with altitude](0015-view-range.md) | **active** | terrain, rendering, streaming | Camera-centred far terrain sampled from the real height stack, altitude-dependent range and aerial perspective; round 2 acceptance 2026-12-05 (24 matched pairs, gates pass). |
| [0016 — Photorealistic cockpits](0016-photoreal-cockpits.md) | **active** | aircraft art, rendering, tools | Repeatable tier-A cockpit pipeline; all 26/26 fleet hero cockpits + fleet cockpit life/FX/soundscape/prop blur shipped. |
| [0017 — Vegetation: real forests](0017-vegetation-forests.md) | **active** | terrain, rendering, tools, packaging | Forest data from the pinned OSM extracts for every region, three-tier instanced rendering (near meshes, mid billboards, far canopy), seasonal foliage/wind, night shadows and canopy-aware crash. |
| [0018 — Pause menus and Back navigation](0018-pause-and-back-navigation.md) | **done** | UI, input, multiplayer | Deterministic single-player pause, non-pausing multiplayer menu and a consistent Back/Escape screen graph. |
| [0019 — Aileron and rudder trim](0019-all-axis-trim.md) | **done** | flight-model, input, net, UI | Historically fitted aileron/rudder trim with data-gated simulation, versioned replay/net carriage and bindings. |
| [0020 — Engine sound](0020-engine-sound.md) | **done** | audio, aircraft data, tools | Physics-driven player engine audio and fleet-wide procedural showcase soundscape (`b6389cad`). |

| [0021 — Round-Earth world](0021-round-earth-world.md) | **done** | world, terrain, simulation boundary | WGS84 geodesy, geodetic terrain/imagery pages, ECEF flight/combat/replay/MP `--globe` pipeline shipped across Europe & North Africa. |
| [0022 — Destructible buildings](0022-destructible-buildings.md) | **done** | world, combat, net, rendering | Any building destructible by bombs and rockets (Phases 1–6 complete); sparse per-cell state, interest-paced online sync (`<= 4 KB/s` destruction, `<= 32 KB/s` combined 64-client), L0/L1/L2/landmark ruins + smoke/fire FX, single-player + `--globe`, session-only (owner decisions 2026-12-07). |
| [0023 — Advanced flight characteristics and stability](0023-flight-handling-and-stability.md) | **done** | flight-model, aircraft data, input, net, docs | Hands-off cruise stability & asymmetric rigging, MIL-F-8785C Level 1 hard-turn damping, high-speed control stiffening, stall/spin refinement, and landing/ground-handling mastery across all 26 aircraft (`FleetEnvelopeTests` 184/184). |
| [0024 — Regional variable weather and continental weather maps](0024-regional-variable-weather.md) | **done** | atmosphere, weather, UI, net, rendering, audio, packaging | Continental European weather maps (wind, clouds, thunderstorms, fog, rain, snowstorms) from drop-in external preset files without rebuilding, single-mission preset selector, and authoritative online client/server sync. |
| [0025 — North Africa theatre expansion](0025-north-africa-theatre.md) | **done** | world, terrain, atmosphere, starts, tools, docs | Expanded `--globe` coverage across Morocco/Algeria/Tunisia/Libya/Egypt (`25°–37.5° N`, `10° W–35° E`): `22` city starts + `8` runway airfields (`desert-alg`), `desert-clear` & `khamsin-dust` weather, `26°–32° N` geodetic DEM & S2GM detail tiles, `4` Africa OSM structure bundles (`133,634` cells), `6` authored colour-only PBR landmarks, and `water-north-africa-1944` (`10,363` OSM water tiles, 1944 dam/canal filters, `0` seams); optional Atlas `50 m` patches and forests remain future polish. |
| [0026 — OpenTrack 6-DOF head tracking](0026-opentrack-head-tracking.md) | **done** | flight-model, input, rendering, ui, tools, docs | Clean-room OpenTrack UDP (`127.0.0.1:4242`, 48-byte `double[6]`) 6-DOF head tracking with per-aircraft `CockpitHeadBox` canopy clamping, zero-alloc seq-lock receiver, Settings/HOTAS/hotkey integration (`F8` toggle, `Kp5`/`Home` recenter), SP/MP cockpit camera support, and synthetic UDP verification. |

| [0027 — Airframe damage and ground contact](0027-airframe-damage-and-ground-contact.md) | **active** (Phases 1–4 implemented; Battle Damage §2 in [0034](0034-combat-simulation-and-structural-damage.md); fleet data/recalibration remain) | flight-model, combat, net, aircraft data | [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md) rollout: component damage with separation and structural limits, plus airframe ground contacts, gear failure, wheel modes and surface materials. Phase 1: ground-contact baseline, single multiplayer health authority, fixed gear as data, crash cause. Step 10: landing physics root causes ([ADR-0018](../adr/0018-inertial-translational-integration.md) inertial translational integration, graded runway deck, survivable-contact fire decoupling). Phases 3–4: `GearOleoSpec`, `WheelMode` + `Controls.TailwheelLock`, gear hydraulics/downlock failure, `ISurfaceMaterialQuery` / `SurfaceMaterialTable`, and controlled water ditching (`CrashCause.Water`). |
| [0028 — True 3D volumetric clouds and synchronized ground shadows](0028-volumetric-3d-clouds.md) | **done** | atmosphere, weather, rendering, flight-model, packaging | Godot 4.7 `CompositorEffect` (`PreTransparent`) spherical-shell compute volumetric clouds, startup GPU noise LUTs, sliding `400×400 km` regional weather field, sky/visibility decoupling, synchronized `512×512` R8 2D `CloudShadowMap` across terrain/sea/rivers/airfields/structures/forests, and in-cloud canopy mist (Phases 1–4 complete; Option C). |
| [0029 — Rendering frame pacing, async landmarks & material consolidation](0029-rendering-frame-pacing.md) | **done** | rendering, streaming, world, tools | Split `FarTerrainLod` into per-ring `4 * step` snapped meshes committed off-worker (`far max 1.73–2.61 ms`), streamed `.glb` landmarks and terrain warmup asynchronously (`structures max 2.28–2.43 ms`), and consolidated all `297` landmark GLBs (`7,712 → 451` materials, `645.32 → 928.27 MiB`) onto `<= 2` surfaces and `4` prewarmed `ShaderMaterial`s. |
| [0030 — Megacity frame pacing](0030-megacity-frame-pacing.md) | **done** | rendering, streaming, world, flight-model | Tightened structure visibility ranges to shader fade bands, enabled `cull_back` on canonicalized closed kit buildings, simplified flat draped roads (`structTrisNetwork 4.09M → 3.26M`, `structMb 967.6 → 848.9 MB`), double-buffered `FarTerrainLod` ring meshes, budgeted `WaterwayStreamer` (`water max 0.00 ms`), and wired `StructureDetailScale`. |
| [0031 — London High-preset GPU throughput & zero scene-graph hitches](0031-london-high-fps-and-zero-hitches.md) | **done** | rendering, streaming, world, flight-model | Staggered terrain evictions, raised `RenderOrigin` to `16 km`, set `GIMode.Disabled` across all world meshes, disabled `High` SDFGI & lowland chunk shadows, split L2 blocks into `2×2` quadrants, budgeted `ForestStreamer` (`22.91 → 2.19 ms`), and pooled structure scratch lists (`render-gpu max 14.52 → 6.50 ms`, Forward draws `729–903`, Sideways `frame p99 6.71 ms`). |
| [0032 — Zero periodic stalls, Early-Z opaque shaders & zero-GC frame pacing](0032-zero-stalls-and-earlyz-gpu.md) | **done** | rendering, streaming, world, flight-model | Async background `StructureObstacleField` prewarm (`0` periodic 2 km stalls across 60 s), `GeodeticImagery` worker `Rgba8` + staged uploads, `TerrainWorld` chunk pooling, 30 m async prefetch, direct L2 quadrant emission (`8.99 → 2.37 ms`), Early-Z no-discard shaders, canonical `cull_back` CW winding, and CPU pre-linearized palettes (`11/11` gates, `2,629` unit tests). |
| [0033 — ForestStreamer GC burst elimination & London Forward+ GPU throughput](0033-forest-gc-and-megacity-gpu.md) | **done** | rendering, streaming, world, flight-model | Flattened `ForestPolygon` value structs, pooled `DecodeFromGzipStream` & `RasterizeCanopy` LOH buffers, moved forest I/O off-thread, pooled `StructureStreamer` focus/unload scratch, added Early-Z `structure_block_opaque.gdshader`, pre-linearized shader constants, and tightened `High` shadow cascade distance & split blending (`render-gpu p50` `5.684 → 3.502 ms` Forward, `5.223 → 3.044 ms` Sideways, `280.6 FPS`). |
| [0034 — Combat simulation, ballistics, payloads & in-flight structural damage](0034-combat-simulation-and-structural-damage.md) | **active** (Phases 1–5 + Phase 6 debris runtime complete) | flight-model, combat, net, rendering, aircraft data | Combat research archive, 24 stores & fleet `loadouts.json`, `ammunition.json` belts & quadratic drag ([ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md)), 32-part OBB damage + 26-aircraft structural limits + `TypeAirframeDamage` sync ([ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md)), calibrated tracer/smoke/airburst/debris visuals ([ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md)). |
| [0035 — Historical WW2 Military Airfields (1940–1945) Across the Continental Map](0035-ww2-military-airfields-1940-1945.md) | **done** | world, terrain, rendering, art, tools, ui, docs | Pan-map 1940–1945 military airfields (~1,030 tiered airfields across 12 macro-regions & 12 architectural/surface profiles), multi-runway geometry, 8 `airfield.gdshader` surfaces, `O(1)` spatial index, lazy `RunwayGradeProfile`, automated DEM/water/OSM QA (`check_airfields.py`), and Launcher/Kneeboard unification. |
| [0036 — Learned AI pilots](0036-learned-ai-pilots.md) | **active** (steps 1–5 done) | flight-model (AI), tools, net | Small RL/imitation-learned policies (not an LLM) flying the real flight/damage model via `Controls` with a human-like perception layer (`PilotPerception` default on for bandits, `--no-ai-senses` opt-out); steps 2d–2f added sun glare, `CloudSlabLineOfSight`, and per-aircraft `perception` blocks; step 3 shipped batched `TrainingEnv` (`46.7k decisions/s`) & Python wrapper; steps 4–5 ([ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md)) added pure-NumPy BC+PPO (`fighter_v1.ispn`, `34.0 KB`), zero-alloc `PolicyNetwork`/`LearnedPilot` (`8.2 µs/decision`), and opt-in `--learned-ai`. |
| [0037 — Temporal anti-aliasing experiment](0037-temporal-aa-experiment.md) | **done** | rendering, tools, UI | Measured MSAA/FXAA/SMAA/TAA/FSR2 on identical fixed-timestep London flights against a supersampled reference (`tools/aa_experiment.sh`): Godot TAA rejected (`sharp 0.45–0.63`), FSR2 native best at 1600×900 but breaks for `~100 ms` on each 16 km origin rebase and costs `+45 %` at 4K. Shipped: `High` defaults to MSAA 4× (`+0.62 ms`), plus a persisted Anti-aliasing setting (Automatic/Off/FXAA/SMAA/MSAA 2×/4×, experimental TAA/FSR 2). |
| [0038 — Cockpit frame pacing](0038-cockpit-frame-pacing.md) | **done** | rendering, simulation boundary, input, settings, tools | Owner-reported cockpit sideways stutter measured in the owner's configuration (`Ultra`, near-4K, 160 Hz, Spitfire cockpit, OpenTrack). Merged 2026-12-14: pacing harness, render-time poses, mirror skipped off screen, airfields built in slices, head tracking sampled at render time, frame-clock policy, VSync/frame-cap settings, and `Ultra` GPU savings. |
| [0039 — Tier 1 god-class refactoring & file-size gate](0039-god-class-refactoring.md) | **done** | codebase, tools, rendering | Decomposed all 7 Tier 1 C# mega-monoliths (`Main.cs`, `StructureStreamer.cs`, `Launcher.cs`, `AircraftVisual.cs`, `LandmarkKit.cs`, `MultiplayerMain.cs`, `TerrainWorld.cs`) into zero-alloc `<= 919`-line modules (`39` Tier 2 files remain ratcheted) and enforced a `1,200`-line hard gate (`sizes`) in `tools/run_gates.sh`. |
| [0040 — Destructible bridges, dams, reservoir restoration & flooding](0040-destructible-bridges-dams-and-flooding.md) | **done** | world, combat, net, rendering, tools | Multi-section bridge/dam damage (`<= 8` spans/bays, pier cascade, hydrostatic breach amplification), water-clearance bridge seating fixes, DEM-contour 1944 reservoir restoration (`barrage-de-vezins`, `barrage-de-la-roche-qui-boit`), and deterministic breach waterfall + downstream valley flood waves ([ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md)). |
| [0041 — Realistic distant aircraft visibility & ground-contrast spotting](0041-realistic-aircraft-visibility-and-spotting.md) | **done** | rendering, flight-model, ui, net | Resolution/FOV-independent 3D oriented far silhouettes, analytical canopy/airframe sun glint, extended low-AGL ground shadows, and `Off`/`Realistic`/`Enhanced` visibility modes ([ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md)). |
| [0042 — Turning-fight stutter over cities and the .NET runtime verdict](0042-turn-fight-stutter-and-runtime-verdict.md) | **done** | simulation boundary, rendering, runtime, world streaming, tools | Owner confirmation flights (`20261214-231257`/`231416`, `120–125 fps`, `0` bursts, `0` obstacle loads) verified `S0–S5/S4b` (`phys_vis_ms=0.000`, `743.8 B/f` alloc gate, `0 B/f` sim/combat/HUD, `0.111–0.125 ms/tick`, ADR-0007 `<= 6 ms` Gen1 ceiling); remaining zoomed jitter isolated to external OpenTrack `neuralnet` webcam cadence (`F8`). |
| [0043 — Ground photorealism Milestone A](0043-ground-photorealism-milestone-a.md) | **done** | rendering, atmosphere, terrain, structures, textures, tools | Continuous aerial perspective (`AtmosphericFogModel`), sky-filled shadow lift + `AgX` tonemapping across `Medium`+, project-original PBR building/road `Texture2DArray` atlases (`8` + `4` slices) with Early-Z organic road verges, 3-octave + midground terrain detail, and wet/soft shorelines ([ADR-0025](../adr/0025-ground-photorealism-pipeline.md)). |
| [0044 — Ground photorealism Milestone B1](0044-ground-photorealism-milestone-b1.md) | **done** | rendering, terrain, weather, vegetation, tools | Foliage normal/SSS translucency, organic *bocage* hedgerows & mixed avenues, weather-reactive ground/roads/roofs/trees, and zero-alloc `< 270 m AGL` 3D ground clutter ring ([ADR-0025](../adr/0025-ground-photorealism-pipeline.md)). |
| [0045 — Ground photorealism Milestone B2](0045-ground-photorealism-milestone-b2.md) | **done** | rendering, terrain, structures, textures, tools | Worker-rasterized `512×512` structure/road/urban ground mask pages (`TerrainGroundMaskCache`), 2 urban PBR ground slices, Sentinel-2 ghost suppression, building contact-AO aprons, and world-locked per-parcel rotated furrows ([ADR-0025](../adr/0025-ground-photorealism-pipeline.md)). |
| [0046 — Ground photorealism Milestone C1](0046-ground-photorealism-milestone-c1.md) | **done** | rendering, airfields, structures, water, weather | Seamless airfield shoulder blending, large-roof weathering & skylight relief, Beer-Lambert river depth & patchy shorelines, and softened rain streaks + grass clutter variety ([ADR-0025](../adr/0025-ground-photorealism-pipeline.md)). |
| [0047 — Ground photorealism Milestone C2](0047-ground-photorealism-milestone-c2.md) | **done** | rendering, terrain, airfields, tools | Edge-sharpened rural agricultural field margins with regional Sentinel-2 `macro_tint` and optional `2–4 m/px` open-portal airfield ortho pack builder/loader ([ADR-0025](../adr/0025-ground-photorealism-pipeline.md)). |
| [0048 — SE England pilot: coastlines, sea & cliffs](0048-southern-england-coastlines-sea-and-cliffs.md) | **done** | terrain, rendering, water, tools | Polder-only `WaterMaskLoader` sea discard, near-chunk curvature parity (`10.5..18.5 km`), contour-aligned coastal quads, `<= 300 m` SE `.water` refinement, offshore spike clamp, and White Cliffs of Dover chalk lithology ([ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md)). |
| [0049 — SE England pilot: satellite-fused forests](0049-southern-england-satellite-fused-forests.md) | **done** | vegetation, terrain, tools, docs | Fused ESA WorldCover `10 m` (`CC BY 4.0`) + optional HRL TCD `10 m` with OSM woods/orchards/scrub/tree-rows (`canopy_fusion.py`), raising SE England woodland `16.00% -> 22.40%` (`ISF1` compatible). |
| [0050 — SE England pilot: baked distant-LOD imagery & gate](0050-southern-england-baked-lod-imagery-pilot.md) | **done** | terrain, rendering, structures, tools | `--ortho-capture` calibration + `build_baked_lod_ortho.py` sun-neutral Tier 1 (`30 m`) & Tier 2 (`8 km` urban `5×5` `DXT1` `Texture2DArray`, `ΔE76 = 1.65 / 2.78`), plus SE evaluation pack awaiting owner go/no-go. |
| [0051 — Europe rollout Wave 1: West & Channel](0051-europe-rollout-wave1-west-and-channel.md) | **done** | terrain, water, vegetation, tools, packaging | Rolled out smooth `<= 300 m` water packs (14 packs), 4-lithology coastal cliff corridors (19 corridors), ESA WorldCover-fused forests (`13.47M` polys), and baked Tier 1 (`330` flat / `629` geo) + Tier 2 (`5,817` `8 km` urban blocks, `814.1 MiB`) across Britain, Ireland, France, and the Low Countries. |
| [0052 — Europe rollout Wave 2: Central, Alps & Nordic](0052-europe-rollout-wave2-central-alpine-nordic.md) | **done** | terrain, water, vegetation, tools, packaging | Roll out Baltic chalk (`Rügen`/`Møns Klint`) & fjord cliffs, clipped coastal `.water`, boreal/central fused forests, and baked LOD imagery across Germany, Alps, Czechia, Poland, Denmark, Norway, and Finland. |
| [0053 — Europe rollout Wave 3: Med, East & packaging](0053-europe-rollout-wave3-mediterranean-east-and-packaging.md) | **done** | terrain, water, vegetation, tools, packaging | Roll out Mediterranean limestone cliffs, Eastern/Med fused forests, `--globe` `rgb3600` parity, full continental QA, and ADR-0013 `.tar.xz` packaging within `~10 GiB`. |
| [0054 — Train bombing, open bomb bay & 40-video promo set](0054-train-bombing-bombbay-and-promo-set.md) | **active** | flight-model, rendering, camera, tools, docs | Historical WW2 intervalometer `ReleaseMode.Train`, open bomb-bay visuals + camera, deterministic cockpit look-around/fixation modes, and 40 curated 1080p60 promo clips. |
| [0055 — Cockpit reference corrections](0055-cockpit-reference-corrections.md) | **complete** | aircraft art, rendering, tools, docs | Source-backed cockpit fixes from the 26-aircraft reference study, one cockpit per merge: ranges, missing instruments/warning lights, sight marks, panel layouts; first up Bf 109 K-4, Ar 234 B-2, Ju 52/3m, Spitfire Mk XIV, Tempest V, P-47D-25. |
| [0056 — Cockpit geometry & visual accuracy](0056-cockpit-geometry-and-visual-accuracy.md) | **complete** | aircraft art, rendering, tools, docs | Fleet-wide 26-aircraft cockpit geometry, windscreen, framing, panel, gunsight, yoke, material, and gate-hardening rework (`P0`–`P3`) across Waves 0–4: `26/26` pass `--strict-controls`, `--all` optics (`W 0°/-2° = 1.000`), and cockpit smoke tests. |
| [0057 — Realistic bomb explosions, shockwaves, debris, plumes & secondary fires](0057-realistic-bomb-explosions.md) | **done** | rendering, combat, flight-model, net, audio, docs | Real-world Hopkinson–Cranz multi-stage bomb detonations: actinic flash, Mach-stem scour & Wilson cloud, ballistic debris with trailing dust whips, toroidal smoke plumes, water columns, surface craters, and delayed flammability-gated secondary fires across bomb sizes, warhead/filler types, and target mediums. |
| [0058 — Realistic shimmer-free multi-genus clouds & synoptic forecast weather maps](0058-realistic-clouds-and-synoptic-weather-maps.md) | **done** | atmosphere, weather, rendering, UI, tools, docs | Zero transparent ground/river cloud bleed-through, NASA GIBS/ERA5/Natural Earth meteorological pattern grounding, anti-shimmering WMO multi-genus 3D clouds, rotating spiraling synoptic cyclones/fronts, and forecast-grade continental weather maps (isobars, fronts, streamlines). |
| [0059 — Realistic bomb blast-shock acoustics](0059-realistic-bomb-blast-acoustics.md) | **done** | audio | Eliminated white-noise bomb hiss with a `44.1 kHz` zero-alloc Friedlander shock-first DSP engine, `-24 dB/oct` rolling atmospheric thunder, yield/distance/medium differentiation, physical 2-pole canopy low-pass barrier, and `"Weapons"` bus routing (`+42.3 dB` early / `+68.8 dB` tail low-vs-hiss improvement). |
| [0060 — Multilingual European localization and structured ATC/radio comms](0060-multilingual-european-localization-and-atc-comms.md) | **done** | UI, flight-model, audio, localization, tools | 29 European WW2 JSON locales (`707` keys each, `1.14 MiB`), `NotoSans-Regular.ttf` OFL fallback (`607 KiB`, Latin-Ext/Cyrillic/Greek), BCP-47/legacy alias resolution, independent persisted `RadioLanguage` (`"auto"` default), engine-free `RadioCommsModel` (`31` events) + `RadioCommsService`, full dialog localization, and `tools/check_locales.py` parity/glyph gate. |
| [0061 — WW2 bombing systems, sights, crew & procedural ordnance](0061-ww2-bombing-systems-sights-crew-and-ordnance.md) | **done** | flight-model, combat, cameras, UI, rendering, aircraft data, net, localization | End-to-end WW2 bombing across all 27 aircraft: wind-aware free-fall, selectable fuzes, water-skip ricochet, 11 animated/drag-coupled bays + interlock (`>= 0.90`), `ju88-a4` dive brakes & *Sturzflugautomatik*, `BombsightModel` (`0.250 m` @ `6 km`) + PD `BombingAutopilot`, 7 period optical reticles, 39 stores (27 preserved + 12 new WW2 IDs), procedural PBR ordnance + persistent racks, `56/56` HOTAS parity, `TypeInputBombing = 30` (`MultiplayerMain.Bombing.cs`), `29×765` locales, `3,120` unit tests, `4/4` `--bombing-test`, `3/3` `--strike-test`, `33/33` GPU QA shots ([ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)); full 13-check `run_gates.sh` runs on merged `main`. |
| [0062 — Connected continental railway network](0062-continental-railway-network.md) | **active** | world, terrain, structures, tools, combat, net, packaging | Zero-rebuild `ISRN` v1 graph, `ADR-0023` bridge-collapse coupling, sparse `250 m` cuts, A* routing & `TypeRailCut = 31` Ch2 sync ([ADR-0032](../adr/0032-continental-railway-network.md)); Wave 2 SP/MP runtime wired (`--living-world-test` pass); continental PBF baking & GPU QA remain. |
| [0063 — Destructible ground vehicles and articulated trains](0063-destructible-ground-vehicles-and-trains.md) | **active** | vehicles, combat, world, rendering, net, art | Data-driven road/rail catalogs, `10/30 Hz` kinematics, analytic derailment, directional RHA damage, `MultiMeshInstance3D` renderers & Ch3 sync ([ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md)); Wave 2 SP/MP runtime wired; GPU QA remains. |
| [0064 — Destructible maritime vessels and submarines](0064-destructible-maritime-vessels-and-submarines.md) | **active** | vehicles, maritime, combat, water, rendering, net, art | 16-archetype catalog, `INavigableWaterQuery` draft/depth gating (`>= 20 m`), flooding/sinking, underwater shocks, `25–45 s` crash-dive, renderer & Ch3 sync ([ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md)); Wave 2 SP/MP runtime wired (incl. `-rollRad` fix); GPU QA remains. |
| [0065 — Destructible integrated AAA, radars and searchlights](0065-destructible-integrated-aaa-and-radars.md) | **active** | combat, ai, world, rendering, audio, net | Degradable sensor-to-shooter air defence (23 catalog entries), ballistic lead solver, sensor-scaled dispersion, crew suppression & `AaaNetProtocol` (`32`/`33`) ([ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md)); Wave 2 SP/MP runtime wired (`--no-aaa`); GPU QA remains. |
| [0066 — Strategic property buildings and hazard destruction](0066-strategic-property-buildings-and-hazard-destruction.md) | **active** | world, structures, combat, rendering, audio, net | Zero-rebuild hazard/facility/`ISSP` v1 overlay (12 profiles), `StrategicHazardResolver` (`MaxCascadeDepth = 4`), `40 km` plumes & `HazardNetProtocol` (`39`/`40`) ([ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md)); Wave 2 SP/MP runtime wired; GPU QA remains. |
| [0067 — Realistic AI tactical flight formations](0067-realistic-ai-tactical-flight-formations.md) | **active** | flight-model (AI), combat, net, audio/comms | Backward-compatible `formations.json` v2 doctrine tree, zero-alloc tactical state machine, seeded human variance, `RadioCommsModel` events & zero new Ch1 wire types ([ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md)); Wave 2 SP runtime wired (`SetFlakThreat` & radio). |
| [0068 — Real-time multi-domain AI traffic director](0068-realtime-multi-domain-ai-traffic.md) | **active** | world, ai, vehicles, maritime, net, performance, tools | Three-tier continental traffic (`Tier 2/1/0`), density pools, `ISRD` v1 / `ISML` v1 + `frontlines.json`, 4-channel ENet Ch3 `EntityNetProtocol` (`34..38`, `<= 6 KB/s`) ([ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)); Wave 2 SP/MP/UI/29-locale wired; real PBF `build_road_network.py` & GPU QA remain. |

Next number: `0069`.
