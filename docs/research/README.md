# Research Index

Design studies, data audits, and pre-spec feasibility reports. These documents inform
architectural decisions and future specs; active workstreams live in [`../specs/`](../specs/README.md).

| Topic | Path | Status | Summary |
| --- | --- | --- | --- |
| Aircraft photoreal exterior data | [`aircraft-photoreal/README.md`](aircraft-photoreal/README.md) | Complete (26/26 types) | Open-licence source audit (3D models, PD/CC0 blueprints, photos, markings) for photorealistic aircraft exteriors. |
| Take-off performance sources | [`takeoff-sources-2026-12.md`](takeoff-sources-2026-12.md) | Complete | Historical flight-manual take-off ground-roll sources for aircraft validation goldens. |
| Destructible buildings with online sync | [`destructible-buildings/README.md`](destructible-buildings/README.md) · [spec 0022](../specs/0022-destructible-buildings.md) | Complete, reviewed; owner decisions in spec 0022 | Architecture comparison, real-bundle density/wire measurements, bandwidth/CPU/memory budgets, and worker-sized draft spec for networked building destruction. |
| Cockpit head-tracking & TrackIR | [`head-tracking-trackir.md`](head-tracking-trackir.md) | Complete | Ecosystem & MIT licensing audit, OpenTrack UDP (`48 B`, `udp/4242`) & FreeTrack 2.0 `FTHeap` specs, 6-DOF cockpit envelope design on `CockpitLookModel`, and phased implementation roadmap. |
| Armoured windscreen refraction | [`armored-windscreen-refraction.md`](armored-windscreen-refraction.md) · [spec 0016](../specs/0016-photoreal-cockpits.md) | Complete, implemented | Snell's-law slab shift (zero deviation, 12–53 mm periscope lift, 0.3–1.5° extra over-the-nose view, 0.1 mrad at 200 m), sourced glass thickness table, measured `SubViewport` portal cost (+1.05 ms GPU) and the zero-cost eye-point compensation with interior counter-shift that shipped. |
| European summer aerial ground detail | [`europe-aerial-ground-detail.md`](europe-aerial-ground-detail.md) | Complete | Open-licence audit of 9 anonymous European orthophoto portals (7 rejected portals documented), 30-location `0.50–1.00 m/px` summer sample dataset across 19 regions/14 biomes, shader root-cause analysis, and two-tier Phase 2 ground-detail upgrade plan. |
| Volumetric 3D clouds & synchronized shadows | [`volumetric-3d-clouds.md`](volumetric-3d-clouds.md) | Complete | Root-cause diagnosis of flat grey sky + sparse billboard clouds, architecture comparison (`CompositorEffect` `PreTransparent` compute shader vs billboards/quads), synchronized 2D shadow map, above-cloud clear sky/visibility decoupling, performance budget, and phased Spec 0028 plan. |
