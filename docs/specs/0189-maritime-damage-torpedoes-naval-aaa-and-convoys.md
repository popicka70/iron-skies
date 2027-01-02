# 0189 — Multi-Zone Maritime Damage, Aerial Torpedoes, Naval AAA & Convoy Spacing

**Status:** done
**Updated:** 2027-01-02
**Area:** combat, flight-model, vehicles, traffic, rendering, multiplayer, missions, tools

## Goal

Give ships realistic, flight-simulator-grade combat behavior across single-player and multiplayer: cannons, bombs, rockets, and aerial torpedoes hit true 3D ship hitboxes and vital internal modules to produce the full spectrum of outcomes from glancing ricochets and partial disabling to fires, slow intact-keel sinking, delayed thermal cook-offs, and instant magazine detonations. Ships defend themselves with per-mount historical AAA respecting live factions, burning vessels promote to 60 km Major Burning Target plumes, and convoys sail at realistic length-scaled separations with COLREGs avoidance around maneuvering and crippled vessels.

## Current state

- `MaritimeVesselSim` (`src/IronSkies.FlightModel/Vehicles/MaritimeVesselSim.cs`, 792 lines) and `MaritimeDamageModel` (`MaritimeDamageModel.cs`, 858 lines) handle 27 vessels in `game/assets/vehicles/vessels.json` with hydrostatic sinking, listing, hull breaks, and tanker BLEVE, but lack oriented 3D hitboxes, vital modules, ricochets, rudder jams, bilge-pump stabilization, delayed magazine cook-offs, per-mount AAA tracking, and `IsMajorBurningTarget`.
- `Main.LivingWorld.Roads.cs` (1,197 lines) forwards gun fire to ground vehicles, trains, and buildings, omitting `_vessels`. `StoreSystem` uses flat center-distance blast hits on ships and misclassifies water as `SoilGrass` under `--globe`.
- No aerial torpedoes exist (`StoreKind` lacks `Torpedo`, `stores.json` has 50 stores, no bubble-wake visuals).
- `Main.LivingWorld.StrategicTargets.cs` promotes trains and ground vehicles to `StrategicPlumeSimulation`, omitting `_vessels`; MP `MpPlumeCategoryShip` stays fixed to event snapshot coordinates.
- `NetworkServer.LivingWorld.cs` (1,035 lines) passes `vessels: null` to `AaaMobileMountManager.StepMobileMounts`; SP naval AAA uses static `Spec.Faction`; submarine hostility check hardcodes player as Allied.
- Convoys spawn at `230 m` column / `400 m` row spacing (`~1.7×` length for 135–160 m ships) in `Main.LivingWorld.Maritime.cs`, `240/250 m` in `TrafficWorld.cs`, and `~84 m` in `StageShowcaseMaritimeUboat`; `MaritimeRouteAutopilot` lacks ship-to-ship collision avoidance.

## Requirements and constraints

- **Determinism & zero allocation:** strictly `double` and `DeterministicMath` in `src/IronSkies.FlightModel`; `0 B/tick` verified via `AllocationProbe.MinAllocatedBytes`; all new damage fields mixed into `MixStateHash`.
- **File-size cap:** every C# and Python file `<= 1,200` lines (`tools/check_file_sizes.py`). Place new logic in dedicated helper/partial files.
- **ADR-0015 licensing:** project-original procedural torpedo meshes, textures, racks, and wake shaders (`LICENSE-ASSETS.md`); zero third-party ripped assets; no swastikas.
- **Multiplayer & bandwidth:** keep Channel 3 traffic `<= 6 KB/s` (no new wire types required); mirror `<= 48` Tier-0 `MaritimeVesselSim` instances on the authoritative server.
- **Localization:** any added UI locale keys must update all 29 `game/assets/locale/*.json` files and pass `tools/check_locales.py`.
- **Existing tests:** keep `catalog.Count == 27`, existing `deckAaaMountIds`, tanker BLEVE sink `<= 40 s`, hull-break sink `<= 30 s`, legacy `DeckMountIndex = -1` suppression, and `0 B` alloc guarantees intact; update `StoreLoaderTests` (`50 -> 55`) and `ScriptedMissionTests` (`13 -> 14`).

## Plan

1. [x] Branch, ADR-0075 & Spec 0189 — create `feature/maritime-damage-torpedoes-and-convoys`, author [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md) and Spec 0189, index both.
2. [x] 3D vessel hitboxes, multi-zone damage model & per-mount naval AAA — add `MaritimeHitGeometry.cs`, `MaritimeDamageModel.Modules.cs`, extend `MaritimeDamageModel.cs`, `MaritimeVesselSim.cs`, `AaaMobileMountManager.cs`, enrich `vessels.json`, add `MaritimeDamageVarietyTests.cs`.
3. [x] Realistic convoy spacing & runtime COLREGs avoidance — add `MaritimeConvoyFormation.cs`, `MaritimeCollisionAvoidance.cs`, wire `MaritimeRouteAutopilot.cs`, `Main.LivingWorld.Maritime.cs`, `Main.LivingWorld.MaritimeSeeding.cs`, `TrafficWorld.cs`, `Main.LivingWorldShowcase.cs`, add `MaritimeConvoyAndAvoidanceTests.cs`.
4. [x] Aerial torpedoes, `--globe` water classification & direct vessel OBB hits — extend `ICombatFrame.cs`, `GlobeCombatFrame.cs`, `GlobeContactSurface.cs`, `StoreSystem.cs`, `StoreDefinition.cs`, `StoreLoader.cs`, `DetonationFxModel.cs`, add 5 torpedoes to `stores.json` + 7 aircraft `loadouts.json`, add `IMaritimeStoreTargetQuery.cs`, `StoreSystem.Torpedo.cs`, `TorpedoSimulationTests.cs`, update `StoreLoaderTests.cs`.
5. [x] Visuals/wakes, SP & MP combat, Major Burning Ship plumes, mission & showcase — extend `OrdnanceMeshBuilder.cs`, `OrdnanceTextureFactory.cs`, `StoreHudState.cs`, `StrategicPlumeSimulation.cs`; add `TorpedoWakeVisual.cs`, `Main.LivingWorld.MaritimeCombat.cs`, `NetworkServer.MaritimeCombat.cs`, `Main.LivingWorldShowcase.Maritime.cs`, `14-channel-torpedo-strike.json` (`gen_export_presets.py`, `ScriptedMissionTests.cs`), dynamic burning-ship plumes, runtime faction fixes, extend `Main.TestLivingWorld.cs`.
6. [x] Visual QA, wiki, full gates, PR, merge & owner-checkout rebuild — update spec/wiki, `--import`, headless checks, GPU screenshot inspection of `naval-torpedo-strike`, full 15-check `tools/run_gates.sh` (`GATE PASSED`), PR merge, rebuild owner checkout.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (all maritime, torpedo, convoy, AAA, store, loadout, mission tests passing, `0 B/tick` alloc).
- `dotnet build game/IronSkies.Game.csproj`
- `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game -- --living-world-test`
- `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game -- --bombing-test`
- `python3 tools/check_maritime_lanes.py`
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py && python3 tools/check_locales.py && python3 tools/workflow/retro.py check`
- `python3 -m unittest tests/python/test_export_presets.py`
- GPU visual QA screenshots of `--living-world-showcase naval-torpedo-strike` under `flock -w 1800 /tmp/iron-skies-gpu.lock timeout 300`, inspected via `read_file`.
- Full 15-check `tools/run_gates.sh` via `tools/workflow/jobs.py` reporting `GATE PASSED`.

## Risks and decisions

- Linked decision: [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md).
- **Sinking-time regression risk:** Tanker BLEVE (`<= 40 s`) and keel-break (`<= 30 s`) tests assert fast catastrophic sinking; keep two distinct sinking regimes (`IsHullBroken` rapid plunge vs intact-keel `SlowlySinking` 45–180 s).
- **Channel 3 bandwidth risk:** Server mirrors Tier-0 vessels without adding new per-module wire packets; verify `tools/net_smoke_test.sh` / full gate stays within budget.
- **Line-cap risk:** `Main.LivingWorld.Roads.cs` (1,197) and `Main.LivingWorld.cs` (1,191) have < 10 lines headroom; route new code into dedicated partial/helper files.

## Remaining work

None — completed and verified.

## Changelog

- 2027-01-02 — initial — Created ADR-0075 and Spec 0189 on `feature/maritime-damage-torpedoes-and-convoys`.
- 2027-01-02 — steps 1–4 — Implemented 3D hitboxes, vital modules, outcome variety, per-mount live-faction AAA, length-scaled convoys + COLREGs avoidance, 5 aerial torpedoes + `--globe` water classification + wakes, SP/MP maritime combat + dynamic 60 km burning-ship plumes, mission `14-channel-torpedo-strike`, showcase `naval-torpedo-strike`, and extended `--living-world-test` (`5,748 / 5,748` unit tests PASS).
- 2027-01-02 — step 6 — Verified `naval-torpedo-strike` GPU visual QA over the English Channel (straight foaming bubble wake, burning/listing Liberty freighter hull above waves, towering 60 km Major Burning Target plume, hydrodynamic water plume, spaced convoy), updated `.cs.uid` files, ran full 15-check `tools/run_gates.sh`, merged PR to `main`, and rebuilt owner checkout.
