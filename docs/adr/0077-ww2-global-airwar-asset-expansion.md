# ADR-0077 — Phased WW2 Global Airwar Asset Expansion: One-by-One Tier A Aircraft & Theatre-Paced Naval/Ground Fleet Integration

- **Status:** Accepted
- **Date:** 2027-01-02
- **Extends:** [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0012](0012-multi-engine-propulsion.md), [ADR-0013](0013-content-distribution.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0019](0019-weapons-ballistics-and-payloads.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0033](0033-destructible-ground-vehicles-and-trains.md), [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md), [ADR-0035](0035-destructible-integrated-aaa-and-radars.md), [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md), [ADR-0046](0046-non-pilot-crew-stations-architecture.md), [ADR-0064](0064-crew-station-ui-mode-and-weapon-separation.md), [ADR-0065](0065-data-driven-landing-gear.md), [ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md), [ADR-0069](0069-realistic-ww2-aaa-fire-control-and-ballistics.md), [ADR-0073](0073-modular-aircraft-livery-markings-and-immatriculation.md), [ADR-0074](0074-multi-region-globe-theatres-and-solomon-islands.md), [ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md), [ADR-0076](0076-single-universal-round-earth-globe.md)

## Context

Iron Skies currently ships **54 flyable Tier A aircraft** (`49` WW2 + `5` WW1, including the first Imperial Japanese Navy fighter `a6m2` in [Spec 0183](../specs/0183-he177-greif-and-a6m2-zero.md)), the `solomons-1942` South Pacific theatre ([ADR-0074](0074-multi-region-globe-theatres-and-solomon-islands.md)), North Africa coverage ([Spec 0025](../specs/0025-north-africa-theatre.md)), the single universal round-Earth globe architecture ([ADR-0076](0076-single-universal-round-earth-globe.md)), and multi-zone maritime damage, aerial torpedoes, naval AAA, and convoy spacing ([ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)).

To sustain authentic air combat across the Pacific (Solomons, Coral Sea, Midway, New Guinea, Home Islands), the Mediterranean/North Africa (Malta, Western Desert, Sicily, Italy), the Eastern Front, and Western Europe/Atlantic, four major content gaps remain:

1. **Japanese WW2 aviation (IJN & IJA):** Only `a6m2` is flyable today; carrier dive/torpedo bombers, land-based twin-engine strike aircraft, late-war interceptors, and Imperial Japanese Army Air Service fighters/bombers are absent.
2. **Italian WW2 aviation (Regia Aeronautica, ANR, and Co-Belligerent ICBAF):** Zero Italian aircraft and no `AircraftNationality.Italy` classification or Breda-SAFAT/Siluro F200 ordnance exist today.
3. **WW2 naval fleet breadth:** `vessels.json` lacks aircraft carriers (`VesselClass.AircraftCarrier`), Pacific/Axis capital ships, cruisers, destroyers, amphibious landing craft, fast attack craft, and diverse submarines needed to exercise [ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md) across theatres.
4. **WW2 AAA, radar, and ground forces:** `AaaSiteRenderer` reuses a single `flak-88-18.glb` model and geometric primitives across 31 cataloged equipment types; Pacific/Italian AAA, WW2 early-warning/fire-control radars, and Soviet/Pacific/Mediterranean/late-war European armor and fortifications are missing or placeholder.

A systematic public-domain and CC BY 4.0 3D asset survey across Sketchfab and `airmuseums.co.uk` evaluated **233 WW2 airwar slots** across these four domains (`43` Japanese aircraft, `28` Italian aircraft, `78` naval vessels, `84` ground force & AAA slots). After rejecting **248** candidates for game-rip signatures, FlightGear GPL bundling, SketchUp 3D Warehouse re-uploads, or insufficient fidelity, the vetted catalog covers **149 slots** with **265 open-licensed donor models** (`38` CC0 1.0 + `227` CC BY 4.0; `39` already downloaded and forensically screened with `38` `CLEAN` and `1` `NEEDS_STRIP_REVIEW` for empty nodes; `226` pending authenticated Sketchfab download) and documents **84 explicit clean-room coverage gaps** (`10` Japanese aircraft, `17` Italian aircraft, `31` naval vessels, `26` ground force slots) for procedural or blueprint-loft Blender authoring.

Attempting to absorb these assets in bulk would destroy the engineering quality bar that makes every Iron Skies aircraft cohesive. We therefore establish a formal, phased expansion architecture.

## Decision

### 1. Strict One-Aircraft-Per-Spec / One-Aircraft-Per-PR Policy (Full Tier A Parity)

Every flyable aircraft added from [Spec 0195](../specs/0195-aircraft-aichi-d3a1-val.md) onward **must be specified, engineered, visually reviewed, gated, and merged strictly one aircraft at a time (one aircraft per spec, one aircraft per PR)** at full Tier A parity.

Each flyable Iron Skies aircraft couples **14 distinct subsystems** that cannot be safely batched across multiple airframes in one PR:

1. **Historical research & outline verification:** Published flight-test/handbook dossier (`docs/research/` + per-aircraft `validation.md` held to `±3%` speed, `±5%` climb, `±5%` stall) and independently digitised `art/aircraft/<id>/side_profile.toml` (`tools/check_side_profile.py`).
2. **Clean-room exterior geometry & break hierarchy:** Blender builder (`tools/blender/build_<id>.py`), 32 break pieces (`Part_*` / `Stub_*`, [ADR-0020](0020-inflight-structural-failure-and-damage-model.md) / [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md)), plane-bisected zero-pivot control surfaces (`check_flap_kinematics.py`, `check_fin_tip.py`, `check_spine_slits.py`), LOD0–2 (`tools/blender/build_lods.py`), and billboard impostor (`tools/make_imposter.py`).
3. **Data-driven landing gear:** Rigid articulated `art/aircraft/<id>/gear.toml` → `gear.json` ([ADR-0065](0065-data-driven-landing-gear.md)), verified by `tools/blender/audit_gear.py` and `LandingGearRigTests`.
4. **Original 4K PBR skin & modular 3-layer livery:** 100% project-original 4K PBR airframe skin (`build_<id>_skin.py`, [ADR-0015](0015-open-code-protected-assets.md)), verified by `check_airframe_skin.py`, `check_normal_maps.py`, and BC7 compression (`tools/aircraft_texture_import.py`), plus decoupled base-camo/markings/immatriculation manifest `livery.json` ([ADR-0073](0073-modular-aircraft-livery-markings-and-immatriculation.md), Spec 0180 zero-dead-end and zero-orphan invariants in `tests/python/test_livery_assets.py`).
5. **Zero-defect hero 3D cockpit:** Standalone `<id>_cockpit.glb` + `cockpit_geometry.toml`, passing `tools/blender/check_cockpit_geometry.py` (`0` authored-part defects, `[bar_ends]`, `[layout]`, extended-head `[see_through]`), `tools/check_cockpit_parts.py`, calibrated optical reflector/telescopic sights, and armoured windscreen refraction (`measure_windscreen_geometry.py`).
6. **Articulated 3D non-pilot crew & gunner stations:** For every multi-crew aircraft, `<id>_stations.glb`, `crew.json`, and `gunners.json` ([ADR-0046](0046-non-pilot-crew-stations-architecture.md) / [ADR-0064](0064-crew-station-ui-mode-and-weapon-separation.md)), passing `check_crew_stations.py --strict-starts` and `check_gun_arcs.py` (`0` self-hits), with Spec 0069 auto-level pilot handoff.
7. **Deterministic zero-allocation 6-DOF aerodynamics & damage coupling:** Custom `aircraft.json`, `aero.csv`, multi-engine feathering/asymmetry ([ADR-0012](0012-multi-engine-propulsion.md)), and `damage.json` coupled aero/systems/thermals/fire ([ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md), `check_damage_data.py`).
8. **Geometry-verified weapons, bombing & torpedoes:** Aligned muzzles (`check_gun_placement.py`), historical belts (`ammunition.json`, [ADR-0019](0019-weapons-ballistics-and-payloads.md) / [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md)), `bombing.json`, `loadouts.json`, bomb-bay interlocks, dive brakes, and aerial torpedoes ([ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) / [ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)).
9. **Calibrated physical acoustics:** Engine/propeller/cannon acoustic parameterization per [Spec 0187](../specs/0187-realistic-engine-damage-and-cannon-audio.md).
10. **Runtime, UI & export wiring:** `Gallery.cs`, `Launcher.cs`, `Main.cs`, `AircraftVisual.cs`, `DamageDecals.cs`, `SpitfireCockpitMotionModel.cs`, `SinglePlayerAircraftSummaryModel.cs`, `game/export_presets.cfg`, and `aero.csv.import` (`importer="keep"`).
11. **29-language localization parity:** Complete key parity across `game/assets/locale/*.json` (`tools/check_locales.py`).
12. **Automated flight/envelope tests & takeoff golden:** Dedicated `<Type>DataTests.cs`, `AircraftFactionResolverTests`, `FleetEnvelopeTests`, and pinned headless `--takeoff-test` golden (`tools/check_takeoffs.py`).
13. **Mandatory reimport & Aircraft Gallery visual QA:** Isolated-`XDG_DATA_HOME` `godot --headless --path game --import`, 9-view exterior snapshots (`./tools/capture_aircraft_snapshots.sh`), and day/night cockpit captures reviewed against historical photographs ([ADR-0009](0009-aircraft-visual-review-loop.md)).
14. **Full 15-check gate sign-off:** Full `tools/run_gates.sh` green on the merged `origin/main` tree before PR merge.

**Prohibited shortcuts:** Multi-aircraft mega-PRs and AI-only unflyable low-poly aircraft stubs (without hero cockpits, `gear.toml`, or full 6-DOF validation) are rejected.

### 2. Clean-Room Donor & Binary Forensic Vetting Pipeline ([ADR-0015](0015-open-code-protected-assets.md))

Every third-party 3D donor adapted for aircraft, naval vessels, AAA, or ground vehicles must clear a strict five-step clean-room pipeline before any mesh enters `game/assets/`:

1. **License gate:** Strictly **CC0 1.0 Public Domain** or **CC BY 4.0 Attribution** only. CC BY-SA, Non-Commercial (NC), No-Derivatives (ND), GPL/LGPL, and unattributed uploads are unconditionally excluded.
2. **Mandatory pre-import binary glTF/GLB forensic scan:** Before Blender opens any downloaded `.glb`/`.gltf`/`.zip`, inspect JSON chunks, node hierarchies, material names, texture/image URIs, `asset.generator`, and `asset.extras` for known contamination signatures:
   - War Thunder / Dagor Engine (`vehicle#`, `dm_`, `_dmg`, `KojfDiscord` rips),
   - World of Warships / World of Tanks (`BigWorld`, Wargaming STL/mesh rips),
   - NinjaRipper / 3D Ripper DX / RenderDoc captures,
   - SketchUp 3D Warehouse unauthorized re-uploads (`skp_camera_`, `edge_color*` on unverified accounts such as excluded `42manako` and `mudroljub`),
   - FlightGear GNU GPL v2+ bundles (`helijah` uploads bundling shared FlightGear cockpit instrument PNGs), and
   - Unreal Engine / Unity / commercial-game exports.
3. **Explicit forensic watchlists & per-donor strip mandates:**
   - **High-texture watchlist (mandatory binary node/texture scan before any Blender import):**
     - `6267ab80b28745a68d6d1357e1e0543a` — *USS Cleveland (CL-55)* by `bsterling` (CC BY 4.0, 144,292 faces, `55` bundled textures; clean attribution chain to `ThomasBeerens`, scan all 55 image names before stripping).
     - `dfc8b1756ce3419287a9e43a9b9dd21c` — *KMS Bismarck* by `everlastinggrey` (CC BY 4.0, 258,514 faces, `68` bundled textures; fallback `94f1132befd8411b9567bbfa4eec77de` by `snrnsrk5` if any texture/node fails audit).
     - `4841dee6b37b430baa82ee9229daec59` — *Nakajima B5N Kate* backup by `abhinab.das000` (CC BY 4.0, 218,683 faces, `16` bundled textures; prefer untextured Grade B primary `1e23907769284f63a876467272cd7235` by `leoxbom`).
   - **Known clean-donor strip notes:**
     - `manilov.ap` VRML97 aircraft donors (e.g. `5db42f9a1fda4c5492561b61f87a9058` A6M3, flagged `NEEDS_STRIP_REVIEW` for `233` empty nodes): reset root transforms and strip all empties, JPEGs, UVs, and Poser pilot figures.
     - `martyn169` and `vonBerlichingen` naval/fortification donors: strip `skp_camera_*` empties, `edge_color*` line meshes, sub-metre fittings, and duplicate inner hull shells (following the proven `hms-revenge.glb` rule in [`art/reference-models/README.md`](../../art/reference-models/README.md)).
     - `snrnsrk5` Soviet heavy tank pack (`4ef5ac2028c0439b806a1c3fe298e67b`): extract strictly WW2 KV-1 / IS-1 / IS-2 hulls and discard post-war vehicles.
     - `Prak` Wirbelwind (`0995d38d4b1f4648b5c1bc1384f4eeaf`): strip baked-in crew figures.
     - `Rysky` GAZ-67 (`3af0e1cd4eaa4b36b7497303e85ae295`): close the open engine hood cleanly before export.
4. **Offline `EXT_meshopt_compression` unpack for CC0 `airmuseums.co.uk` donors:** Direct `.glb` files from `airmuseums.co.uk` (`mgg8`, CC0 1.0) use `EXT_meshopt_compression` + `EXT_texture_webp`. Unpack locally in a scratch cache outside Git before Blender 4.5 LTS import (`npx -y @gltf-transform/cli copy input.glb input-unpacked.glb`), then immediately strip all bundled materials/images.
5. **Unconditional texture strip & ADR-0015 provenance split:** Strip 100% of third-party textures, materials, UVs, vertex colors, floating 3D decals (including any prohibited political emblems), display stands, and placeholder crew meshes. All shipped 4K airframe PBR skins, hero cockpits, crew stations, and colour-only vehicle/vessel/AAA palettes are authored 100% originally under [ADR-0015](0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`). Record every donor's Sketchfab UID, author, license, SHA-256 prefix, and stripped elements in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and per-asset `LICENSE` files (`tools/check_licenses.py`). Raw downloaded donor archives stay strictly outside Git.

### 3. Poly, VRAM, Package & GPU Frame-Time Budgets

| Asset Class | LOD0 Triangle Budget | Texture / Material Budget | Package & GPU Frame-Time Budget |
| --- | --- | --- | --- |
| **Flyable Aircraft** (Tier A) | `<= 60,000` tris (`<= 58k` target); LOD1 ~45%, LOD2 ~16% | 100% original 4K PBR skins compressed to **BC7** via `aircraft_texture_import.py`; modular 3-layer `livery.json` ([ADR-0073](0073-modular-aircraft-livery-markings-and-immatriculation.md)); hero cockpit `<= 32 MiB` VRAM, `<= 80` base-pass draws | ~20–32 MB per aircraft on disk (master + BC7 import + LODs/cockpit/stations); `0 B/frame` steady-state runtime allocation |
| **Naval Vessels** ([ADR-0034](0034-destructible-maritime-vessels-and-submarines.md) / [ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) | `<= 28,000` tris capital/carrier (`<= 24k` subs/monitors, `<= 15k` small craft) | **Colour-only PBR (`0` embedded textures, `0` UVs)**; glTF `-Z` bow / `+X` starboard / `Y = 0` waterline (`MaritimeVesselRenderer.ModelLoader.cs`), `SrgbToLinear()` compatible | `<= 1.5 MB` per GLB; `MaritimeVesselRenderer` `MultiMeshInstance3D` `<= 0.5 ms` GPU, `0 B/frame` |
| **Ground Vehicles & AAA** ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md) / [ADR-0035](0035-destructible-integrated-aaa-and-radars.md)) | `<= 15,000` tris (`<= 14k` armor/trucks, `<= 12k` AAA/radars/fortifications) | **Colour-only PBR (`0` embedded textures, `0` UVs)**; `Y = 0` ground contact (`+X` forward ground vehicles, `-Z` barrel forward AAA) | `<= 0.9 MB` per GLB; `MultiMeshInstance3D` `<= 0.5 ms` GPU, `0 B/frame` |

Zero-texture colour-only PBR GLBs keep the entire Naval Waves 1–2 and Ground Force Waves 1–2 footprint compact (~40–80 MB combined), protecting [ADR-0013](0013-content-distribution.md) / [ADR-0028](0028-modular-pck-world-distribution.md) thin-installer budgets while reserving VRAM for 4K aircraft and terrain.

### 4. Decoupled Specialized Subsystems & Technical Prerequisites

Rather than burying foundational engine changes inside individual aircraft or vehicle PRs, four specialized subsystems are cleanly decoupled:

1. **Axis Pacific & Italian Airwar Foundation ([Spec 0194](../specs/0194-axis-pacific-and-italian-airwar-foundation.md)):** Executes **first** before any Wave 1 aircraft spec. Adds `AircraftNationality.Italy`, all remaining Japanese IJA/late-IJN and Italian ammunition belts, Japanese/Italian bombs and the `it-f200-torp` aerial torpedo, clean IJA/Italian modular insignia atlases (zero prohibited political symbols), and clean-room donor intake playbook conventions.
2. **Floatplane & Flying-Boat Hydrodynamics Prerequisite (future dedicated spec, required before `a6m2n`, `f1m2`, `h8k2`, `e13a`, `h6k`, `z506`, `z501`, `ro43`):** Adds deterministic engine-free hull/float buoyancy, planing step lift, hydrodynamic spray/drag, water rudder steering, and sea-surface takeoff/alighting states. Floatplanes and flying boats remain explicitly queued behind this prerequisite rather than faking water operations with invisible wheels.
3. **Carrier Flight-Deck Operations Prerequisite (future dedicated spec, scheduled after Naval Wave 1 [Spec 0202](../specs/0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)):** Adds moving flight-deck contact surfaces, tailhook arrestor wires, deck spotting/catapult launches, and carrier recovery AI. Naval Wave 1 ships destructible carrier hulls (`VesselClass.AircraftCarrier`, [ADR-0075](0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md) multi-zone hitboxes and deck AAA) immediately as strategic targets without blocking on deck landing physics.
4. **Multi-Model 3D AAA Rendering ([Spec 0204](../specs/0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)):** Adds optional `"modelPath"` per equipment entry in `game/assets/combat/aaa_catalog.json` and generalizes `AaaSiteRenderer` to render per-equipment instanced GLB meshes across Axis, Allied, Soviet, Japanese, and Italian batteries within the `<= 0.5 ms` `MultiMeshInstance3D` budget.

### 5. Phased Rollout Roadmap & Master Queue

#### Phase A — Active Expansion Specs (`0194`–`0205`)

| Spec | Track | Scope | Prerequisites |
| --- | --- | --- | --- |
| [0194](../specs/0194-axis-pacific-and-italian-airwar-foundation.md) | Foundation | `AircraftNationality.Italy`, 10 IJA/IJN/Italian ammo belts, 10 bombs/torpedoes (`it-f200-torp`), IJA/Italian markings (`ija-1942`, `ra-1940`, `anr-1944`, `icbaf-1944`), donor playbook | ADR-0077 |
| [0195](../specs/0195-aircraft-aichi-d3a1-val.md) | Aircraft (1/1) | **Aichi D3A1 Model 11 ("Val")** (`d3a1`) — CC0 `mgg8` (`de101e23e4e044b2909135416d8755d8`), dive brakes, 2-seat cockpit + rear Type 92 gunner station | `0194` |
| [0196](../specs/0196-aircraft-mitsubishi-g4m1-betty.md) | Aircraft (1/1) | **Mitsubishi G4M1 Model 11 ("Betty")** (`g4m1`) — CC0 `mgg8` (`52df65347ae54a028586dbf90e2492a3`), twin radial, Type 91 torpedo bay, 5 non-pilot stations incl. tail 20 mm | `0194` |
| [0197](../specs/0197-aircraft-mitsubishi-a6m5-zero.md) | Aircraft (1/1) | **Mitsubishi A6M5 Model 52 Zero** (`a6m5`) — CC0 `mgg8` (`d4c7c301d2754e9da0a37e9992886a2a`), Sakae 21, long-barrel 20 mm Type 99 Mk 2 | `0194` |
| [0198](../specs/0198-aircraft-nakajima-ki43-ii-hayabusa.md) | Aircraft (1/1) | **Nakajima Ki-43-II Hayabusa ("Oscar")** (`ki43`) — CC0 `mgg8` (`39680b038f75498d9266ab4016e7e14e`), first IJA fighter, butterfly flaps, twin 12.7 mm Ho-103 | `0194` |
| [0199](../specs/0199-aircraft-macchi-c202-folgore.md) | Aircraft (1/1) | **Macchi C.202 Folgore** (`mc202`) — CC0 `mgg8` (`3c078c6a7488484b99ed8406a35764db`), first Italian fighter, RA.1000/DB 601, asymmetric 20 cm port wing | `0194` |
| [0200](../specs/0200-aircraft-savoia-marchetti-sm79-sparviero.md) | Aircraft (1/1) | **Savoia-Marchetti SM.79 Sparviero** (`sm79`) — CC0 `mgg8` (`b60a57a55e964bce8401ad999518e810`), trimotor, dorsal *gobbo* + ventral gondola stations, twin `it-f200-torp` | `0194` |
| [0201](../specs/0201-aircraft-fiat-cr42-falco.md) | Aircraft (1/1) | **Fiat CR.42 Falco** (`cr42`) — CC0 `mgg8` (`92016bf987b94d7e996899153012bdf8`), Warren-truss sesquiplane biplane, open hero cockpit, twin 12.7 mm Breda-SAFAT | `0194` |
| [0202](../specs/0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md) | Naval Wave 1 | `VesselClass.AircraftCarrier`, carriers, battleships, cruisers, destroyers, corvettes, armed freighters/Marus/tug (`adapt_ccby_ships_wave2.py`), Solomons/Atlantic/Med seeding | ADR-0077 (independent of `0194`) |
| [0203](../specs/0203-ww2-naval-fleet-wave2-amphibious-submarines-and-coastal.md) | Naval Wave 2 | Amphibious landing craft (LCVP/LCM/LVT/MFP), fast attack/monitors/minesweepers, Axis/Allied submarines, plus procedural ADR-0015 gap hulls (`Akagi`, `Essex`, `LST`, `Daihatsu`, `S-Boot`, `Gato`, `T2` tanker) | `0202` |
| [0204](../specs/0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md) | Ground Wave 1 | Multi-model 3D `AaaSiteRenderer`, Axis/Allied/Soviet/Japanese AAA & searchlights (`adapt_ccby_aaa_wave2.py`), procedural radars (`Freya`, `Würzburg`, `Chain Home`, `SCR-584`), barrage balloon, Italian/Soviet AAA gaps | ADR-0077 (independent of `0194`) |
| [0205](../specs/0205-ww2-ground-forces-wave2-armor-artillery-and-fortifications.md) | Ground Wave 2 | Multi-theatre armor, SPGs, artillery, CC0 V-1 + V-2 rocket sites, Atlantic Wall bunkers/pillboxes, airfield logistics, armored train cars (`adapt_ccby_ground_wave3.py`) | `0204` |

#### Phase B — Follow-On One-by-One Aircraft Queue (`0206+`)

Each row below represents **one future dedicated Tier A spec and PR** (`a6m2` is already shipped via [Spec 0183](../specs/0183-he177-greif-and-a6m2-zero.md), completing `33` covered Japanese slots and `11` covered Italian slots across Wave 1 + Phase B):

**Remaining Vetted Japanese WW2 Aircraft (28 slots: 24 operational + 4 late-war/experimental):**

| Slot | Aircraft | Donor License & Author | Public Sketchfab UID | Prerequisites / Notes |
| --- | --- | --- | --- | --- |
| `ki84_hayate` | Nakajima Ki-84-Ia Hayate ("Frank") | CC0 1.0 (`mgg8`) | `4f69a0832c484d2a8186dc26ca0a8b5e` | `0194` (IJA `ija-20-ho5`); single-seat |
| `ki61_hien` | Kawasaki Ki-61-II KAI Hien ("Tony") | CC0 1.0 (`mgg8`) | `efeb7aa1b0ad4e5fba61c101454b4d5d` | `0194`; liquid-cooled Ha-140 ([ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| `n1k2j_shiden_kai` | Kawanishi N1K2-J Shiden-Kai ("George") | CC0 1.0 (`mgg8`) | `841d27e017be4c7fa98b0cdc89775986` | `0194` (4× `ijn-20-type99-mk2`); single-seat |
| `j2m3_raiden` | Mitsubishi J2M3 Raiden ("Jack") | CC0 1.0 (`mgg8`) | `87078bfbdb4e40b19d5aeafd4eb26513` | `0194`; high-climb interceptor |
| `b6n_tenzan` | Nakajima B6N2 Tenzan ("Jill") | CC0 1.0 (`mgg8`) | `4f523b277b904949a99cdf5fdf132965` | `0194`; 3-crew stations ([ADR-0046](0046-non-pilot-crew-stations-architecture.md)), Type 91 torpedo |
| `d4y_suisei` | Yokosuka D4Y1 Suisei ("Judy") | CC0 1.0 (`mgg8`) | `395813c2bbea4b5c9ae0b4c9e2cc01f6` | `0194`; liquid-cooled Atsuta, 2-crew station, dive brakes |
| `b7a_ryusei` | Aichi B7A2 Ryusei ("Grace") | CC0 1.0 (`mgg8`) | `8d75ca9c67634f5498df606750c03370` | `0194`; inverted gull wing, 2-crew station, torpedo/dive bay |
| `b5n_kate` | Nakajima B5N2 Kate (Type 97) | CC BY 4.0 (`leoxbom`) | `1e23907769284f63a876467272cd7235` | `0194`; 3-crew stations, Type 91 torpedo & 800 kg AP (backup `4841dee6b37b430baa82ee9229daec59` watchlist) |
| `a6m3_zero` | Mitsubishi A6M3 Model 32 Zero ("Hamp") | CC BY 4.0 (`manilov.ap`) | `5db42f9a1fda4c5492561b61f87a9058` | `0194`; strip 233 VRML97 empty nodes + Poser pilot |
| `ki44_shoki` | Nakajima Ki-44-II Hei Shoki ("Tojo") | CC0 1.0 (`mgg8`) | `1a14f49e902e480ba46862c2cf481f81` | `0194`; butterfly combat flaps, single-seat |
| `ki100` | Kawasaki Ki-100-Ib (Type 5 Fighter) | CC0 1.0 (`mgg8`) | `e94d0d1cf5eb43078768a9dd0a0f9bee` | `0194`; Ha-112 radial conversion of Ki-61 |
| `ki27_nate` | Nakajima Ki-27 Otsu ("Nate") | CC0 1.0 (`mgg8`) | `cdeb6a704bb04442bfa7f65f09fe4160` | `0194` (`ija-77-type89`); fixed spatted gear |
| `ki45_toryu` | Kawasaki Ki-45 KAI Toryu ("Nick") | CC0 1.0 (`mgg8`) | `c5f0167e34994bc1b2a638c4580f7a40` | `0194` (`ija-37-ho203`); twin-engine, 2-crew rear station |
| `ki102_randy` | Kawasaki Ki-102b ("Randy") | CC0 1.0 (`mgg8`) | `f503d47104b44f858c76f2afb2d3fc6a` | `0194`; twin-engine heavy attacker, 2-crew station |
| `j1n1_gekko` | Nakajima J1N1-S Gekko ("Irving") | CC0 1.0 (`mgg8`) | `f66070b13a1846de898f0a34794939f3` | `0194`; twin-engine night fighter, oblique 20 mm mount, 2-crew |
| `g3m_nell` | Mitsubishi G3M2 Nell (Type 96) | CC0 1.0 (`mgg8`) | `0b21f42475414dec925bb934401b24f0` | `0194`; twin-engine, 7-crew stations, Type 91 torpedo |
| `p1y_ginga` | Yokosuka P1Y1 Ginga ("Frances") | CC0 1.0 (`mgg8`) | `618ff2b85e8a45fba7d5a51714818f4d` | `0194`; twin-engine fast torpedo/dive bomber, 3-crew stations |
| `ki21_sally` | Mitsubishi Ki-21-IIb ("Sally") | CC0 1.0 (`mgg8`) | `b0077c4141dc4a4fa980c982682cbf40` | `0194`; twin-engine IJA heavy bomber, 7-crew stations |
| `ki67_hiryu` | Mitsubishi Ki-67-I Hiryu ("Peggy") | CC0 1.0 (`mgg8`) | `87ccdd6e218f40b7bb53cb8876d659e4` | `0194`; twin-engine IJA bomber/torpedo, 6–8 crew stations |
| `ki48_lily` | Kawasaki Ki-48-II ("Lily") | CC0 1.0 (`mgg8`) | `3822aaff79f14c2fae5ef71bf8eb7401` | `0194`; twin-engine IJA light bomber, 4-crew stations |
| `ki30_ann` | Mitsubishi Ki-30 ("Ann") | CC BY 4.0 (`burakmescioglu`) | `4d7838f0a8134995a6bc3d9d341f78be` | `0194`; fixed spatted gear, 2-crew station |
| `a6m2n_rufe` | Nakajima A6M2-N Rufe | CC BY 4.0 (`manilov.ap`) | `753427678aa74a248ec40c1a35d2c05e` | **Blocked on Floatplane Hydrodynamics spec**; strip VRML97 empties |
| `f1m_pete` | Mitsubishi F1M2 ("Pete") | CC0 1.0 (`mgg8`) | `fdff814bd16947159f74e41650628ecf` | **Blocked on Floatplane Hydrodynamics spec**; biplane, 2-crew station |
| `h8k_emily` | Kawanishi H8K2 ("Emily") | CC0 1.0 (`mgg8`) | `5a9ddd4384d9482da7b85a17a4cc46cd` | **Blocked on Floatplane Hydrodynamics spec**; 4-engine, 10-crew stations |
| `j7w1_shinden` | Kyushu J7W1 Shinden *(late-war prototype)* | CC0 1.0 (`mgg8`) | `682e24c6824d439dacd1f72a714eaae5` | `0194` (4× `ijn-30-type5`); canard pusher dynamics |
| `kikka` | Nakajima Kikka *(late-war prototype)* | CC0 1.0 (`mgg8`) | `ed0a25fe448a4721b9b11f05d231935f` | `0194` (`ijn-30-type5`); twin Ne-20 turbojet ([ADR-0012](0012-multi-engine-propulsion.md)) |
| `r2y_keiun` | Yokosuka R2Y1 Keiun *(prototype)* | CC BY 4.0 (`ami_fidel_cs`) | `49e96ed5f69a40d0a5a94cacb4d3a761` | `0194`; optional experimental coupled-engine recon |
| `mxy7_ohka` | Yokosuka MXY-7 Ohka Model 11 *(special)* | CC0 1.0 (`mgg8`) | `42e5c1bca994483395f86f5ffd9f0f93` | Optional special rocket-powered glider (air-launched from `g4m1` / experimental) |

**Remaining Vetted Italian WW2 Aircraft (8 slots: 7 operational CC0 + 1 optional experimental CC BY):**

| Slot | Aircraft | Donor License & Author | Public Sketchfab UID | Prerequisites / Notes |
| --- | --- | --- | --- | --- |
| `macchi_c205v_veltro` | Macchi C.205V Veltro | CC0 1.0 (`mgg8`) | `73546ef4aa35430a864152e61d6174d7` | `0194`; DB 605, reuses `lw-mg151-mgeschoss`, asymmetric port wing |
| `fiat_g55_centauro` | Fiat G.55 Centauro | CC0 1.0 (`mgg8`) | `1035312a7d1c41cd9b69e69f61cfda8e` | `0194`; DB 605, 3× `lw-mg151-mgeschoss` + 2× `it-127-breda-safat` |
| `macchi_c200_saetta` | Macchi C.200 Saetta | CC0 1.0 (`mgg8`) | `1efaf6881ec34403bf89abb853b7f7a2` | `0194`; Fiat A.74 radial, open/semi-open cockpit |
| `fiat_g50_freccia` | Fiat G.50 Freccia | CC0 1.0 (`mgg8`) | `bb9e204380ac4715a124a616f8719fd5` | `0194`; Fiat A.74 radial, open hero cockpit |
| `fiat_cr32` | Fiat CR.32quater | CC0 1.0 (`mgg8`) | `825a3ed1173c410db0b08633c54a66b1` | `0194`; inline Fiat A.30, Warren-truss biplane |
| `cant_z1007bis_alcione` | CANT Z.1007bis Alcione | CC0 1.0 (`mgg8`) | `85750760ee90426f8b22dbce8351789c` | `0194`; wooden trimotor, twin-fin H-tail, 5-crew stations |
| `piaggio_p108b` | Piaggio P.108B | CC0 1.0 (`mgg8`) | `c9b442f7038b4d7eab86f441eb7b569b` | `0194`; 4-engine strategic bomber, remote wing-nacelle turrets, 8-crew stations |
| `campini_caproni_n1` | Campini-Caproni N.1 (C.C.2) *(experimental)* | CC BY 4.0 (`RodrigoLhamas`) | `6dd8dbf721994586a4559afa1ac09952` | Optional non-combat 1940 motorjet showcase |

#### Phase C — Clean-Room Procedural & Blueprint-Loft Coverage Gaps (84 slots)

Where no clean CC0 or CC BY 4.0 donor exists (all public uploads were absent, low-poly/voxel, underwater wrecks, FlightGear GPL, or game rips), Iron Skies builds 100% original ADR-0015 meshes directly in Blender from public-domain 3-view blueprints ([ADR-0010](0010-blueprint-driven-aircraft.md)):

- **Japanese aircraft blueprint-loft gaps (`10` slots):** `a5m_claude`, `e13a_jake` *(floatplane)*, `e7k_alf` *(floatplane)*, `h6k_mavis` *(flying boat)*, `m6a_seiran` *(floatplane)*, `ki49_donryu`, `ki46_dinah`, `ki51_sonia`, `ki32_mary`, and `ki200_shusui` (can share Me 163 B-1a aerodynamic workflow under ADR-0015).
- **Italian aircraft blueprint-loft gaps (`17` slots):** `reggiane_re2000`, `reggiane_re2001`, `reggiane_re2002_ariete`, `reggiane_re2005_sagittario`, `ambrosini_sai207_403`, `caproni_vizzola_f5`, `imam_ro57_58`, `savoia_marchetti_sm81_pipistrello`, `savoia_marchetti_sm82_marsupiale`, `savoia_marchetti_sm84`, `cant_z506_airone` *(floatplane)*, `cant_z501_gabbiano` *(flying boat)*, `fiat_br20_cicogna`, `breda_ba65`, `breda_ba88_lince`, `caproni_ca133_309_314`, and `imam_ro37_43_44` *(Ro.43/44 floatplanes)*.
- **Naval procedural gaps (`31` slots):** Priority hulls (`IJN Akagi`, `USS Essex`, `US LST`, `IJN Daihatsu`, Kriegsmarine `S-Boot`, `USS Gato` WW2 SS, T2 Fleet Oiler) are built procedurally in [Spec 0203](../specs/0203-ww2-naval-fleet-wave2-amphibious-submarines-and-coastal.md); remaining fleet carriers (`Lexington`, `Wasp`, `Hiryu`/`Soryu`, `Ark Royal`), cruisers (`Baltimore`, `Atlanta`, `County`, `Leipzig`, `Condottieri`, `Kirov`), destroyers (`Z-class`, `Soldati`, `Shimakaze`, `Gnevny`, `US DE`), and RN/IT/SU submarines follow as theatre needs arise.
- **Ground force & AAA procedural gaps (`26` slots):** Priority radars (`Freya`, `Würzburg` / `Würzburg-Riese`, `Chain Home`, `SCR-584`, `Type 13/21`), barrage balloon, `37 mm 61-K`, `90 mm M1`, and Italian `Breda 20/65` & `90/53` are built procedurally in [Spec 0204](../specs/0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md); remaining specialty armor/SPGs (`Wespe`/`Hummel`, `Sd.Kfz. 234 Puma`, `M7 Priest`, `M8 Greyhound`, `DUKW`, `M45` trailer extracted from existing `m16-halftrack.glb`) follow in later ground updates.

## Alternatives Considered

| Option | Why rejected |
| --- | --- |
| **Multi-aircraft mega-batch PRs (5–10 aircraft per PR)** | Guarantees review fatigue, tangled `run_gates.sh` failures, silent `cockpit_geometry`/`gear.toml`/`livery.json` defects, and multi-day branch drift across `Main.cs`, `Launcher.cs`, `Gallery.cs`, and `export_presets.cfg`. |
| **AI-only low-poly unflyable aircraft stubs** | Creates a two-tier fleet with visibly degraded silhouettes in dogfights, breaks Iron Skies' invariant that every airframe in the sky is player-flyable with true 6-DOF physics, and creates permanent technical debt. |
| **Keeping third-party donor textures & materials** | Violates [ADR-0015](0015-open-code-protected-assets.md) outbound asset protection, introduces inconsistent specular/albedo calibration against `airframe_pbr_core.gdshaderinc`, risks hidden copyrighted decals or prohibited emblems, and bloats VRAM on naval/ground MultiMeshes. |
| **Pure from-scratch procedural lofting for all 149 covered slots** | Unnecessarily delays Pacific, Mediterranean, and naval/ground theatre readiness by months when forensically verified CC0 (`mgg8`) and clean CC BY 4.0 base meshes already deliver accurate proportions and strip cleanly to geometry-only donors. |

## Consequences

- **Positive:** Every new flyable aircraft ships at uncompromising Tier A parity (6-DOF, 4K PBR, modular liveries, 0-defect hero cockpit, 3D crew stations, Gallery proof, full 15-check gates); naval and ground fleets scale rapidly across all theatres in bounded colour-only PBR waves (`<= 0.5 ms` GPU, `< 80 MB` disk); licensing and rip-exclusion hygiene stay provably watertight.
- **Constraints:** No aircraft spec `0195+` may start before [Spec 0194](../specs/0194-axis-pacific-and-italian-airwar-foundation.md) lands; no floatplane/flying boat (`a6m2n`, `f1m2`, `h8k2`) may start before the floatplane hydrodynamics prerequisite; no pending Sketchfab CC BY 4.0 donor enters Blender without first passing binary glTF forensic screening and recording provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md) and [`docs/assets-and-licensing.md`](../assets-and-licensing.md).
- **Parallelism:** Naval Wave 1 ([Spec 0202](../specs/0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)) and Ground Force Wave 1 ([Spec 0204](../specs/0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)) touch disjoint files from [Spec 0194](../specs/0194-axis-pacific-and-italian-airwar-foundation.md) and may execute in parallel with the aircraft track.
