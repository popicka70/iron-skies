# ADR-0071: Mouse-Pointer UI Policy, Dual-Size Military Navigation Chart & Unambiguous Tactical Radio Guidance

- **Status:** Accepted (extends [ADR-0064](0064-crew-station-ui-mode-and-weapon-separation.md) and [ADR-0063](0063-online-server-gameplay-content.md); preserves [ADR-0001](0001-engine-and-language.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0014](0014-round-earth-world.md), [ADR-0015](0015-open-code-protected-assets.md), and [ADR-0029](0029-multilingual-localization-and-radio-comms.md))
- **Date:** 2026-12-30
- **Area:** UI, input, navigation, multiplayer, radio, localization, world
- **Related:** [ADR-0063](0063-online-server-gameplay-content.md),
  [ADR-0064](0064-crew-station-ui-mode-and-weapon-separation.md),
  [owner preferences](../wiki/owner-preferences.md),
  [camera and HUD policy](../wiki/camera-and-hud.md),
  [multiplayer and globe](../wiki/multiplayer-and-globe.md),
  [spec 0170](../specs/0170-mouse-pointer-ui-mode-and-non-gunner-weapon-separation.md),
  [spec 0171](../specs/0171-dual-size-military-navigation-map-and-pictogram-legend.md),
  [spec 0172](../specs/0172-unambiguous-online-radio-guidance-and-gazetteer-parity.md)

## Context

Live playtesting of Online Theatre Operations (e.g., Kursk / Prokhorovka) and single-player flights surfaced four tightly coupled usability and situational-awareness gaps:

1. **Mouse left-click firing pilot forward guns blocks clickable in-flight UI:** Outside defensive gunner stations, `Input.IsMouseButtonPressed(MouseButton.Left)` still fired forward pilot guns in Cockpit and external views. As a result, any clickable HUD element (map controls, panning, zooming, legend toggles, tooltips, future cockpit/mission widgets) had to fight accidental gunfire and fragile pointer-hit exclusions, and `KneeboardMapPanel` remained `MouseFilterEnum.Ignore`.
2. **The in-game map is too sparse for WW2 military navigation:** `KneeboardMapPanel` rendered a single `356×436 px` flat parchment square showing at most `6` major cities (`start_locations.json`, which had only `Kursk` and `Kharkiv` across the entire `300 km` Kursk battlefield), `12` airfields, grid lines, and range rings — with **no elevation relief, no contour lines, no spot heights, no coastlines, no rivers, no forests, no railways, no major roads, no regional towns/landmarks/ports/dams, no online sector labels, and no panning/scrolling**.
3. **Map pictograms are unexplained:** Airfield tiers (`[S]/[T]/[F]`), readiness bars, damaged-pad triangles, resupply diamonds, supply corridor states, paratroop drop zones, recon reticles, static target icons, GCI alert rings, wind barbs, and tactical contacts carried no in-game legend or hover description, leaving players guessing what symbols meant.
4. **Online radio messages were ambiguous and disconnected from the map:**
   - `OnlineGciDirector` tagged detected raids with `refRadar.SectorId` (the radar station's home sector, often 80+ km from the fight) instead of the operation sector nearest to the raid centroid, and `OnlineActionRadioDirector.ResolveNearestSectorId` preserved that stale radar sector.
   - `NetworkServer.OnlineAi.cs` only personalized GCI vectors for airborne peers (`>= 45 m` AGL or `>= 45 m/s`), sending radar-relative bearings to spawned pilots on the airfield/climbout.
   - Radio phrasing juxtaposed `bearing 175°` with `heading south` and RAF-only `angels 10` without clearly stating **which heading the pilot should fly from their own position**, **their relative clock position (`2 o'clock`)**, **metric altitude / relative high-low**, or **clearly labeling the referenced sector (such as Prokhorovka) on the in-game map**.

## Decision

Adopt a four-pillar navigation, radio-clarity, and mouse-input architecture shared 1:1 between Single-Player (`Main`) and Multiplayer (`MultiplayerMain`):

### Pillar 1 — Pointer-First UI Input Policy (Spec 0170)

- **Left-click (`LMB`) fires weapons strictly in defensive Gunner positions** (`CameraMode.Gunner` in `CrewControlMode.WeaponControl` with mouse captured and LMB release latch cleared).
- **In all other camera views and roles** (`Cockpit`, `Chase`, `Flyby`, `Track`, `Top`, `Bombardier`, `Observer`, and `Gunner` in `StationSelect` or when the Large Map is open), `LMB` **never fires forward weapons** (`CrewStationControlModel.CanFirePilotMouseWeapons` returns `false` unconditionally). Forward pilot weapons fire via keyboard (`Space`, `Ctrl+1`, `Ctrl+2`, `Shift+Space`, `T`) and HOTAS bindings (`HotasButton.Fire*` / `Release`).
- **Right-click (`RMB`) drag on the 3D world** continues to capture the pointer while held for smooth unbounded camera look/orbit in both Single-Player and Multiplayer, returning cleanly to `MouseModeEnum.Visible` on release.
- **Scroll-wheel isolation:** When hovering over an interactive map panel, the mouse wheel zooms the chart and consumes the event rather than zooming Chase/Fly-By cameras. Opening the Large Map keeps `MouseModeEnum.Visible` and safely suspends gunner capture/firing with an LMB release latch upon closing.

### Pillar 2 — Dual-Size Military Topographic Navigation Chart (Spec 0171)

Replace the static single-size kneeboard chart with a **unified dual-size military navigation system** backed by engine-free, deterministic, zero-alloc-per-frame models (`NavigationChartCatalog`, `NavigationChartTerrainRasterizer`, `NavigationChartViewportModel`, `NavigationChartLegendCatalog`):

- **Size 1 — Enhanced Compact Kneeboard (`M`, right-hand cockpit chart):** Retains a compact, gunsight-clear cockpit form factor while adding real async topographic terrain (hypsometric elevation tints, NW hillshade, contours, sea/polders, forests), vector coastlines, named rivers, major railways/roads at close zoom, towns/cities/landmarks/ports/airfields, **labeled Online Operation sectors**, off-chart edge pointers to the active radio/objective reference, clickable zoom/expand (`⛶`)/legend (`?`) controls, scroll-wheel zoom, and live hover pictogram descriptions.
- **Size 2 — Large Military Navigation Map (`Shift+M`, or click `⛶` on the Compact Map; `Esc` closes before opening the Pause/In-Game Menu):** Wide centered (`~86%×86%`) live non-pausing tactical navigation chart suitable for WW2 dead-reckoning and visual pilotage:
  - `5` zoom scales (`Tactical 10 km`, `Approach 25 km`, `Sector 65 km`, `Operational 160 km`, `Theatre 360 km`) plus smooth wheel zoom and `LMB` click-drag panning/scrolling, `Center Ownship` re-lock, and Online `AO Fit`.
  - Async off-thread `512×512` military topographic rasterizer unwrapping `CarvedTerrain` and `MountainPatchManager` cleanly (avoiding `WaterwayData` LRU thrash) to render hypsometric elevation bands, NW hillshade, zoom-adaptive elevation contours, sea/polders, forest canopy/landcover, urban tinting, and local elevation spot heights (`▲ 268m`), seamlessly reprojecting the previous frame during pans/zooms.
  - Sharp vector overlays with user-toggleable layers (`Relief`, `Water`, `Rail & Roads`, `Places`, `Airfields`, `Tactical`, `Grid`): coastlines (`EuropeanCoastlinesData`), 191 named continental rivers (`europe-rivers.json`) + regional OSM waterways, regional `.isrn` railways (ticked railroad ink) and `.isrd` major roads, historical WW2 gazetteer (`nav_gazetteer.json` + `start_locations.json` + `start_locations_landmarks.json` + `maritime_ports.json` + `dams.json` + `strategic_facilities.json` + `1,036` airfields), kind-distinct strike target icons, ownship breadcrumb track, and live cursor telemetry (`Lat/Lon`, `Terrain Elev m`, `Bearing / Clock / Distance / ETE from ownship`) plus an interactive two-point Bearing/Distance/ETE navigation ruler.

### Pillar 3 — Interactive Pictogram Legend & Hover Descriptions (Spec 0171)

- Centralize every map symbol into `NavigationChartLegendCatalog` (grouped by Navigation, Geography & Infrastructure, Airfields & Logistics, Combat & Radio) with localized title + plain-language description across all 29 locales.
- Expose explanations in **two always-accessible ways**:
  1. **Hover Tooltip Inspector** on both Compact and Large maps: hovering any pictogram shows its drawn symbol badge, plain explanation of what the symbol represents, instance details (name, coalition, runway heading/length, readiness, health), and **live bearing, clock position, and distance from the player's aircraft**.
  2. **Toggleable Pictogram Legend (`?` button)** on both Compact (popover/drawer) and Large (`Legend` / `Radio & Ops` tabbed side drawer) maps, drawing every real vector icon next to its localized meaning.

### Pillar 4 — Unambiguous Player-Relative Online Radio Guidance & Gazetteer Parity (Spec 0172)

- **Server-side accuracy (zero wire breaking changes):**
  - `OnlineGciDirector` resolves each detected raid's `SectorId` to the operation sector nearest to `(CentroidLat, CentroidLon)` rather than `refRadar.SectorId`; `OnlineActionRadioDirector.ResolveNearestSectorId` likewise resolves the nearest sector to the target centroid for combat vectors.
  - `NetworkServer.OnlineAi.cs` computes `ForPlayerPosition(lat, lon)` for **all spawned coalition players** (including pilots on the runway/climbout, not only `>= 45 m` AGL), reserving unpersonalized radar-center bearings strictly for Ready Room peers.
- **Unambiguous player-relative phrasing across all 29 locales:**
  - Engine-free `OnlineRadioGuidanceFormatter` formats live clock position (`12`–`11 o'clock`), explicit **steer heading (`FLY 175°`)**, distance from player (`42 km`), metric altitude (`3,000 m`) with relative high/co-alt/low cue, clearly separated enemy travel direction (`enemy heading S`), and named sector (`near Prokhorovka`).
- **Map-to-Radio coherence (preserving ADR-0063 anti-GPS discipline):**
  - Every active operation sector, airfield, and static target is automatically injected into the chart's top-priority place catalog so no named location in any radio transmission can ever be missing from the map.
  - Client-side `OnlineGciSectorAlert` derives a static, fading WW2 grease-pencil reported-zone plot from the already-quantized radio packet (`playerPos + BearingDeg * RangeKm`, zero live enemy tracking) paired with the labeled sector circle, an optional fading vector ray from ownship, compact-map off-screen edge pointers, and a clickable `Radio & Ops` recent-message log in the Large Map.

## Alternatives Considered

| Decision | Rejected Alternative | Why Rejected |
| --- | --- | --- |
| Retire LMB pilot weapon fire unconditionally; keep LMB firing only in Gunner `WeaponControl` | Keep LMB firing pilot guns outside UI hitboxes with a toggle setting | Leaves accidental gunfire whenever the pointer slips 1 px past a map button or while dragging/scrolling the chart, and blocks future clickable cockpit/HUD controls. |
| Async off-thread procedural military topographic rasterizer (`DEM + hillshade + contours + canopy/water`) + crisp vector overlays | Display raw Sentinel-2 satellite `ortho.jpg` behind icons | Satellite imagery has low contrast under red/blue/amber tactical icons, lacks contour lines/spot heights/night-red legibility, and is unavailable uniformly across `--globe` zoom spans without large VRAM/I/O cost. |
| Keep static fading client-side GCI plot from quantized radio bearing/range + labeled sector ring | Add live real-time enemy GPS markers on the map or 3D HUD diamonds | Violates ADR-0063 and owner preference against arcade markers while removing the authentic WW2 radar-controller loop. |
| Dedicated `nav_gazetteer.json` + automatic injection of active operation sectors/targets | Rely solely on `start_locations.json` (144 major cities) | Leaves historic battlefields and regional towns (Prokhorovka, Oboyan, Belgorod, Bayeux, Saint-Lô, Bastogne, El Alamein) blank on the navigation chart. |

## Consequences

- **Unlocks rich clickable in-flight UI:** Pilot, external, Bombardier, and Observer views always provide an unobstructed UI pointer without firing guns; RMB remains dedicated to smooth camera look/orbit, and Gunner stations retain full ADR-0064 live/safe separation.
- **True WW2 military navigation at a glance or in depth:** Pilots can glance at the enhanced Compact Kneeboard (`M`) or open the full scrollable/zoomable Military Topographic Map (`Shift+M`) with relief, contours, rivers, railways, roads, forests, towns, landmarks, ruler, and self-explaining pictograms.
- **Zero-confusion online situational awareness:** Every GCI and Ops Controller radio call tells the pilot immediately which heading and clock direction to turn from their own nose, how far and high the target is relative to them, which way the enemy is flying, and highlights the exact named sector on both maps.
- **Performance & architecture:** Heavy terrain rasterization and regional rail/road loading stay off the main thread (`0 B/frame` steady-state), `OnlineNetProtocol` stays 100% wire-compatible, and all 29 European locales maintain full parity via `tools/check_locales.py`.
