# 0020 — Engine sound

**Status:** done\
**Updated:** 2026-12-10\
**Area:** audio, aircraft data, tools

## Goal

Make the player’s piston engines, propellers, and turbojets distinguishable by
sound as RPM, load, and camera view change.

## Current state

All 26 flyable types define `engineSound` in `aircraft.json`. `EngineAudio.cs`
feeds the same managed `EngineSynth.cs` used by the offline renderer, with one
voice per installed engine and cockpit/chase filtering. Piston profiles include
outlet geometry for the flow-driven exhaust roar; `--engine-roar-off` bypasses
that layer while `--legacy-engine-audio` selects the original generic generator.

## Requirements and constraints

No changes to the simulation or cockpit. Keep the legacy path for definitions
without audio data and for A/B comparisons. No recordings in the game package.

## Plan

1. [x] Wire a parameterised synthesiser into both player modes.
2. [x] Populate the roster and validate it with an offline renderer and real references.
3. [x] Add pulse-modulated, flow-driven piston exhaust roar and validate it against the same references.

## Acceptance and verification

Run `dotnet test --filter FullyQualifiedName~EngineSoundTests` and
`tools/run_gates.sh --jobs 2`. The [research and listening guide](../audio/engine-sound.md)
records the offline renderer, 52 sweeps, six reference comparisons and CPU measurements.
All 10 gates passed at `5aed362`: 758 .NET tests, 469 Python tests and all take-off
goldens. The Spitfire IX remained at 612 m with hash `CA807B7A96EA1777`.
All 10 gates also passed at `6d91fb1`: 763 .NET tests, 473 Python tests and all
take-off goldens, including the same Spitfire IX distance and hash.

## Risks / decisions

Separate known mechanical parameters from acoustic estimates; field recordings
have unknown microphone response, true RPM, load, and Doppler shift.

## Remaining work

Obtain an owner listening review. Measure end-to-end Release playback on a
desktop audio backend; the headless Dummy backend measures large-batch Debug fills.
A licensed authentic Jumo 004 recording would be needed to validate its rotor orders.

## Changelog

- 2026-12-05 — opened the engine-sound workstream.
- 2026-12-05 — added the player synth, JSON reader and legacy toggle.
- 2026-12-05 (`995910c`, `ac7d643`) — authored all 26 profiles and added offline verification.
- 2026-12-05 (`44f18a7`) — calibrated to six open references and batched playback.
- 2026-12-05 (`5aed362`) — added the in-repo comparison and passed all local gates.
- 2026-12-05 (`6d91fb1`) — added piston exhaust roar and 0020 A/B; both spectral bands improved on all five piston references.
- 2026-12-10 — enabled fleet-wide procedural showcase soundscape across all 26 flyable aircraft (`EngineAudio.UsesShowcaseSoundscape`, data-driven `FleetSoundscapeProfile` in `SpitfireAudioMath.cs` & `SpitfireSoundscapeSynth.cs`) with 7.7/12.7/20/30 mm gun calibre mapping, unarmed/turret-only suppression, single/twin/tri/quad harmonic & per-engine damage/seizure cues, axial turbojet Jumo 004 whine + efflux roar, fixed-gear hydraulic suppression with oleo roll & brake squeal, tricycle tailwheel suppression, 0 B steady-state allocation (`AllocationProbe`), and bit-identical `spitfire-mk9` output. Verified: 5/5 `run_gates.sh` PASS (1,993 .NET + 633 Python + licenses + destruction `DF8418CF94B7A721`), 5/5 takeoff goldens OK, 4 offline `--record-audio` WAV captures (0 clipped, finite), and `--globe-profile` 3-run median p50 delta `+0.036 ms` on both `p51d-25` and `b17g` (<= +0.15 ms gate).
