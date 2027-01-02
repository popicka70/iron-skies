# 0194 — Axis Pacific & Italian Airwar Foundation (Nationality, Ballistics, Ordnance, Markings & Donor Intake)

**Status:** done
**Updated:** 2027-01-02
**Area:** flight-model, combat, aircraft data, livery, rendering, UI, localization, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)

## Goal

Establish the shared nationality, ballistics, ordnance, modular livery, localization, and clean-room donor-intake foundation required before implementing the Wave 1 one-by-one Japanese and Italian Tier A aircraft ([Specs 0195–0201](0195-aircraft-aichi-d3a1-val.md)). Completing this foundation in one dedicated, engine-free + asset-catalog PR prevents duplicated enum/catalog churn across every subsequent aircraft PR while preserving 100% determinism, zero-allocation physics, and zero-orphan livery invariants.

## Current State

- **Shipped fleet (`54` aircraft):** `49` WW2 + `5` WW1, including the first Japanese aircraft (`a6m2`) shipped in [Spec 0183](0183-he177-greif-and-a6m2-zero.md).
- **Nationality (`src/IronSkies.FlightModel/Combat/AircraftFactionResolver.cs`):** `AircraftNationality` defines `Unknown = 0` through `Japan = 6`; `Italy` does not exist yet. `SinglePlayerAircraftSummaryModel.cs` and `Gallery.Localization.cs` have no Italian service/nation localization mapping.
- **Ammunition (`game/assets/weapons/ammunition.json`):** Contains `66` cartridges and `27` belts (including IJN `ijn-77-type97` and `ijn-20-type99-mk1` from Spec 0183). Missing IJA 7.7 mm/12.7 mm/20 mm/37 mm, IJN flexible 7.7 mm/13.2 mm/long-barrel 20 mm Mk 2/30 mm, and Italian 7.7 mm/12.7 mm Breda-SAFAT cartridges and belts.
- **Ordnance (`game/assets/stores/stores.json`):** Contains `55` stores (including `ijn-type97-60`, `ijn-type98-250`, `tank-330l-ijn`, and `ijn-type91-mod2` from Specs 0183 & 0189). Missing heavy IJN 800 kg AP/HE bombs, IJA 50/100/250 kg bombs, Italian 450 mm Siluro F200 aerial torpedo, and Italian 50/100/250/500 kg bombs.
- **Modular liveries (`game/assets/liveries/`):** Contains `25` marking entries (`24` 1024×1024 RGBA atlases + `none`, including `ijn-1941`, `ijn-1943`, and legacy `italian-anr` labeled *"Italian Co-Belligerent Air Force (1944)"*) and `44` immatriculation presets. `tests/python/test_livery_assets.py` strictly enforces zero dead-ends and zero orphan markings/immatriculations across the shipped fleet.
- **Aircraft playbook (`docs/aircraft-playbook.md`):** Covers 3-view blueprint lofting thoroughly, but lacks a dedicated reusable section for clean-room third-party CC0/CC BY 4.0 donor forensic checks and offline `EXT_meshopt_compression` unpacking.

## Requirements and Constraints

- **Determinism & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** All new C# code in `src/IronSkies.FlightModel` stays engine-free, `double`-only, deterministic, and `0 B/tick` (verified via `AllocationProbe.MinAllocatedBytes`).
- **Visual-only livery boundary ([ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md) §5):** Cosmetic marking selection must not silently mutate default `AircraftFactionResolver` IFF/AAA allegiance or flight physics.
- **Prohibited political emblems:** Zero banned political symbols anywhere in marking atlases, manifests, or docs (no fascist *fasces* on Regia Aeronautica / ANR markings; clean geometric/historical theatre insignia only).
- **Zero-orphan livery invariant:** Every new marking atlas and immatriculation preset added here must pass `tests/python/test_livery_assets.py` immediately without weakening any test assertion.
- **Original asset protection ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** All procedural ordnance meshes/textures and national insignia atlases are 100% project-original (`LICENSE-ASSETS.md`) and pass `tools/check_licenses.py`.
- **Zero regression:** All 54 existing aircraft takeoffs (`tools/check_takeoffs.py`), existing store/ammo/livery tests, and 29-locale parity (`tools/check_locales.py`) must stay green.

## Design & Technical Specification

### 1. Italian Nationality, Faction Resolution & Localization

1. **`src/IronSkies.FlightModel/Combat/AircraftFactionResolver.cs`:**
   - Append `Italy = 7` to `public enum AircraftNationality : byte` (preserving wire/ordinal compatibility for `0..6`).
   - Update `IsAxisAircraft(string? aircraftId)` to return `true` for `Germany`, `Japan`, and `Italy` (Axis default covering Regia Aeronautica 1940–43 and ANR 1943–45).
   - Add an explicit zero-allocation mission-context helper `ResolveAaaFactionForMission(string? aircraftId, MissionDate missionDate, bool coBelligerentItalianAllied = false)` so post-Armistice (`>= 1943-09-08`) Italian Co-Belligerent Air Force (ICBAF) missions/operations can assign `AaaFaction.Allied` cleanly at the mission/operation layer without violating [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md) §5's visual-only livery boundary.
   - Keep `ResolveNationality(string? aircraftId)` ready to accept Wave 1 Italian IDs (`mc202`, `sm79`, `cr42`) as each aircraft lands, and add unit coverage in `AircraftFactionResolverTests.cs` for `AircraftNationality.Italy` enum/faction resolution and post-Armistice ICBAF mission resolution.
2. **`game/scripts/SinglePlayerAircraftSummaryModel.cs` & `game/scripts/Gallery.Localization.cs`:**
   - Map `(_, AircraftNationality.Italy) => "single.service.ww2_italy"` in `ResolveServiceLocalizationKey`.
   - Extend `NormalizeWeaponLabel` with clean display labels for new Japanese & Italian guns (`7.7 mm Type 89`, `7.7 mm Type 92`, `12.7 mm Ho-103`, `13.2 mm Type 3`, `20 mm Type 99 Mk 2`, `20 mm Ho-5`, `30 mm Type 5`, `37 mm Ho-203`, `7.7 mm Breda-SAFAT`, `12.7 mm Breda-SAFAT`).
   - Map `"Regia Aeronautica (Italy)"` in `Gallery.Localization.cs` via `LocalizationService.Tr("single.service.ww2_italy")`.
3. **29-Language Localization (`game/assets/locale/*.json`):**
   - Add `"single.service.ww2_italy"` across all 29 locale JSON files (English: `"Regia Aeronautica (Italy)"`), keeping identical key sets verified by `tools/check_locales.py`.

### 2. Japanese IJA / Late-IJN & Italian Ammunition Belts (`game/assets/weapons/ammunition.json`)

`AmmunitionDefinition` stores projectile physics (`caliberMm`, `massKg`, `dragFactorM2PerKg`, `kind`, `penetrationMmRha`, `explosiveMassKg`, `blastRadiusM`, `incendiary`, `tracerColor`, `tracerIgnitionDelayS`, `tracerBurnS`, `selfDestructS`, `damageScale`, `source`), while muzzle velocity (`muzzleVelocity`) and rate of fire (`rpm`) live on each aircraft's `weapons[]` / `gunners.json` mounts. Add **10 new historical belts** (`27 → 37` belts) and their constituent cartridges (`66 → 94` cartridges), with canonical per-mount MV/ROF reference figures documented here so Specs `0195`–`0201+` stay consistent:

| Belt ID | Weapon & Cartridge | Canonical Mount MV / ROF | Representative Rounds (Mass, Filler, Penetration, Tracer) | Primary Users |
| --- | --- | --- | --- | --- |
| `ija-77-type89` | IJA 7.7×58 mmSR Type 89 fixed MG | `780–810 m/s`, `750–900 rpm` | Ball `10.5 g` (`7 mm` RHA), AP-I `11.4 g` (`11 mm` RHA), HE-I `10.8 g` (`0.5 g` fill), Red Tracer `10.5 g` (`1.2 s`) | `ki27`, early `ki43`, `ki48` |
| `ijn-77-type92-flex` | IJN 7.7×56 mmR Type 92 flexible MG | `750 m/s`, `600 rpm` (97-rd pan) | Ball `11.3 g`, AP-I `11.0 g` (`10.5 mm` RHA), Incendiary `10.8 g`, Red Tracer `10.8 g` (`1.2 s`) | `d3a1`, `g4m1`, `b5n`, `d4y` |
| `ija-127-ho103` | IJA 12.7×81 mmSR Type 1 Ho-103 | `760–780 m/s`, `600–900 rpm` | AP-I `36.5 g` (`19 mm` RHA), Ma-102/103 HE-I `33.0 g` (`0.8 g` PETN, `0.40 m` blast), AP-T red tracer `35.5 g` (`1.5 s`) | `ki43`, `ki44`, `ki61`, `ki84`, `ki67` |
| `ijn-132-type3` | IJN 13.2×99 mm Type 3 heavy MG | `790 m/s`, `800 rpm` | AP-I `51.5 g` (`23 mm` RHA), HE-I `49.0 g` (`1.5 g` fill), Red Tracer `50.0 g` (`1.7 s`) | Late `a6m5c`, `b7a2`, `g4m2` |
| `ijn-20-type99-mk2` | IJN 20×101 mmRB Type 99 Model 2 | `750 m/s`, `480–520 rpm` | Type 1 HEF/HEI `128 g` (`9.5 g` PETN/RDX, `0.95 m` blast, `4.5 s` SD), AP-I `130 g` (`22 mm` RHA), HE-T red SD `127 g` (`2.6 s` burn, `4.0 s` SD) | `a6m5`, `n1k2j`, `j2m3`, `b7a2` |
| `ija-20-ho5` | IJA 20×94 mm Ho-5 cannon | `730–750 m/s`, `750–850 rpm` | Ma-202 HEI `78.5 g` (`6.5 g` PETN/RDX, `0.85 m` blast), AP-I `84.5 g` (`19 mm` RHA), HEI-T red `80.0 g` (`1.9 s`) | `ki84`, `ki61-ii`, `ki100`, `ki45`, `ki67` |
| `ijn-30-type5` | IJN 30×122 mm Type 5 cannon | `730 m/s`, `450–500 rpm` | HEI `345 g` (`45 g` Type 98/RDX, `2.15 m` blast, `3.5 s` SD), AP-T orange/red `355 g` (`36 mm` RHA, `2.2 s`) | `j7w1`, `kikka`, late `j2m` |
| `ija-37-ho203` | IJA 37×112 mmR Ho-203 cannon | `570 m/s`, `120 rpm` | HEI `475 g` (`40 g` TNT/RDX, `2.10 m` blast, `4.0 s` SD), AP-T red `490 g` (`32 mm` RHA, `2.3 s`) | `ki45`, `ki102` |
| `it-77-breda-safat` | Italian 7.7×56 mmR Breda-SAFAT | `730–750 m/s`, `800–900 rpm` | Ball `11.3 g` (`6.5 mm` RHA), AP `11.0 g` (`10 mm` RHA), Incendiary `10.8 g`, White-Yellow Tracer `10.7 g` (`1.1 s`) | `mc202`, `sm79` waist, `cr32` |
| `it-127-breda-safat` | Italian 12.7×81 mmSR Breda-SAFAT | `765 m/s`, `575–700 rpm` | AP-I `35.5 g` (`19 mm` RHA), *Scoppiante* HE-I `33.0 g` (`0.8 g` PETN + incendiary, `0.40 m` blast), AP-T white/red `35.0 g` (`1.5 s`) | `mc202`, `sm79`, `cr42`, `mc200`, `g50`, `g55` |

- **20 mm Italian Cannon Reuse:** Italian late-war Serie 5 fighters (`mc205v`, `g55`) mounted German-supplied 20×82 mm **MG 151/20** cannons and directly reuse the existing `lw-mg151-mgeschoss` belt — no duplicate belt ID is created.
- **Citations:** Every new cartridge carries an explicit `source` citation (US Navy OP 1667 *Japanese Explosive Ordnance*, US War Dept. TM 9-1985-4/6, Regia Aeronautica ordnance tables).

### 3. Japanese & Italian Bombs, Ordnance & Aerial Torpedo (`game/assets/stores/stores.json`)

Extend `game/assets/stores/stores.json` (`55 → 65` stores, preserving all existing `55` entries byte-identically) and add corresponding procedural ADR-0015 paint/profile mappings in `game/scripts/OrdnanceMeshBuilder.cs` and `game/scripts/OrdnanceTextureFactory.cs`:

| Store ID | Kind / Warhead | Total Mass | Body (`L × Ø`) | Filler / Key Parameters | Visual Profile & Paint Scheme |
| --- | --- | ---: | --- | --- | --- |
| `ijn-type99-800-ap` | `bomb` / `armor-piercing` | `797.0 kg` | `2.35 × 0.409 m` | `22.8 kg` Type 91 (`tnt`), `impact+delay` (`0.12 s`), `armingVaneMinSeconds: 2.5` | `us-ap-boxfin` / `ijn-ap-grey-band` |
| `ijn-type80-800-he` | `bomb` / `general-purpose` | `805.0 kg` | `2.88 × 0.450 m` | `382.0 kg` Type 98 (`tnt`), `impact`, `skipCapable: true` | `vvs-fab-ring` / `ijn-navy-grey` |
| `ija-50kg` | `bomb` / `general-purpose` | `49.0 kg` | `1.04 × 0.180 m` | `20.5 kg` TNT/picric (`tnt`), `impact`, `skipCapable: true` | `vvs-fab-ring` / `ija-olive-brown` |
| `ija-100kg` | `bomb` / `general-purpose` | `100.0 kg` | `1.36 × 0.240 m` | `46.5 kg` TNT/picric (`tnt`), `impact`, `skipCapable: true` | `vvs-fab-ring` / `ija-olive-brown` |
| `ija-250kg` | `bomb` / `general-purpose` | `248.0 kg` | `1.83 × 0.305 m` | `109.0 kg` TNT/picric (`tnt`), `impact`, `skipCapable: true` | `vvs-fab-ring` / `ija-olive-brown` |
| `it-f200-torp` | `torpedo` / `torpedo` ([ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) | `900.0 kg` | `5.46 × 0.450 m` | `200.0 kg` Tritolital (`aluminized`); `20.6 m/s` (`40 kt`), `3.0 m` depth, `3,000 m` range, `180 m` arming, max drop `92 m/s` / `110 m` alt / `18°` pitch / `20°` bank | `torpedo-ww2-tailbox` / `it-torpedo-steel` |
| `it-50t` | `bomb` / `general-purpose` | `54.0 kg` | `1.04 × 0.214 m` | `28.5 kg` TNT (`tnt`), `impact`, `skipCapable: true` | `lw-sc-ring` / `it-bomb-grey-blue` |
| `it-100m` | `bomb` / `general-purpose` | `102.0 kg` | `1.28 × 0.278 m` | `53.0 kg` TNT (`tnt`), `impact`, `skipCapable: true` | `lw-sc-ring` / `it-bomb-grey-blue` |
| `it-250m` | `bomb` / `general-purpose` | `250.0 kg` | `1.62 × 0.365 m` | `126.0 kg` TNT (`tnt`), `impact`, `skipCapable: true` | `lw-sc-ring` / `it-bomb-grey-blue` |
| `it-500m` | `bomb` / `general-purpose` | `500.0 kg` | `2.08 × 0.440 m` | `252.0 kg` TNT (`tnt`), `impact`, `skipCapable: true` | `lw-sc-ring` / `it-bomb-grey-blue` |

- Note: IJA 200 L underwing drop tanks (`tank-200l-ija`) may be added either here or with `ki43` in [Spec 0198](0198-aircraft-nakajima-ki43-ii-hayabusa.md).
- Update `OrdnanceMeshBuilder.cs` (include `"it-f200-torp"` in wooden stabilizer tailbox selection if appropriate) and `OrdnanceTextureFactory.cs` (add `"ija-olive-brown"`, `"ijn-ap-grey-band"`, `"it-bomb-grey-blue"`, `"it-torpedo-steel"` + `InferFallbackScheme` `it-` / `ija-` prefixes).

### 4. IJA & Italian Modular National Markings & Immatriculations ([ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md))

Extend `tools/textures/build_livery_markings.py` (100% original procedural vector PIL artwork, `1024×1024` RGBA8, BC7 `.import` with mipmaps) and regenerate `game/assets/liveries/markings.json` and `immatriculations.json`:

1. **Four new national marking atlases (zero prohibited political emblems):**
   - `ija-1942` — *Imperial Japanese Army Air Service (IJAAF 1941–1945)*: vermilion-crimson *Hinomaru* (`Q0`/`Q1`/`Q2`, subtle white contrast border on dark-green upper wing `Q0`, transparent `Q3` fin so unit *Sentai* markings stay crisp).
   - `ra-1940` — *Regia Aeronautica (1940–1943)*: clean white Savoy cross on rudder (`Q3`), clean neutral dark/white-ring geometric identification discs on wings (`Q0`/`Q1`) and clean fuselage (`Q2`), strictly omitting prohibited political *fasces* emblems.
   - `anr-1944` — *Aeronautica Nazionale Repubblicana (1943–1945)*: clean historical two-bar geometric yellow/black square-bracket / tricolour rectangular identification flash (`Q0`/`Q1`/`Q2`), transparent `Q3` fin, zero prohibited political symbols.
   - `icbaf-1944` — *Italian Co-Belligerent Air Force (1943–1945)*: concentric green-white-red tricolour roundel (`Q0`/`Q1`/`Q2`) and vertical green-white-red rudder stripes (`Q3`). Preserve existing `italian-anr` entry in `markings.json` for backward compatibility with existing saved settings (`user://settings.cfg`) on `spitfire-mk9` and `p39q`.
2. **Curated historical immatriculation presets (`immatriculations.json`):**
   - IJA *Sentai*: `ija-64-sentai-1` (*64th Sentai* Burma/China), `ija-50-sentai-24` (*50th Sentai*).
   - IJN bomber/carrier extensions: `ijn-ai-208` (Carrier *Akagi* dive-bomber tail code), `ijn-k-310` (*Kanoya/Takao Kokutai* medium bomber).
   - Italian *Squadriglia-Number*: `ra-90-4` (*90a Squadriglia*, white Mediterranean fuselage band), `ra-278-1` (*278a Squadriglia Aerosiluranti*, white fuselage band), `anr-1-12` (*1° Gruppo Caccia*), `icbaf-51-4` (*51° Stormo* Co-Belligerent).
3. **Zero-orphan test compliance (`tests/python/test_livery_assets.py`):**
   - Wire `ra-1940` and `anr-1944` in `tools/textures/fleet_livery_rules.py` onto shipped aircraft historically operated by the Regia Aeronautica and ANR (`bf109-g6`, `bf109-k4`, `ju87d`, `ju88-a4`), wire `icbaf-1944` onto `spitfire-mk9` and `p39q` (which already carry Co-Belligerent Italian liveries), and wire `ija-1942` onto `a6m2` (or scope presets cleanly via `compatibleRoles` / `compatibleAircraft` matching shipped airframes until `d3a1`, `g4m1`, `ki43`, `mc202`, `sm79`, and `cr42` join in Specs `0195`–`0201`), then regenerate affected `livery.json` manifests via `tools/textures/build_fleet_liveries.py`. This keeps `test_livery_assets.py` (`0` orphans, `0` dead-ends) 100% strict without disabling any check.

### 5. Clean-Room Donor Intake & Meshopt-Unpack Playbook (`docs/aircraft-playbook.md`)

Add a concise, reusable **"Clean-room third-party donor intake (CC0 / CC BY 4.0)"** section to [`docs/aircraft-playbook.md`](../aircraft-playbook.md) documenting:
- Mandatory pre-import binary glTF/GLB forensic screening (rejecting War Thunder, WoWS/WoT, NinjaRipper, SketchUp Warehouse re-uploads, and FlightGear GPL bundles before Blender opens the file).
- Offline `EXT_meshopt_compression` + `EXT_texture_webp` unpack command (`npx -y @gltf-transform/cli copy input.glb input-unpacked.glb`) in a git-ignored local scratch directory (`$XDG_CACHE_HOME/iron-skies/...` or `build/`) before importing `airmuseums.co.uk` (`mgg8`) CC0 donors into Blender 4.5 LTS.
- Standard Blender clean-room import hygiene: reset root transforms, strip all materials/images/UVs/color attributes/empties/floating 3D decals/static ordnance/placeholder pilots, level ground stance to `0°` flight datum, verify measured span/length against published dimensions, and record donor provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md) and [`docs/assets-and-licensing.md`](../assets-and-licensing.md).

## File Touch-List

| File | Change |
| --- | --- |
| `src/IronSkies.FlightModel/Combat/AircraftFactionResolver.cs` | Add `AircraftNationality.Italy = 7`, include in `IsAxisAircraft`, add `ResolveAaaFactionForMission` helper |
| `game/scripts/SinglePlayerAircraftSummaryModel.cs` | Add `AircraftNationality.Italy` service key + Japanese/Italian `NormalizeWeaponLabel` rules |
| `game/scripts/Gallery.Localization.cs` | Map Italian service/nation localization label |
| `game/assets/locale/*.json` (all 29 files) | Add `"single.service.ww2_italy"` across all 29 locales |
| `game/assets/weapons/ammunition.json` | Add 10 Japanese IJA/late-IJN & Italian belts + constituent cartridges with cited sources |
| `game/assets/stores/stores.json` | Add 10 Japanese & Italian bombs + `it-f200-torp` aerial torpedo with cited sources |
| `game/scripts/OrdnanceMeshBuilder.cs`, `game/scripts/OrdnanceTextureFactory.cs` | Add original ADR-0015 procedural paint schemes & `it-f200-torp` / `it-` / `ija-` visual fallbacks |
| `tools/textures/build_livery_markings.py`, `tools/textures/fleet_livery_rules.py` | Generate `ija-1942`, `ra-1940`, `anr-1944`, `icbaf-1944` atlases + immatriculations + zero-orphan fleet rules |
| `game/assets/liveries/{markings.json,immatriculations.json,markings/*.png,markings/*.png.import}` | Regenerated manifests, 4 new BC7-imported RGBA8 atlases (zero prohibited symbols) |
| `game/assets/aircraft/{bf109-g6,bf109-k4,ju87d,ju88-a4,spitfire-mk9,p39q,a6m2}/livery.json` | Regenerated via `build_fleet_liveries.py` for zero-orphan historical reachability |
| `docs/aircraft-playbook.md` | Add clean-room third-party donor forensic check & `EXT_meshopt_compression` unpack section |
| `tests/IronSkies.FlightModel.Tests/{AircraftFactionResolverTests,BallisticsAndBeltsTests,WeaponBallisticsDivergenceTests,StoreLoaderTests,StoreMetadataTests,TorpedoSimulationTests,AircraftLiveryTests,SinglePlayerAircraftSummaryTests}.cs` | Pin new enum, 10 belts, 10 stores (`it-f200-torp` envelope/run), zero-alloc checks, and livery/summary coverage |

## Plan

1. [x] Add `AircraftNationality.Italy`, mission-date ICBAF helper, `SinglePlayerAircraftSummaryModel` / `Gallery.Localization` mappings, 29-locale `"single.service.ww2_italy"` keys, and unit tests.
2. [x] Add the 10 Japanese/Italian ammunition belts (`ammunition.json`) and 10 stores incl. `it-f200-torp` (`stores.json`) + `OrdnanceMeshBuilder` / `OrdnanceTextureFactory` procedural schemes + C# ballistics, store, torpedo, and `AllocationProbe.MinAllocatedBytes` zero-alloc tests.
3. [x] Generate `ija-1942`, `ra-1940`, `anr-1944`, and `icbaf-1944` markings atlases + curated immatriculations (`build_livery_markings.py`), update `fleet_livery_rules.py` / `build_fleet_liveries.py` for zero-orphan compliance, run isolated-XDG Godot `--import` + BC7 verification, and pass `tests/python/test_livery_assets.py`.
4. [x] Document clean-room donor intake & `EXT_meshopt_compression` unpack rules in `docs/aircraft-playbook.md`.
5. [x] Run full `tools/run_gates.sh` green on `feature/0194-axis-pacific-italian-foundation` ahead of PR review and merge.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
python3 -m unittest tests/python/test_livery_assets.py -v
python3 tools/check_locales.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
./tools/run_gates.sh
```

- `dotnet test`: 100% pass including `AircraftFactionResolverTests`, `BallisticsAndBeltsTests` (`37` belts), `StoreLoaderTests` (`65` stores), `TorpedoSimulationTests` (`it-f200-torp` drop envelope, arming, underwater run, and `0 B/tick` allocation check), `SinglePlayerAircraftSummaryTests`, and `AircraftLiveryTests`.
- `tests/python/test_livery_assets.py`: 0 orphan markings, 0 orphan immatriculations, 0 dead-ends, BC7 mipmapped `.import` verified on all 4 new atlases, transparent `Q3` fin quadrant enforced wherever `finRudder == false`, zero prohibited political emblems.
- `tools/check_locales.py`, `tools/check_licenses.py`, `tools/check_docs.py`, `tools/check_file_sizes.py`, and full 15-check `tools/run_gates.sh`: all `GATE PASSED`.

## Changelog

- 2027-01-02 — Implemented all 5 foundation sections on `feature/0194-axis-pacific-italian-foundation`: `AircraftNationality.Italy = 7` + zero-alloc `ResolveAaaFactionForMission` (1943-09-08 Armistice / ICBAF), 29-locale `single.service.ww2_italy` + 10 Japanese/Italian `NormalizeWeaponLabel` rules, 28 new cartridges (`66 → 94`) & 10 belts (`27 → 37`), 10 new Japanese/Italian stores (`55 → 65`, incl. `it-f200-torp` aerial torpedo) + ADR-0015 procedural schemes, 4 clean BC7 marking atlases (`ija-1942`, `ra-1940`, `anr-1944`, `icbaf-1944`, zero prohibited emblems) + 8 immatriculations with zero-orphan fleet reachability across 7 airframes, clean-room donor intake & `EXT_meshopt_compression` playbook section in `docs/aircraft-playbook.md`, and full C#/Python test coverage.
- 2027-01-02 — Created Spec 0194 under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md) as the shared Axis Pacific & Italian Airwar foundation ahead of one-by-one aircraft Specs `0195`–`0201`.
