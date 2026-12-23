# 0078 — Aerial building detail and regional architectural kits

**Status:** active
**Updated:** 2026-12-23
**Area:** structures, art, rendering, tools

> **Related:** [ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md),
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P3,
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md),
> [structures playbook](../structures-playbook.md),
> [spec 0009](0009-world-structures-normandy.md), [spec 0010](0010-europe-structures.md),
> [spec 0022](0022-destructible-buildings.md).

## Goal

Ordinary buildings across all 49 Europe and North Africa regions read cleanly and authentically
from flight-sim altitudes (`100–4,000 m` AGL) without rebuilding continental `.pck` packs or
over-engineering street-level micro-geometry: metric roof overhangs/parapets, rooftop chimneys,
dormers, party walls, and industrial monitors inside `1.6 km`, true pitched/parapeted extruded
courtyard roofs, coherent terraces and multi-part buildings, calibrated regional PBR materials,
and depth-cued reflective aerial facades.

## Current state

- Live `HEAD` baseline captured (`docs/media/structures/building-detail-baseline-2026-12-23.jpg`):
  - `StructureKit.cs` builds `10–22` triangle flush unit boxes shared identically from `0–6 km`.
  - `StructureStreamer.MeshBuild.cs` extrudes all non-box footprints (`10.9–12.7 %` of urban
    footprint area in Normandy, Prague, and Paris) as dead-flat horizontal slabs with forced
    slate/zinc roofs.
  - `structure_common.gdshaderinc` stamps unsnapped flat window dots, clips panes at corners,
    leaves gable triangles blank, guesses PBR texture slices via RGB ratios, and tiles brick at
    `42 × 21 cm`.
  - Neighbouring terraced houses and multi-part OBBs (`id >> 3`) hash palette variants
    independently, creating checkerboard rows and colliding roof wedges.

## Requirements and constraints

- **Zero `.pck` rebuilds:** `StructureCell.FormatVersion = 2`, stable record IDs, obstacle queries,
  and destruction sync/animation (ADR-0016/0042) remain 100 % backward-compatible.
- **Flight-sim detail discipline:** zero 3D street-level micro-geometry (no 3D window frames, doors,
  railings, downpipes, or bespoke generic GLBs); L0a rooftop furniture and detailed meshes stay
  strictly within `<= 1.6 km` (`<= 1.0 km` `Medium`, off `Low`).
- **Performance & memory budgets:**
  - London sideways `High` GPU delta `<= +0.6 ms` (Early-Z `0 discard` on opaque passes).
  - Main-thread streaming `<= 1.8 ms` mean / `<= 4.0 ms` max; `0 B/frame` steady-state heap alloc
    (`--only alloc`, `0` GCs); `structGeoms <= 900`, `structTris <= 6,000,000`.
  - All C# and Python files obey the `<= 1,200`-line file-size gate (`tools/check_file_sizes.py`).
- **Licensing (ADR-0015):** new procedural/authored PBR textures in `game/assets/structures/textures/`
  are all-rights-reserved original assets (`LICENSE-ASSETS.md`); code and shaders remain MIT; package
  growth `<= 25 MiB`.

## Plan

1. [x] Commit [ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md) and update
   this spec with the approved zero-rebuild pan-European architecture.
2. [ ] **Regional kits & upgraded PBR atlases:** author 8 regional kit profiles
   (`game/assets/structures/kits/*.json`), wire optional `"kit"` + explicit material slice indices
   across all 40 palette JSONs, and expand `tools/textures/gen_structure_and_network_textures.py`
   to 12 metric-calibrated seamless PBR slices (`512²`, ADR-0015) with `--self-test` pass.
3. [ ] **Engine-free worker geometry (`TerraceClusterer` & `ExtrudedRoofBuilder`):** implement
   pure-C#, pooled, zero-alloc multi-part harmonization (`id >> 3`), terrace row union-find
   clustering, bounded mitered inset-ridge pitched roofs for courtyard/irregular polygons, and
   parapeted flat roofs with rooftop monitor placement in `src/IronSkies.FlightModel/World/`,
   backed by deterministic unit tests in `tests/IronSkies.FlightModel.Tests/`.
4. [ ] **Metric-offset near kit & rooftop furniture meshes (`StructureKit.NearDetail.cs`):** build
   L0a metric-offset unit meshes (overhanging eaves/soffits, gable verges, ridge caps, flat/mansard
   parapets) and compact metric furniture meshes (`Chimney`, `Dormer`, `PartyWall`, `RoofMonitor`)
   canonicalized CW outward for `cull_back`.
5. [ ] **Two-tier L0a streaming, furniture pools & destruction parity (`StructureStreamer.NearDetail.cs`):**
   run clustering/roof/furniture planning on the background worker, swap cell `MultiMesh`es cleanly
   between L0a (`<= 1.6 km`) and L0b/L1 (`1.6–6.0 km`) respecting quality presets (`Low`/`Medium`/
   `High`/`Ultra`), and clear matching rooftop-furniture instances whenever a parent building is
   destroyed (`StructureStreamer.DestructionOverlays.cs`).
6. [ ] **Aerial facade & roof grammar shader (`structure_common.gdshaderinc`):** add metric-offset
   vertex displacement, integer corner-safe window bay snapping, three-zone elevation (ground-floor
   plinth/shopfront/loading bay, storey string-courses/cornices, gable-end attic windows), 1-step
   interior-parallax recessed windows with Fresnel sky/sun reflection, explicit material-slice
   lookup, and roof ridge/hip/eave/soot weathering (`0 discard` on opaque).
7. [ ] **Visual, LOD, performance & allocation verification:** re-capture London City, London
   Suburb, Caen, and Prague (`150–450 m` + `1,000 m`), compare side-by-side against baseline, run
   `dotnet test`, `dotnet build`, `check_docs.py`, `check_licenses.py`, `check_file_sizes.py`,
   `--only alloc`, and `--structures-test` / GPU verification.
8. [ ] **Docs, wiki & merge:** update `docs/wiki/structures-and-landmarks.md`,
   `docs/wiki/rendering-and-performance.md`, and `docs/structures-playbook.md`, run
   `tools/run_gates.sh --changed main`, merge `--no-ff`, and push.

## Acceptance and verification

- Side-by-side before/after captures in London City, London Suburb, Caen, and Prague (`docs/media/structures/`)
  confirm overhanging eaves, chimneys/dormers/party walls/monitors inside `1.6 km`, pitched courtyard
  roofs on extruded Prague/Paris/Caen blocks, coherent London terraces, and corner-safe reflective
  windows with distinct ground floors.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` and `dotnet build game/IronSkies.Game.csproj` pass.
- `python3 tools/textures/gen_structure_and_network_textures.py --self-test` passes.
- `python3 tools/check_docs.py`, `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py` pass.
- `./tools/run_gates.sh --only alloc` confirms `0 B/f` sim/combat/HUD and `0` GCs; London `High` GPU
  delta `<= +0.6 ms`.
- `tools/run_gates.sh --changed main` passes on merged `main`.

## Risks and decisions

- **Extruded polygon roof self-intersection:** complex OSM polygons can contain acute spikes or narrow
  necks; `ExtrudedRoofBuilder` validates mitered offsets against self-intersection and edge inversion,
  falling back cleanly to a `0.65 m` parapeted flat roof with monitors rather than emitting inverted
  geometry.
- **ADR-0040 P1 lighting interoperability:** facade Fresnel reflections and albedo saturation are tuned
  conservatively now and will be re-checked once ADR-0040 P1 physical atmosphere ships.

## Remaining work

Steps 2–8.

## Changelog

- 2026-12-23 — Proposed as ADR-0040 P3 sketch.
- 2026-12-23 — Activated under accepted ADR-0043 (zero-rebuild pan-European aerial building detail).
