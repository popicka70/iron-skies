# 0019 — Aileron and rudder trim

**Status:** active  
**Updated:** 2026-12-05  
**Area:** flight-model, aircraft data, input, net, replay, UI, docs

## Goal

Implement historically fitted cockpit-adjustable trim for every flyable aircraft while
preserving elevator-only behaviour and byte-identical simulation for aircraft or callers
that do not opt in to another trim axis.

## Current state

- `Controls` and `AircraftSimulator` already contain latent aileron/rudder trim fields
  and default authorities, but no aircraft fit flag disables those controls for a
  type.
- Only elevator trim is collected in `Main`/`MultiplayerMain`, exposed by keyboard and
  HOTAS bindings, shown in the HUD and carried in the multiplayer input message.
- Replay controls contain all three trim fields in format 1/2 because they were present
  in the `Controls` record when replays were introduced.
- Historical fit evidence and per-aircraft data are not recorded.

## Requirements and constraints

- An absent `trim` data object means elevator trim only, exactly as today.
- Aileron/rudder trim values are normalised and clamped to −1…+1; a type without the
  corresponding fit ignores the value in the deterministic simulation.
- Authorities default to 0.10 for aileron and 0.20 for rudder and may be overridden in
  `aircraft.json`; they are gameplay scaling values, not claimed historical tab ranges.
- New replay/net encodings are versioned while old encodings remain decodable with
  missing trim axes at zero.
- Autopilots and AI remain trim-neutral.
- Do not modify terrain, water, structures, landmarks, map-generation, Italy theatre or
  cockpit geometry.

## Plan

1. [x] Record the workstream, evidence convention and compatibility gates.
2. [x] Add per-aircraft trim fit/authority data and deterministic simulator gating with
   tests.
3. [x] Version replay/network trim-axis carriage, preserve old decoders and update the
   networking ADR.
4. [x] Add keyboard/HOTAS bindings, reset, HUD values/help and settings-screen evidence.
5. [ ] Run all requested gates and record measured outputs.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --takeoff-test
godot --headless --path game scenes/Main.tscn -- --mission-test
godot --headless --path game scenes/Main.tscn -- --formation-test
godot --headless --path game scenes/Main.tscn -- --strike-test
godot --headless --path game scenes/Main.tscn -- --gunner-test
./tools/net_smoke_test.sh <port>
```

The Spitfire take-off remains 612 m with hash `CA807B7A96EA1777`; every aircraft
take-off hash is recorded before/after; the gunner test remains 6178/97; the mission
test reports `landed=1`; old and new replay/network fixtures round-trip.

## Risks and decisions

- A type is marked fitted only from cockpit-adjustable evidence. Ground-adjustable trim
  tabs do not count as in-flight trim.
- Existing latent `Controls`/replay fields do not prove that historical aircraft use
  them; the aircraft fit object is the authoritative runtime gate.
- The networking change follows the existing “new type, accept old type” precedent from
  ADR-0004 and the current `TypeInputStores` codec.
- The historical evidence table is maintained in [`../trim.md`](../trim.md).

## Remaining work

1. Replay/network compatibility and ADR addendum.
2. Input/UI and captured binding screens.
3. Full gates, per-aircraft hash table and final report.

## Changelog

- 2026-12-05 — working tree — added active all-axis trim workstream.
- 2026-12-05 — 3174492 — added active all-axis trim workstream.
- 2026-12-05 — working tree — added per-aircraft fit gating, authoritative trim source
  table and deterministic roll/yaw tests; 26 aircraft definitions validated.
- 2026-12-05 — working tree — added replay v3/v4 and input type 14 with legacy fallback;
  23 replay/network protocol tests and the game build pass.
- 2026-12-05 — working tree — added persisted Shift/Ctrl trim chords, HOTAS axes/buttons,
  all-trim reset and E/A/R HUD with absent-axis markers; reviewed three 1280×720
  captures and measured roll/yaw trim response in the P-51D headless probe.
