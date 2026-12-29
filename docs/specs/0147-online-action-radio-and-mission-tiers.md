# Spec 0147 — Online Action Radio Guidance & Fast / Medium / Long-Term Mission Pacing

- **Status:** done
- **Date:** 2026-12-29
- **Areas:** multiplayer, mission, ai, radio, hud, ui, net, localization, tools, docs
- **Depends on:** [ADR-0063](../adr/0063-online-server-gameplay-content.md), [Spec 0127](0127-online-theatre-operations-and-ready-room.md), [Spec 0128](0128-online-living-ai-tasks-and-gci.md), [Spec 0143](0143-online-mission-variety-and-coop-mode.md)

## Problem

Online players reported struggling to locate active combat in large 200–500 km European and North African theatres and requested:

1. **Occasional authentic radio messages guiding the player to the action** (bearing, distance, altitude, and sector) — without arcade 3D floating markers or real-time enemy GPS pins.
2. **Clear classification of online missions into Fast-Paced, Medium-Paced, and Long-Term tiers** catering to players who want 20–40 minute instant airborne combat, 60–90 minute tactical sorties, or 3-hour / multi-day strategic campaigns.

Audit of the shipped Spec 0128 / 0143 stack exposed five root causes:

- `OnlineGciDirector` computed bearings/ranges relative to the distant EWR radar site rather than the player's own aircraft.
- Operations with sparse or one-sided EWR coverage (e.g. Axis in `normandy-breakout-1944`, Allies in `big-week-strategic-raids-1944`) or low-altitude / ground / convoy objectives produced complete radio silence.
- Client GCI messages rendered through `_headTrackStatusLabel` (`ShowHeadTrackStatus`), getting erased immediately by flap, gear, engine, or autopilot status messages, with no VHF audio cue and no on-demand "Request Vector" pilot call.
- `PickCapPatrolTarget` scattered AI CAP across random contested sectors regardless of where active human pilots were flying, with a fixed `12 km` fighter engagement radius even in fast dogfight modes.
- Operations lacked an explicit **Fast / Medium / Long-Term** pace classification across the Ready Room, Admin Operation Picker, and curated playlists.

## Design

### 1. Three-Tier Mission Pacing (`OnlineMissionPace`)

- Engine-free `OnlineMissionPace` (`Fast = 0`, `Medium = 1`, `LongTerm = 2`) in `OnlineMissionMode.cs` with optional JSON `"missionPace": "fast" | "medium" | "long_term"` in `OperationDefinition.cs` (defaulting deterministically via `DefaultPaceFor(MissionProfile, DurationSeconds)` when omitted).
- Backward-compatible `[0xB4, 0x02]` briefing trailer extension on `TypeMissionBriefing = 46` (keeps legacy trailerless and `[0xB4, 0x01]` packets 100% compatible).
- **12 curated operations** cleanly classified across all 3 tiers (`4 Fast`, `4 Medium`, `4 Long-Term`), adding `caen-scramble-1944` (25-minute compact Normandy beachhead-to-Caen airborne fighter scramble) and adding forward tactical Air Gates to Medium & Long-Term theatres so players can choose either quick airborne entry or full runway/apron sorties.
- Dedicated pace playlists (`fast-paced-playlist.json`, `medium-paced-playlist.json`, `long-term-playlist.json`) alongside `default-playlist.json` (`12` operations), `fast-combat-playlist.json`, `bomber-ops-playlist.json`, `coop-bomber-defense-playlist.json`, and `all-coop-playlist.json`.
- Color-coded **Pace Badges** (`FAST-PACED`, `MEDIUM-PACED`, `LONG-TERM`) in Ready Room header + pace filter & `[FAST]` / `[MED]` / `[LONG]` prefixes in the Server Admin operation selector.

### 2. Player-Relative Action Radio Director (`OnlineActionRadioDirector`)

- Pure engine-free `OnlineActionRadioDirector` (`0 B/tick` steady-state) working alongside `OnlineGciDirector`:
  - **Per-player relative BRAA:** Recomputes bearing (`000°–359°`) and distance (`km`) relative to **each airborne pilot's current aircraft coordinates** for radar-detected raids and action guidance vectors while preserving `OnlineGciDirector` EWR SEAD blind-zone detection (`RadarLost`, `foreign=0`).
  - **Opening vector on takeoff / Air-Gate entry:** Sends one welcome action vector ~6–8 s after a pilot becomes airborne (`> 50 m` AGL / `> 45 m/s` or `AirSpawnGate` spawn).
  - **Occasional pace-tuned guidance:** Periodic updates (`Fast`: `38 s`, `Medium`: `58 s`, `LongTerm`: `80 s`), automatically suppressed while the pilot is within `4.5 km` of a hostile aircraft (actively dogfighting) or shortly after receiving a radar GCI vector.
  - **Role-aware, coalition-isolated priority:**
    - Fighters/interceptors: hostile bomber raids/swarms -> nearest hostile air contacts (EWR crisp accuracy, or coarser `±15°` / `±5 km` forward ground-observer reports within `30 km` of friendly sectors/airfields when EWR is absent/destroyed) -> active coalition CAP/intercept task -> nearest contested frontline sector.
    - Bombers/attackers: active coalition strike/CAS/convoy interdiction task or enemy static target, plus close-in hostile fighter warning (`<= 18 km`).
    - Transports (`c47`, `ju52-3m`): nearest friendly airfield needing resupply or softened paratroop drop zone.
  - **On-demand "Request Vector" (`Tab`, `FlightAction.RadioRequestVector` / `HotasButton.RadioRequestVector`):** Sends `SortieRequestAction.RequestVector = 4` on `TypeSortieRequest = 49` (server rate-limited `8 s` per peer + ingress guard), immediately replying with a tailored player-relative vector.
  - **Hot-sector AI CAP focus & pace-tuned engagement radius:** Biases half of new AI CAP patrols toward the contested frontline sector nearest active opposing human flights (strictly respecting `OnlineSpawnProtection` 8 km airfield exclusion), and tunes `AiEngageRadiusMeters` (`18 km` Fast / `15 km` Medium / `12 km` Long-Term).

### 3. Dedicated Cockpit VHF Radio Feed & Subtle Audio Cue

- `HudRadioFeedPanel` (`game/scripts/HudRadioFeedPanel.cs`): Dedicated procedural Canvas2D WW2 VHF radio subtitle box anchored cleanly below `HudCompassPanel`, stacking up to 2 recent transmissions with smooth fade-out, `0 B/frame` steady-state, full `ColorVisionMode` / `HudHighContrast` accessibility, never overwritten by flap/gear/throttle status toasts, and hidden when HUD is toggled off (`H`), paused, Ready Room, Debrief, or inside hooded bombsight eyepieces.
- Subtle synthesized WW2 VHF radio squelch/carrier pip cue (`MultiplayerMain.OnlineGci.cs`) when no recorded `.ogg` voice clip exists (muted in headless mode).
- Four new structured `RadioMessageId` entries (`GciActionVector`, `GciStrikeVector`, `GciSupplyVector`, `GciPatrolVector`) and 29-locale parity (`tools/check_locales.py`).

## Verification

- [x] Unit tests: `OnlineActionRadioAndPaceTests`, `RadioCommsModelTests`, `OnlineMissionVarietyAndCoopTests`, `OnlineNetProtocolTests`, `OnlineAiAndGciTests` (`106/106` targeted C# tests passing; full suite verified in `tools/run_gates.sh`).
- [x] Operation/locale/size/docs checks: `python3 tools/check_online_operations.py` (`12` ops, `8` playlists), `python3 -m unittest tests/python/test_online_operations.py` (`21/21`), `python3 tools/check_locales.py` (`29` locales × `1,262` keys, `0` missing glyphs), `python3 tools/check_file_sizes.py` (`<= 1,200` lines), `python3 tools/check_docs.py` (`0` issues).
- [x] Headless `--globe` E2E (`6/6` passing): `net_online_variety_coop_test.sh` (pace tiers, Co-op, Fast Air Combat dual Air Gates + manual `RequestVector`, Big Week B-17G `StrikeVector` without Allied EWR), `net_online_ai_test.sh` (`foreign=0`, `seadRadarLost=site1012`, `medTick=6.32 ms`, `maxKBpsPerPeer=9.4`), `net_online_playlist_test.sh` (`12`-op playlist), `net_online_ops_test.sh`, `net_online_campaign_test.sh`, `net_security_test.sh`.
- [x] Visual GPU captures (`1280×720`) verifying Ready Room pace badges (`[COMPETITIVE · PvP] [LONG-TERM] [THEATRE OPS]`) and in-flight cockpit VHF radio subtitle strip below the compass (`HudRadioFeedPanel`, `Tab GCI` key legend, zero overlap).
- [x] Full `tools/run_gates.sh` on merged `origin/main` (required pre-merge gate).

## Changelog

- 2026-12-29 — Spec 0147 created and implemented on `feature/online-action-radio-and-mission-tiers`: `OnlineMissionPace` (`Fast`/`Medium`/`LongTerm`), `12` balanced operations (`4/4/4`, adding `caen-scramble-1944` and optional forward Air Gates across Medium/Long-Term operations), 3 pace playlists, `OnlineActionRadioDirector` player-relative BRAA & role-aware guidance, `Tab` `RequestVector` (`SortieRequestAction.RequestVector = 4`), `HudRadioFeedPanel` + synthesized WW2 VHF cue, Ready Room/Admin pace badges & filters, hot-sector CAP focus, 29-locale parity, `6/6` `--globe` MP E2E suites, and `1280×720` GPU captures.
