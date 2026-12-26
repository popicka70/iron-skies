# 0135 — Forest Foliage Depth, IGN LOD Transitions & Airfield/Meadow 3D Grass

**Status:** done
**Updated:** 2026-12-26
**Area:** rendering, vegetation, terrain clutter, shaders, tests

> **Related:** [Spec 0079](0079-vegetation-and-canopy.md) (trees & continuous forest canopy),
> [Spec 0044](0044-ground-photorealism-milestone-b1.md), [ADR-0040](../adr/0040-photoreal-rendering-architecture.md).

## Goal

Address the vegetation and low-altitude ground visual-fidelity feedback from Discussion `#1` (`#20770047`) without geometry/package bloat or allocation/GPU regressions:
1. Replace visible 4×4 Bayer screen-door checkerboard transitions across `tree.gdshader`, `tree_impostor.gdshader`, and `ground_clutter.gdshader` with smooth high-frequency Interleaved Gradient Noise (IGN) and vertex height tapering.
2. Eliminate the "bright green sphere" look on near and mid-distance trees by deepening leaf-cluster normal relief, adding world-space multi-bough normal breakup, introducing crown-core PBR `AO` self-shadowing, and calibrating European summer deciduous foliage away from bright lime toward natural olive/oak tones.
3. Replace sparse isolated grass specks (`MaxGrass = 3600`, `4` tufts per `16×16 m` cell) and barren airfield lawn verges with a distance-tiered 3D grass carpet (`MaxGrass = 14000`, `0 B/frame` runtime alloc) and short mown verge grass beside runways that stays strictly off paved decks, shoulders, west aprons, and perimeter tracks.

## Changes Implemented

1. **`game/assets/shaders/tree.gdshader` & `game/assets/shaders/tree_impostor.gdshader`:**
   - Replaced 4×4 `bayer4` dither with complementary high-frequency IGN (`ign(FRAGCOORD.xy)`) across the `380–520 m` mesh-to-impostor handover and far fade.
   - Strengthened leaf-cluster normal maps (`0.36 -> 0.62` near, `0.24 -> 0.44` impostor) + world-space multi-bough normal breakup, added crown-core/height PBR `AO` (`[0.24..1.0]`, `AO_LIGHT_AFFECT = 0.58`), widened natural per-tree hue/value diversity, and calibrated European summer deciduous greens to deep olive/oak tones matched seamlessly across LODs.
2. **`src/IronSkies.FlightModel/World/GroundClutterModel.cs` & `game/scripts/World/GroundClutterRing.cs`:**
   - Added pure deterministic `ItemsPerCellForDistance` (`22–24` tufts/cell inside `68 m`, `10–12` inside `140 m`, `5` out to `240 m`; halved under dense forest canopies) and `IsOnAirfieldHardSurface` (excluding runway decks + `13 m` shoulders, secondary runways, west dispersal/hangar apron bays, and perimeter track).
   - Raised `MaxGrass` to `14,000` (single instanced `MultiMesh`, zero runtime allocations), sampled `IGroundSurface` (`_ground`) on airfield verges so tufts never sink below graded runway embankments, and tuned compact tuft scale so ground and `100 m` AGL views read as natural grass rather than oversized crossed cards.
3. **`game/assets/shaders/ground_clutter.gdshader`:**
   - Replaced `bayer4` with smooth vertex height tapering + IGN fade, added rolling wind-gust waves, and calibrated muted olive European turf colors matching meadow/airfield ground ortho.
4. **Tests:** Added `ItemsPerCellForDistance_ConcentratesCarpetNearCameraAndHalvesInForest` and `IsOnAirfieldHardSurface_ExcludesRunwayAndWestApronsWhileAllowingEastVergeGrass` in `tests/IronSkies.FlightModel.Tests/GroundClutterModelTests.cs`.

## Verification

- Visual BEFORE/AFTER GPU captures (`1280×720`) verified on Normandy airfield (`hurricane-mk2b` ground chase), low-altitude Normandy pasture (`spitfire-mk9`), and Ardennes forest (`--globe`, `spitfire-mk9`).
- `dotnet test` (`GroundClutterModelTests` 5/5 PASS), `./tools/run_gates.sh --changed origin/main`, and `./tools/run_gates.sh --only alloc` green.

## Changelog

- 2026-12-26 — Implemented Spec 0135 foliage/IGN shader upgrade and tiered meadow/airfield 3D grass carpet.
