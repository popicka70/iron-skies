# 0205 — WW2 Ground Forces Wave 2: Multi-Theatre Armor, SPGs, Artillery, Strategic Rocket/Bunker Sites & Airfield Logistics

**Status:** planned
**Updated:** 2027-01-02
**Area:** vehicles, structures, airfields, traffic, combat, rendering, art, tools
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md), [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md), [Spec 0204](0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)

## Goal

Close Iron Skies' multi-theatre ground-target gaps across Eastern Front (Soviet), Western Europe (German/US/UK), Mediterranean (Italian/Commonwealth), and Solomon Islands (Japanese/USMC) battlefields: adapt `58` forensically vetted CC0 1.0 & CC BY 4.0 tanks, SPGs, armored cars, towed artillery, strategic V-1/V-2 rocket sites, Atlantic Wall/pillbox fortifications, airfield logistics vehicles/props, and Wehrmacht armored train cars into colour-only ADR-0015 GLBs (`<= 14k` tris, `0` embedded textures), add procedural Pacific palm-log bunkers & V-1 Ski-Site launch ramps, and wire them cleanly into `ground_vehicles.json`, `trains.json`, `strategic_facilities.json`, `AirfieldStructureLayout.cs`, and regional `RoadVehicleRoster.cs` / `RailConsistTemplates.cs` spawn tables.

## Current state

- `game/assets/vehicles/ground_vehicles.json` defines `19` road archetypes (`GroundVehicleCatalog.cs`, `GroundVehicleTypes.cs`), of which only `kv1_e` is Soviet (leaving Eastern Front columns missing `T-34`, `IS-2`, `SU-85`/`100`/`122`, `Katyusha`, `BA-64`, `ZiS-5`, `GAZ-67`), and zero Japanese or Italian ground vehicles exist. Six existing archetypes (`sherman_m4`, `m3_halftrack`, `wirbelwind`, `sdkfz_251`, `kubelwagen_82`, `willys_mb`) still use low-poly procedural meshes from `tools/blender/vehicles/build_ww2_ground_vehicles.py`.
- `game/assets/vehicles/trains.json` defines `14` rolling-stock archetypes (`RailConsistTemplates.cs`), including `armoured_gun_car_bp42` (`armored-gun-car.glb` by `AlexandrKovbasa1`), ready to accept matched `1.435 m` standard-gauge `Kommandowagen s.Sp.` and `Infanteriewagen s.Sp.` armored train cars.
- `game/assets/structures/strategic_facilities.json` & `game/scripts/World/StrategicFacilityKit.cs` render procedural `storage_tank`, `cracking_tower`, `sawtooth_hall`, `bunker`, and `magazine` batches, with no authored V-1 Ski-Site, V-2 launch pad, or Atlantic Wall coastal bunker GLBs yet.
- `game/scripts/World/AirfieldPropMeshes.cs` & `AirfieldStructureLayout.cs` already load adapted colour-only GLBs (`raf-j-hangar.glb`, `casemate-bunker.glb`, `french-house-ww2.glb`) via `AaaSiteRenderer.TryFlattenGlbForPropShader`.
- `src/IronSkies.FlightModel/Traffic/RoadVehicleRoster.cs` selects road convoy and parked-hub archetypes for `Axis`, `Allies`, `Soviet`, and `Neutral`, without theatre/region awareness (Eastern Front vs Western Europe vs Mediterranean vs Solomons).

## Requirements and constraints

- **Engine-free determinism & zero allocation:** `GroundVehicleCatalog.cs`, `GroundVehicleTypes.cs`, `RoadVehicleRoster.cs`, and `RailConsistTemplates.cs` stay `double`-only with `System.Text.Json` source-gen (`VehicleCatalogJsonContext`) and `0 B/tick` steady-state allocations (`AllocationProbe.MinAllocatedBytes == 0`).
- **Canonical coordinate conventions (strictly distinct by renderer!):**
  - **Road vehicles & trains** (`GroundVehicleRenderer.cs`, `TrainRenderer.cs`, `adapt_ccby_ground_wave2.py`): Blender `+X` forward, `+Z` up, `-Y` right, `Z = 0.0` tyre/track/railhead -> glTF 2.0 Y-up **`+X` forward, `+Y` up, `+Z` right, `Y = 0.0` contact** (`1.435 m` gauge for railcars).
  - **Fortifications, strategic sites & airfield props** (`StrategicFacilityKit.cs`, `AirfieldPropMeshes.cs`, `adapt_ccby_airfield_aaa.py`): Blender `+Y` forward, `+Z` up, `+X` right, `Z = 0.0` ground -> glTF 2.0 Y-up **`-Z` forward, `+Y` up, `+X` right, `Y = 0.0` contact**.
- **Poly, file-size, texture & GPU budgets:**
  - Road vehicles, artillery & armored railcars: **`<= 14,000` tris**, **`<= 900 KB`** GLB, `0` embedded images/textures/samplers (`POSITION+NORMAL` only).
  - Fortifications, bunkers, rockets & airfield props: **`<= 10,000` tris**, **`<= 750 KB`** GLB, `0` embedded textures.
  - `GroundVehicleRenderer` (`MaxModelVehiclesPerPool = 128`), `TrainRenderer`, and `StrategicFacilityKit` remain within `<= 0.5 ms` GPU overhead and `0 B/frame` allocations (`PrewarmModelBatches` called before `Main.CompactHeapForFlight()`).
- **Mandatory binary glTF forensic pre-gate & ADR-0015 clean-room policy:** Run `forensic_check_glb` over every downloaded `.glb` before Blender import (rejecting War Thunder / WoT / CoD / NinjaRipper / MudRunner / SketchUp Warehouse rip tokens); strip all embedded images/textures/UVs/color attributes/empties/custom split normals; assign 100% original Protected ADR-0015 colour-only PBR palettes compatible with `VertexColorModelLoader` (`BaseMaterial3D.AlbedoColor.SrgbToLinear()`). Zero banned political symbols.

## Mandatory Per-Model Strip & Cleanup Directives

`tools/blender/vehicles/adapt_ccby_ground_wave3.py` (new, following `adapt_ccby_ground_wave2.py` & `adapt_ccby_airfield_aaa.py`) MUST enforce these inspected per-donor geometric cleanups:

1. **`snrnsrk5` Soviet Heavy Tank Pack (`4ef5ac2028c0439b806a1c3fe298e67b`, 179,180 faces):** Pack contains 6 tanks in a row — **extract ONLY the 3 WW2 tanks on the left (`KV-1`, `IS-1`, `IS-2` with 122 mm muzzle brake & late glacis) and discard all 3 post-WW2 tanks (`IS-3`, `IS-4`, `T-10`) on the right!**
2. **`Prak` Flakpanzer IV Wirbelwind (`0995d38d4b1f4648b5c1bc1384f4eeaf`, 42,893 faces):** **MUST strip the placeholder helmeted crew figure standing inside the open-top 9-sided turret!**
3. **`Rysky` GAZ-67 (`3af0e1cd4eaa4b36b7497303e85ae295`, 55,764 faces):** Engine hood panel is modeled propped open — **close/reposition the open hood panel flush onto the engine bay on import!**
4. **`twilightfox` SU-122 (`42241721212741e68664e0d265fddceb`):** Strip floating demonstration 122 mm shell positioned to the left of the hull.
5. **`_JooL_` StuG III Ausf. G (`14e16abe7e8d4fb3888c92f4a72a487a`):** Strip rectangular white snow ground plane underneath tracks.
6. **`klopikc` PaK 40 & ZiS-3 Pair (`2c1247a637a247b3aae49e664646bc68`):** Split into two separate towed gun GLBs (`pak-40.glb`, `zis-3.glb`) and delete floating 3D label text.
7. **`artfletch` QF 25-Pounder (`b01ddd2143cc4cc9bc387530d5133e1d`):** Trim rectangular grass museum base slab cleanly at `Z = 0.0`.
8. **`dagrover` Festung IJmuiden M178 (`e9c63e300820417280aad0367859edd1`) & `lightdatavision` Rye Harbour Pillbox (`4e57ed6def3a4095884df4a68024ef9a`):** Trim outer dune/grass photogrammetry skirts watertight (matching `build_casemate_bunker()` in `adapt_ccby_airfield_aaa.py`), strip modern graffiti textures, and remove the modern electrical box on the Rye Harbour corner.
9. **`robinmikart` Opel Blitz Ambulance (`1d81ceaa4d0e4c29afdb893ed8fef919`) & American LaFrance Crash Tender (`9548e406e29e49e18a7ea39a4de1111d`):** Strip door cross / town lettering when applying neutral/military/airfield colour-only PBR.
10. **`mgg8` CC0 V-1 Flying Bomb (`168a3758a31c4c018b1a9fb009fe314f`, already downloaded & audited `CLEAN`, SHA-256 `82db694c874ece68`, `52,483` tris, `5.3 × 1.9 × 7.7 m`, `319.7 KB`, `airmuseums.co.uk/models/aircraft/fieseler-fi-103-v-1.glb`):** Unpack `EXT_meshopt_compression` via `npx -y @gltf-transform/cli copy` before Blender import, strip bundled materials/UVs, and export both trestle-parked (`v1-trestle.glb`) and ramp-mounted (`v1-flying-bomb.glb`) meshes.

## Vetted CC0 1.0 & CC BY 4.0 Donor Roster (Wave 2)

All URLs resolve as `https://sketchfab.com/3d-models/<uid>`. License is `CC BY 4.0` unless explicitly marked **`CC0 1.0`**.

### 1. Soviet Forces — Eastern Front Gap Closure (`game/assets/vehicles/ground/`)

| Target Archetype ID | Vehicle / Equipment | Grade | License | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | Length (m) |
| --- | --- | :---: | --- | --- | --- | ---: | --- | ---: |
| `t34_76` | T-34/76 Model 1942 Medium Tank | **A** | CC BY 4.0 | `1b931275d2b4416cb5d9a0f1034de1e8` | `Hsu.Pei.Ge` | 175,484 | `t34-76.glb` | 6.68 |
| `t34_85` | T-34/85 Medium Tank | **A** | CC BY 4.0 | `58d1ec1a786f4065a504da5ccf6fc7b5` | `Federico.Oviedo` | 610,094 | `t34-85.glb` | 8.10 |
| `is1_heavy` / `is2_heavy` | IS-1 & IS-2 Heavy Tanks *(WW2 extract only)* | **B** | CC BY 4.0 | `4ef5ac2028c0439b806a1c3fe298e67b` | `snrnsrk5` | 179,180 | `is1-heavy.glb`, `is2-heavy.glb` | 8.56 / 9.90 |
| `su_122` | SU-122 Self-Propelled Howitzer | **B** | CC BY 4.0 | `42241721212741e68664e0d265fddceb` | `twilightfox` | 519,923 | `su-122.glb` | 6.95 |
| `su_85` | SU-85 Tank Destroyer | **A** | CC BY 4.0 | `2fb9d8a5caa247bbb5a5eb2518f3e0b2` | `Hsu.Pei.Ge` | 166,519 | `su-85.glb` | 8.15 |
| `su_100` | SU-100 Tank Destroyer | **A** | CC BY 4.0 | `b31f0902aa554702bb265700ce655b25` | `Hsu.Pei.Ge` | 168,357 | `su-100.glb` | 9.45 |
| `bm13_katyusha` | BM-13N Katyusha Rocket Truck | **A** | CC BY 4.0 | `bb46c77dc61b46a0be797fe12aa9a36e` | `TomattoNutshell` | 205,704 | `bm13-katyusha.glb` | 7.15 |
| `ba_64` | BA-64 Armored Reconnaissance Car | **A** | CC BY 4.0 | `4140c251acb9462d8a421a9d215b029b` | `stasmaltsev` | 325,358 | `ba-64.glb` | 3.66 |
| `gaz_67` | GAZ-67 4×4 Military Utility Car *(close hood)* | **B** | CC BY 4.0 | `3af0e1cd4eaa4b36b7497303e85ae295` | `Rysky` | 55,764 | `gaz-67.glb` | 3.35 |
| `zis_5` | ZiS-5 Soviet Military Cargo Truck | **B** | CC BY 4.0 | `78d4f763fc254920aa584f5b2128db43` | `alex.yefremov` | 19,336 | `zis-5.glb` | 6.06 |
| `zis_2_at` | 57 mm ZiS-2 Anti-Tank Gun (ZiS-3 Carriage) | **A** | CC BY 4.0 | `61e3cb4b62ad48b186596b0cd88fc156` | `sergey.s.filin` | 50,338 | `zis-2-at.glb` | 6.80 |

*(Clean backups: `01af3ca4a7bf41ebbd5f1986edeb77fd` `RomanGurd` T-34/85 34,652f; `5bb85c4490b84aefa24459be0e09aaf0` `Tkachenko_TRV` ZiS-5 intact+wrecked trio 82,194f.)*

### 2. German Forces — Armor, Tank Destroyers, Halftracks & Anti-Tank (`game/assets/vehicles/ground/`)

| Target Archetype ID | Vehicle / Equipment | Grade | License | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | Length (m) |
| --- | --- | :---: | --- | --- | --- | ---: | --- | ---: |
| `panther_g` | PzKpfw V Panther Ausf. G | **A** | CC BY 4.0 | `a876fc53e6ec4c849adebe1bce1ce887` | `dan11l11l` | 386,263 | `panther-g.glb` | 8.66 |
| `tiger_ii` | PzKpfw VI Ausf. B Tiger II (Henschel) | **A** | CC BY 4.0 | `f33fc5fbaef04727b4f9b9a1230084d6` | `pechy.v` | 252,050 | `tiger-ii.glb` | 10.29 |
| `panzer_iii_l` | PzKpfw III Ausf. L Medium Tank | **A** | CC BY 4.0 | `edeb4c4cbb3543a98526a9fdbf9c11c0` | `jimhatama` | 59,559 | `panzer-iii-l.glb` | 6.28 |
| `panzer_ii` | PzKpfw II Light Tank | **A** | CC BY 4.0 | `c45f980006a541ebbecb4ccdf1a8f54d` | `vmatthew` | 365,517 | `panzer-ii.glb` | 4.81 |
| `stug_iv` | StuG IV Assault Gun | **A** | CC BY 4.0 | `6bbee57f422348abb2e480c932fb36bd` | `M1RON` | 138,186 | `stug-iv.glb` | 6.70 |
| `stug_iii_g` | StuG III Ausf. G Assault Gun *(strip snow plane)* | **B** | CC BY 4.0 | `14e16abe7e8d4fb3888c92f4a72a487a` | `_JooL_` | 245,034 | `stug-iii-g.glb` | 6.85 |
| `hetzer` | Jagdpanzer 38(t) Hetzer | **A** | CC BY 4.0 | `2fdb125a6c1d460284ea04f0310da812` | `pechy.v` | 293,082 | `hetzer.glb` | 6.38 |
| `jagdtiger` | Jagdtiger Heavy Tank Destroyer | **A** | CC BY 4.0 | `0a1e08cf55ab476582ce19ff8d30155a` | `adipriatna` | 532,764 | `jagdtiger.glb` | 10.65 |
| `wirbelwind` *(upgrade)* | Flakpanzer IV Wirbelwind *(strip turret crew!)* | **B** | CC BY 4.0 | `0995d38d4b1f4648b5c1bc1384f4eeaf` | `Prak` | 42,893 | `wirbelwind.glb` | 5.92 |
| `sdkfz_251` *(upgrade)* | Sd.Kfz. 251/9 'Stummel' Halftrack | **A** | CC BY 4.0 | `afd59bd8666c4c3c9ad5a2d964342900` | `pechy.v` | 159,119 | `sdkfz-251.glb` | 5.80 |
| `pak_38` | 5 cm PaK 38 Anti-Tank Gun | **A** | CC BY 4.0 | `14b502dd874c4b0a9964a208df944484` | `Army_boy` | 114,794 | `pak-38.glb` | 4.75 |
| `pak_40` / `zis_3` | 7.5 cm PaK 40 & 76 mm ZiS-3 Pair *(split + strip labels)* | **B** | CC BY 4.0 | `2c1247a637a247b3aae49e664646bc68` | `klopikc` | 51,358 | `pak-40.glb`, `zis-3.glb` | 6.20 / 6.09 |

### 3. US & UK / Commonwealth Forces (`game/assets/vehicles/ground/`)

| Target Archetype ID | Vehicle / Equipment | Grade | License | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | Length (m) |
| --- | --- | :---: | --- | --- | --- | ---: | --- | ---: |
| `sherman_m4` *(upgrade)* | M4A3(75) Sherman Medium Tank | **A** | CC BY 4.0 | `8766b7d04637437e884c511f89126a98` | `barking_dogo` | 279,188 | `sherman-m4.glb` | 5.91 |
| `sherman_firefly` | Sherman VC Firefly (17-pounder) | **A** | CC BY 4.0 | `c903938af7f347dc9c64cda035e9f7ab` | `barking_dogo` | 328,246 | `sherman-firefly.glb` | 7.77 |
| `m3a1_stuart` | M3A1 Stuart Light Tank | **B** | CC BY 4.0 | `1392409ee2ed4ef4907b03abe128e575` | `adamero33susuwu33` | 203,945 | `m3a1-stuart.glb` | 4.53 |
| `m26_pershing` | M26 Pershing Heavy Tank | **A** | CC BY 4.0 | `7a90f9f5250a4ab28c744684e7055558` | `Artemis03` | 71,774 | `m26-pershing.glb` | 8.65 |
| `m3_halftrack` *(upgrade)* | M3 Armored Personnel Halftrack | **A** | CC BY 4.0 | `b8632849332f47868a82b0ce8408cbbb` | `D0K` | 1,474,158 | `m3-halftrack.glb` | 6.17 |
| `churchill_iv` | Churchill Mk III/IV Infantry Tank | **A** | CC BY 4.0 | `278e198e0e454e27af7298aa2a6b9d57` | `moltentoastwizzard` | 204,106 | `churchill-iv.glb` | 7.44 |
| `cromwell_iv` | Cromwell Mk IV Cruiser Tank | **A** | CC BY 4.0 | `373a8bb8189b42a690a51d41170280d1` | `rks.sdsk` | 398,530 | `cromwell-iv.glb` | 6.35 |
| `universal_carrier` | Universal Carrier Mk II (Bren Carrier) | **A** | CC BY 4.0 | `7ae49e2042f447dc983a567b85423b8e` | `artfletch` | 81,742 | `universal-carrier.glb` | 3.65 |
| `daimler_mk2` | Daimler Armoured Car Mk II | **A** | CC BY 4.0 | `1263c0deebc34b918d973d2fd2ccacbd` | `EddyNL` | 96,067 | `daimler-mk2.glb` | 3.96 |
| `humber_mk4` | Humber Armoured Car Mk IV | **A** | CC BY 4.0 | `0d68b9291c704de5b340f9d39659a1f7` | `crazyyuan` | 28,452 | `humber-mk4.glb` | 4.57 |
| `long_tom_155mm` | 155 mm M1/M2 'Long Tom' Heavy Field Gun | **A** | CC BY 4.0 | `efc0e89a6eab47baa2d69de5be0bec8b` | `Belmaks` | 306,152 | `long-tom-155mm.glb` | 10.30 |
| `qf_25pdr` | Ordnance QF 25-Pounder *(trim base slab)* | **B** | CC BY 4.0 | `b01ddd2143cc4cc9bc387530d5133e1d` | `artfletch` | 378,908 | `qf-25pdr.glb` | 4.65 |

### 4. Japanese & Italian Forces — Solomons & Mediterranean (`game/assets/vehicles/ground/`)

| Target Archetype ID | Vehicle / Equipment | Grade | License | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | Length (m) |
| --- | --- | :---: | --- | --- | --- | ---: | --- | ---: |
| `jp_type95_hago` | Type 95 Ha-Go Light Tank | **A** | CC BY 4.0 | `9ebd80d2ea12441dae8e41ad695d939d` | `JesperLandin` | 82,846 | `jp-type95-hago.glb` | 4.30 |
| `jp_type97_chiha` | Type 97 Chi-Ha Medium Tank (57 mm) | **A** | CC BY 4.0 | `065a12f663a3437da8b3c5a7d4504767` | `sashha.` | 97,378 | `jp-type97-chiha.glb` | 5.55 |
| `jp_type97_chiha_kai` | Type 97 Shinhoto Chi-Ha Kai (47 mm) | **A** | CC BY 4.0 | `f1228ae5671549f9915fc995dfbcdb69` | `sashha.` | 102,580 | `jp-type97-chiha-kai.glb` | 5.55 |
| `jp_coastal_14cm` | IJN 14 cm/50 Type 3 Shielded Coastal Gun | **A** | CC BY 4.0 | `a87525567d1e4ab8a1ee10f1a5f3a3ec` | `ThomasBeerens` | 223,419 | `jp-coastal-14cm.glb` | 7.20 |
| `it_m13_40` | Carro Armato M13/40 Medium Tank | **A** | CC BY 4.0 | `6f458ef189744e80be4f430fcffa959b` | `Hsu.Pei.Ge` | 247,910 | `it-m13-40.glb` | 4.92 |
| `it_m15_42` | Carro Armato M15/42 Medium Tank | **A** | CC BY 4.0 | `fd4196a368d949e58abfc44251f39654` | `jpo1703` | 305,625 | `it-m15-42.glb` | 5.09 |
| `it_semovente_105` | Semovente da 105/25 M43 Assault Gun | **B** | CC BY 4.0 | `c9f0db70a5084045839958cfa899676c` | `ArthurF22` | 5,948 | `it-semovente-105.glb` | 5.07 |
| `it_l3_33` | L3/33 (CV-33 / L3/35) Tankette | **A** | CC BY 4.0 | `ec19198adace49c3bd381037ff4f5425` | `Tom.McCahey` | 53,332 | `it-l3-33.glb` | 3.17 |

### 5. Fortifications, Strategic Rockets, Airfield Logistics & Armored Trains

| Target System / ID | Asset | Grade | License | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | Placement / Integration |
| --- | --- | :---: | --- | --- | --- | ---: | --- | --- |
| Strategic Crossbow | **Fieseler Fi 103 / V-1 Flying Bomb** *(audited `CLEAN`, SHA-256 `82db694c874ece68`)* | **A** | **CC0 1.0** | `168a3758a31c4c018b1a9fb009fe314f` | `mgg8` | 52,483 | `game/assets/structures/models/v1-flying-bomb.glb`, `v1-trestle.glb` | Pas-de-Calais Crossbow Ski-Sites (`strategic_facilities.json`) + procedural `v1-ski-site-ramp.glb`! |
| Strategic Rocket | V-2 (A-4) Ballistic Rocket *(backup `a77d8db1d64546c6ab1b338e592bb82c`, `Mad_Lobster_Workshop`, 32,388f, Gr.A)* | **B** | CC BY 4.0 | `c12726a34e534e53af7134e22b1f9cca` | `Diccbudd` | 3,176 | `game/assets/structures/models/v2-rocket.glb` | Peenemünde / Hague V-2 launch sites (`strategic_facilities.json`). |
| Coastal Fort | Atlantic Wall Concrete Observation / MG Bunker | **B** | CC BY 4.0 | `65a0b82826f440d9aef3181946881c2b` | `Tactical_Beard` | 834 | `game/assets/structures/models/atlantic-wall-bunker.glb` | Coastal battery / Normandy beachhead strongpoints. |
| Coastal Fort | Festung IJmuiden Atlantikwall M178 Bunker | **B** | CC BY 4.0 | `e9c63e300820417280aad0367859edd1` | `dagrover` | 290,576 | `game/assets/structures/models/atlantikwall-m178.glb` | Heavy concrete coastal casemate (`strategic_facilities.json` & airfields). |
| Pillbox | British Coastal Pillbox (Rye Harbour) | **B** | CC BY 4.0 | `4e57ed6def3a4095884df4a68024ef9a` | `lightdatavision` | 99,922 | `game/assets/airfields/models/uk-coastal-pillbox.glb` | Southern England airfields & coastal defences (`AirfieldStructureLayout.cs`). |
| Pillbox | Dutch 'Stekelvarken S3' Concrete Kazemat | **B** | CC BY 4.0 | `f409a77deaaf4e3888d47f76ec48dbdd` | `sjoerdnijkerk` | 2,052 | `game/assets/airfields/models/dutch-kazemat-s3.glb` | Low Countries / Channel airfields & crossings. |
| Field Fort | Modular WW2 Trench & Pillbox Set | **B** | CC BY 4.0 | `f91624a4e7bd4832ba06f8f7f3ff45e5` | `Richi11` | 17,518 | `game/assets/airfields/models/ww2-trench-kit.glb` | Frontline & airfield perimeter trench sections. |
| Beach Obstacle | Czech Hedgehog Anti-Tank Obstacle | **A** | CC BY 4.0 | `cfa712e8851a4881989ea890bfc6910e` | `GrostyBoi` | 1,972 | `game/assets/airfields/models/czech-hedgehog.glb` | Normandy beachhead rows & road checkpoints. |
| Road / Airfield | Opel Blitz Ambulance / Radio Box Van | **A** | CC BY 4.0 | `1d81ceaa4d0e4c29afdb893ed8fef919` | `robinmikart` | 70,071 | `game/assets/vehicles/ground/opel-blitz-radio-van.glb` | Axis convoy & parked Luftwaffe airfield support (`opel_blitz_van`). |
| Airfield Crash | 1940s American LaFrance Fire Truck (Crash Tender) | **A** | CC BY 4.0 | `9548e406e29e49e18a7ea39a4de1111d` | `robinmikart` | 137,336 | `game/assets/vehicles/ground/airfield-crash-tender.glb` | Parked beside RAF/USAAF control towers (`airfield_crash_tender`). |
| Road Upgrade | Willys MB Jeep w/ .50 cal M2HB Pedestal | **A** | CC BY 4.0 | `80c3dd34239a402f83e09cd93fe0c6a7` | `jeandiz` | 491,488 | `game/assets/vehicles/ground/willys-mb.glb` | Upgrades procedural `willys-mb.glb` (`willys_mb`). |
| Road Upgrade | VW Type 82 Kübelwagen Military Car | **A** | CC BY 4.0 | `61bc53d45f444c28a42455ad41438955` | `kryoxshade` | 1,151,070 | `game/assets/vehicles/ground/kubelwagen-82.glb` | Upgrades procedural `kubelwagen-82.glb` (`kubelwagen_82`). |
| Airfield Props | WW2 Fuel Drums & Tarped Supply Pallet Pack | **A** | CC BY 4.0 | `0c6f87ea51234a328b106ee220827595` | `vmatthew` | 75,760 | `game/assets/airfields/models/ww2-supply-drums.glb` | Dispersal bays & supply depots (`AirfieldStructureLayout.cs`). |
| Armored Train | Kommandowagen s.Sp. Command Railcar | **A** | CC BY 4.0 | `aac1772f1d004919a2e95fc75e3387b5` | `AlexandrKovbasa1` | 21,618 | `game/assets/vehicles/trains/armored-command-car.glb` | `kommandowagen_ssp` in `trains.json` + `RailConsistTemplates.cs` (1.435 m gauge). |
| Armored Train | Infanteriewagen s.Sp. Infantry Railcar | **A** | CC BY 4.0 | `8529da6c7a4f486fb4a2f33e5cfabb83` | `AlexandrKovbasa1` | 21,121 | `game/assets/vehicles/trains/armored-infantry-car.glb` | `infanteriewagen_ssp` in `trains.json` + `RailConsistTemplates.cs` (1.435 m gauge). |

## Procedural Companion Builds (`tools/blender/vehicles/build_ww2_fortification_gaps.py`, new)

100% original Protected ADR-0015 procedural Blender models (`<= 6,000` tris each, `0` embedded textures):
1. **`game/assets/structures/models/v1-ski-site-ramp.glb`:** Authentic 48 m inclined Walter catapult launch ramp + concrete non-magnetic calibration pad + curved "ski" storage bunker paired directly with the CC0 `v1-flying-bomb.glb` (`168a3758a31c4c018b1a9fb009fe314f`).
2. **`game/assets/airfields/models/pacific-log-bunker.glb`:** Palm-log, coral-rock, and sandbag Pacific pillbox/revetment closing the zero-Sketchfab `fort_pacific_pillbox` gap for Guadalcanal / Munda / Rabaul (`solomons-1942`).

## Catalog, Theatre Roster & Facility Wiring

1. **`game/assets/vehicles/ground_vehicles.json` & `RoadVehicleRoster.cs`:**
   - Add all Wave 2 road/armor/SPG/artillery archetypes with accurate `activeFrom`/`activeTo`, directional RHA (`FrontMm`, `SideMm`, `RearMm`, `TopMm`), `1..3` oriented hitboxes (`EngineOrBoiler`, `HullOrCargo`, `TurretOrAa`), `cargoHazard` (`Ammunition` / `Fuel` / `Troops` / `FlakMount`), and `modelPath`.
   - Upgrade existing procedural `modelPath` targets (`sherman-m4.glb`, `m3-halftrack.glb`, `wirbelwind.glb`, `sdkfz-251.glb`, `willys-mb.glb`, `kubelwagen-82.glb`) in place so existing missions and tests automatically receive hero silhouettes.
   - Extend `RoadVehicleRoster.cs` with an optional region/theatre parameter (defaulting cleanly to Europe for backward compatibility) so **Eastern Front** spawns `t34_76`, `t34_85`, `is2_heavy`, `su_122`, `su_85`, `su_100`, `bm13_katyusha`, `ba_64`, `gaz_67`, `zis_5` (and Soviet SPAA `zis6_quad_maxim` from [Spec 0204](0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)); **Western Europe** spawns `panther_g`, `tiger_ii`, `stug_iv`, `hetzer`, `sherman_firefly`, `churchill_iv`, `cromwell_iv`, `m26_pershing`, `universal_carrier`, `daimler_mk2`; **Mediterranean / North Africa** spawns `it_m13_40`, `it_m15_42`, `it_semovente_105`, `it_l3_33`, `panzer_iii_l`, `panzer_ii`, `m3a1_stuart`, `daimler_mk2`; and **Solomons (`solomons-1942`)** spawns `jp_type95_hago`, `jp_type97_chiha`, `jp_type97_chiha_kai`, `m3a1_stuart`, `sherman_m4`, `willys_mb`.
2. **`game/assets/vehicles/trains.json` & `RailConsistTemplates.cs`:**
   - Add `kommandowagen_ssp` and `infanteriewagen_ssp` (`VehicleCategory.ArmoredGunCar`, `gaugeMm: 1435`, `lengthM: 7.0`) and weave them into Axis armored BP-42 moving & parked consists.
3. **`game/assets/structures/strategic_facilities.json`, `StrategicFacilityKit.cs` & `AirfieldStructureLayout.cs`:**
   - Add optional `"modelPath"` support on `StrategicComponentSpec` / `StrategicFacilityKit` (reusing `AaaSiteRenderer.TryFlattenGlbForPropShader` for `airfield_prop.gdshader` MultiMesh batches) to render Pas-de-Calais V-1 Ski-Site complexes (`v1-ski-site-ramp.glb` + `v1-flying-bomb.glb`, `ammo-depot` / `fuel-depot` / `reinforced-bunker` hazard profiles from `hazard_properties.json`), V-2 launch sites (`v2-rocket.glb`), Flak towers (split from `1056ea79c3154aadb775e958924fd4c3` in [Spec 0204](0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)), and Atlantic Wall coastal strongpoints (`atlantic-wall-bunker.glb`, `atlantikwall-m178.glb`, `jp-coastal-14cm.glb`).
   - Register `uk-coastal-pillbox`, `dutch-kazemat-s3`, `ww2-trench-kit`, `czech-hedgehog`, `ww2-supply-drums`, and `pacific-log-bunker` in `AirfieldPropMeshes.cs` & `AirfieldStructureLayout.cs` for regional airfield templates.

## Plan

1. [ ] Acquire vetted Wave 2 CC BY 4.0 `.glb` downloads locally outside Git (confirming CC0 `168a3758a31c4c018b1a9fb009fe314f` V-1 is already `CLEAN`, SHA-256 `82db694c874ece68`) and run mandatory binary glTF forensic checks across every file.
2. [ ] Author `tools/blender/vehicles/adapt_ccby_ground_wave3.py` enforcing all `10` per-model strip/edit rules (`snrnsrk5` WW2-only split, `Prak` crew strip, `Rysky` hood close, `SU-122` shell strip, `StuG III` snow plane, `klopikc` split, photogrammetry skirt trims, `mgg8` V-1 meshopt unpack), water-fill decimation (`<= 14k` tris vehicles / `<= 10k` tris props, `0` embedded textures), and ADR-0015 colour-only PBR palettes; build & visually inspect renders under `flock /tmp/iron-skies-blender.lock`.
3. [ ] Author `tools/blender/vehicles/build_ww2_fortification_gaps.py` for procedural `v1-ski-site-ramp.glb` and `pacific-log-bunker.glb`.
4. [ ] Populate `game/assets/vehicles/ground_vehicles.json`, `game/assets/vehicles/trains.json`, `RoadVehicleRoster.cs`, and `RailConsistTemplates.cs`, updating `GroundVehicleAndTrainTests.cs` (including theatre/date filtering and `0 B/tick` allocation assertions).
5. [ ] Add optional authored-GLB `MultiMeshInstance3D` batching to `StrategicFacilityKit.cs`, add Crossbow V-1 / V-2 / coastal-bunker sites to `game/assets/structures/strategic_facilities.json`, and wire airfield props into `AirfieldPropMeshes.cs` & `AirfieldStructureLayout.cs`.
6. [ ] Update `art/reference-models/README.md`, `game/assets/vehicles/ground/LICENSE`, `game/assets/vehicles/trains/LICENSE`, `game/assets/airfields/models/LICENSE`, `game/assets/structures/models/LICENSE` (new), `docs/assets-and-licensing.md`, and `game/export_presets.cfg`; run Godot `--import`, GPU visual QA, and full verification gates.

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

- Every exported Wave 2 GLB passes automated glTF verification: `0` images, `0` textures, `0` samplers, `<= 14,000` tris (`<= 900 KB`) for vehicles/railcars, `<= 10,000` tris (`<= 750 KB`) for fortifications/props, `Y = 0.0` contact, exact orientation (`+X` forward for road/rail, `-Z` forward for structures/airfield props), and `1.435 m` rail gauge for armored train cars.
- Visual render inspection explicitly confirms: zero Cold War tanks (`IS-3`/`IS-4`/`T-10`) in `is1-heavy.glb` / `is2-heavy.glb`, zero crew mannequin inside `wirbelwind.glb`, closed flush engine hood on `gaz-67.glb`, and clean ground seating on photogrammetry bunkers/pillboxes.
- `GroundVehicleRenderer`, `TrainRenderer`, and `StrategicFacilityKit` remain `<= 0.5 ms` GPU and `0 B/tick` steady-state managed allocation across Europe, Kursk, Mediterranean, and Solomons theatres.

## Risks and decisions

- **Multi-stage PR slicing:** Wave 2 covers `58` vetted donors (`61` adapted GLBs after splitting `snrnsrk5` `IS-1`/`IS-2`, `klopikc` `PaK 40`/`ZiS-3`, and `mgg8` `v1-trestle`/`v1-flying-bomb`) plus `2` procedural builds across vehicles, trains, fortifications, and airfield props; implementers may land it cleanly as two sequential PRs (`Wave 2A: Multi-Theatre Armor, Artillery & Armored Trains` and `Wave 2B: V-1/V-2 Strategic Sites, Fortifications & Airfield Logistics`) under this single spec to keep reviews and binary asset deltas crisp.
- **Package size discipline ([ADR-0013](../adr/0013-content-distribution.md)):** Capping `63` colour-only GLBs at `0.2–0.9 MB` (`~26–36 MB` combined, `0` external texture maps) keeps installer growth well within ADR-0013 limits while replacing primitive stand-ins across four theatres.
- **Line-cap headroom:** `Main.LivingWorld.Roads.cs` (`1,198` lines) and `Main.LivingWorld.cs` (`1,161` lines) are near the `1,200`-line hard cap; route all new `StrategicFacilityKit` model-loading code into a dedicated new partial `game/scripts/World/StrategicFacilityKit.ModelLoader.cs` and theatre roster lookups into `RoadVehicleRoster.cs`.

## Remaining work

- Entire spec is planned (pending execution after [Spec 0204](0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)).

## Changelog

- 2027-01-02 — initial — Authored Spec 0205 covering Soviet, German, US/UK, Japanese, and Italian ground vehicles/artillery, CC0 V-1 & V-2 strategic sites, fortifications, airfield logistics, Wehrmacht armored train cars, mandatory per-model strip rules, and verification gates.
