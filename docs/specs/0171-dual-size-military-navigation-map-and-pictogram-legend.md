# 0171 — Dual-Size Military Navigation Map, Topographic Features & Pictogram Legend

**Status:** done
**Updated:** 2026-12-30
**Area:** UI, navigation, world, rendering, multiplayer, localization, tools

## Goal

Implement [ADR-0071](../adr/0071-mouse-ui-mode-military-navigation-map-and-radio-clarity.md) Pillars 2 and 3: upgrade the in-game map into a **two-size military navigation system** — an enriched interactive **Compact Kneeboard (`M`)** and a **Large Military Topographic Map (`Shift+M` / expand button)** — featuring real elevation relief, contours, spot heights, coastlines, rivers, forests, railways, major roads, regional towns/landmarks/ports/dams, labeled online sectors, mouse panning/zooming, bearing/distance measurement, and an always-accessible **Pictogram Legend & Hover Tooltip Inspector** across all 29 locales.

## Current state

- `KneeboardMapPanel` (`356×436 px`, non-interactive) shows only flat beige parchment, up to 6 major cities from `start_locations.json`, up to 12 airfields, grid lines, range rings, unlabeled online sector circles, and unexplained icons.
- `KneeboardMapModel.cs` sits at its `1,200`-line file-size ratchet cap (`tools/check_file_sizes.py`).

## Requirements and constraints

- **Keep `KneeboardMapModel.cs <= 1,200` lines** and every new C# file well under `1,200` lines; preserve `KneeboardMapTests` green.
- **Zero-allocation steady-state rendering (`0 B/frame`):** Offload DEM/hillshade/contour/canopy rasterization (`256×256` compact / `512×512` large) and lazy local `.isrn`/`.isrd` rail/road loading to background worker tasks with reusable preallocated buffers (`NavigationChartTerrainRasterizer.Workspace`), unwrapping `CarvedTerrain` and `MountainPatchManager` to avoid `WaterwayData` LRU thrash.
- **Two sizes & smooth interaction:**
  - **Compact (`M`):** ~`392×484 px` cockpit-safe overlay with terrain relief, coastlines, rivers, towns, airfields, labeled online sectors, off-chart GCI/objective edge pointer, clickable `−`/`+`/`⛶`/`?` buttons, wheel zoom, and hover tooltips.
  - **Large (`Shift+M` or `⛶`):** ~`86%×86%` centered live non-pausing military chart with `5` zoom scales (`10 / 25 / 65 / 160 / 360 km`), `LMB` drag pan, cursor-anchored wheel zoom, `Center Ownship`, Online `AO Fit`, layer filter chips (`Relief`, `Water`, `Rail & Roads`, `Places`, `Airfields`, `Tactical`, `Grid`), live cursor telemetry (`Lat/Lon`, `Elev m`, `BRG / Clock / Distance / ETE from ownship`), interactive Bearing/Distance/ETE ruler, and collapsible right drawer (`Legend` + `Radio & Ops` tabs).
- **Pictogram descriptions:** Every map symbol is defined once in `NavigationChartLegendCatalog` and surfaced via BOTH hover tooltips (with live bearing/clock/distance from player) and the clickable `?` Pictogram Legend showing each drawn vector icon beside its localized description.
- **Expanded gazetteer & export registration:** Add `game/assets/starts/nav_gazetteer.json` (historical WW2 towns/battlefields across Europe & North Africa including Kursk/Prokhorovka/Belgorod/Oboyan/Korocha, Normandy, Ardennes, Battle of Britain, Ruhr, North Africa), register in `tools/gen_export_presets.py` and `docs/assets-and-licensing.md`, and merge active Online Operation sectors/targets at top priority.
- **29-locale parity & visual review:** Translate all new keys across all 29 locale JSONs (`python3 tools/check_locales.py`) and visually inspect GPU captures (`<= 1200 px`) across Compact, Large, Legend, Night, and Kursk `--globe` views.

## Plan

1. [x] Author `game/assets/starts/nav_gazetteer.json`, register in `tools/gen_export_presets.py` and `docs/assets-and-licensing.md`, and build engine-free core models (`NavigationChartCatalog.cs`, `NavigationChartTerrainRasterizer.cs`, `NavigationChartViewportModel.cs`, `NavigationChartLegendCatalog.cs`) with comprehensive xUnit & zero-alloc tests.
2. [x] Implement Godot runtime & Canvas2D rendering (`game/scripts/Map/NavigationChartTerrainBaker.cs`, `NavigationChartRenderer.cs`, `NavigationChartRenderer.Tactical.cs`, `NavigationChartLegendDrawer.cs`, `NavigationChartPanel.cs`, `NavigationChartPanel.Input.cs`).
3. [x] Wire `NavigationChartPanel` into Single-Player (`Main.cs`, `Main.Hud.cs`, `Main.KneeboardAndDebrief.cs`, `Main.InputAndMenu.cs`, `Main.CliOptions.cs`) and Multiplayer (`MultiplayerMain.OnlineOpsClient.cs`, `MultiplayerMain.OnlineGci.cs`, `MultiplayerMain.OnlineLogistics.cs`, `MultiplayerMain.InputAndMenu.cs`).
4. [x] Add 29-locale strings, CLI capture flags (`--nav-map-mode`, `--nav-map-legend`), capture & visually inspect real GPU renders across day/night/Kursk/Normandy/Alps.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~NavigationChart|FullyQualifiedName~KneeboardMap"`
- `python3 tools/check_locales.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py && python3 tools/check_docs.py`
- Visual inspection of real GPU captures (`compact`, `large`, `large+legend`, `night`, `kursk-online-overlay`) confirming legible topographic relief, rivers, railways, labeled Prokhorovka/Kursk sectors, tooltips, and legend icons with zero overlap.

## Risks and decisions

- Unwrapping `CarvedTerrain` and `MountainPatchManager` before DEM rasterization is mandatory to avoid 64-tile `WaterwayData` LRU stalls ([pitfalls-and-gotchas.md](../wiki/pitfalls-and-gotchas.md)).
- Regional `.isrn`/`.isrd` graphs are loaded lazily off-thread for the active region only, never slowing mission startup.

## Remaining work

- None.

## Changelog

- 2026-12-30 — created Spec 0171 under ADR-0071.
- 2026-12-30 — implemented `nav_gazetteer.json` (309 WW2 towns/battlefields), engine-free `0 B` rasterizer/viewport/catalog/legend core, Godot `NavigationChartPanel` (Compact `M` + Large `Shift+M`, async DEM relief/contours/hillshade/forests/rivers/railways/roads, clickable legend `?`, hover tooltips, navigation ruler, dark-slate/crimson night palettes), SP/MP wiring, 29-locale parity (`1,358` keys, `0` missing glyphs), and GPU visual review across Kursk, Tyrolean Alps, Normandy, and night flight.
