# Architecture Decision Records (ADRs)

Irreversible technical, architectural, and licensing decisions for Iron Skies.
Every ADR documents context, considered alternatives, and consequences.
When documents disagree, **ADR > SPEC > Wiki L2 > active spec > older plan**.

## Index

| ADR | Status | Date | Summary |
| --- | --- | --- | --- |
| [0001 — Engine and language](0001-engine-and-language.md) | Accepted | 2026-11-23 | Godot 4.7 engine with C# gameplay/world scripts and an engine-free flight model core. |
| [0002 — Flight model](0002-flight-model.md) | Accepted | 2026-11-23 | Custom deterministic 6-DOF simulation in C# with no physics engine coupling. |
| [0003 — Maps and persistence](0003-maps-and-persistence.md) | Accepted | 2026-11-23 | Data-driven theatres, SQLite mission/world persistence, and content-addressed storage. |
| [0004 — Networking](0004-networking.md) | Accepted | 2026-11-23 | Authoritative ENet dedicated server with client prediction and snapshot interpolation. |
| [0005 — Licensing and costs](0005-licensing-and-costs.md) | Accepted | 2026-11-23 | MIT code, open/free geodata only, zero mandatory runtime fees. |
| [0006 — Floating origin](0006-floating-origin.md) | Accepted | 2026-11-23 | Double-precision simulation with camera-relative floating-origin render rebasing (`RenderOrigin`). |
| [0007 — C# runtime](0007-csharp-runtime.md) | Accepted | 2026-11-23 | Strict zero-allocation step loop, fixed timestep, and bit-exact cross-platform math (`DeterministicMath`). |
| [0008 — Ortho imagery source](0008-ortho-imagery-source.md) | Accepted | 2026-11-27 | Copernicus/ESA Sentinel-2 quarterly cloudless mosaic (`S2MSI_L3__MCQ`) for streamed 120 m / 30 m ortho tiles. |
| [0009 — Aircraft visual review loop](0009-aircraft-visual-review-loop.md) | Accepted | 2026-11-28 | Acceptance by reimported in-game Aircraft Gallery snapshots against historical reference photos. |
| [0010 — Blueprint-driven aircraft](0010-blueprint-driven-aircraft.md) | Accepted | 2026-11-28 | Parametric lofting from public-domain 3-view blueprints gated by side/top IoU >= 0.93 and data-authored paint. |
| [0011 — World structures](0011-world-structures.md) | Accepted | 2026-11-28 | 1940s-filtered OSM buildings, instanced roof/facade kits, roads/rail/bridges streamed in 2 km cells and 8 km L2 blocks. |
| [0012 — Multi-engine propulsion](0012-multi-engine-propulsion.md) | Accepted | 2026-12-01 | Data-driven per-engine array layout supporting twin-, tri-, and four-engine aircraft, feathering, and failures. |
| [0013 — Content distribution](0013-content-distribution.md) | Accepted | 2026-12-01 | Generated terrain/structure/forest bundles distributed out-of-git as versioned GitHub Release `.tar.xz` packs. |
| [0014 — Round-Earth world](0014-round-earth-world.md) | Accepted (experimental `--globe`) | 2026-12-05 | WGS84 geodetic world, ECEF physics/combat frame (`GlobeFlight`), and geodetic terrain/imagery streaming. |
| [0015 — Open code, protected assets](0015-open-code-protected-assets.md) | Accepted | 2026-12-06 | MIT for code; all rights reserved (`LICENSE-ASSETS.md`) for project-original art and single-asset builder scripts. |
| [0016 — Destructible buildings sync](0016-destructible-buildings-sync.md) | Accepted | 2026-12-07 | Cell-versioned sparse destruction ledger with interest-paced server-to-client sync. |
| [0017 — Airframe damage and ground contact](0017-airframe-damage-and-ground-contact.md) | Accepted | 2026-12-09 | Simulation-owned component damage, structural failure, oleo law, surface materials, and realistic wheel/airframe ground contacts. |
| [0018 — Inertial translational integration](0018-inertial-translational-integration.md) | Accepted | 2026-12-10 | Inertial-frame translational velocity integration, graded C¹ runway decks, and survivable ground-contact vs fire separation. |
| [0019 — Weapons ballistics and payloads](0019-weapons-ballistics-and-payloads.md) | Accepted | 2026-12-13 | Quadratic projectile drag (`DeterministicMath`), data-driven `ammunition.json` belts, gun convergence, and unified fleet payload/*Rüstsatz* architecture. |
| [0020 — In-flight structural failure and damage model](0020-inflight-structural-failure-and-damage-model.md) | Accepted | 2026-12-13 | Extends ADR-0017 §2 with 32-part hierarchy, multi-layer `damage.json` hitboxes, 3-stage overspeed/flutter, combat-weakened over-G snapping, CoG/inertia shift, and `<= 45 B` net sync. |
| [0021 — Combat visuals, tracers and audio sync](0021-combat-visuals-tracers-and-audio-sync.md) | Accepted | 2026-12-13 | Screen-space clamped `tracer_streak.gdshader`, pyrotechnic burnout/*Glimmspur*/*Zerleger*, smoke ribbons, fleet muzzle FX, break-piece `Part_*`/`Stub_*` debris, and `<= 0.40 ms` GPU budget. |
| [0022 — Continental multi-runway airfields, mission-date availability & spatial indexing](0022-continental-multi-runway-airfields.md) | Accepted | 2026-12-13 | Full 1940–1945 3-tier continental airfield rollout (~1,030 fields incl. neutrals & post-war urbanized sites), `runways[]` v2 schema, `MissionDate` timespan filtering, `O(1)` CSR spatial index, and lazy `RunwayGradeProfile` caching. |
| [0023 — Segmented bridge/dam destruction, runtime reservoir restoration & flooding](0023-segmented-bridge-dam-destruction-and-flooding.md) | Accepted | 2026-12-14 | Deterministic cell-bridge IDs, `TypeStructSegmented` (`25`) Channel 2 sync, `dams.json` + DEM-contour reservoir restoration, `IWaterSurfaceProvider` bridge seating, and analytic `DamHydrology` valley flood waves. |
| [0024 — Realistic distant aircraft visibility and ground-contrast spotting](0024-realistic-aircraft-visibility-and-spotting.md) | Accepted | 2026-12-14 | Resolution/FOV-independent 3D oriented aspect silhouettes, analytical canopy/wing sun glint, extended low-AGL cruciform ground shadows, and `Off` / `Realistic` / `Enhanced` visibility modes (`0 B/frame`). |
| [0025 — Two-milestone ground photorealism pipeline](0025-ground-photorealism-pipeline.md) | Accepted | 2026-12-15 | Continuous aerial perspective from `1.2 km`, sky-filled shadow lift + `AgX` tonemapping, project-original PBR `Texture2DArray` atlases for buildings/roads, 3-octave + midground terrain detail, and wet/soft shorelines (Milestone A; Milestone B OSM splat clipmap & clutter deferred). |
| [0026 — Coastal smoothing, geology, satellite canopy & baked LOD imagery](0026-europe-coastal-canopy-and-baked-lod-imagery.md) | Accepted | 2026-12-15 | Smooth `30 m` coastal SDF mask, contour-aligned sea-shelf & clipped `.water` coasts, data-driven coastal cliff lithology (`coastal_cliffs.json`), ESA WorldCover + Copernicus TCD fused forests, and two-tier sun-neutral world-baked distant-LOD imagery (`30 m` continental + `8–10 m` urban `Texture2DArray`). |
| [0027 — Learned AI policy format (`ISPN`) & inference](0027-learned-ai-policy-inference-and-format.md) | Accepted | 2026-12-16 | Compact little-endian `ISPN` v1 binary policy container (`<= 2 MB`, FNV-1a verified, MIT), scalar IEEE 754 `double` + `DeterministicMath.Tanh` zero-alloc C# inference (`<= 20 µs`), shared 32-dim `PolicyObservationBuilder`, and opt-in `--learned-ai` bandit control. |
| [0028 — Modular Godot `.pck` world distribution](0028-modular-pck-world-distribution.md) | Accepted | 2026-12-19 | Runtime `ContentPackLoader` autoload mounting `<exe>/packs/*.pck`, thin `Minimal` Linux/Windows/Server base packages, shared `< 2 GiB` PCK v4 world packs (`world-pck-*` releases, `sim`/`visual` roles), and zero-dependency installers for GitHub Releases. |
