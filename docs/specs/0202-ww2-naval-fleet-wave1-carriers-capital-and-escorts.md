# 0202 — WW2 Naval Fleet Wave 1: Aircraft Carriers, Capital Ships, Cruisers, Destroyers, Escorts & Convoy Transports

**Status:** planned
**Updated:** 2027-01-02
**Area:** vehicles, maritime, combat, traffic, rendering, art, tools
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md), [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md), [Spec 0189](0189-maritime-damage-torpedoes-naval-aaa-and-convoys.md)

## Goal

Expand Iron Skies' surface fleet from European-centric hulls into a multi-theatre WW2 naval roster spanning Pacific, Atlantic, North Sea, Nordic, and Mediterranean operations: add the `AircraftCarrier` vessel class cleanly to the engine-free maritime simulation, adapt forensically vetted CC BY 4.0 aircraft carriers, battleships, battlecruisers, cruisers, destroyers, corvettes, and armed convoy auxiliaries into colour-only ADR-0015 GLBs (`<= 28k` tris, `0` embedded textures), wire historical armor/damage/per-mount AAA specs in `game/assets/vehicles/vessels.json`, and seed Solomons, Atlantic, and Mediterranean maritime traffic lanes while holding `MultiMeshInstance3D <= 0.5 ms` GPU time and `0 B/tick` steady-state allocations.

## Current state

- `game/assets/vehicles/vessels.json` currently defines `27` archetypes backed by `17` GLB meshes in `game/assets/vehicles/vessels/` (`4` procedural ADR-0015 warships plus `13` adapted CC BY 4.0 capital/merchant/coaster/trawler hulls).
- `VesselClass` in `src/IronSkies.FlightModel/Vehicles/MaritimeVesselCatalog.cs` defines `7` values (`InlandCraft = 0` .. `Submarine = 6`) with no `AircraftCarrier` class; `MaritimeVesselRenderer.cs` hardcodes `ClassCount = 7` (`MaxActiveVessels = 64`), and `MaritimeHitGeometry.cs` places superstructure boxes strictly on the centerline (`acrossM = 0`).
- `corvette` currently reuses `destroyer-v-class.glb`, `light-cruiser` reuses `cruiser-admiral-scheer.glb`, and `battleship-bismarck` uses the procedural hull (`build_battleship_bismarck.py`). Zero aircraft carriers, zero Imperial Japanese Navy (IJN) vessels, zero Marine Nationale vessels, and zero Solomon Islands (`solomons-1942`) maritime lanes exist.
- `tests/IronSkies.FlightModel.Tests/MaritimeVesselTests.cs` asserts `catalog.Count == 27`.
- `tools/blender/vehicles/adapt_ccby_ships.py` establishes the exact clean-room ship adaptation pipeline (`forensic_check_glb_header`, image/UV/SketchUp edge stripping, waterline Z-plane bisection, `VertexColorModelLoader` compatibility).

## Requirements and constraints

- **Engine-free determinism & zero allocation ([ADR-0001](../adr/0001-engine-and-language.md), [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md)):** All catalog, hitbox, damage, and convoy-formation changes in `src/IronSkies.FlightModel/Vehicles/` use `double` and `DeterministicMath` only, with `0 B/tick` verified via `AllocationProbe.MinAllocatedBytes` and all state mixed into `MixStateHash`.
- **Canonical maritime coordinate system:** Match `MaritimeVesselCatalog.cs`, `MaritimeVesselRenderer.cs`, and `tools/blender/vehicles/adapt_ccby_ships.py` exactly:
  - **Blender build frame:** `+Y` bow, `+X` starboard, `+Z` up, waterline at `Z = 0.0`, midships near `(0, 0)`.
  - **glTF 2.0 Y-up export (Godot):** `-Z` bow, `+X` starboard, `+Y` up, waterline at `Y = 0.0`, 1:1 true metres. (Do **not** confuse with ground vehicles/trains, which use `+X` forward in `GroundVehicleRenderer.cs`.)
- **Clean-room ADR-0015 & binary forensic gate:** Strictly CC BY 4.0 vetted donors (all raw downloads stored locally outside Git); mandatory binary glTF 2.0 JSON chunk scan (`forensic_check_glb_header`) before Blender import rejecting War Thunder / Dagor / WoWS / Wargaming / NinjaRipper / FlightGear GPL / banned political symbol signatures; unconditional stripping of all embedded images, textures, samplers, UVs, color attributes, custom split normals, cameras, lights, empties, flags, and baked-in miniature aircraft; original Iron Skies Protected colour-only PBR palettes (`LICENSE-ASSETS.md`) compatible with `VertexColorModelLoader` (`BaseMaterial3D.AlbedoColor.SrgbToLinear()`).
- **Poly, file-size & GPU budgets:** Every adapted GLB `<= 28,000` tris (`~12k–28k` carriers/capital ships, `~6k–18k` escorts/merchants), `<= 1.5 MB`, `0` embedded images/textures/samplers (`POSITION+NORMAL` only); `MaritimeVesselRenderer` stays `<= 0.5 ms` GPU across `MaxActiveVessels = 64` (ADR-0034 / ADR-0077).
- **Scope boundary on carrier flight-deck ops:** Wave 1 delivers destructible aircraft carrier targets, anti-carrier torpedo/dive-bomber gameplay, and task-force silhouettes; dynamic carrier takeoff, catapult, and arresting-wire flight-deck physics are decoupled into a dedicated follow-on carrier-operations spec per [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
- **Line-cap & backward compatibility:** Obey the `<= 1,200`-line file cap (`tools/check_file_sizes.py`), keep all `27` existing vessel IDs intact, preserve `DeckAaaMountIds.Length <= 8` (`MaritimeHitGeometry.MaxDeckAaaMounts`), and never include banned political symbols in meshes, palettes, or docs.

## Engine & Simulation Extensions

### 1. Additive `VesselClass.AircraftCarrier` (`MaritimeVesselCatalog.cs` & consumers)

1. Append `AircraftCarrier = 7` to `VesselClass : byte` in `src/IronSkies.FlightModel/Vehicles/MaritimeVesselCatalog.cs` (strictly additive so existing byte values `0..6` and serialized data remain unchanged) and add `"AircraftCarrier" => VesselClass.AircraftCarrier` to `ParseVesselClass`.
2. Cruisers (`USS Cleveland`), destroyers (`USS Fletcher`, `IJN Samidare`, `IJN Kagero`), and battleships remain on `VesselClass.Combatant`, and corvettes (`Flower-class`) remain on `VesselClass.PatrolEscort` / `Combatant` using `LengthM` and `DisplacementTonnes` for formation and AI role classification — avoiding unnecessary enum churn.
3. Update every `VesselClass` consumer cleanly:
   - **`src/IronSkies.FlightModel/Vehicles/MaritimeHitGeometry.cs`:** Add `VesselClass.AircraftCarrier` branch in `GetSuperstructureHeight` and `GetSuperstructureBounds` shifting the island bounding box starboard (`acrossM in [+0.28 * BeamM, +0.52 * BeamM]`, `alongM in [-0.08 * LengthM, +0.18 * LengthM]`) while keeping the broad flush flight-deck hull envelope accurate for dive-bombing, strafing, and torpedo runs; treat midships hangar/avgas bays as `VesselVitalModule.FuelBunker` and bomb/torpedo stowage as `VesselVitalModule.Magazine`.
   - **`src/IronSkies.FlightModel/Vehicles/MaritimeDamageModel.Modules.cs`:** Add `VesselClass.AircraftCarrier => 0.016` base damage-control/conflagration weighting and trigger `IsMajorBurningTarget` (60 km `PlumeCategoryShip` smoke column per ADR-0075) when hangar/avgas fires ignite.
   - **`game/scripts/World/MaritimeVesselRenderer.cs`:** Bump `ClassCount` from `7` to `8` and add a clean procedural flat-top carrier + starboard island fallback mesh in `BuildProceduralHullMesh(VesselClass.AircraftCarrier)`.
   - **`game/scripts/Main.LivingWorld.Maritime.cs` & `game/scripts/Main.LivingWorld.MaritimeSeeding.cs`:** Keep carriers centered inside escort screens (`isEscort` excludes `AircraftCarrier` so destroyers/cruisers screen carrier flanks) and add carrier/escort branches to `ResolveFactionDateVesselId`.

### 2. Mandatory Pre-Import Forensic Audit & Watchlist

Before any downloaded `.glb` enters Blender, `tools/blender/vehicles/adapt_ccby_ships_wave2.py` MUST execute `forensic_check_glb_header(path)` over the glTF 2.0 JSON chunk (nodes, meshes, materials, images, bufferViews, `asset.extras`) and abort immediately on any rip signature (`warthunder`, `dagor`, `wows`, `wargaming`, `ninjaripper`, `flightgear`, `helijah`, `vehicle#`, `hp_bow`, `hp_stern`, `mp_gm`, `mp_cm`, `_dds`, `not my model`).

| Watchlist / Special Handling | Sketchfab UID | Author | Raw Complexity | Mandatory Gate & Fallback Policy |
| --- | --- | --- | ---: | --- |
| **WATCHLIST — USS Cleveland (CL-55)** | `6267ab80b28745a68d6d1357e1e0543a` | `bsterling` (attributes `ThomasBeerens`) | 144,292 faces, 21m / 55t | High texture count (`55` textures) requires full binary GLB node/material/image forensic inspection before import; strip all `55` embedded textures & UVs and apply USN Measure 22 colour-only PBR. If quarantined, fall back to `da03808e0aa74ca89a237ce4da2ac29e` (`KTKloss`, 9,473 faces, Grade C) until procedural cruiser lands. |
| **WATCHLIST — KMS Bismarck upgrade** | `dfc8b1756ce3419287a9e43a9b9dd21c` | `everlastinggrey` | 258,514 faces, 27m / 68t | High texture count (`68` textures) requires full binary GLB forensic inspection verifying zero game-rip strings and zero banned political symbols; strip all `68` textures & UVs. If quarantined, fall back cleanly to `94f1132befd8411b9567bbfa4eec77de` (`snrnsrk5`, 81,437 faces, 13m / 7t, Grade B, CC BY 4.0) or retain existing procedural `battleship-bismarck.glb`. |
| **SketchUp-node stripping (`martyn169`)** | `ad2795ab8cf643afbc2d60dba655607a`, `ce2862b9e3994c2ea108c2cf2419b5c5`, `8374ac75479f430cb004ef091d1924c5`, `38fca50067954743afed2897a2212e37`, `d85ceea012c245259ca2ce16788da424`, `e3a6e441103145f0a7354717891c0c9d` | `martyn169` | 227k – 1.72M faces | Known clean SketchUp naval artist (source of in-game `hms-revenge.glb`). Enable `drop_edge_color=True`, strip `skp_camera_*`/`SketchUp` empties, deduplicate double-sided inner shells (`dedup_islands=True`), strip national flags (`HNoMS Norge`, `HDMS Niels Juel`), and water-fill decimate hulls separately from deck clutter. |
| **SketchUp-node + deck-plane stripping (`vonBerlichingen`)** | `826d09ed54ab425a83ba09e82f082c70` | `vonBerlichingen` | 40,853 faces, 8m / 7t | Known clean HOI4 mod artist (source of `me163-b1a-vonberlichingen`). Strip SketchUp exporter nodes, all `7` embedded textures, flags, and baked-in miniature deck aircraft before assigning Kriegsmarine PBR. Clean zero-SketchUp backup: `a49fee998a8445a5837f44e932b582be` (`KTKloss`, 5,816 faces, Grade C). |
| **Catapult floatplane stripping (`MN Dunkerque`)** | `1387f876ef6849ebafb1a62e042187d0` | `agt14032013` | 3,491,952 faces, 45m / 40t | Strip stern catapult third-party floatplane mesh and all `40` textures on import so adapted GLB is 100% hull geometry + ADR-0015 Marine Nationale PBR. |

## Vetted Sketchfab CC BY 4.0 Donor Roster (Wave 1)

All URLs resolve as `https://sketchfab.com/3d-models/<uid>`. Every entry below is CC BY 4.0 (`by`); zero excluded or ripped UIDs are used.

### Aircraft Carriers (`VesselClass.AircraftCarrier`)

| Target `vessels.json` ID | Ship & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB (`game/assets/vehicles/vessels/`) | LOA × Beam × Draft (m) | Disp. (t) |
| --- | --- | :---: | --- | --- | ---: | --- | --- | ---: |
| `cve-hms-dasher` | HMS Dasher (D37) — Avenger-class CVE | **A** | `ad2795ab8cf643afbc2d60dba655607a` | `martyn169` | 1,094,692 | `cve-hms-dasher.glb` | 150.0 × 21.2 × 7.7 | 15,126 |
| `cv-ijn-shinano` | IJN Shinano — Yamato-hull Armored CV | **A** | `23b3cfa42dd04e388da866b58dbf76b3` | `xNotDumb` | 257,214 | `cv-ijn-shinano.glb` | 266.0 × 36.3 × 10.3 | 71,890 |
| `cv-kms-graf-zeppelin` | KMS Graf Zeppelin — Graf Zeppelin-class CV | **B** | `826d09ed54ab425a83ba09e82f082c70` | `vonBerlichingen` | 40,853 | `cv-kms-graf-zeppelin.glb` | 262.5 × 31.5 × 7.6 | 33,550 |
| `cv-uss-enterprise` *(temp)* | USS Enterprise (CV-6) — Yorktown-class *(Grade C stand-in)* | **C** | `bf79e093d4c94b0eb02097c178dd6e98` | `KTKloss` | 15,982 | `cv-uss-enterprise-standin.glb` | 251.4 × 25.3 × 7.9 | 25,500 |
| `cv-ijn-shokaku` *(temp)* | IJN Shokaku — Shokaku-class *(Grade C stand-in)* | **C** | `208f8ceb4ac84ad08b439bdba9a20dc9` | `KTKloss` | 13,166 | `cv-ijn-shokaku-standin.glb` | 257.5 × 26.0 × 8.9 | 32,105 |
| `cv-hms-illustrious` *(temp)* | HMS Illustrious (87) — Illustrious-class *(Grade C stand-in)* | **C** | `825c4437833749dfb6658219122f986b` | `KTKloss` | 2,146 | `cv-hms-illustrious-standin.glb` | 225.6 × 29.2 × 8.5 | 28,619 |
| `cvl-uss-independence` *(temp)* | USS Independence (CVL-22) — Independence-class *(Grade C stand-in)* | **C** | `ec30b6bdd81e4a3292685933b9f4ea13` | `KTKloss` | 2,860 | `cvl-uss-independence-standin.glb` | 189.7 × 21.8 × 7.9 | 14,751 |

*Note:* The 4 `KTKloss` Grade C 1/4000 waterline miniatures (`Enterprise`, `Shokaku`, `Illustrious`, `Independence`) are explicitly temporary silhouette fallbacks for distant Pacific/Mediterranean carrier task forces until procedural fleet carriers (`IJN Akagi`, `USS Essex`) land in [Spec 0203](0203-ww2-naval-fleet-wave2-amphibious-submarines-and-coastal.md) (and `cv-ijn-shinano` backup `f5cdc35b8e92484c9b497992a2cb94bb` by `VKomives`, 4,910 faces, provides a clean low-poly fallback if needed).

### Battleships & Battlecruisers (`VesselClass.Combatant`)

| Target `vessels.json` ID | Ship & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB (`game/assets/vehicles/vessels/`) | LOA × Beam × Draft (m) | Disp. (t) |
| --- | --- | :---: | --- | --- | ---: | --- | --- | ---: |
| `bb-ijn-yamato` | IJN Yamato — Yamato-class Battleship | **A** | `7ba282462fb84ce5aaf7713c39b96c41` | `maya_2023` | 168,350 | `bb-ijn-yamato.glb` | 263.0 × 38.9 × 10.4 | 71,659 |
| `bb-ijn-musashi` | IJN Musashi — Yamato-class Battleship | **A** | `d651f0c270134d33a96db292839044a1` | `everlastinggrey` | 849,064 | `bb-ijn-musashi.glb` | 263.0 × 38.9 × 10.4 | 71,659 |
| `bb-uss-iowa` | USS Iowa (BB-61) — Iowa-class Fast BB | **A** | `2b4cda059c9e4824bde477f5b3b93fdd` | `D34TH11` | 471,734 | `bb-uss-iowa.glb` | 270.4 × 33.0 × 11.3 | 57,540 |
| `bb-uss-arizona` | USS Arizona (BB-39) — Pennsylvania-class BB | **A** | `ce2862b9e3994c2ea108c2cf2419b5c5` | `martyn169` | 1,716,948 | `bb-uss-arizona.glb` | 185.3 × 29.6 × 8.8 | 36,500 |
| `bc-hms-hood` | HMS Hood — Admiral-class Battlecruiser | **B** | `e08f6df07350462aaa4a2d91c3180e14` | `S1Priv` | 83,102 | `bc-hms-hood.glb` | 262.3 × 31.8 × 9.8 | 47,430 |
| `bb-mn-jean-bart` | MN Jean Bart — Richelieu-class Fast BB | **A** | `fc2481ba6d9944b9ae71034da4c6e55f` | `agt14032013` | 502,425 | `bb-mn-jean-bart.glb` | 247.8 × 33.0 × 9.9 | 47,548 |
| `bb-mn-dunkerque` | MN Dunkerque — Dunkerque-class Fast BB | **A** | `1387f876ef6849ebafb1a62e042187d0` | `agt14032013` | 3,491,952 | `bb-mn-dunkerque.glb` | 214.5 × 31.1 × 8.7 | 35,500 |
| `battleship-bismarck` *(upgrade)* | KMS Bismarck / Tirpitz — Bismarck-class BB | **A** / **B** | `dfc8b1756ce3419287a9e43a9b9dd21c` *(watchlist)* / `94f1132befd8411b9567bbfa4eec77de` *(fallback)* | `everlastinggrey` / `snrnsrk5` | 258,514 / 81,437 | `battleship-bismarck.glb` | 251.0 × 36.0 × 9.3 | 50,300 |
| `bb-fi-vainamoinen` | Väinämöinen — Finnish Coastal Defence BB | **A** | `8374ac75479f430cb004ef091d1924c5` | `martyn169` | 849,309 | `bb-fi-vainamoinen.glb` | 93.0 × 16.9 × 4.5 | 3,900 |
| `bb-no-norge` | HNoMS Norge — Eidsvold-class Coastal BB | **A** | `38fca50067954743afed2897a2212e37` | `martyn169` | 438,955 | `bb-no-norge.glb` | 94.6 × 15.7 × 5.4 | 4,233 |
| `bb-dk-niels-juel` | HDMS Niels Juel — Danish Coastal BB | **A** | `d85ceea012c245259ca2ce16788da424` | `martyn169` | 478,211 | `bb-dk-niels-juel.glb` | 90.0 × 16.3 × 5.0 | 3,800 |

### Cruisers, Destroyers, Escorts & Convoy Transports

| Target `vessels.json` ID | Ship & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB (`game/assets/vehicles/vessels/`) | LOA × Beam × Draft (m) | Disp. (t) |
| --- | --- | :---: | --- | --- | ---: | --- | --- | ---: |
| `cl-uss-cleveland` | USS Cleveland (CL-55) — Cleveland-class CL | **A** | `6267ab80b28745a68d6d1357e1e0543a` *(watchlist)* | `bsterling` | 144,292 | `cl-uss-cleveland.glb` | 185.9 × 20.2 × 7.5 | 14,131 |
| `dd-uss-fletcher` | USS Fletcher (DD-445) — Fletcher-class DD | **A** | `5cddc3309139413e8c08462c8741b884` | `hellomynameis.jeffz` | 23,727 | `dd-uss-fletcher.glb` | 114.7 × 12.1 × 5.4 | 2,500 |
| `dd-ijn-samidare` | IJN Samidare — Shiratsuyu-class DD | **A** | `b37939147c854e61857f5b248f9efd29` | `everlastinggrey` | 64,750 | `dd-ijn-samidare.glb` | 107.5 × 9.9 × 3.5 | 1,980 |
| `dd-ijn-kagero` | IJN Kagero — Kagero-class DD | **B** | `3cbb00e8502a4d12b57539744e96ca7d` | `leoxbom` | 16,368 | `dd-ijn-kagero.glb` | 118.5 × 10.8 × 3.8 | 2,490 |
| `corvette` *(upgrade)* | Flower-class Corvette (replaces V-class DD reuse) | **B** | `5b91614d72b5417c8ef354e83ffafae9` | `BoeingModels` | 2,650 | `corvette-flower.glb` | 62.5 × 10.1 × 3.5 | 1,170 |
| `armed-freighter-xx` | Armed WW2 Liberty/Victory Freighter ('Ship XX') | **A** | `4c7e7188d5d54dceab52c5b3e15184d3` | `agt14032013` | 1,133,599 | `armed-freighter-xx.glb` | 138.0 × 18.2 × 8.5 | 12,400 |
| `maru-freighter-kk` | WW2 Bulk Cargo Freighter / Armed Maru ('Ship KK') | **A** | `34291d52f2954407939198d75d76c481` | `agt14032013` | 621,864 | `maru-freighter-kk.glb` | 128.0 × 17.0 × 8.0 | 9,800 |
| `troopship-maru-hh` | WW2 Troopship / Armed Maru Transport ('Ship HH') | **A** | `c8348bb85e6f4cb08c2ca060a8235acd` | `agt14032013` | 586,517 | `troopship-maru-hh.glb` | 146.0 × 19.2 × 8.4 | 14,200 |
| `ocean-tug-goliath` | Goliath Steam Ocean/Harbour Tug | **A** | `e3a6e441103145f0a7354717891c0c9d` | `martyn169` | 227,088 | `ocean-tug-goliath.glb` | 34.0 × 7.6 × 3.8 | 420 |

*Verified clean backups:* `50cae57378cf430eab71e8f0dba21c96` (`leoxbom` USS Fletcher, 19,876 faces, Gr.B), `da03808e0aa74ca89a237ce4da2ac29e` (`KTKloss` USS Cleveland, 9,473 faces, Gr.C), `f5cdc35b8e92484c9b497992a2cb94bb` (`VKomives` IJN Shinano, 4,910 faces, Gr.B), `a49fee998a8445a5837f44e932b582be` (`KTKloss` Graf Zeppelin, 5,816 faces, Gr.C).

## Blender Adaptation Script (`tools/blender/vehicles/adapt_ccby_ships_wave2.py`, new)

Follows `tools/blender/vehicles/adapt_ccby_ships.py` cleanly (keeping the file `<= 1,200` lines or factoring shared ship helpers into a small sibling module if needed):

1. **Forensic pre-check:** Run `forensic_check_glb_header()` on every input `.glb` before `bpy.ops.import_scene.gltf`.
2. **Total third-party stripping:** Unparent meshes baking world matrices, delete cameras/lights/empties/edge-line meshes (`edge_color*` for `martyn169`/`vonBerlichingen`), remove all UV layers, color attributes, custom split normals, images, and textures, plus explicit per-ship clutter cuts (flags, `Graf Zeppelin` deck planes, `Dunkerque` floatplane).
3. **True-metre normalization & waterline bisection:** Rotate bow to `+Y` in Blender (exporting `-Z` bow in glTF Y-up), center beam on `X = 0` and midships on `Y = 0`, align waterline cleanly at `Z = 0.0` (`Y = 0.0` in glTF), scale to historical LOA (`±0.5 m`), and bisect hull geometry at `Z = -0.75 m` and `Z = +0.65 m` so anti-fouling red and black boot-top bands read crisply from low-level torpedo approaches.
4. **Water-fill per-part decimation:** Protect hull shells and main turrets while simplifying high-poly fittings/railings/propellers to `<= 28,000` tris and `<= 1.5 MB` per GLB (`0` images, `0` textures, `0` samplers, outward hull normals verified).
5. **Original ADR-0015 Protected colour-only PBR naval palettes** (linear RGB matching `VertexColorModelLoader` `SrgbToLinear()`):
   - **USN Measure 22:** 5-N Navy Blue lower hull, 5-O Ocean Gray turrets, 5-H Haze Gray superstructure, 20-B Deck Blue decks (`Iowa`, `Arizona`, `Cleveland`, `Fletcher`, `Enterprise`, `Independence`).
   - **IJN Kure / Sasebo Naval Grey:** dark blue-grey Kure/Sasebo steel (`#3A4148` / `#4A525A`), brown linoleum destroyer decks (`Samidare`, `Kagero`), weathered hinoki/teak battleship & flight decks (`Yamato`, `Musashi`, `Shinano`, `Shokaku`).
   - **RN Admiralty AP 507A/B/C:** Home Fleet dark/medium/light grey + teak/corticine decks (`Dasher`, `Hood`, `Illustrious`, `Flower` corvette).
   - **Kriegsmarine Hellgrau 50 / Dunkelgrau 51 / Baltikum:** medium-light Atlantic grey, dark steel superstructure trim, and contrasting Baltic-stripe hull bands with zero banned political symbols (`Bismarck`, `Graf Zeppelin`).
   - **Marine Nationale & Nordic Coastal:** pale Mediterranean blue-grey (`Jean Bart`, `Dunkerque`) and Baltic dark slate-grey (`Väinämöinen`, `Norge`, `Niels Juel`).

## `vessels.json` Specs, Naval AAA & Maritime Traffic Seeding

- **Historical combat parameters:** Author every Wave 1 ship in `game/assets/vehicles/vessels.json` with historical `activeFrom`/`activeTo` bounds (e.g., `bb-uss-arizona` active through `1941-12-07`, `bc-hms-hood` through `1941-05-24`, `cv-ijn-shinano` `1944-11-19..1944-11-29`, `bb-uss-iowa` from `1943-02-22`), displacement, max speed (`m/s`), turning circle diameter, `compartmentCount` (`4–6`), belt/deck/superstructure/armament RHA (`mm`), `cargoHazardClass` (`Magazine` / `Munitions` / `Fuel`), and ADR-0075 `deckAaaMountIds` (`<= 8` entries):
  - **USN ships:** `oerlikon-20mm`, `bofors-40mm`, `5in-38`.
  - **RN / Allied escorts:** `oerlikon-20mm`, `bofors-40mm`, `qf-4in`.
  - **Kriegsmarine ships:** `flakvierling-20mm`, `flak-37mm`, `flak-105-39`.
  - **IJN ships:** Use `jp-type96-25mm` and `jp-type89-127mm` once [Spec 0204](0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md) lands (or include those two IJN catalog IDs cleanly before wiring IJN ship entries so `AaaMobileMountManager` and `MaritimeVesselTests` have zero dangling mount IDs).
- **Multi-theatre maritime seeding:**
  - Add Solomons (`solomons-1942`) maritime lanes, ports, and carrier/Tokyo-Express task-force templates (`dd-ijn-samidare`, `dd-ijn-kagero`, `troopship-maru-hh`, `maru-freighter-kk`, `bb-ijn-yamato`, `cv-ijn-shokaku`, `dd-uss-fletcher`, `cl-uss-cleveland`, `cv-uss-enterprise`) — extending `Main.LivingWorld.MaritimeSeeding.cs` so globe-native theatres with authored maritime lanes are no longer unconditionally skipped.
  - Enrich Atlantic, North Sea, Baltic, and Mediterranean lanes in `game/assets/traffic/maritime_lanes.json` and `maritime_berths.json` with `cve-hms-dasher`, `corvette` (Flower hull), `bc-hms-hood`, `bb-mn-jean-bart`, `bb-mn-dunkerque`, `armed-freighter-xx`, `ocean-tug-goliath`, and Nordic coastal BBs gated strictly by `MissionDate`.

## Plan

1. [ ] Extend `VesselClass` with `AircraftCarrier = 7` in `MaritimeVesselCatalog.cs` and update `MaritimeHitGeometry.cs`, `MaritimeDamageModel.Modules.cs`, `MaritimeVesselRenderer.cs`, `Main.LivingWorld.Maritime.cs`, and `Main.LivingWorld.MaritimeSeeding.cs` with unit tests (`0 B/tick`).
2. [ ] Acquire vetted Wave 1 CC BY 4.0 `.glb` downloads locally outside Git, run mandatory binary glTF forensic audit (explicitly checking watchlist UIDs `6267ab80b28745a68d6d1357e1e0543a` and `dfc8b1756ce3419287a9e43a9b9dd21c`), and quarantine any failing file onto its verified fallback.
3. [ ] Author `tools/blender/vehicles/adapt_ccby_ships_wave2.py` with SketchUp/clutter stripping, waterline bisection, water-fill decimation (`<= 28k` tris, `<= 1.5 MB`, `0` embedded textures), and ADR-0015 colour-only PBR naval palettes; build and render-inspect all Wave 1 GLBs under `flock /tmp/iron-skies-blender.lock`.
4. [ ] Add Wave 1 archetypes to `game/assets/vehicles/vessels.json`, upgrade `corvette` and `battleship-bismarck` `modelPath` entries, update `MaritimeVesselTests.cs`, and add Solomons/Atlantic/Mediterranean lanes in `game/assets/traffic/maritime_lanes.json` & `maritime_berths.json`.
5. [ ] Update `art/reference-models/README.md`, `game/assets/vehicles/vessels/LICENSE`, `docs/assets-and-licensing.md`, and `game/export_presets.cfg` (`tools/gen_export_presets.py`); run Godot `--import` and GPU showcase visual QA (`naval-torpedo-strike` + carrier/capital review).
6. [ ] Pass all automated unit, license, lane, doc, file-size, `--living-world-test`, and full `tools/run_gates.sh` checks.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game -- --living-world-test
python3 tools/check_maritime_lanes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/workflow/retro.py check
./tools/run_gates.sh
```

- Every exported Wave 1 GLB passes automated glTF inspection: `0` images, `0` textures, `0` samplers, `<= 28,000` tris, `<= 1.5 MB`, waterline `Y = 0.0`, bow `-Z`, starboard `+X`.
- `MaritimeVesselRenderer` stays `<= 0.5 ms` GPU frame time at `64` active vessels and `0 B/tick` managed allocation in `MaritimeVesselSim` / `MaritimeHitGeometry` / `AaaMobileMountManager`.
- GPU visual captures under `flock -w 1800 /tmp/iron-skies-gpu.lock timeout 300` confirm clean waterline seating, crisp boot-top/anti-fouling separation, outward normals, and accurate starboard island alignment on carriers.

## Risks and decisions

- **Watchlist quarantine risk:** Both `6267ab80b28745a68d6d1357e1e0543a` (`USS Cleveland`, 55t) and `dfc8b1756ce3419287a9e43a9b9dd21c` (`KMS Bismarck`, 68t) carry large texture sets and must pass binary GLB forensic inspection before Blender import; pre-verified fallbacks (`da03808e0aa74ca89a237ce4da2ac29e`, `94f1132befd8411b9567bbfa4eec77de`, or existing procedural `battleship-bismarck.glb`) guarantee zero schedule block if either is rejected.
- **Package size discipline ([ADR-0013](../adr/0013-content-distribution.md)):** Capping `27` Wave 1 GLBs at `0.4–1.5 MB` each keeps total ship-model growth bounded (`~22–30 MB` total, zero external texture bloat).
- **Decoupled carrier flight ops:** Treating carriers initially as destructible maritime combatants/targets lets Pacific anti-carrier strikes ship immediately while flight-deck arrestor/catapult physics remain cleanly scoped to a separate spec.

## Remaining work

- Entire spec is planned (pending execution after [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)).

## Changelog

- 2027-01-02 — initial — Authored Spec 0202 covering `VesselClass.AircraftCarrier`, vetted CC BY 4.0 Wave 1 donor roster, forensic watchlist, `adapt_ccby_ships_wave2.py` pipeline, `vessels.json` integration, and verification gates.
