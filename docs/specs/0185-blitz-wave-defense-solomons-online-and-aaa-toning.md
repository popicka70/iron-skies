# 0185 — Fast-Paced Blitz Wave Defense Online Missions, Solomon Islands Online Support & Fleet-Wide AAA Toning

**Status:** done
**Updated:** 2027-01-01
**Area:** multiplayer, mission, ai, combat, world, ui, localization, tools, docs

## Goal

Add a very fast-paced, continuous-action online mission tier (**Blitz Wave Defense**, `5–6` minutes per round) on top of the existing online operations — featuring airborne starts within `<= 40 s` of the target area, mixed waves of AI bombers and ground-attack aircraft striking friendly ground forces at low-to-middle altitudes in good VFR weather, player auto-respawn with mission-assigned aircraft, brief round-ending countdown banners, and automatic rotation into the next mission including the **Solomon Islands (`solomons-1942`)** theatre — while also **toning down overly heavy AAA** across existing single-player and online missions.

## Current state

- `game/assets/online_operations/` ships `12` Europe/North Africa operations (`4` Fast `25–45 min`, `4` Medium `60–90 min`, `4` Long-Term `120–180 min`) and `8` playlists validated by `tools/check_online_operations.py`. None are `5–6` minute continuous-action Blitz rounds, none auto-respawn or assign mission aircraft automatically, and none run in `solomons-1942`.
- Dedicated `--globe` multiplayer currently assumes `europe-1944` in `MultiplayerMain.cs` (theatre resolved before online ops, Normandy heightmap attached unconditionally, airfields filtered without `FilterForTheatre`/`ResolveAllForTheatre`), `TrafficWorld.cs` (hardcoded Europe UTM 30N projection), `ServerModeProbe.cs` (no active theatre signal), and `OnlineBriefingMapCanvas` (Europe coastline polygons only).
- AAA density is currently heavy in both SP (`Main.LivingWorld.cs`) and MP (`NetworkServer.LivingWorld.cs`): up to `128` procedural airfield AAA rings spawn continent-wide (`3–4` guns per Tier 1 airfield) alongside `19` dense curated `aaa_sites.json` batteries, with no per-operation `aaaIntensity` or firing-tempo throttle.

## Requirements and constraints

- **Zero-alloc & determinism:** preserve `0 B/tick` and pure-`double` `DeterministicMath` in `src/IronSkies.FlightModel` (`OnlineMissionDirector`, `OnlineTaskGenerator`, `OnlineAiScaler`, `AaaBatteryModel`, `TrafficWorld`).
- **Authentic WW2 sim invariants:** keep cockpit camera locked online, zero arcade HUD markers or live enemy icons, authentic flight/weapon/AAA ballistics, and historically grounded aircraft rosters per theatre (e.g. `a6m2`, `p38j`, `p39q`, `b25j`, `b26b`, `a20g` in Solomons; European fronts matching `1940–1944`).
- **Blitz round rules:** `300–360 s` rounds, `~10 s` round-ending countdown before automatic next-mission rotation, airborne spawns `<= 40 s` flight time from defended friendly ground forces, low-to-middle altitudes (`<= 2,500 m`), crisp VFR weather (`weather_flyability.py` compliant), mixed AI bomber + ground-attack waves, automatic airborne respawn (`~4.5 s`), mission-assigned aircraft on spawn/rotation, and light/restrained AAA.
- **Backward compatibility:** keep all `12` existing operations, `8` existing playlists (`default-playlist.json` stays 12 ops for `net_online_playlist_test.sh`), existing AAA unit-test contracts (`AaaCatalog.Equipment.Length == 31`, `AaaAirfieldRingGenerator` default `gunDensityScale = 1.0`, `AaaBatteryModel` default `FireTempoScale = 1.0`), and legacy `OnlineNetProtocol` briefing packets intact via additive trailer `v3`.
- **File size & localization gates:** obey `<= 1,200`-line file-size cap (`tools/check_file_sizes.py`) via clean partial files (`NetworkServer.OnlineBlitz.cs`, `MultiplayerMain.OnlineTheatreSwitch.cs`) and maintain 29-locale parity (`tools/check_locales.py`).

## Plan

1. [x] Create feature branch `feature/0185-blitz-wave-defense-solomons-aaa-tuning` and Spec 0185.
2. [x] Tone down AAA across existing SP/MP missions (`aaa_sites.json` duplicate gun trim, `AaaAirfieldRingGenerator` `gunDensityScale`, `AaaBatteryModel` `FireTempoScale`, `Main.LivingWorld.cs`, `NetworkServer.LivingWorld.cs` per-operation `aaaIntensity` & AO-scoped rings).
3. [x] Extend engine-free online core (`OnlineMissionProfile.BlitzWaveDefense`, `OnlineMissionPace.Blitz`, `OnlineAaaIntensity`, `OperationAiTuning`, `OnlineMissionDirector`, `OnlineTaskGenerator`, `OnlineAiScaler`, `OnlineNetProtocol` v3 trailer) and multi-CRS `TrafficWorld` (`EPSG:32757` Solomons support + defending ground-force columns).
4. [x] Wire dedicated server Blitz loop (`NetworkServer.OnlineBlitz.cs`: airborne auto-respawn, mission-assigned aircraft, defending ground columns, low/mid-altitude bomber & ground-attack bomb release) and live multi-theatre (`solomons-1942` <-> `europe-1944`) server/probe support.
5. [x] Wire client Blitz seamless auto-deploy/respawn, round-ending countdown HUD, live cross-theatre client switch (`MultiplayerMain.OnlineTheatreSwitch.cs`), Ready Room/Admin `BLITZ` badges & Solomons briefing map coastlines, and 29-locale strings.
6. [x] Author 7 curated Blitz Wave Defense operations (`3` Solomons + `4` Europe), 3 Blitz playlists (`blitz-action-playlist`, `blitz-solomons-playlist`, `blitz-europe-playlist`), and upgrade `tools/check_online_operations.py` (`<= 40 s` spawn-to-target, altitude, duration, AAA intensity & `solomons-1942` checks).
7. [x] Add unit tests, Python validator tests, headless `--globe` cross-theatre Blitz E2E test (`tools/net_online_blitz_test.sh`), GPU visual verification captures, docs/wiki updates, and pass full `tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_online_operations.py
python3 tools/check_locales.py
python3 -m unittest tests/python/test_online_operations.py -v
./tools/net_online_blitz_test.sh 7861
./tools/net_online_variety_coop_test.sh 7863
./tools/net_online_playlist_test.sh 7865
./tools/net_online_ops_test.sh 7867
./tools/net_online_ai_test.sh 7869
./tools/net_smoke_test.sh 7871
./tools/run_gates.sh
```

## Risks and decisions

- **Solomon Islands weather flyability:** `solomons-trade-winds.json` drops to `580 m` cloud base over Bougainville (`-6.20, 155.30`), below `weather_flyability.py`'s `600 m` broken ceiling limit. The 3 Solomons Blitz operations target Munda Lagoon (`-8.33, 157.26`), Guadalcanal / Henderson Field (`-9.43, 160.06`), and Vila Kolombangara / Vella Lavella (`-8.13, 157.15`), where `solomons-trade-winds` samples `40–44 km` visibility, `0` precipitation, and `770–820 m` scattered trade cumulus (`0.26–0.28` coverage).
- **Additive `default-playlist.json` preservation:** keeping `default-playlist.json` at its 12 Europe/North Africa operations preserves `net_online_playlist_test.sh` and Europe-only dedicated server deployments, while dedicated `blitz-action-playlist`, `blitz-solomons-playlist`, and `blitz-europe-playlist` provide immediate Blitz hosting and mixed-theatre rotation gracefully skips uninstalled theatres on hosts lacking `solomons-geodetic-1942`.
- **AAA toning without physics nerf:** AAA shell ballistics, fuzes, radar clutter, and hit models remain physically authentic (ADR-0069); density is reduced by trimming excessive site gun multiplicity, scoping online airfield rings to operation airfields, and adding a clean `FireTempoScale` cadence multiplier.

## Remaining work

- None; all 7 Blitz operations (`3` Solomons + `4` Europe), 3 playlists, live cross-theatre switching, AAA density/tempo toning, unit tests, 7/7 MP E2E suites, visual Ready Room verification, and full gates are complete.

## Changelog

- 2027-01-01 — Created Spec 0185 on `feature/0185-blitz-wave-defense-solomons-aaa-tuning`.
- 2027-01-01 — Shipped Blitz Wave Defense (`7` ops, `3` playlists, `9.8–25.7 s` spawn-to-target, `300–360 s` rounds, `10 s` debrief countdown, auto-respawn, mission-assigned aircraft, mixed ground-attack & bomber waves), live `solomons-1942` <-> `europe-1944` server/client hot-switching + Solomons coastline maps + 29-locale parity (`1,445` keys, `0` missing glyphs), and fleet-wide SP/MP AAA density & fire-tempo toning. Verified: `267/267` Online/Traffic/AAA/Core C# unit tests (`0 B/tick`), `22/22` Python operation validator tests (`19` ops, `11` playlists), `7/7` `--globe` MP E2E suites (`net_online_blitz_test.sh`, `net_online_variety_coop_test.sh`, `net_online_playlist_test.sh`, `net_online_ops_test.sh`, `net_online_ai_test.sh`, `net_online_campaign_test.sh`, `net_smoke_test.sh`), and `1280×720` Solomons Ready Room GPU capture.
- 2027-01-01 — Fixed live client cross-theatre switch (`RebuildClientVisualWorldForTheatreSwitch()` now cleanly tears down and rebuilds all `_worldRoot` destruction/AAA/strategic-plume nodes and traffic renderers with zero `ObjectDisposedException`), closed Server Admin modal (`_inGameMenu`) on Blitz auto-deploy, fixed `Launcher.ServerBrowser.cs` Solomons pack check (`IsInstalled` vs `SupportsGlobe`) and graceful missing-pack return to Launcher, skipped European structure obstacles & strategic facilities in `solomons-1942` on server/client, and upgraded `tools/net_online_blitz_test.sh` to exercise full-world client theatre switching and `Launcher --join` `GlobeSolomons` probing with zero runtime exceptions.
