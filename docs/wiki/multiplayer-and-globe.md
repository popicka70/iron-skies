---
updated: 2026-12-26
covers:
  - "game/scripts/MultiplayerMain*.cs"
  - "game/scripts/Net/**"
  - "game/scripts/World/Globe*.cs"
  - "game/scripts/SimBridge.cs"
  - "Dockerfile"
  - "deploy/server/**"
  - "src/IronSkies.FlightModel/Net/**"
  - "src/IronSkies.FlightModel/Online/**"
  - "src/IronSkies.FlightModel/Traffic/**"
  - "src/IronSkies.FlightModel/World/**"
related_adrs:
  - "0004"
  - "0006"
  - "0014"
  - "0016"
  - "0020"
  - "0022"
  - "0030"
  - "0039"
  - "0042"
  - "0045"
  - "0062"
  - "0063"
related_specs:
  - "0018"
  - "0021"
  - "0022"
  - "0024"
  - "0025"
  - "0034"
  - "0035"
  - "0057"
  - "0061"
  - "0062"
  - "0065"
  - "0066"
  - "0068"
  - "0073"
  - "0088"
  - "0093"
  - "0123"
  - "0125"
  - "0126"
  - "0127"
  - "0128"
  - "0129"
  - "0130"
---

# Multiplayer & Round-Earth (`--globe`) Boundary

Rules for authoritative client/server simulation, WGS84 ECEF tangent transforms, and SP/MP feature parity.

## Non-Negotiable Invariants

- **Authoritative server simulation:** Headless Linux server owns truth for aircraft health, destruction ledger (`DestructionNetProtocol`), weather preset (`TypeWeather`), and weapon hits. Clients predict locally and never silently diverge in damage or weather rules.
- **WGS84 `--globe` coordinate separation:** `GlobeFlight` owns ECEF state while publishing mirrored theatre-local grid ENU into `state.Position`. Whenever querying theatre-local heightmaps, structures, forests, or obstacles from `GlobeFlight` integration-local space, convert explicitly via `GlobeFlight.IntegrationLocalToGrid` / `SimBridge.ObstaclesFor` / `SimBridge.ForestCanopyFor`.
- **Match `globe.Orientation` between aircraft and cockpit camera:** Both `Main.cs` and `MultiplayerMain.cs` must apply `_renderOrigin.Globe?.Orientation(...)` to cockpit `cockpitBasis` (matching `_aircraft.GlobalTransform`), avoiding horizon tilt drift far from the projection origin.
- **Share pure policies between SP and MP:** Keep camera/HUD/eye-datum/weather logic in pure shared classes (`SpitfireCockpitMotionModel`, `HudMessagePolicy`, `ArmoredWindscreenView`, `CockpitViewStabilizer`) instead of duplicating diverge-prone logic in `MultiplayerMain.cs`.
- **Continental airfields, `MissionDate` sync & `O(1)` spatial index ([ADR-0022](../adr/0022-continental-multi-runway-airfields.md), Spec 0035):** Authoritative MP session header `NetSessionTime.MissionDatePacked` (`18 B` frame) locks mission date so SP/MP filter the 1,030-airfield v2 catalog identically (`AirfieldCatalog.FilterForDate`). All clear-zone, blend, and closest-field lookups use immutable `AirfieldSpatialIndex` CSR buckets (`0.5°` / `32 km`, `0 B` heap alloc), and `GradedAirfieldGround` constructs multi-runway `RunwayGradeProfile` entries lazily on demand.

## Owner Feedback & Lessons Learned

- **MP feature parity (`C`, `F1/F2/F5`, HUD, crosshair, OpenTrack):** Owner expects identical cockpit ergonomics, eye datums, crosshair rules (`ShouldShowFallbackCrosshair`), settings menus, and OpenTrack support in multiplayer as in single-player.
- **North Africa & Europe `--globe` expansion (spec 0025):** `--globe` automatically activates for North Africa starts and long continental flights (`europe-1944`), using geodetic terrain/imagery tiles and WGS84 surface curvature (`--globe-terrain-check` verifies placement).
- **Authoritative 32-part airframe damage (`TypeAirframeDamage = 29`, `ADR-0020`):** Event-driven 42-byte reliable wire frames replicate `AirframeDamageState` masks, 4-bit part integrities, pilot state, and fluid leaks whenever `Revision` changes. Remote MP clients set `AllowIrreversibleStructuralFailure = false` and sync `Part_*`/`Stub_*` + pooled debris from server frames.
- **Wrecks after a respawn (spec 0071):** the server swaps a dead player's simulator after 5 s, so clients own the wreck from then on (`MultiplayerMain.Wrecks.cs`). The respawn shows up either as a damage frame with `Revision == 0` or as the first snapshot with health above 0; handle both orders.
- **Snapshots carry velocity and body rates only for the receiver itself:** `remote.Current.Velocity` is always zero. Use `remote.Motion` (`RemoteMotionEstimator`).
- **Never block the client's main thread after it connects:** the server already flies its aircraft and drops it when it stays silent. Stream spawn content (`_structures.SetFocus` without `immediate`); the server allows 30 s until the first control input (`NetworkServer.Peers.cs`), then ENet's 5 s minimum.
- **No lazy world setup in the server tick:** the tick first runs when a player joins, so one-off work (such as dam hydrology) belongs in `NetworkServer.Start` before it listens.
- **Never pass `maxChannels` to `ENetMultiplayerPeer.CreateServer`:** Godot 4.7.2 hands it to ENet as the incoming bandwidth, so clients throttle themselves to a few bytes per second and drop most inputs after a join. Without it all channels work.
- **Deploy with `deploy/server/setup.sh` ([`dedicated-server.md`](../dedicated-server.md)):** one script for first setup and updates; try changes to it in a fresh Ubuntu VM. The container uses the host network, because ports published by Docker bypass `ufw`.
- **Join asks the server for its world frame before it loads a world (`ServerModeProbe.cs`):** a globe join with version 0 is refused before the password check and without a player; the reason tells flat or globe, also on release 1.3.1. Keep that order in `NetworkServer.OnPeerPacket`, and never use globe version 0. `--connect` does not ask and still needs `--globe`.
- **A custom `SceneMultiplayer` needs `RootPath`:** without it every received packet is dropped with an error.
- **One snapshot per recipient and tick:** a second version of a tick breaks the acknowledged delta baseline (garbage poses until the next keyframe).
- **Bombing input sync & `--globe` solver parity (`TypeInputBombing = 30`, [Spec 0061](../specs/0061-ww2-bombing-systems-sights-crew-and-ordnance.md), ADR-0030):** Standalone `src/IronSkies.FlightModel/Net/BombingNetProtocol.cs` carries bay open, dive brake, autopilot/auto-release flags, fuze, release mode, and station group without growing `NetProtocol.cs` (`2,397 / 2,397`); legacy `TypeInputBrakes` (`15`) still decodes cleanly. Client emission lives in `game/scripts/MultiplayerMain.Bombing.cs`, server authority in `game/scripts/Net/NetworkServer.Bombing.cs` (`NetworkServer.cs` `1,712 / 1,714`). `BombsightModel.Solve` and skip-bounce normals accept `ICombatFrame` for WGS84 `--globe` parity.
- **Unified bomb detonation sync & acoustic delay ([Spec 0057](../specs/0057-realistic-bomb-explosions.md)):** `DestructionNetProtocol.DetonationV2.cs` keeps `TypeStructDetonation` compact (`35 B` legacy when fields default, `42 B` extended with warhead/filler/medium/buried/fuel/event-kind metadata), broadcasting both explosive `DetonationCount` and `ImpactFxCount` from `NetworkServer.cs`. One `DetonationFxSystem` serves local stores, AI formations, and remote events identically across flat and `--globe` tangent frames (`ICombatFrame.TryWorldToHorizontal`), paired with `d / 343 m/s` speed-of-sound delayed synthesis in `DetonationAudioSynth.cs` / `DetonationAudio.cs`.
- **Living World Channel 2/3 networking (ADRs [0032](../adr/0032-continental-railway-network.md)/[0035](../adr/0035-destructible-integrated-aaa-and-radars.md)/[0036](../adr/0036-realtime-multi-domain-ai-traffic.md)/[0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md), Specs 0062–0068):** The client opens 4 ENet channels (`0` control, `1` flight, `2` destruction + `RailNetProtocol` `31` + `AaaNetProtocol` `32` + `HazardNetProtocol` `39`/`40`, `3` `AaaNetProtocol` `33` + `EntityNetProtocol` `34`..`38`). `NetworkServer.LivingWorld.cs`, `NetworkClient.LivingWorld.cs`, and `MultiplayerMain.LivingWorld.cs` keep `NetworkServer.cs` within its baseline cap while enforcing `EntityInterestScheduler` (`<= 6 KB/s` nominal, `10 KB/s` burst) and live `TrainConsist.CarCount` lookup. `GameSettings.TrafficDensity` persists `[general] traffic_density` (`medium` default; `--traffic-density off|low|medium|high`, `--no-aaa`), and legacy automated `--*-test` harnesses disable ambient traffic/lethal AAA automatically.
- **Online `TrafficWorld` & Channel 3 rendering ([ADR-0039](../adr/0039-online-continental-traffic-server.md), [Spec 0073](../specs/0073-online-continental-traffic.md) steps 1–4, [Spec 0128](../specs/0128-online-living-ai-tasks-and-gci.md)):** Engine-free `TrafficWorld` + 50 km `TrafficSpatialGrid` (`0 B/tick` steady-state) run in `NetworkServer.LivingWorld.cs`, seeding road/rail/maritime/ambient-air traffic plus task-bound convoys (`--traffic-density off|low|medium|high`) and streaming `EntityNetProtocol` (`34..38`) within `<= 6 KB/s` nominal (`<= 10 KB/s` burst) per peer with `TypeEntityAck (38)` repeats and `HeadingRev++` turnaround re-spawns. Clients render pooled proxies in `MultiplayerMain.OnlineTraffic.cs` reusing `GroundVehicleRenderer`, `TrainRenderer`, `MaritimeVesselRenderer`, pooled air `MultiMeshInstance3D`, and `EntityDestructionFx`/`DetonationFxSystem`. Continental 50,000-actor parallelism (`Spec 0073` steps 5–7) remains pending.
- **Spec 0088 wire compatibility & `--globe` tangent parity ([ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md), [Spec 0088](../specs/0088-photoreal-explosions-shockwaves-and-animated-destruction.md)):** Zero new packet types or size changes: `ImpactMediumKind.Air = 8` fits the existing 4-bit medium field in `42 B` `TypeStructDetonation = 23` (`DestructionNetProtocol.DetonationV2.cs`), and `EntityEventKind.HullBreak = 6` fits the existing `byte` kind in `21 B` Channel 3 `TypeEntityEvent = 37` (`EntityNetProtocol.cs`, client-decoded in `MultiplayerMain.ExplosionsAndDestruction.cs` ready for Spec 0073 server-side maritime sim). `DetonationFxSystem*`, `TargetDestructionAnimator*`, `EntityDestructionFx`, and `ForestStreamer.BlastResponse.cs` transform blast waves, collapse proxies, and scars into `RenderOrigin` / `--globe` local tangent frames consistently across SP and MP.
- **Online dialog, dedicated-only multiplayer & online roadmap ([Spec 0123](../specs/0123-launcher-online-split-and-language-bar.md), [ADR-0062](../adr/0062-oidc-online-authentication.md), [ADR-0063](../adr/0063-online-server-gameplay-content.md)):** Multiplayer options live in the dedicated `LauncherScreen.Online` dialog (`Launcher.OnlineUi.cs`) with aircraft/loadout pickers, LAN/registry browser, and persisted last server address/port; Leave Server and auth failures return directly to Online (`LaunchConfig.OpenOnlineSetup`). In-session *Host & Play* (`ServerProcessManager`, `--host`, `--hosted`) is removed; online runs on dedicated `--server` processes. [ADR-0062](../adr/0062-oidc-online-authentication.md) (OIDC authentication, superseding `ADR-0061`) is shipped under [Spec 0125](../specs/0125-oidc-core-server-and-deploy.md) & [Spec 0126](../specs/0126-oidc-client-login-and-admin-ui.md); [ADR-0063](../adr/0063-online-server-gameplay-content.md) Phases 1–2 ([Spec 0127](../specs/0127-online-theatre-operations-and-ready-room.md) & [Spec 0128](../specs/0128-online-living-ai-tasks-and-gci.md) + [Spec 0073](../specs/0073-online-continental-traffic.md) steps 1–4) are shipped, with Phases 3–4 specified in [Specs 0129](../specs/0129-online-logistics-and-dynamic-front.md)–[0130](../specs/0130-online-playlist-and-oidc-logbook.md).
- **Online Living AI, Dynamic EC Task Board & Radar-Driven GCI ([ADR-0063](../adr/0063-online-server-gameplay-content.md) Phase 2, [Spec 0128](../specs/0128-online-living-ai-tasks-and-gci.md)):** Dedicated operations servers run engine-free `OnlineTaskGenerator` (`3–5` simultaneous timed tasks per coalition: Bomber Stream, CAS, Logistics Convoys bound to `TrafficWorld` IDs at `>= 70%` interdiction, Recon RTB pinpoint reveal, and CAP; strict per-coalition `TypeObjectiveUpdate` filtering with `foreign=0`), `OnlineAiScaler` (`1–12` humans → `12` CAP / `24` total 6-DOF AI slots `65..127` tapering linearly to `4` CAP / `16` total at `24–64` humans while keeping bomber/escort/recon active; `LearnedPilot` `fighter_v1.ispn` + `PilotPerception` cloud LOS in `NetworkServer.OnlineAi.cs` / `NetworkServer.OnlineAiCombat.cs`), and `OnlineGciDirector` (scanning intact `AaaBatteryModel` EWR units with radar range and Earth-curvature horizon checks; destroying an EWR creates an immediate detection blind zone and coalition-isolated `GciRadarLost`). `TypeGciVector = 51` is filtered per recipient coalition on the server (`foreign=0`) and drives 29-language `RadioCommsService` callouts + coarse fading sector alerts in `MultiplayerMain.OnlineGci.cs`, `ReadyRoomPanel.Tabs.cs`, `OnlineBriefingMapModel.cs`, and `KneeboardMapPanel.cs` (zero arcade HUD markers or real-time enemy GPS pins; recon-revealed targets retain pinpoint reticles even after `Succeeded` RTB). Verify with `./tools/net_traffic_test.sh <port>` and `./tools/net_online_ai_test.sh <port>`.
- **Online Theatre Operations, Ready Room & Airfield Sortie Loop ([ADR-0063](../adr/0063-online-server-gameplay-content.md), [Spec 0127](../specs/0127-online-theatre-operations-and-ready-room.md)):** Activating `--operation <id-or-path>` (or `IRON_SKIES_OPERATION`, starting with `normandy-breakout-1944`) switches dedicated servers into data-driven Theatre Operations while omitting it keeps legacy M0 free-flight untouched. Standalone `OnlineNetProtocol.cs` adds Channel 0 reliable packet IDs `46..52` (`TypeMissionBriefing`, `TypeFrontlineState`, `TypeObjectiveUpdate`, `TypeSortieRequest`, `TypeSortieResult`, `TypeGciVector`, `TypeRosterUpdate`), keeping `NetProtocol.cs`, `OidcNetProtocol.cs`, and `NetAccessControl.cs` byte-identical. `NetworkServer.OnlineOps.cs` (`NetworkServer.cs` `1,546 / 1,626`) holds joining peers in Ready Room state (exempt from in-flight silence timeout, no auto-spawn/5 s auto-respawn), enforces `CoalitionPlaneset` balance/cooldown/stock and `SpawnSlotManager` pad/runway/air-gate deconfliction, drives `OnlineMissionDirector` (`0 B/tick`), and uses `RemoveFlightPlayerKeepSession` for RTB `Finish Sortie` / crash / bailout debriefs without dropping ENet. On clients, `MultiplayerMain.OnlineOpsClient.cs` restores `AirfieldStreamer` `--globe` MP parity (rebuilt for operation `MissionDate`), drives `ReadyRoomPanel` + `OnlineBriefingMapModel` (`KneeboardMapModel.cs` `1,200 / 1,200`) + `OnlineDebriefOverlay` + Kneeboard (`M`) operation overlays, and integrates modal mouse mode with Spec 0131 `SyncMpMouseModeForCrewStation()`. Verify via `python3 tools/check_online_operations.py` and `./tools/net_online_ops_test.sh <port>`.
- **OIDC wire protocol, `ServerModeProbe` order & `/data` persistence ([ADR-0062](../adr/0062-oidc-online-authentication.md), [Spec 0125](../specs/0125-oidc-core-server-and-deploy.md), [Spec 0126](../specs/0126-oidc-client-login-and-admin-ui.md)):** Standalone `OidcNetProtocol.cs` adds Channel 0 reliable IDs `42..45` (`TypeAuthOidcChallenge`, always-encrypted ephemeral ECDH P-256 + HKDF-SHA256 + AES-256-GCM `TypeAuthOidcToken` bound to 16 B challenge nonce, `TypeAdminCommand`, `TypeAdminState`) and `AuthFail` constants `9..11` (`AuthFailOidcRequired`, `AuthFailOidcInvalid`, `AuthFailOidcExpired`), keeping `NetProtocol.cs` (`1,801`) and `NetAccessControl.cs` (`1,466`) byte-identical. Keep `ServerModeProbe` globe-version-0 mode queries evaluated before OIDC auth checks (with per-IP pending cap `>= 4` released immediately on disconnect) so launcher Join never stalls or collides. Keep `NetworkServer.cs` within its `1,626`-line baseline by isolating server OIDC/admin state in `NetworkServer.Oidc.cs` and draining async JWKS/JWT completions on the main thread; persist roles, allowlist, bans, and audit logs atomically via `OidcAccessStore` to `--access-file` (`/data/oidc-access.json` on Docker writable `/data` volume with `read_only: true` rootfs), never broadcast raw player emails, and never store OIDC tokens in `settings.cfg` (`user://auth/oidc.json` mode `0600` only).
- **Flat + `--globe` weapon FX parity at `0 B/s` extra bullet traffic ([ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md), [Spec 0093](../specs/0093-daylight-muzzle-flash-and-caliber-tracers.md)):** `NetProtocol.CombatSync.cs` packs `NetPlayerState.WeaponsFiring` into bit 7 (`0x80`) of the existing `playerId` byte (`1..127`) across full snapshots, deltas, and `--globe` wrappers (`0` extra wire bytes, bit-identical when idle), retiring `NetworkServer.GlobeEntities` arbitrary `i -= 5` round sampling. Remote clients drive `AircraftVisual.UpdateRemoteCombatFx` (`SpitfireCombatFx.UpdateRemoteWeapons`) and belt-calibrated `_calibratedTracers` deterministically (`0 B/frame`). `NetworkServer.CombatSync.cs` emits `TypeGunnerFire` from real turret barrel tips (flat ENU or `--globe` ECEF) with optional 3-byte caliber/`TracerColorKind` tail (`51 B` legacy / `54 B` extended), and `MultiplayerMain` forward-projects tracers (`muzzle + dir * speed`), triggers `GunnerVisual.TriggerRemoteTurretFlash`, and wires `_combat.SetSurfaceQueries(...)` for MP water plumes.

## Key Entry Points

- Network protocol, traffic, AI & OnlineOps sync: `src/IronSkies.FlightModel/Net/{NetProtocol,DestructionNetProtocol,BombingNetProtocol,OidcNetProtocol,OnlineNetProtocol,OidcTokenValidator,OidcAccessStore,OidcClientAuth}.cs`, `src/IronSkies.FlightModel/Traffic/{TrafficWorld,TrafficSpatialGrid}.cs`, `src/IronSkies.FlightModel/Online/{OperationDefinition,CoalitionPlaneset,SpawnSlotManager,OnlineMissionDirector,OnlineTaskGenerator,OnlineAiScaler,OnlineGciDirector}.cs`, `game/scripts/MultiplayerMain.{Bombing,OnlineOpsServer,OnlineOpsClient,OnlineTraffic,OnlineGci}.cs`, `game/scripts/Net/NetworkServer.{Bombing,Oidc,OnlineOps,LivingWorld,OnlineAi,OnlineAiCombat}.cs`, `game/scripts/Net/NetworkClient.{Oidc,OnlineOps}.cs`, `game/scripts/{ReadyRoomPanel,ReadyRoomPanel.Tabs,OnlineBriefingMapModel,OnlineDebriefOverlay}.cs`
- Continental airfield catalog, dates & spatial index: `src/IronSkies.FlightModel/World/AirfieldCatalog.cs`, `AirfieldSpatialIndex.cs`, `MissionDate.cs`, `GradedAirfieldGround.cs`
- Geodesy & globe frame: `game/scripts/World/GlobeFlight.cs`, `GlobeGeodesy.cs`, `game/scripts/SimBridge.cs`
- Multiplayer host/client: `game/scripts/MultiplayerMain.cs`, `tools/net_smoke_test.sh`

## Verification

- `./tools/net_smoke_test.sh <port>` (or `./tools/run_gates.sh --jobs 2`)
- `./tools/net_oidc_test.sh <port>` for OIDC handshake, encrypted token envelope, silent refresh retry, admin RPCs, and restart persistence
- `./tools/net_online_ops_test.sh <port>` and `python3 tools/check_online_operations.py` for Theatre Operations Ready Room, rejects, runway slot deconfliction, ground RTB refund vs air-gate abort, and legacy free-flight parity
- `./tools/net_traffic_test.sh <port>` and `./tools/net_online_ai_test.sh <port>` for `TrafficWorld` Channel 3 sync (`<= 6/10 KB/s`), client proxy reception, 6-DOF AI + `LearnedPilot` pop-scaling (`12 -> 4` CAP), zero-spy-leak dynamic tasks & radar GCI (`foreign=0`), and SEAD `RadarLost` blind zones
- `./tools/net_globe_smoke_test.sh <port> combat|idle|flat` for globe join or snapshot changes (not in `run_gates.sh`)
- `./tools/net_wreck_test.sh <port> [--globe]` for respawn, wreck or remote-damage changes (not in `run_gates.sh`)
- `godot --headless --path game scenes/Main.tscn -- --globe --globe-terrain-check` and `--precision-test`
