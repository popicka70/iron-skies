# 0115 — Eastern Front Air War Expansion & Shared VVS/Axis Foundation

**Status:** done
**Updated:** 2026-12-25
**Area:** flight-model, combat, audio, aircraft art, rendering, aircraft data, tools, docs

> **Related:** [Spec 0011](0011-aircraft-roster.md) (Wave 3 roster),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0092](0092-ballistics-ammunition-belts-and-impact-fidelity.md),
> [Spec 0113](0113-sketchfab-ground-assets.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md),
> [Reference Models Audit](../../art/reference-models/README.md).

## Goal

Deliver the Eastern Front Air War expansion across the continental `europe-1944` theatre by
landing one clean, zero-allocation prerequisite foundation branch
(`feature/0115-eastern-front-foundation`) before individual Wave 3 Eastern Front aircraft
branches (`la5fn`, `yak9`, `il2m3`, `ju87d`, `yak3`, `p39q`, `pe2`) merge. This ensures every
Eastern Front aircraft builds against shared, conflict-free canonical ammunition belts, Soviet
external ordnance and launch rails, VVS night lighting and metric cockpit dials, gun-calibre
acoustics, and Junkers Ju 87 *Jericho-Trompete* dive-siren synthesis while leaving all 33
existing aircraft bit-identical.

## Current State

- **Shipped fleet (40 flyable aircraft):** All 33 Western Front aircraft (10 RAF, 10 USAAF, 13
  Luftwaffe) plus all 7 Eastern Front Wave 3 aircraft (`la5fn`, `p39q`, `yak9`, `yak3`, `il2m3`,
  `pe2`, `ju87d`) — 10 RAF, 10 USAAF, 14 Luftwaffe, and 6 VVS — with 4K BC7 PBR exteriors,
  0-defect Spec 0016 hero cockpits, Spec 0095 defensive gunner station GLBs (`il2m3`, `pe2`,
  `ju87d`), Spec 0061 bombing systems, and Spec 0091–0093 ballistics/tracers.
- **Forensic 3D base meshes already staged (clean CC BY 4.0):**
  - `art/reference-models/la5-manilov/la5.glb` (`manilov.ap`, Sketchfab
    `c57d2bcc90bc4184aaebf8d009122a87`, 34,247 tris, early razorback La-5 requiring rear-deck
    cut-down to La-5FN bubble canopy; strip 32 mats / 21 JPEGs / UVs / Poser pilot / inner
    canopy `KAB_M02`).
  - `art/reference-models/yak9-starpovich/yak-9.glb` (`Starpovich`, Sketchfab
    `08ea8d09a2b943bead5814e1aa712684`, 12,346 tris; strip 2 mats / 5 PNGs / UVs; refine 3,188-tri
    airframe smooth shell).
- **Shared Foundation (implemented on `feature/0115-eastern-front-foundation`):**
  - **Ammunition & Belts (`game/assets/weapons/ammunition.json`):** Expanded from `38` to **`55`**
    cartridges (`+17`) and from `15` to **`22`** belts (`+7`), preserving all 38 existing
    cartridges and 15 belts verbatim:
    - 7.62 mm ShKAS: `762-shkas-t46` (green tracer), `762-shkas-pz` (HE-I spotting), belt
      `vvs-shkas` (1/5 tracer using existing `762-shkas-ball`/`762-shkas-api` + new rounds).
    - 12.7 mm Berezin UBS/UBT: `127-ub-b32-api`, `127-ub-mdz-hei`, `127-ub-bzt-apit`, belt
      `vvs-ub-127` (1/4 tracer).
    - 20 mm ShVAK: `20mm-shvak-oz-hei`, `20mm-shvak-ozt-heit`, `20mm-shvak-bz-api`, belt
      `vvs-shvak` (1/4 tracer).
    - 23 mm VYa-23: `23mm-vya-oz-hei`, `23mm-vya-ozt-heit`, `23mm-vya-bz-api`, belt `vvs-vya23`
      (1/4 tracer).
    - 37 mm NS-37: `37mm-ns37-ap-t`, `37mm-ns37-he-t`, belt `vvs-ns37`.
    - 37 mm US M4 (VVS Lend-Lease P-39Q): `37mm-m4-he-t` (4.5 s SD), `37mm-m4-ap-t`, belt
      `usaaf-37mm-m4`.
    - 37 mm Luftwaffe BK 3.7 (Ju 87 G): `37mm-bk37-pzgr40-apcr` (140 mm RHA tungsten APCR),
      `37mm-bk37-sprgr-heit` (3.2 s *Zerleger* SD), belt `lw-bk37-at`.
  - **Soviet External Ordnance & Procedural PBR Visuals (`game/assets/stores/stores.json`,
    `OrdnanceMeshBuilder.cs`, `OrdnanceRackBuilder.cs`, `OrdnanceTextureFactory.cs`,
    `StoreHudState.cs`):** Expanded from `39` to **`45`** stores (`+6`), 100% procedural
    Protected ADR-0015 geometry and PBR textures:
    - Bombs: `fab-50sv` (`50 kg`), `fab-100` (`100 kg`), `fab-250sv` (`250 kg`), `fab-500sv`
      (`500 kg`) with cylindrical-ring-tail silhouette (`vvs-fab-ring`), matte grey-olive PBR
      scheme (`vvs-grey-fab`), Soviet Der-21/BD3 pylon (`vvs-der`), and HUD names
      `FAB-50`/`FAB-100`/`FAB-250`/`FAB-500`.
    - Rockets: `rs-82` (`82 mm`, `6.8 kg`, `~340 m/s` Δv) and `rs-132` (`132 mm`, `23.1 kg`,
      `~350 m/s` Δv) with procedural silhouettes (`rocket-rs82`, `rocket-rs132`), weathered
      olive-grey PBR scheme (`vvs-rocket-grey-green`), persistent fluted steel launch rails
      (`ro82-rail`, `ro132-rail`), and HUD names `RS-82`/`RS-132`.
  - **Audio & Ju 87 *Jericho-Trompete* Dive-Siren Hook (`BombingSpec.cs`,
    `BombingSpecLoader.cs`, `DiveBrakeState.cs`, `SpitfireAudioMath.DiveSiren.cs`,
    `SpitfireSoundscapeSynth.DiveSiren.cs`, `EngineAudio.cs`):**
    - `SpitfireAudioMath.ClassifyGunCalibre` recognizes `ShVAK`, `UBS`, `UBT`, `Berezin`,
      `ShKAS`, `7.62`, `VYa-23`/`VYa`/`23 mm`, `NS-37`, `BK 3.7`, and `M4 37`/`37 mm`.
    - Data-gated `DiveBrakeSpec.HasDiveSiren` / `BombingSpec.HasDiveSiren` /
      `DiveBrakeState.HasDiveSiren` + `FleetSoundscapeProfile.HasDiveSiren` (`ju87*` or explicit
      `bombing.json` `"hasDiveSiren": true`) drives a zero-allocation twin-spat detuned
      airspeed/Doppler siren (`SpitfireAudioMath.ComputeDiveSiren`), strictly bypassed and
      bit-identical on all 33 existing aircraft.
  - **VVS Cockpit Lighting, Metric Dials & Export Presets (`SpitfireCockpitMotionModel.cs`,
    `GalleryShowcaseModel.cs`, `FighterCockpit.cs`, `tools/gen_export_presets.py`,
    `game/export_presets.cfg`):**
    - `CockpitLightingNation.Vvs` (authentic Soviet UL-2/UF cool blue-white flood + UV
      cyan-green phosphor dial luminescence) mapped for `la5fn`, `yak9`, `yak3`, `il2m3`, `pe2`
      and labelled `"VVS (Soviet Union)"` in `GalleryShowcaseModel`.
    - `FighterCockpit.Fit.VvsFighter` metric instrument suite: US-800 ASI (`50–800 km/h`),
      VD-12 altimeter (`m`), VR-30 variometer (`±30 m/s`), TE-45 tachometer (`0–3,500 RPM`),
      MV-12/16 manifold pressure (`300–1,600 mmHg`), TM-41 oil (`0–120 °C`), TVE-41/TCT-9
      coolant/CHT (`0–120 °C` liquid / `0–300 °C` radial, optional node binding), B-3 fuel, and
      optional `NeedleTurn`/`CompassCard`.
    - Added `assets/aircraft/*/bombing.json` to `tools/gen_export_presets.py` and regenerated
      all 6 presets in `game/export_presets.cfg`.

## Wave 3 Eastern Front Roster

| # | Id | Aircraft | Side | Role | Armament Belts | Ordnance Stores | Cockpit Fit / Lighting |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EF-01 | `la5fn` | Lavochkin La-5FN | VVS | Fighter | `vvs-shvak` (2× 20 mm) | `fab-50sv`, `fab-100` | `Fit.VvsFighter` / `Vvs` |
| EF-02 | `yak9` | Yakovlev Yak-9D | VVS | Fighter | `vvs-shvak`, `vvs-ub-127` | — | `Fit.VvsFighter` / `Vvs` |
| EF-03 | `yak3` | Yakovlev Yak-3 | VVS | Fighter | `vvs-shvak`, `vvs-ub-127` | — | `Fit.VvsFighter` / `Vvs` |
| EF-04 | `il2m3` | Ilyushin Il-2M3 Shturmovik | VVS | Attack | `vvs-vya23`, `vvs-shkas`, `vvs-ub-127` (rear) | `fab-50sv`, `fab-100`, `fab-250sv`, `rs-82`, `rs-132` | `Fit.VvsFighter` / `Vvs` |
| EF-05 | `p39q` | Bell P-39Q Airacobra (VVS) | VVS | Fighter | `usaaf-37mm-m4`, `usaaf-50-late` | `fab-100`, `an-m57-250` | USAAF fit / `UsaAf` |
| EF-06 | `pe2` | Petlyakov Pe-2 | VVS | Dive bomber | `vvs-ub-127`, `vvs-shkas` | `fab-100`, `fab-250sv`, `fab-500sv` | Twin metric / `Vvs` |
| EF-07 | `ju87d` | Junkers Ju 87 D/G Stuka | Axis | Dive bomber / AT | `lw-mg17-fighter`, `lw-mg81-def`, `lw-bk37-at` (G pod) | `sc-50`, `sc-250`, `sc-500`, `sc-1000`, `sd-50`, `sd-250` | Luftwaffe fit + `HasDiveSiren` |

## Requirements and Constraints

- **Sketchfab CC0 / CC BY 4.0 Provenance & ADR-0015 Outbound Protection:**
  - Only verified Public Domain, CC0 1.0, or CC BY 4.0 base meshes may be ingested.
  - Every candidate download MUST undergo forensic inspection before opening in Blender:
    reject ripped game assets (War Thunder / Dagor `vehicle#*`, World of Warships `HP_*`/`MP_*`,
    DirectX/NinjaRipper 8-hex-hash `.dds`), SketchUp 3D Warehouse re-uploads (`edge_color*`,
    `skp_camera_*`), FlightGear GPL models (`helijah`), and Sketchfab Standard (`free-st`)
    licences. Record both accepted and excluded models with SHA-256 and Sketchfab UID in
    `art/reference-models/README.md`.
  - Strip all third-party materials, embedded textures, UVs, placeholder pilots, and cameras;
    author 100% original Protected ADR-0015 4K PBR skins and hero cockpits (`LICENSE-ASSETS.md`).
    Match `game/assets/aircraft/hurricane-mk2b/LICENSE` wording (`Creative Commons Attribution 4.0`
    for adapted base geometry + Protected ADR-0015 notice for original artwork) so
    `tools/check_licenses.py` passes cleanly. Never include banned historical tail emblems
    anywhere in assets, textures, or briefs.
- **Determinism & Zero Allocation (ADR-0007):** All flight-model, weapon, store, audio, and
  cockpit-lighting hot paths allocate **`0 B`** per step/block.
- **File-Size Ratchet (`tools/check_file_sizes.py`):** New files stay `<= 1,200` lines;
  grandfathered files (`SpitfireSoundscapeSynth.cs <= 1,720`) never grow (use `partial` splits).
- **33-Aircraft Non-Regression:** The foundation branch touches zero existing aircraft folders
  and keeps all 33 existing aircraft, takeoff goldens, and showcase audio bit-identical. Fleet
  count assertions (`Assert.Equal(33, ...)`) are updated only when each aircraft branch merges.

## Plan

1. [x] **Shared Eastern Front Foundation (`feature/0115-eastern-front-foundation`):**
   - Add 17 Soviet/37 mm cartridges and 7 belts to `game/assets/weapons/ammunition.json` +
     ballistic/zero-alloc unit tests in `BallisticsAndBeltsTests.cs`.
   - Add 4 Soviet FAB bombs (`fab-50sv`, `fab-100`, `fab-250sv`, `fab-500sv`) and 2 rockets
     (`rs-82`, `rs-132`) with procedural meshes (`vvs-fab-ring`, `rocket-rs82`, `rocket-rs132`),
     persistent racks (`ro82-rail`, `ro132-rail`, `vvs-der`), PBR textures (`vvs-grey-fab`,
     `vvs-rocket-grey-green`), and HUD short names.
   - Extend `SpitfireAudioMath.ClassifyGunCalibre` for Soviet/37 mm guns and wire the
     data-gated `HasDiveSiren` Ju 87 *Jericho-Trompete* acoustic hook across `BombingSpec`,
     `DiveBrakeState`, `SpitfireAudioMath.DiveSiren.cs`, `SpitfireSoundscapeSynth.DiveSiren.cs`,
     and `EngineAudio.cs`.
   - Add `CockpitLightingNation.Vvs` (`SpitfireCockpitMotionModel.cs`, `GalleryShowcaseModel.cs`),
     `FighterCockpit.Fit.VvsFighter` metric panel fit, and `assets/aircraft/*/bombing.json` in
     `tools/gen_export_presets.py` / `game/export_presets.cfg`.
2. [x] **First VVS Fighters (`la5fn`, `yak9`):** Adapted vetted CC BY 4.0 base meshes
   (`la5-manilov` cut down to La-5FN bubble canopy, PR #36; `yak9-starpovich` smooth-refined,
   PR #39), authored Protected ADR-0015 4K VVS skins, hero metric cockpits (`Fit.VvsFighter`),
   validated FDMs, and gallery/cockpit QA.
3. [x] **Shturmovik & Stuka (`il2m3`, `ju87d`):** Forensically vetted CC0 `mgg8` meshes, wired
   `il2m3` rear UBT gunner + `il2m3_stations.glb` + `vvs-vya23`/`fab-*`/`rs-82`/`rs-132` loadouts
   (PR #42) and `ju87d` slatted dive brakes + `hasDiveSiren: true` + `ju87d_stations.glb` + SC
   500/1000 dive-bomber loadouts (zero banned tail emblems).
4. [x] **Wave 3 Completion (`yak3`, `p39q`, `pe2`):** Delivered Yak-3 (PR #40), VVS Lend-Lease
   P-39Q (`usaaf-37mm-m4`, PR #38), and twin-engine Pe-2FT dive bomber with 4 defensive gunner
   stations (`pe2_stations.glb`, `Fit.VvsTwin`, PR #43).
5. [x] **Fleet Integration & Golden Sweep:** Reconciled all 40-aircraft fleet counts,
   `takeoff_goldens.json`, `AirTrafficPlan` IDs (`205u`, `305u`–`310u`), `FleetExteriorKinematicsModel.Wave3.cs`,
   `Main.WorldBuild.cs` pairings, `check_crew_stations.py --require-all` (40 aircraft / 16 `*_stations.glb`),
   and full 14-check `tools/run_gates.sh`.

## Acceptance and Verification

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/check_gun_placement.py
python3 -m unittest tests/python/test_export_presets.py
set -o pipefail; tools/run_gates.sh --changed origin/main
```

**Foundation acceptance criteria:**
- `ammunition.json` loads `55` cartridges and `22` belts; all 7 Eastern Front belts fire
  deterministically with `0 B` allocation and match downrange velocity bands.
- `stores.json` loads `45` stores; `rs-82` (`~340 m/s`) and `rs-132` (`~350 m/s`) burnout Δv
  pass within `±10%`; procedural meshes, RO rails, PBR materials, and HUD short names compile
  cleanly with 0 warnings.
- `SpitfireAudioMath.ClassifyGunCalibre` maps all Soviet/37 mm names; `HasDiveSiren` produces
  measurable twin-spat wail energy with `0 B` allocation when enabled and remains bit-identical
  silent on all 33 existing aircraft.
- `CockpitLightingNation.Vvs` and `Fit.VvsFighter` pass unit/build checks without modifying any
  of the 33 existing aircraft or `AllFleetAircraftIds`.
- `tools/run_gates.sh --changed origin/main` reports `GATE PASSED`.

## Risks and Decisions

- **Merge-conflict prevention:** Landing all shared Eastern Front ammo, stores, racks, audio
  calibres, Ju 87 dive-siren hook, VVS lighting, and `Fit.VvsFighter` on a single prerequisite
  branch prevents seven parallel aircraft branches from inventing incompatible IDs or colliding
  on shared enums.
- **File-size caps:** Moved `ClassifyGunCalibre` + dive-siren math into
  `SpitfireAudioMath.DiveSiren.cs` and siren DSP into `SpitfireSoundscapeSynth.DiveSiren.cs` so
  `SpitfireAudioMath.cs` stays well under `1,200` lines and grandfathered
  `SpitfireSoundscapeSynth.cs` stays strictly below its `1,720`-line baseline.
- **Fleet count bumps deferred:** Existing 33-aircraft count checks (`Assert.Equal(33, ...)`) are
  intentionally preserved untouched in Step 1 so foundation merges independently of aircraft art
  readiness.

## Remaining Work

None — Steps 1–5 are complete (fleet expanded from `33` to **`40` flyable aircraft**). Follow-on
Wave 3 types (`mc205`, `hurricane-2c`, etc.) and optional Ju 87 G `lw-bk37-at` anti-tank gun-pod
loadout remain tracked in [Spec 0011](0011-aircraft-roster.md).

## Changelog

- 2026-12-25 — `feature/0115-eastern-front-foundation` — Created Spec 0115 and implemented Step 1
  shared Eastern Front foundation: `+17` cartridges / `+7` belts (`55`/`22`), `+6` Soviet stores
  (`45`) with procedural FAB/RS meshes, RO rails, and PBR textures, Eastern Front gun-calibre audio
  and data-gated Ju 87 *Jericho-Trompete* dive-siren hook, `CockpitLightingNation.Vvs` +
  `Fit.VvsFighter`, and `bombing.json` export preset inclusion.
- 2026-12-25 — Wave 3 Eastern Front integration (`PR #35` foundation, `PR #36` `la5fn`, `PR #38`
  `p39q`, `PR #39` `yak9`, `PR #40` `yak3`, `PR #42` `il2m3`, `PR #43` `pe2`, `feature/0011-ju87d`
  `ju87d`) — Completed Steps 2–5 and expanded the shipped fleet from `33` to **`40` aircraft**
  with full 14-check merge gates green and `check_crew_stations.py --require-all` passing across
  all 40 aircraft (16 `*_stations.glb`).
