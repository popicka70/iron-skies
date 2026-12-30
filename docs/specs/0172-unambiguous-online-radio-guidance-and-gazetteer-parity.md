# 0172 — Unambiguous Player-Relative Online Radio Guidance & Gazetteer Parity

**Status:** done
**Updated:** 2026-12-30
**Area:** multiplayer, radio, online, navigation, localization, tests

## Goal

Implement [ADR-0071](../adr/0071-mouse-ui-mode-military-navigation-map-and-radio-clarity.md) Pillar 4 so every online GCI and Operations Controller radio message immediately tells the pilot **where the target is relative to their own aircraft** (steer heading, relative clock position, distance, metric altitude with high/low cue, clearly separated enemy heading, and named map sector) and aligns 1-to-1 with labeled sectors and fading WW2 grease-pencil plots on the in-game map.

## Current state

- `OnlineGciDirector.EvaluateCoalitionDetections` assigns `refRadar.SectorId` (the detecting radar's home sector) instead of the operation sector closest to the enemy raid centroid, and `OnlineActionRadioDirector.ResolveNearestSectorId` keeps that radar sector.
- `NetworkServer.OnlineAi.cs` only personalizes `ForPlayerPosition` for peers with `agl >= 45 m || speed >= 45 m/s`, sending radar-relative bearings to spawned pilots on the runway or initial climb.
- `radio.gci.*` messages juxtapose `bearing {1}°` and `heading {4}` with `angels {3}` without stating pilot steer direction, clock position, or metric/relative altitude.
- `KneeboardMapPanel.DrawOnlineSectors` omitted sector names completely (so locations like Prokhorovka were invisible on the in-flight map).

## Requirements and constraints

- **Zero wire-protocol breaking changes:** `OnlineNetProtocol.TypeGciVector = 51` remains 100% byte-identical.
- **Zero arcade GPS leaks (ADR-0063):** Map GCI plots remain coarse, static-at-report-time fading zones derived strictly from the already-quantized radio packet (`BearingDeg`, `RangeKm`, `SectorId`), never live enemy trackers or 3D HUD markers.
- **Nearest-sector accuracy:** Detected raids resolve `SectorId` to the operation sector closest to `(CentroidLat, CentroidLon)`.
- **Spawned-peer personalization:** Every spawned coalition player (on apron/runway or airborne) receives player-relative bearing and distance; unpersonalized radar-center packets are sent only to peers in the Ready Room.
- **Unambiguous 29-locale radio phrasing:** Engine-free `OnlineRadioGuidanceFormatter` computes relative clock position (`1..12`), metric altitude + high/co-alt/low cue, explicit pilot steer heading, and distinct enemy travel heading across all 29 locales (`tools/check_locales.py`).
- **Radio log & map sync:** Client stores the last `16` radio transmissions for the Large Map's `Radio & Ops` tab (click to focus sector) and plots the coarse fading vector/reported zone + compact off-chart edge pointer.

## Plan

1. [x] Fix raid sector resolution in `OnlineGciDirector.cs` and `OnlineActionRadioDirector.cs`, and personalize GCI vectors for all spawned peers in `NetworkServer.OnlineAi.cs` / `NetworkServer.OnlineActionRadio.cs`.
2. [x] Implement engine-free `OnlineRadioGuidanceFormatter.cs` (`0 B` math helpers + localized formatting), extend `OnlineGciSectorAlert` with optional static reported-zone coordinates, and wire `MultiplayerMain.OnlineGci.cs` + `HudRadioFeedPanel.cs` + `NavigationChartPanel`.
3. [x] Update GCI/controller radio strings across all 29 locales, add comprehensive xUnit tests (`OnlineRadioGuidanceFormatterTests`, updated `OnlineAiAndGciTests` / `OnlineActionRadioAndPaceTests`), and verify online MP E2E suites.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~OnlineRadioGuidance|FullyQualifiedName~OnlineAiAndGci|FullyQualifiedName~OnlineActionRadio|FullyQualifiedName~RadioComms"`
- `python3 tools/check_locales.py && python3 tools/check_online_operations.py`
- `./tools/net_online_ai_test.sh <port>` passes with zero foreign-coalition leaks and nearest-sector resolution.

## Risks and decisions

- Preserving `RadioCommsCatalog.GetExpectedArgCount` parity across existing `RadioMessageId` entries avoids breaking `RadioCommsModelTests`; new clarity fields use cleanly formatted strings or additive keys checked by `tools/check_locales.py`.

## Remaining work

- None.

## Changelog

- 2026-12-30 — created Spec 0172 under ADR-0071.
- 2026-12-30 — fixed nearest-sector raid resolution in `OnlineGciDirector`/`OnlineActionRadioDirector`, enabled spawned-peer player-relative vectors, added `OnlineRadioGuidanceFormatter` (`FLY <hdg>° (<clock>)`, metric + relative altitude, static WW2 chart plots), wired `LocalizationService.TrArgs` & Large Map clickable `Radio & Ops` drawer, updated all 29 locales, and verified unit + GPU + online E2E tests.
