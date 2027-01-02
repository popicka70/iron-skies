# 0204 — WW2 Ground Forces Wave 1: Multi-Model 3D AAA Rendering, Searchlights, Axis/Allied/Soviet/Pacific Flak & Radars

**Status:** planned
**Updated:** 2027-01-02
**Area:** combat, world, rendering, art, tools
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md), [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md), [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md), [Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md)

## Goal

Replace generic primitive boxes and single-model `flak-88-18.glb` reuse across Iron Skies' integrated air-defence network with authentic, per-equipment instanced 3D AAA, searchlight, radar, and barrage-balloon models: add optional `"modelPath"` (and elevating barrel/dish sub-mesh metadata) to `game/assets/combat/aaa_catalog.json`, generalize `AaaSiteRenderer` to batch every equipment ID into prewarmed `MultiMeshInstance3D` pools with live yaw/elevation tracking inside the `<= 0.5 ms` GPU & `0 B/frame` budget, adapt `16` vetted CC BY 4.0 German/Allied/Soviet/Japanese AAA & searchlight donors, procedurally author zero-Sketchfab radar/AAA gaps (`Freya`, `Würzburg`, `Würzburg-Riese`, `Chain Home`, `SCR-584`, `Barrage Balloon`, `37 mm 61-K`, Italian `Breda 20/65` & `90/53`), and add Japanese & Italian equipment entries to `aaa_catalog.json` while strictly respecting [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) ballistics and [Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md) restrained AAA density.

## Current state

- `game/assets/combat/aaa_catalog.json` defines `31` equipment entries (`AaaCatalog.cs` -> `AaaEquipmentSpec`, `AaaEquipmentDto`, `AaaJsonContext`), with no `"modelPath"` property. `AaaAirfieldRingTests.cs:31` and `AaaBatteryTests.cs:28` assert `catalog.Equipment.Length == 31`.
- `game/scripts/World/AaaSiteRenderer.ModelLoader.cs` hardcodes a single path `HeavyFlakModelPath = "res://assets/combat/models/flak-88-18.glb"` and assigns it to **every** `AaaEquipmentCategory.HeavyGun` (so British `QF 3.7-inch`, US `90 mm M1`, Soviet `85 mm 52-K`, and `12.8 cm Flak 40` all render as an `8.8 cm Flak 18` with static non-elevating barrel).
- Every `LightGun`, `EarlyWarningRadar`, `FireControlRadar`, `OpticalDirector`, `Searchlight`, and `BarrageBalloon` in `game/scripts/World/AaaSiteRenderer.cs` renders as primitive `SurfaceTool` boxes/octagons (`BuildGunCarriageMesh`, `BuildBarrelMesh`, `BuildRadarMesh`, `BuildDirectorMesh`, `BuildProjectorMesh`, `BuildBalloonMesh`).
- `AaaSiteUnitRenderItem` (`AaaSiteRenderer.cs:10`) passes `AaaEquipmentCategory` without identifying which specific equipment ID in `AaaCatalog` the unit belongs to, even though `Main.LivingWorld.cs:984–996` already resolves `AaaEquipmentSpec` and live `(aimAz, aimEl)` from `_aaaModel.GetUnitAimAngles(s, u, ...)`.
- `AaaAirfieldRingGenerator.cs` populates Axis (German), Soviet, and Western Allied airfield rings, with no Japanese (Solomons) or Italian (Mediterranean) regional gun selection yet.

## Requirements and constraints

- **Engine-free determinism & zero allocation:** `src/IronSkies.FlightModel/Combat/AaaCatalog.cs`, `AaaAirfieldRingGenerator.cs`, and `AaaBallisticsTable.cs` remain `double`-only with `System.Text.Json` source-gen (`AaaJsonContext`, zero reflection) and `0 B/tick` steady state (`AllocationProbe.MinAllocatedBytes == 0`).
- **Hot-path `0 B/frame` rendering & GPU budget:** `AaaSiteRenderer` preallocates per-equipment `BatchSlot` buffers during scene initialization (before `Main.CompactHeapForFlight()`), indexes directly by `int EquipmentIndex` (zero per-frame dictionary lookups or string allocations), and stays within **`<= 0.5 ms` GPU** (`MultiMeshInstance3D` + `MultiMeshBulkUpload.Commit`).
- **Canonical AAA coordinate convention:** Match `AaaSiteRenderer.cs` and `tools/blender/vehicles/adapt_ccby_airfield_aaa.py`:
  - **Blender build frame:** `+Y` forward (barrel muzzle / radar dish face / searchlight lens), `+Z` up, `+X` right, ground contact at `Z = 0.0`, pivot centered on azimuth turntable `(0, 0)`.
  - **glTF 2.0 Y-up export (Godot):** `-Z` forward, `+Y` up, `+X` right, ground contact at `Y = 0.0`.
- **Poly, texture & ADR-0015 budgets:** Adapted AAA & searchlight GLBs **`<= 12,000` tris** (`<= 650 KB`), procedural radars/gaps **`<= 8,000` tris** (`<= 450 KB`), **`0` embedded images/textures/samplers**, colour-only ADR-0015 PBR (`<= 6` material surfaces), mandatory `forensic_check_glb` pre-gate, zero banned political symbols.
- **Restrained AAA density ([Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md)):** Adding new 3D models and Japanese/Italian equipment definitions must **never** increase gun count per site or override `gunDensityScale` / `FireTempoScale` / AO-scoped airfield ring toning.

## Architecture: Multi-Model `AaaSiteRenderer` & `aaa_catalog.json`

### 1. Catalog Schema Extension (`AaaCatalog.cs` & `aaa_catalog.json`)

Add three strictly optional, backward-compatible JSON properties to `AaaEquipmentDto` / `AaaEquipmentSpec` in `src/IronSkies.FlightModel/Combat/AaaCatalog.cs`:

- `"modelPath"`: optional `res://assets/combat/models/<slug>.glb` path (empty falls back to category procedural mesh).
- `"barrelModelPath"`: optional `res://assets/combat/models/<slug>-barrel.glb` path for guns/searchlights split into an azimuth-rotating carriage/pedestal mesh (`modelPath`) plus a trunnion-pivoted elevating barrel/projector drum (`barrelModelPath`, pivoted at `(0, 0, 0)` pointing `-Z` at `0°` elevation).
- `"trunnionHeightM"`: optional trunnion pivot height above `Y = 0` (`double`, default `1.55` for heavy guns, `1.05` for light guns, `1.75` for searchlights) used when placing the elevating sub-mesh.

Add `TryGetEquipmentIndex(string id, out int index)` on `AaaCatalog` so `Main.LivingWorld.cs` and `Main.LivingWorldShowcase.cs` pass an `int EquipmentIndex` directly with zero allocations.

### 2. Generalizing `AaaSiteRenderer.cs` & `AaaSiteRenderer.ModelLoader.cs`

1. Extend `AaaSiteUnitRenderItem` with `int EquipmentIndex = -1` (default `-1` preserves all existing call sites).
2. Add `PrewarmEquipmentModels(AaaCatalog catalog)` on `AaaSiteRenderer`, called during Living World bootstrap before `Main.CompactHeapForFlight()`:
   - Deduplicates every unique `modelPath` and `barrelModelPath` across `catalog.Equipment`.
   - Flattens each GLB once via `TryFlattenGlbForPropShader(resPath, _propMaterial)` (linear `SrgbToLinear()` vertex colours + `(roughness, metallic)` in UV + `airfield_prop.gdshader` batching).
   - Allocates one `BatchSlot` + pre-sized `float[]` instance buffer per unique mesh (capped to `MaxUnitsPerBatch = 256` or per-model pool cap `128`, reusing shared `MultiMeshBulkUpload.Commit`).
3. Update `AaaSiteRenderer.UpdateUnits`:
   - Route each intact/suppressed/damaged unit with a loaded `EquipmentIndex` mesh into its per-equipment `BatchSlot` (retiring hardcoded `HeavyFlakModelPath` and primitive category boxes!).
   - Apply yaw (`HeadingRad = aimAz`) to carriage/pedestal meshes, apply `BuildBarrelBasis(fwd, right, upAxis, el, scale)` at `pos + upAxis * (trunnionHeight * scale)` to elevating `barrelModelPath` meshes (and searchlight drums), spin radar dish meshes continuously via `radarSpin`, and route destroyed radars into their `80°` blast-toppled state and destroyed guns/lamps into charred canted wrecks.
   - Keep `BuildGunCarriageMesh`, `BuildRadarMesh`, etc. strictly as null-safe fallback paths when a model path is omitted or missing in minimal unit-test environments.

## Vetted CC BY 4.0 Donor Roster (`tools/blender/vehicles/adapt_ccby_aaa_wave2.py`, new)

Follows `tools/blender/vehicles/adapt_ccby_airfield_aaa.py` (`forensic_check_glb`, strip all images/textures/UVs/color attributes/empties/custom normals, align `-Z` barrel/dish forward & `Y = 0.0` ground contact, `<= 12,000` tris, `<= 650 KB`, ADR-0015 colour-only PBR). Where a donor's gun cradle/barrel cleanly separates from its cruciform/Dreibein pedestal, export paired `<slug>.glb` (carriage) + `<slug>-barrel.glb` (elevating barrel/shield pivoted at trunnion) so guns track live elevation angles cleanly! All URLs resolve as `https://sketchfab.com/3d-models/<uid>`.

| Nation | Target `aaa_catalog.json` ID | Weapon / Equipment | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB (`game/assets/combat/models/`) | Strip / Adaptation Notes |
| --- | --- | --- | :---: | --- | --- | ---: | --- | --- |
| **DE** | `flak-38-20mm` | 2 cm Flak 38 Light AA Gun | **A** | `836f12951045472ca9fbb13d4066fc1f` | `trolosqlfod` | 26,741 | `flak-38-20mm.glb` | Visually verified single-barrel Flak 38 on triangular Dreibein (uploader mislabeled title as Flakvierling); Dunkelgelb/Gunmetal PBR. |
| **DE** | `flakvierling-20mm` | 2 cm Flakvierling 38 Quad AA | **A** | `8d9a764879a745a696af01d83e37736a` | `DFS_studio` | 38,496 | `flakvierling-20mm.glb` | Clean quad-20mm on Dreibein; backup turret-only `5f105645388d43e489b3409467d82400` (`PaintedTarget`, 11,240 faces, Gr.B). |
| **DE** | `flak-37mm` | 3.7 cm Flak 37 on Sd.Ah. 52 | **A** | `316a6d053458455193aecaf2cea0f2c9` | `Hsu.Pei.Ge` | 53,073 | `flak-37mm.glb` | Decimate wheels/spokes `<= 12k` tris; Dunkelgelb/Panzergrau/Gunmetal PBR. |
| **DE** | `flak-88-36` | 8.8 cm Flak 36/37 (Shielded Emplaced) | **A** | `84f0c518357f4caf853511c6f4527d58` | `ragnar` | 44,070 | `flak-88-36-shielded.glb` | Primary emplaced `flak-88-36` upgrade; complements existing `flak-88-18.glb`. |
| **DE** | `flak-105-39` / alt `flak-88-36` | 8.8 cm Flak 18/36 (Unshielded Cruciform) | **A** | `95b1335520714a78b83f67a1c04a75da` | `bear17` | 27,469 | `flak-88-36-open.glb` | Clean untextured cruciform mount; used as unshielded 88 mm / early-war variant (and paired with procedural `10.5 cm Flak 39` barrel). |
| **DE** | `flak-128-40` | 12.8 cm Flakzwilling 40 (split from Flakturm Pack) | **B** | `1056ea79c3154aadb775e958924fd4c3` | `vonBerlichingen` | 14,434 | `flak-128-40.glb` | **Split individual twin 12.8 cm gun mount** from the 3 concrete Flaktürme (retain split towers for [Spec 0205](0205-ww2-ground-forces-wave2-armor-artillery-and-fortifications.md)); strip SketchUp nodes/textures. |
| **DE** | `flakscheinwerfer-150` | 150 cm Flakscheinwerfer 37 Searchlight | **A** | `bc6233051f70457a9a13b38c46fc9cb9` | `ragnar` | 12,429 | `flakscheinwerfer-150.glb` | Split reflector drum at trunnion yoke so lamp tracks illuminated targets; reflective mirror face PBR. |
| **DE** | *(companion prop)* | Maschinensatz 8 kW Searchlight Generator | **B** | `23cb7c44e3e540e5b34defd7e5192f50` | `dominikfonta` | 384,920 | `flak-generator-8kw.glb` | Water-fill decimate heavily to `<= 6k` tris; rendered beside `flakscheinwerfer-150` emplacements. |
| **Allied** | `bofors-40mm` | Bofors 40 mm Twin AA Mount | **B** | `1e43d34dc2604bfaa949ffc5d6cc5a06` | `mikegr1` | 32,100 | `bofors-40mm.glb` | Emplacement/naval twin Bofors mount; Allied Olive Drab / SCC 15 + Gunmetal PBR. |
| **Allied** | `oerlikon-20mm` | Oerlikon 20 mm AA Autocannon | **B** | `b09003e21521434eb554e3d6f75ced3d` | `PaintedTarget` | 7,176 | `oerlikon-20mm.glb` | Clean pedestal mount with 60-rd drum & split shield; Olive Drab / Admiralty Grey PBR. |
| **UK** | `qf-3-7in` | QF 3.7-inch Mobile Heavy AA Gun | **A** | `c6bec247e8794c0f899f7eb70e184da3` | `artfletch` | 445,671 | `qf-3-7in.glb` | Clean museum photogrammetry; decimate `<= 12k` tris, SCC 15 Khaki/Olive PBR (optional revetment backup `431ccbb6be4842d9b84510743b524718` by `artfletch`, 1,567,534 faces — strip modern plaque/gate). |
| **USSR** | `85mm-52k` | 85 mm 52-K M1939 Heavy AA Gun | **B** | `610e7f5ac1ed4fe2bd3af11e75958b2f` | `United4192` | 18,426 | `aa-85mm-52k.glb` | Clean cruciform 4-wheel carriage; Soviet 4BO olive-green PBR (museum scan backup `5612c34fb4ac47cf97f80ea0a46ed823` by `neominigan`, 1,681,598 faces — strip plinth). |
| **USSR** | `dshk-12-7mm` / SPAA | ZiS-6 / GAZ-AAA Quad Maxim M4 AA Truck | **B** | `24fd5725989f46879b26f978d3de965e` | `MysterySandwich` | 869,612 | `aa-zis6-quad-maxim.glb` | Decimate to `<= 12k` tris; Soviet 4BO + wood bed PBR; used both as static airfield AA mount and mobile Soviet SPAA (`ground_vehicles.json` in [Spec 0205](0205-ww2-ground-forces-wave2-armor-artillery-and-fortifications.md)). |
| **JP** | `jp-type96-25mm` *(new)* | Type 96 25 mm Twin AA Autocannon | **A** | `a4aa2a6927ab4b81bdbaad513e4de14d` | `ThomasBeerens` | 47,806 | `jp-type96-25mm.glb` | Decimate `<= 10k` tris; IJN dark grey / IJA khaki PBR (game-ready backup `ae14b1a65be444f0a01f41844e142529` by `Daniel_Baku`, 7,830 faces, Gr.A). |
| **JP** | `jp-type93-13mm` *(new)* | Type 93 13.2 mm Twin AA Machine Gun | **A** | `b386eaf88e2c443ab6458db50c2790f4` | `ThomasBeerens` | 51,392 | `jp-type93-13mm.glb` | Decimate `<= 9k` tris; Solomons/Pacific perimeter light AA. |
| **JP** | `jp-type89-127mm` *(new)* | 12.7 cm/40 Type 89 Dual-Purpose Heavy AA | **A** | `eea876d98dd24867b440a32add7344c6` | `ThomasBeerens` | 285,113 | `jp-type89-127mm.glb` | Decimate `<= 12k` tris; open twin DP heavy mount for Rabaul/Munda/Henderson Island heavy batteries. |

## Procedural ADR-0015 Radar & AAA Gap Builds (`tools/blender/vehicles/build_ww2_radars_and_aaa_gaps.py`, new)

100% project-original procedural Blender models (`<= 8,000` tris each, `<= 450 KB`, `0` embedded textures, Protected `LICENSE-ASSETS.md`) covering every zero-Sketchfab gap already present in `aaa_catalog.json` plus Pacific & Mediterranean theatre requirements:

1. **Early-Warning & Fire-Control Radars:**
   - `radar-freya.glb` (`freya`) — rotating `6.2 × 2.2 m` vertical dipole-mattress lattice array on cylindrical steel pedestal cabin.
   - `radar-wurzburg.glb` (`wurzburg`) — `3.0 m` parabolic mesh dish on cruciform trailer with dipole feed horn & operator cabin.
   - `radar-wurzburg-riese.glb` (`wurzburg-riese`) — iconic `7.4 m` FuMG 65 Giant Würzburg parabolic lattice dish on rotating concrete/steel plinth cabin.
   - `radar-chain-home.glb` (`chain-home`) & `radar-chain-home-low.glb` (`chain-home-low`) — British lattice steel mast arrays + timber/concrete receiver hut.
   - `radar-scr-584.glb` (`scr-584`) & `radar-gl-mk2.glb` (`gl-mk2`) — US M17 box trailer with roof-mounted `1.8 m` solid parabolic dish (`SCR-584`) and British twin-cabin Yagi mattress (`GL Mk II`).
   - `radar-rus-2.glb` (`rus-2`), `radar-son-2.glb` (`son-2`), and `radar-jp-type13.glb` (`jp-radar-type13`, new) — Soviet PVO Redut/SON-2 arrays and Japanese ladder-frame Type 13 air-search mast for Solomons airbases.
2. **Optical Directors & Barrage Balloon:**
   - `director-kommandogeraet-40.glb` (`kommandogeraet-40`), `director-kerrison.glb` (`kerrison-predictor`), `director-puazo-3.glb` (`puazo-3`) — `4 m` stereoscopic rangefinder bars on rotating fire-control pedestals.
   - `barrage-balloon.glb` (`barrage-balloon`) — RAF Type M / Caquot 3-lobed finned tethered balloon (`19 m` length, clean silver-grey fabric PBR; replaces rejected Toy Soldiers rips).
3. **Missing AAA Guns:**
   - `aa-37mm-61k.glb` (`37mm-61k`) & `aa-25mm-72k.glb` (`25mm-72k`) — Soviet 4-wheel ZU-7/72-K carriages with sloped shields & vertical clip feeds.
   - `aa-90mm-m1.glb` (`90mm-m1`) & `aa-m45-quadmount.glb` (`m45-quadmount`) — US 90 mm M1/M2 cruciform heavy AA gun and M45 Maxson Quad .50 turret on M20 trailer (or clean extraction of the quad turret from existing `m16-halftrack.glb`).
   - `it-breda-20mm.glb` (`it-breda-20mm`, new) & `it-cannone-90-53.glb` (`it-cannone-90-53`, new) — Italian *Breda 20/65 Mod. 35* tripod autocannon and *Cannone da 90/53* heavy AA gun for Mediterranean/North Africa/Italy theatres.

## New Japanese & Italian `aaa_catalog.json` Entries (ADR-0069 & Spec 0185)

Add `6` historically calibrated equipment entries to `game/assets/combat/aaa_catalog.json` (`31 -> 37` total; update `AaaAirfieldRingTests.cs:31` & `AaaBatteryTests.cs:28`):

| Equipment ID | Display Name | Category | Active Dates | Key ADR-0069 Ballistic / Sensor Specs |
| --- | --- | --- | --- | --- |
| `jp-type96-25mm` | Type 96 25 mm Twin AA | `light_gun` | `1940-01-01..1945-09-02` | `25 mm`, `900 m/s`, `0.250 kg`, `220 RPM` (twin practical), `15-rd` box clips (`2.6 s` reload), `impact_self_destruct` (`5.5 s`), `ring_sight`, `mountsOnMobile: true`. |
| `jp-type93-13mm` | Type 93 13.2 mm Twin AA MG | `light_gun` | `1940-01-01..1945-09-02` | `13.2 mm`, `800 m/s`, `0.052 kg`, `900 RPM` (twin), `30-rd` clips, `impact`, `ring_sight`, `mountsOnMobile: true`. |
| `jp-type89-127mm` | 12.7 cm/40 Type 89 Heavy DP AA | `heavy_gun` | `1940-01-01..1945-09-02` | `127 mm`, `720 m/s`, `23.0 kg` (`1.9 kg` TNT), `14 RPM`, `mechanical_time` (`2.0–35 s`, `0.26 s` scatter), `16°/s` slew, `mountsOnMobile: true`. |
| `jp-radar-type13` | IJN Type 13 Air-Search Radar | `early_warning_radar` | `1942-11-01..1945-09-02` | `100,000 m` detect range, `3.0°` min elev, `300 m` min AGL, `allWeather: true`. |
| `it-breda-20mm` | Breda 20/65 Mod. 35 Light AA | `light_gun` | `1940-01-01..1945-05-08` | `20 mm`, `840 m/s`, `0.134 kg`, `220 RPM`, `12-rd` strip feed, `impact_self_destruct` (`5.0 s`), `course_speed_sight`, `mountsOnMobile: true`. |
| `it-cannone-90-53` | Cannone da 90/53 Heavy AA | `heavy_gun` | `1941-01-01..1945-05-08` | `90 mm`, `830 m/s`, `10.33 kg` (`0.84 kg` TNT), `15 RPM`, `mechanical_time` (`1.8–32 s`, `0.22 s` scatter), `12°/s` slew. |

Update `AaaAirfieldRingGenerator.cs` to select `jp-type96-25mm` / `jp-type93-13mm` for IJN/IJA airfields in `solomons-1942` and `it-breda-20mm` on Italian/Regia Aeronautica airfields, while keeping Spec `0185` restrained gun density (`gunDensityScale`, `FireTempoScale`, AO-scoped rings) untouched.

## Plan

1. [ ] Extend `AaaCatalog.cs` (`ModelPath`, `BarrelModelPath`, `TrunnionHeightM`, `TryGetEquipmentIndex`) and add the `6` Japanese & Italian entries to `game/assets/combat/aaa_catalog.json` (`31 -> 37`, updating `AaaAirfieldRingTests.cs` & `AaaBatteryTests.cs` plus new 3-DOF ballistic validation tests).
2. [ ] Generalize `AaaSiteRenderer.cs` & `AaaSiteRenderer.ModelLoader.cs` to render per-equipment prewarmed `MultiMeshInstance3D` batches with yaw + elevation barrel/drum articulation (`0 B/frame`, `<= 0.5 ms` GPU); wire `EquipmentIndex` from `Main.LivingWorld.cs` and `Main.LivingWorldShowcase.cs`.
3. [ ] Author `tools/blender/vehicles/adapt_ccby_aaa_wave2.py` to forensically check and adapt all `16` vetted CC BY 4.0 AAA & searchlight donors (`<= 12k` tris, `0` textures, `-Z` forward, `Y = 0.0` ground).
4. [ ] Author `tools/blender/vehicles/build_ww2_radars_and_aaa_gaps.py` for procedural ADR-0015 radars (`Freya`, `Würzburg`, `Würzburg-Riese`, `Chain Home`, `SCR-584`, `GL Mk II`, `RUS-2`, `SON-2`, `Type 13`), optical directors, `Barrage Balloon`, Soviet `61-K`/`72-K`, US `90 mm`/`M45`, and Italian `Breda 20/65` & `90/53`.
5. [ ] Populate `"modelPath"` / `"barrelModelPath"` across all `37` entries in `aaa_catalog.json`, wire Pacific/Italian selection in `AaaAirfieldRingGenerator.cs`, and add Solomons curated coastal/airfield sites to `game/assets/combat/aaa_sites.json` respecting Spec `0185` restrained density.
6. [ ] Update `art/reference-models/README.md`, `game/assets/combat/models/LICENSE`, `docs/assets-and-licensing.md`, and `game/export_presets.cfg`; run Godot `--import`, GPU visual inspection of multi-model AAA batteries, and full verification gates.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game -- --living-world-test
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/workflow/retro.py check
./tools/run_gates.sh
```

- All `37` `aaa_catalog.json` equipment entries resolve valid non-empty `"modelPath"` GLBs (`0` embedded textures, `<= 12k` tris, `Y = 0.0` grounded, `-Z` forward) with zero primitive fallback cubes shown in-game.
- `AaaSiteRenderer.UpdateUnits` runs with `0 B/frame` allocations (`AllocationProbe` / `--only alloc <= 300 B/f`) and `<= 0.5 ms` GPU render time.
- GPU visual QA confirms distinct German/Allied/Soviet/Japanese/Italian gun silhouettes, rotating `Freya` / `Würzburg-Riese` / `SCR-584` dishes, `150 cm` searchlight beams anchored to real projector drums, and clean blast-toppled radar/gun wrecks.

## Risks and decisions

- **Split-mesh elevation vs monolithic GLBs:** Photogrammetry scans (`qf-3-7in.glb` from `artfletch`) are single watertight meshes where splitting the barrel cleanly can risk artifacts; allow optional `barrelModelPath` (null = yaw-only whole-mount tracking, non-null = yaw carriage + live pitching barrel/lamp drum) so clean mechanical CAD/Blender donors elevate while scans rotate cleanly without mesh tears.
- **AAA density creep ([Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md)):** Keep total units per curated Solomons/European battery restrained (`2–4` guns) so improved visual fidelity never brings back overly dense flak walls.
- **Export preset inclusion:** Ensure `assets/combat/models/*.glb` and `assets/combat/models/LICENSE` are covered in `game/export_presets.cfg` via `tools/gen_export_presets.py` so exported builds never fall back to primitive boxes.

## Remaining work

- Entire spec is planned (pending execution after [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)).

## Changelog

- 2027-01-02 — initial — Authored Spec 0204 covering multi-model `AaaSiteRenderer` generalization, `"modelPath"` schema extension, `16` vetted CC BY 4.0 AAA/searchlight donors, procedural ADR-0015 radar/AAA gap builds, Japanese & Italian catalog entries, and verification gates.
