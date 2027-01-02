# 0203 — WW2 Naval Fleet Wave 2: Amphibious Landing Craft, Submarines, Fast Attack Craft & Procedural Priority Gap Hulls

**Status:** planned
**Updated:** 2027-01-02
**Area:** vehicles, maritime, combat, traffic, rendering, art, tools
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md), [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md), [Spec 0202](0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)

## Goal

Complete Iron Skies' WW2 naval ecosystem across coastal, amphibious, submarine, and fleet-carrier warfare: adapt vetted CC BY 4.0 landing craft, fast attack craft, bombardment monitors, minesweepers, and Axis/Allied/IJN/French submarines into colour-only ADR-0015 GLBs, build `7` high-priority clean-room procedural ADR-0015 warships/auxiliaries (`IJN Akagi`, `USS Essex`, `US LST`, `IJN Daihatsu`, Kriegsmarine `S-Boot`, US `Gato`-class submarine, and `T2-SE-A1` Fleet Oiler) where Sketchfab contains only game rips, add `VesselClass.LandingCraft`, and wire Normandy beach-assault, Guadalcanal/Solomons barge-busting, and English Channel coastal patrol seeding.

## Current state

- In `game/assets/vehicles/vessels.json`, `landing-craft` currently reuses `merchant-boat-uuu.glb`, `e-boat` and `mtb-mgb` reuse `torpedo-boat.glb` (a 1908 Swedish torpedo boat), `oil-tanker` reuses `freighter-liberty.glb`, and `type-ixc-uboat` / `rn-s-class-sub` reuse `type-viic-uboat.glb`.
- [Spec 0202](0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md) introduces `VesselClass.AircraftCarrier = 7` and Wave 1 surface capital/escort hulls, using temporary Grade-C 1/4000 waterline miniatures for `USS Enterprise` and `IJN Shokaku` until full-detail fleet carriers land.
- Several core WW2 naval airwar targets — `IJN Akagi`, `USS Essex`, `US LST`, `IJN Daihatsu`, Kriegsmarine `S-Boot` (`S-100`), US `Gato`-class WW2 submarine, and `T2-SE-A1` Fleet Oiler — have zero clean CC0/CC BY models on Sketchfab (all existing uploads are War Thunder/WoWS rips, Free3D re-uploads, or post-war refits), requiring 100% project-original procedural Blender builds under [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Requirements and constraints

- **Engine-free determinism & zero allocation:** Preserve `double`-only `DeterministicMath`, `0 B/tick` steady-state allocations (`AllocationProbe.MinAllocatedBytes == 0`), and `MixStateHash` coverage in `src/IronSkies.FlightModel/Vehicles/`.
- **Canonical maritime coordinate convention:** Blender `+Y` bow, `+X` starboard, `+Z` up, waterline `Z = 0.0` -> glTF 2.0 Y-up export `-Z` bow, `+X` starboard, `+Y` up, waterline `Y = 0.0`, 1:1 true metres (matching `MaritimeVesselCatalog.cs`, `MaritimeVesselRenderer.cs`, and `adapt_ccby_ships.py`).
- **Strict poly, texture & GPU budgets:**
  - Adapted landing craft & fast attack craft: **`<= 15,000` tris**, **`<= 750 KB`** GLB, `0` embedded images/textures/samplers.
  - Adapted submarines, monitors & minesweepers: **`<= 24,000` tris**, **`<= 1.2 MB`** GLB, `0` embedded images/textures/samplers.
  - Procedural priority gap builds: **`<= 28,000` tris** (`<= 1.5 MB`) for fleet carriers (`Akagi`, `Essex`), **`<= 18,000` tris** (`<= 1.0 MB`) for `Gato`, `T2` oiler, `LST`, `S-Boot`, and `Daihatsu`, `0` embedded textures.
  - Total GPU draw cost inside `MaritimeVesselRenderer` stays **`<= 0.5 ms`** (`MaxActiveVessels = 64`).
- **Submarine validation invariants (`MaritimeVesselCatalog.cs`):** Every `VesselClass.Submarine` entry must supply a valid `submarine` block obeying `minSafeDiveDepthM >= 20.0`, `crashDiveDurationSec in [25.0, 45.0]`, `crashDivePitchDeg in [-18.0, -12.0]`, `gunImmuneDepthM = 6.0`, and `cannotDiveIntegrityFraction in (0, 1)`.
- **ADR-0015 licensing & zero banned symbols:** Adapted CC BY 4.0 meshes carry original Protected ADR-0015 colour-only PBR palettes (`art/reference-models/README.md` + `game/assets/vehicles/vessels/LICENSE`); procedural gap hulls in `build_ww2_naval_gaps.py` are 100% project-original Protected assets (`LICENSE-ASSETS.md`, zero third-party meshes, zero banned political symbols).

## Engine Extensions (`VesselClass.LandingCraft`)

1. Append `LandingCraft = 8` to `VesselClass : byte` in `src/IronSkies.FlightModel/Vehicles/MaritimeVesselCatalog.cs` (following `AircraftCarrier = 7` from [Spec 0202](0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)) and wire `"LandingCraft" => VesselClass.LandingCraft` in `ParseVesselClass`.
2. Update `MaritimeVesselRenderer.cs` (`ClassCount = 9`, box-bow ramp procedural fallback mesh in `BuildProceduralHullMesh`), `MaritimeHitGeometry.cs` (low freeboard + aft coxswain/wheelhouse superstructure bounds), `MaritimeDamageModel.Modules.cs` (high vulnerability to `7.62–20 mm` strafing for plywood/thin-steel `LCVP` / `Daihatsu` vs armored `MFP AF 413` flak ferries), and `Main.LivingWorld.MaritimeSeeding.cs` (`ResolveFactionDateVesselId`).
3. Support shallow-draft beach approach (`DraftM = 0.7–1.5 m`, `InlandAllowed = true`) and optional static beached placement (`isDocked = true` at coastal assault berths for open-ramp `lcvp-beached`).

## Vetted CC BY 4.0 Donor Roster (`tools/blender/vehicles/adapt_ccby_ships_wave3.py`, new)

Every input `.glb` runs through the mandatory binary glTF 2.0 forensic gate (`forensic_check_glb_header` + `FORBIDDEN_TOKENS`), strips all embedded images/textures/samplers/UVs/empties/SketchUp nodes, normalizes to `-Z` bow / `Y = 0.0` waterline, and applies original ADR-0015 colour-only PBR naval palettes. All URLs resolve as `https://sketchfab.com/3d-models/<uid>`.

### Amphibious Landing Craft (`VesselClass.LandingCraft`)

| Target `vessels.json` ID | Craft & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | LOA × Beam × Draft (m) | Mandatory Strip / Prep Notes |
| --- | --- | :---: | --- | --- | ---: | --- | --- | --- |
| `lcvp-higgins` | LCVP Higgins Boat (Closed Ramp, Underway) | **A** | `e2edab27282d415db2351a47d164744b` | `TakeAndPlay` | 31,682 | `lcvp-higgins.glb` | 11.1 × 3.3 × 0.9 | Decimate to `<= 12k` tris; USN amphibious grey + plywood deck PBR. |
| `lcvp-higgins-beached` | LCVP Higgins Boat (Beached / Open Ramp) | **A** | `d112cbc8f65140b7a9118bb39d4db8e5` | `TakeAndPlay` | 31,682 | `lcvp-higgins-beached.glb` | 11.1 × 3.3 × 0.7 | Paired open-ramp static/beached berth mesh (backup `92b2ec48991545f7baea8b0954489be8` by `RedC130`, 170,108 faces — strip stern flag & SketchUp nodes). |
| `lcm3-landing-craft` | LCM(3) Mechanized Tank Landing Craft | **A** | `726157b72da347549dab62e590f4d06c` | `lm9241221` | 485,150 | `lcm3-landing-craft.glb` | 15.2 × 4.3 × 1.2 | Water-fill decimate to `<= 14k` tris; Allied naval grey PBR. |
| `lvt4-amtrac` | LVT-4 'Water Buffalo' Tracked Amtrac | **B** | `e1fcd16d71d54923b6761f9495e7353b` | `Swonky55` | 344,318 | `lvt4-amtrac.glb` | 7.95 × 3.25 × 1.0 | Decimate track links cleanly to `<= 14k` tris; USMC Olive Drab / ocean-grey PBR. |
| `mfp-af413-flak` | Marinefährprahm / Artilleriefährprahm AF 413 | **A** | `278687ccca6b4719a3bd90fad959cccb` | `everlastinggrey` | 16,497 | `mfp-af413-flak.glb` | 47.0 × 6.5 × 1.5 | Decimate cleanly to `<= 15k` tris; Kriegsmarine coastal grey PBR; carries `flak-88-36` + `flak-37mm` + `flakvierling-20mm` mounts! |

### Fast Attack Craft, Monitors & Minesweepers

| Target `vessels.json` ID | Vessel & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | LOA × Beam × Draft (m) | Mandatory Strip / Prep Notes |
| --- | --- | :---: | --- | --- | ---: | --- | --- | --- |
| `mo4-guard-boat` | Soviet MO-4 Guard Ship (*Morskoi Okhotnik*) | **A** | `7083c470eea44d5a97833b0a6665f2a4` | `Pitty` | 32,161 | `mo4-guard-boat.glb` | 26.9 × 4.0 × 1.5 | Decimate to `<= 15k` tris; Soviet VMF Baltic/Black Sea grey PBR; `dshk-12-7mm` deck AA. |
| `ijn-t1-mtb` | IJN Type T-1 Motor Torpedo Boat (*Gyoraitei*) | **B** | `378fafe3377c47a788baeb3496e8041e` | `nana7mi` | 6,430 | `ijn-t1-mtb.glb` | 18.0 × 4.3 × 0.7 | Clean low-poly mesh; IJN coastal dark grey PBR; `jp-type93-13mm` deck AA. |
| `pt-elco-80ft` | Elco 80-foot PT Boat | **C** | `474bbf4750c445049d3f83d6d77fde6f` | `cfdemarcellus` | 13,998 | `pt-elco-80ft.glb` | 24.4 × 6.3 × 1.6 | Refine cockpit/gun tubs cleanly; USN Pacific dark green/grey PBR; `oerlikon-20mm` + `bofors-40mm`. |
| `hms-roberts-monitor` | HMS Roberts (F40) — Roberts-class Monitor | **A** | `890c91bc4d844c41823ca5b45d165950` | `martyn169` | 1,665,470 | `hms-roberts-monitor.glb` | 113.8 × 27.4 × 4.1 | Strip `martyn169` SketchUp `edge_color*` / `skp_camera_*` nodes & inner shells; decimate `<= 24k` tris; RN AP 507 PBR; D-Day shore-bombardment centerpiece. |
| `m1915-minesweeper` | Minensuchboot 1915 (M-1915) Minesweeper | **A** | `7bf5a5714aa64f88991b778e29766af8` | `martyn169` | 635,711 | `m1915-minesweeper.glb` | 59.3 × 7.3 × 2.2 | Strip `martyn169` SketchUp nodes/inner shells; decimate `<= 20k` tris; Kriegsmarine grey PBR. |

### Submarines (`VesselClass.Submarine`)

| Target `vessels.json` ID | Submarine & Class | Grade | Sketchfab UID (32-hex) | Author | Raw Faces | Target GLB | LOA × Beam × Draft (m) | Mandatory Strip / Prep Notes |
| --- | --- | :---: | --- | --- | ---: | --- | --- | --- |
| `type-viid-uboat` | Type VIID Minelaying U-Boat | **A** | `da8cc9fafbb7440d9b9203349302eb35` | `martyn169` | 116,222 | `type-viid-uboat.glb` | 76.9 × 6.4 × 5.0 | Strip `martyn169` SketchUp nodes/inner shells; decimate `<= 22k` tris; Kriegsmarine U-boat grey PBR. |
| `type-ii-uboat` | Type II Coastal U-Boat | **A** | `3ed21cdb515344bd8d70c0cd1e93e98a` | `martyn169` | 75,329 | `type-ii-uboat.glb` | 42.7 × 4.1 × 3.8 | Strip `martyn169` SketchUp nodes; decimate `<= 18k` tris; North Sea/Baltic coastal U-boat. |
| `type-xxi-uboat` | Type XXI *Elektroboot* U-Boat | **B** | `0ff124b1141b470998f83319801fe1dd` | `S1Priv` | 4,781 | `type-xxi-uboat.glb` | 76.7 × 8.0 × 6.3 | Late-war (`1945-01-01..1945-05-08`) high submerged speed (`8.8 m/s`); dark anti-radar grey PBR. |
| `seehund-midget-sub` | Type XXVIIB Seehund Midget Submarine | **A** | `29f68d416a68482da875307228402242` | `twilightfox` | 26,284 | `seehund-midget-sub.glb` | 11.9 × 1.7 × 1.7 | **MUST strip separate launched torpedo floating ahead of bow**; decimate `<= 12k` tris; Channel late-war (`1944-12-01..1945-05-08`). |
| `ijn-maruyu-sub` | IJN Type 3 Maru-Yu Transport Submarine | **A** | `66e57a48b4c04f7da32d03d9aeb76bfd` | `SavyTheCreator` | 162,831 | `ijn-maruyu-sub.glb` | 41.2 × 3.9 × 3.0 | Decimate `<= 20k` tris; IJN dark olive-grey PBR; Solomons/Pacific resupply sub. |
| `ijn-kohyoteki-sub` | IJN Type A Ko-hyoteki Midget Submarine | **A** | `93cde98a93fd4b2e9820e780e5ec9c91` | `SavyTheCreator` | 10,886 | `ijn-kohyoteki-sub.glb` | 23.9 × 1.85 × 1.85 | Clean low-poly; IJN hull black/dark grey PBR; Pearl Harbor / Guadalcanal raid sub. |
| `mn-surcouf-sub` | MN Surcouf Submarine Cruiser | **A** | `eb728c76b39f462683fa8987f55da59a` | `martyn169` | 72,903 | `mn-surcouf-sub.glb` | 110.0 × 9.0 × 7.2 | Strip `martyn169` SketchUp nodes; decimate `<= 22k` tris; Free French (`Allied`, `1940-07-01..1942-02-18`) twin 203 mm gun housing. |

*Optional Type VIIC mesh upgrade reserve:* `687498dcb8e945b9af73a9268405c882` (`zalypaglada`, U-96 Type VIIC, 501,010 faces, Gr.A, CC BY 4.0) or `859e239610244048bc33f5a1f10534ca` (`CraZyHoorK`, 93,047 faces, Gr.A — strip wooden display cradle) may optionally upgrade existing procedural `type-viic-uboat.glb` if desired.

## Procedural Priority Gap Hulls (`tools/blender/vehicles/build_ww2_naval_gaps.py`, new)

100% project-original procedural Blender builds under [ADR-0015](../adr/0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`, zero third-party meshes, historical dimensions only) closing the seven highest-impact WW2 airwar naval gaps where Sketchfab holds only game rips:

| Target `vessels.json` ID | Ship & Historical Dimensions | Class | Poly / Size Budget | Signature Architectural Features & Gameplay Role |
| --- | --- | --- | --- | --- |
| `cv-ijn-akagi` | **IJN Akagi** (260.7 × 31.3 × 8.7 m, 41,300 t) | `AircraftCarrier` | `<= 28k` tris, `<= 1.5 MB` | Signature port-side bridge island, downward-curved starboard funnel, overhanging flight deck with bow support pillars, 3 deck elevators, sponson 12 cm & 25 mm AA tubs; Pearl Harbor / Midway centerpiece. |
| `cv-uss-essex` | **USS Essex (CV-9)** (265.8 × 28.4 × 8.4 m, 36,380 t) | `AircraftCarrier` | `<= 28k` tris, `<= 1.5 MB` | Port deck-edge elevator, starboard island with Mk 37 directors and 4× twin 5-in/38 turrets, broad 40 mm Bofors sponsons, Measure 22/32 naval PBR; supersedes temporary Grade-C USN carrier stand-ins. |
| `lst-mk2` | **US LST Mk 2 (Landing Ship, Tank)** (100.0 × 15.2 × 2.4 m, 4,080 t) | `LandingCraft` | `<= 15k` tris, `<= 800 KB` | Hinged clamshell bow doors, open upper vehicle deck with ventilators/davits, aft bridge/funnel deckhouse, 40 mm / 20 mm gun tubs; Normandy & Pacific amphibious assault convoys. |
| `ijn-daihatsu` | **IJN Daihatsu 14 m Landing Barge** (14.6 × 3.35 × 0.8 m, 20 t) | `LandingCraft` | `<= 8k` tris, `<= 400 KB` | Flat bow drop-ramp, open cargo well, aft armored steering bay; primary Solomons / Guadalcanal / New Guinea nocturnal barge-busting target. |
| `e-boat` *(upgrade)* | **Kriegsmarine Schnellboot S-100 (S-Boot)** (34.9 × 5.1 × 1.7 m, 100 t) | `FastAttack` | `<= 15k` tris, `<= 750 KB` | Sloped armored *Kalotte* skull-cap wheelhouse, flush foredeck housing twin recessed 533 mm torpedo tubes, midships 2 cm / aft 3.7 cm Flak tubs; replaces generic `torpedo-boat.glb` on `e-boat`. |
| `us-gato-sub` | **US Gato-class Fleet Submarine (WW2 Fit)** (95.0 × 8.3 × 5.2 m, 2,424 t) | `Submarine` | `<= 20k` tris, `<= 1.0 MB` | 1943–44 step-down shear conning tower, periscope/SJ radar shears, 4-in/5-in deck gun + 40 mm/20 mm AA; authentic Pacific/Allied submarine replacing U-boat mesh reuse. |
| `oil-tanker` *(upgrade)* | **T2-SE-A1 Fleet Oiler / Ocean Tanker** (159.6 × 20.7 × 9.2 m, 21,880 t) | `Merchant` | `<= 18k` tris, `<= 900 KB` | Low long liquid-cargo tank deck with raised fore-and-aft catwalk, midships bridge island, aft machinery/funnel house, bow/stern gun tubs; replaces `freighter-liberty.glb` reuse on `oil-tanker` (`FuelTanker` BLEVE target). |

## Beach-Assault & Coastal Convoy Seeding

1. **Normandy D-Day Beachheads (`normandy-1944`, `1944-06-06..1944-07-15`):** Seed offshore bombardment anchorages (`hms-roberts-monitor`) and shallow-draft landing lanes (`lst-mk2`, `lcm3-landing-craft`, `lcvp-higgins`, `lvt4-amtrac`, plus static `lcvp-higgins-beached` berths along Gold/Juno/Sword/Omaha/Utah coastlines) in `game/assets/traffic/maritime_lanes.json` and `maritime_berths.json`.
2. **Guadalcanal / Solomons (`solomons-1942`, `1942-08-07..1943-12-31`):** Seed Allied Lunga Point / Tulagi amphibious waves (`lst-mk2`, `lcvp-higgins`, `lvt4-amtrac`, `pt-elco-80ft`, `us-gato-sub`) and IJN coastal barge / submarine supply routes (`ijn-daihatsu`, `ijn-t1-mtb`, `ijn-maruyu-sub`, `ijn-kohyoteki-sub`) plus `cv-ijn-akagi` / `cv-uss-essex` carrier task forces.
3. **English Channel / North Sea / Baltic Patrols (`europe-1944`):** Upgrade existing Axis coastal escorts and patrols to authentic `e-boat` (`s-boot-s100.glb`), `mfp-af413-flak`, `m1915-minesweeper`, `type-ii-uboat`, `type-viid-uboat`, `type-xxi-uboat`, `seehund-midget-sub`, Allied `oil-tanker` (`t2-oiler-tanker.glb`), and Soviet `mo4-guard-boat` patrols.

## Plan

1. [ ] Add `VesselClass.LandingCraft = 8` to `MaritimeVesselCatalog.cs` and update `MaritimeHitGeometry.cs`, `MaritimeDamageModel.Modules.cs`, `MaritimeVesselRenderer.cs`, and `Main.LivingWorld.MaritimeSeeding.cs`.
2. [ ] Acquire vetted Wave 2 CC BY 4.0 `.glb` downloads locally outside Git and pass mandatory binary glTF forensic checks.
3. [ ] Author `tools/blender/vehicles/adapt_ccby_ships_wave3.py` (strip SketchUp nodes, `Seehund` floating torpedo, flags, textures; water-fill decimate within `<= 15k` / `<= 24k` tris; apply ADR-0015 colour-only PBR); build & inspect renders under `flock /tmp/iron-skies-blender.lock`.
4. [ ] Author `tools/blender/vehicles/build_ww2_naval_gaps.py` for the `7` original ADR-0015 procedural priority gap hulls (`IJN Akagi`, `USS Essex`, `US LST`, `IJN Daihatsu`, `S-Boot`, `US Gato`, `T2 Fleet Oiler`); build & inspect renders under `flock /tmp/iron-skies-blender.lock`.
5. [ ] Add Wave 2 entries to `game/assets/vehicles/vessels.json` (upgrading `e-boat`, `oil-tanker`, and `landing-craft` `modelPath` entries), seed Normandy/Solomons/Channel lanes & berths in `maritime_lanes.json` / `maritime_berths.json`, and update `MaritimeVesselTests.cs`.
6. [ ] Update `art/reference-models/README.md`, `game/assets/vehicles/vessels/LICENSE`, `docs/assets-and-licensing.md`, and `game/export_presets.cfg`; run Godot `--import`, GPU visual QA, and full verification gates.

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

- Every exported Wave 2 adapted and procedural GLB passes automated glTF verification: `0` images/textures/samplers, bow `-Z`, starboard `+X`, waterline `Y = 0.0`, and poly/byte limits (`<= 15k` small craft, `<= 24k` subs/monitors, `<= 28k` procedural fleet carriers).
- Submarine crash-dive tests (`MaritimeVesselTests.cs`) pass for all newly added `VesselClass.Submarine` entries (`minSafeDiveDepthM >= 20 m`, `25–45 s` crash dive, gun immunity below `6 m`, underwater blast crush).
- `oil-tanker` (`t2-oiler-tanker.glb`) retains tanker BLEVE sinking (`<= 40 s`) and `PlumeCategoryShip` promotion; `MaritimeVesselRenderer` stays `<= 0.5 ms` GPU and `0 B/tick`.

## Risks and decisions

- **Shallow-water beach seating:** Landing craft approaching shallow beaches must not stall prematurely on deep-draft keel guards; `DraftM <= 1.2 m` and `InlandAllowed = true` align with `INavigableWaterQuery` coastal SDF clearance while static `lcvp-higgins-beached` uses docked berths.
- **Procedural build complexity:** Splitting `build_ww2_naval_gaps.py` into clean per-ship functions (or two modules if approaching the 1,200-line cap) keeps `tools/check_file_sizes.py` green without cutting silhouette accuracy on `IJN Akagi` and `USS Essex`.
- **Midget submarine dive bounds:** `Seehund` and `Ko-hyoteki` historically operated shallow; keeping `MinSafeDiveDepthM = 20.0` satisfies `MaritimeVesselCatalog.MinimumSubmarineDiveDepthM` invariants while differentiating shallow `MaxOperatingDepthM` (`30–50 m`) and `CrushDepthM` (`70–100 m`).

## Remaining work

- Entire spec is planned (pending execution after [Spec 0202](0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)).

## Changelog

- 2027-01-02 — initial — Authored Spec 0203 covering `VesselClass.LandingCraft`, Wave 2 amphibious/fast-attack/submarine CC BY 4.0 roster (`adapt_ccby_ships_wave3.py`), `7` procedural ADR-0015 priority gap hulls (`build_ww2_naval_gaps.py`), Normandy/Solomons/Channel seeding, and verification gates.
