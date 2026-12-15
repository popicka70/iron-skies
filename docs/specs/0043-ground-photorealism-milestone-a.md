# 0043 — Ground Photorealism Milestone A: Atmosphere, PBR Structures/Roads, Terrain Detail & Shorelines

**Status:** done
**Updated:** 2026-12-15
**Area:** rendering, atmosphere, terrain, structures, textures, tools

> **Related ADRs & docs:** [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [Spec 0014](0014-water-and-rivers.md),
> [Spec 0015](0015-view-range.md), [Spec 0033](0033-forest-gc-and-megacity-gpu.md),
> [Europe Aerial Ground Detail Research](../research/europe-aerial-ground-detail.md).

## Goal

Eliminate the "cartoon / miniature diorama" ground appearance across all Iron Skies theatres without changing offline terrain/structure bundle formats, breaking Early-Z opaque city rendering, or exceeding 4K `High` / `Ultra` GPU budgets, by delivering Milestone A of [ADR-0025](../adr/0025-ground-photorealism-pipeline.md):

1. Continuous physical aerial perspective starting at `<= 1.2 km` instead of `55–82 km`.
2. Cool sky-filled indirect shadow lift + standardized `AgX` tonemapping across `Medium`, `High`, and `Ultra`.
3. Project-original procedural PBR `Texture2DArray` atlases for buildings (`8` materials) and roads/rail/masonry (`4` materials) with calibrated palette weathering, contact AO, and Early-Z-preserving organic road verges.
4. Extended 3-octave (`6.4 m` / `32 m` / `136.5 m`) + `682.7 m` midground macro terrain micro-detail and restrained synthetic green boost.
5. Damp wet-bank terrain darkening and organic feathered river/reservoir shorelines.

## Motivation & Baseline Diagnosis

Baseline `1200×675` `High` captures over Normandy, London, and Barrage de Vezins (`build/ground-photorealism-ab/before/`) confirm six visual defects:

- **Zero haze inside `55–82 km` (`ViewRangeController`):** `FogDepthBegin = 0.55 * outer` with `FogDepthCurve = 2.0` leaves distant horizons razor-sharp with no aerial perspective gradient.
- **Crushed pitch-black shadows:** `GIMode.Disabled` + black `AmbientLightColor` + `ACES` tonemapping collapse shaded building facades, trees, and hillsides to near-black.
- **Plastic flat-palette buildings & paper-tape roads:** `structure_common.gdshaderinc` uses flat 16-entry palette colours (`0.86` whitewash, bright red tiles) and hard `step()` cutouts; `network_common.gdshaderinc` draws flat solid ribbons with sharp edges over grass.
- **Smooth midground hills & soft `< 200 m` ground:** `terrain_common.gdshaderinc` cuts detail normals at `1.8 km` and albedo at `2.8 km` (finest tile `32 m`), leaving `2–15 km` hills airbrushed and applying `landcover.g * 0.30` artificial green tint.
- **Hard polygonal water contacts:** `river.gdshader` floors shallow bank alpha at `0.10`, producing stepped blue edges against dry terrain.

## Design & File Map

### W1 — Continuous Aerial Perspective, Sky-Filled Shadows & AgX (`AtmosphericFogModel`, `SkyAtmosphereModel`, `GraphicsQualityModel`)
- **`src/IronSkies.FlightModel/Atmosphere/AtmosphericFogModel.cs`** (new, engine-free, `0 B/call`):
  - Computes `FogBandParams(BeginMeters, EndMeters, Curve, Density, SkyAffect, AerialPerspective)`.
  - Clear/calm (`sigma = NaN` or `vis >= 8.5 km`): `BeginMeters = min(1200.0, outer * 0.08)`, `Curve = 1.35`, `SkyAffect = 0.32`, `AerialPerspective = 0.78`.
  - Fog/storm (`vis < 8.5 km`): preserves meteorological Koschmieder inward pull (`1.5× / 2.1×` visibility) with smooth transitions.
- **`game/scripts/World/ViewRangeController.cs`**, **`Main.WorldBuild.cs`**, **`MultiplayerMain.WorldAndDestruction.cs`**:
  - Delegate `ComputeFogBand` and initial `Godot.Environment` fog settings to `AtmosphericFogModel`.
- **`game/scripts/World/SkyAtmosphereModel.cs`** & **`WeatherVisualController.cs`** (& **`RearViewMirrorRig.cs`**):
  - Keep all `Midday*` constants bit-identical (`SkyAtmosphereModelTests`).
  - Add `ComputeAmbientLightEnergy(in SkyAtmosphereState)` (`1.36` clear daylight, tapering for overcast/night) and `ComputeAmbientLightColor(in SkyAtmosphereState)` (`Lerp(FogLightColor, SkyTopColor, 0.28)`), dirty-checked in `WeatherVisualController` (`0 B/frame`).
- **`src/IronSkies.FlightModel/Control/GraphicsQualityModel.cs`**:
  - Switch `Medium` and `High` from `Aces` to `Agx` (`TonemapWhite = 2.00`, `TonemapAgxContrast = 1.16`; `Ultra` `1.18`).

### W2 — Procedural PBR Structure & Network Texture Generator
- **`tools/textures/gen_structure_and_network_textures.py`** (new, ADR-0015 original):
  - Deterministic `512×512` toroidally seamless RGBA8 albedo+roughness (`A`) + RGB8 tangent-normal (`_normal.png`) pairs under `game/assets/structures/textures/` with `--self-test`.
  - **8 Structure slices (`struct_0_*`..`struct_7_*`):** `plaster`, `brick`, `stone`, `timber`, `clay_tile`, `slate`, `corrugated`, `concrete`.
  - **4 Network slices (`net_0_*`..`net_3_*`):** `tarmac`, `gravel`, `ballast`, `masonry`.
- **`game/assets/structures/textures/LICENSE`** + **`docs/assets-and-licensing.md`**: register protected in-house textures (`LICENSE-ASSETS.md`).

### W3 — PBR Textured Buildings, Weathered Palettes & Feathered Roads
- **`game/scripts/World/StructureStreamer.MaterialsAndVisibility.cs`** & **`StructureStreamer.cs`**:
  - Lazily load/cache `struct_albedo_arr`/`struct_normal_arr` (8 layers) and `net_albedo_arr`/`net_normal_arr` (4 layers), skipping cleanly on headless servers.
  - Apply subtle physical luma/chroma weathering in `ColourTable` (softly capping stark whitewash and over-saturated terracotta).
- **`game/assets/shaders/structure_common.gdshaderinc`**:
  - Deterministic material slice routing + distance-gated (`3.4 km` albedo/roughness, `1.35 km` normals) tangent-space normal perturbation for L0/L1 buildings; preserve lightweight Early-Z `STRUCTURE_MERGED_BLOCK_INTACT` for L2 blocks with subtle rooftop seed variation.
  - Soft `smoothstep` recessed window reveals, sill/lintel accents, suppressed wall bump inside window glass, strengthened `0..3 m` ground-contact grime skirt, and roof ridge-to-eave moss/soot shading.
- **`game/assets/shaders/network_common.gdshaderinc`**:
  - Strictly preserve `0` `discard` and `0` `ALPHA` on `NETWORK_NO_DITHER` Early-Z variants.
  - Sample `net_albedo_arr`/`net_normal_arr` (`tarmac`, `gravel`, `ballast`, `masonry`) inside `2.2 km` (`0.9 km` normals), add twin wheel-track darkening, and blend outer road edges (`0.72..1.0`) with noise into earthy/dusty matte verges (`roughness 0.96`).

### W4 — Extended 3-Octave Terrain Detail & Midground Macro Breakup (`terrain_common.gdshaderinc`)
- Reduce `landcover.g` artificial green push (`0.30 → 0.12`).
- Add `6.4 m` close micro-octave (`< 360 m`, exact `1600` cycles per `10,240 m` wrap), extend near (`32 m`) to `2.2 km` and mid (`136.5 m`) to `5.5 km` (normals out to `3.2 km`), and add `682.7 m` (`15/10240`) rotated midground macro breakup (`1.2–14 km`, 1 albedo tap, 0 normal taps) to eliminate smooth airbrushed hills.

### W5 — Damp Shorelines & Organic River/Lake Edges (`terrain_common.gdshaderinc`, `river.gdshader`)
- **`terrain_common.gdshaderinc`:** Darken and lower roughness on narrow damp bank rims (`river_mask_pages` `channel` `0.01..0.85` inside `3.2 km` and coastal `water` `0.02..0.72`).
- **`river.gdshader`:** Perturb `bank_depth` with world-locked noise (`p * 0.28`), remove the hard `0.10` shore alpha floor via `smoothstep(0.0, 0.14, eff_depth)`, and add subtle shallow shoreline meniscus softness.

## Performance, VRAM & Package Budgets

- **Package size delta:** `~6–8 MiB` compressed PNGs in `game/assets/structures/textures/` (negligible vs `~10 GB` cap).
- **VRAM delta:** `~24 MiB` for `Texture2DArray`s (8×512²×2 + 4×512²×2 RGBA8 with mipmaps).
- **Frame budget:** `<= +0.6 ms` at `1440p`/`4K` `High`; `0 B/frame` steady heap allocations (`--only alloc`); `0` `discard`s on Early-Z opaque passes.
- **File sizes:** All C# and Python files strictly `<= 1,200` lines (`tools/check_file_sizes.py`).

## Plan & Checklist

1. [x] Step 1 — Sync `main`, branch `feature/0043-ground-photorealism-milestone-a`, capture baseline screenshots.
2. [x] Step 2 — Author [ADR-0025](../adr/0025-ground-photorealism-pipeline.md) and Spec 0043.
3. [x] Step 3 — Implement W1 (`AtmosphericFogModel`, `SkyAtmosphereModel`, `WeatherVisualController`, `ViewRangeController`, `GraphicsQualityModel`, unit tests).
4. [x] Step 4 — Implement W2 (`gen_structure_and_network_textures.py --self-test`, `LICENSE`, `docs/assets-and-licensing.md`, `check_licenses.py`).
5. [x] Step 5 — Implement W3 (`StructureStreamer` `Texture2DArray`s + weathered palettes, `structure_common.gdshaderinc`, `network_common.gdshaderinc`).
6. [x] Step 6 — Implement W4 & W5 (`terrain_common.gdshaderinc` 3-octave/macro + damp banks, `river.gdshader` organic shore feathering).
7. [x] Step 7 — Godot `--import`, A/B visual review (`normandy`, `london`, `vezins`), tuning (`FogSkyAffect = 0.12`, closer midground macro), and London `High` sideways GPU benchmark.
8. [x] Step 8 — Close Spec 0043, record wiki delta & roadmap Milestone B note, pass `tools/run_gates.sh --changed main`, merge to `main`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — **2,929 / 2,929 passed** (`0` failures, including `AtmosphericFogModelTests` `0 B` allocation check and `System.Double`-only core compliance).
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` — **0 warnings, 0 errors**.
- `python3 tools/textures/gen_structure_and_network_textures.py --self-test` — **12 / 12** PBR texture pairs passed wrap-continuity, calibration (`mean=0.78–0.82`), and determinism checks (`8.4 MiB` total on disk).
- `python3 tools/check_licenses.py`, `python3 tools/check_docs.py`, `python3 tools/check_file_sizes.py` — all pass (`0` issues).
- Side-by-side `1200×675` `High` A/B inspection (`normandy`, `london`, `vezins` under `build/ground-photorealism-ab/{before,after}/`) confirmed: black-crushed shadows lifted to cool sky-lit fill, bright airy sky horizon with continuous distant haze, weathered PBR brick/plaster/slate/corrugated buildings, compacted rutted dirt/tarmac roads with organic verges, richer midground pasture breakup, and feathered river/reservoir shorelines.
- London `High` sideways GPU benchmark (`3608×2030`, `spit-side-london-clear.high.vsync-off`, 15 s): `frames=2153`, **`gpu50=6.67 ms`**, `p50=6.97 ms`, `p95=7.41 ms`, `p99=7.83 ms`, `max=8.95 ms`, `fps=143.5`, `gc0/1/2=1/0/0` (`0` Gen1/Gen2 pauses).
- `./tools/run_gates.sh --changed main` passes on feature branch and merged `main`.

## Changelog

- 2026-12-15 — init — Created ADR-0025 and Spec 0043 on `feature/0043-ground-photorealism-milestone-a` after capturing baseline A/B views (`normandy`, `london`, `vezins`).
- 2026-12-15 — done — Implemented W1–W5 (`AtmosphericFogModel` double-only continuous haze, sky-filled `AmbientLight*`, `AgX` on Medium/High/Ultra, 12 procedural PBR structure/network texture pairs under ADR-0015, textured buildings & Early-Z feathered roads, 3-octave + 682.7 m midground terrain detail, damp/soft shorelines); tuned `FogSkyAffect = 0.12` + midground contrast from A/B captures; verified `2,929/2,929` unit tests and `3608×2030` London `High` sideways `gpu50=6.67 ms` (`143.5 fps`, `0` Gen1/Gen2).
