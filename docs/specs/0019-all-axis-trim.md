# 0019 — Aileron and rudder trim

**Status:** done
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
5. [x] Run all requested gates and record measured outputs.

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

## Measured verification

- `dotnet test`: **752 passed**.
- `dotnet build game/IronSkies.Game.csproj`: **0 warnings, 0 errors**.
- `python3 -m unittest discover -s tests/python -v`: **446 passed**.
- `python3 tools/check_licenses.py`: all assets registered.
- P-51D trim probe after 2 s: roll rate `-0.054556375 → 0.025884502` rad/s
  (`+0.080440877`), yaw rate `-0.006171594 → -0.050025909` rad/s
  (`-0.043854315`), `PASS`.
- Mission: `objective0=3/3 landed=1`; formation: `pass=True`; strike: `hits=3/3`;
  gunner: `rounds=6178 hits=97`; net smoke: 2 clients, live menu and 30 Hz snapshots.

Identical commands were run at baseline `e9449b7` and on this branch:
`godot --headless --path game scenes/Main.tscn -- --takeoff-test --start-location airfield
--aircraft <id>`.

| Aircraft | Distance | Tick | Before hash | After hash |
| --- | ---: | ---: | --- | --- |
| A-20G | 1181 m | 8092 | `57D17D5E0895DC2B` | `57D17D5E0895DC2B` |
| Ar 234 B-2 | 1302 m | 10842 | `311F34BFFDD72841` | `311F34BFFDD72841` |
| B-17G | 1174 m | 9026 | `5F7F06436565B2C8` | `5F7F06436565B2C8` |
| B-24J | 1147 m | 8040 | `E66EA05EBCE8BDCE` | `E66EA05EBCE8BDCE` |
| B-25J | 1179 m | 7786 | `D16E29FEA49A895F` | `D16E29FEA49A895F` |
| B-26B | 1177 m | 8560 | `541A8F1CC69A85A7` | `541A8F1CC69A85A7` |
| Bf 109 G-6 | 728 m | 5713 | `B470DA1E689D109F` | `B470DA1E689D109F` |
| Bf 109 K-4 | 753 m | 5663 | `482DEED44A1D1157` | `482DEED44A1D1157` |
| Bf 110 G-4 | 669 m | 4748 | `629E7128113BE796` | `629E7128113BE796` |
| C-47 | 695 m | 6927 | `8B52DE5F6476BD44` | `8B52DE5F6476BD44` |
| Fw 190 A-8 | 812 m | 5658 | `6BA142A66946809B` | `6BA142A66946809B` |
| Fw 190 D-9 | 724 m | 5191 | `F6CA00E3C826E558` | `F6CA00E3C826E558` |
| Halifax III | 652 m | 4848 | `67444952666A9255` | `67444952666A9255` |
| He 111 H-16 | 823 m | 5981 | `6C3BDCFD23D2565E` | `6C3BDCFD23D2565E` |
| Ju 52/3m | 438 m | 4949 | `1CBBF49DDAA0AF7A` | `1CBBF49DDAA0AF7A` |
| Ju 88 A-4 | 929 m | 6867 | `9ADFD74070286FC4` | `9ADFD74070286FC4` |
| Lancaster I | 1183 m | 7584 | `BF06DEDCCC628BAB` | `BF06DEDCCC628BAB` |
| Me 262 A-1a | 983 m | 9208 | `0C67CA521E2FE7AB` | `0C67CA521E2FE7AB` |
| Mosquito FB VI | 738 m | 5025 | `375A4B1DF94FBA46` | `375A4B1DF94FBA46` |
| P-38J | 1153 m | 7271 | `8DB3F3D61461D2C6` | `8DB3F3D61461D2C6` |
| P-47D-25 | 1169 m | 8068 | `70A87CAE539A105F` | `70A87CAE539A105F` |
| P-51D-25 | 600 m | 4623 | `AE27AF53C150EA0C` | `AE27AF53C150EA0C` |
| Spitfire Mk XIV | 626 m | 5113 | `F11290E35B735CA0` | `F11290E35B735CA0` |
| Spitfire LF Mk IX | 612 m | 5136 | `CA807B7A96EA1777` | `CA807B7A96EA1777` |
| Tempest V | 667 m | 4911 | `F3170B661EEFC090` | `F3170B661EEFC090` |
| Typhoon IB | 647 m | 4948 | `785DDC72173EC74A` | `785DDC72173EC74A` |

## Risks and decisions

- A type is marked fitted only from cockpit-adjustable evidence. Ground-adjustable trim
  tabs do not count as in-flight trim.
- Existing latent `Controls`/replay fields do not prove that historical aircraft use
  them; the aircraft fit object is the authoritative runtime gate.
- The networking change follows the existing “new type, accept old type” precedent from
  ADR-0004 and the current `TypeInputStores` codec.
- The historical evidence table is maintained in [`../trim.md`](../trim.md).

## Remaining work

None.

## Changelog

- 2026-12-05 — 3174492 — added active all-axis trim workstream.
- 2026-12-05 — `ba25e5e` — fitted historical trim axes per aircraft and gated the
  deterministic simulation by data.
- 2026-12-05 — `85cbd3f` — added replay v3/v4 and input type 14 with legacy fallback.
- 2026-12-05 — `cb90e66` — added keyboard/HOTAS trim controls, HUD, probe and UI proof.
- 2026-12-05 — working tree — verified all gates and 26 byte-identical take-off
  trajectories and marked the workstream done.
