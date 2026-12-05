# 0020 — Engine sound

**Status:** active  
**Updated:** 2026-12-05  
**Area:** audio, aircraft data, tools

## Goal

Make the player’s piston engines, propellers, and turbojets distinguishable by
sound as RPM, load, and camera view change.

## Current state

`game/scripts/EngineAudio.cs` is a shared V12/three-blade oscillator with wind.

## Requirements and constraints

No changes to the simulation or cockpit. Keep the legacy path for definitions
without audio data and for A/B comparisons. No recordings in the game package.

## Plan

1. [x] Wire a parameterised synthesiser into both player modes.
2. [ ] In progress: populate the roster and validate it with an offline renderer and real references.

## Acceptance and verification

Run the offline frequency/behaviour checks and render the full roster; compare
with licensed recordings and run `tools/run_gates.sh`.

## Risks / decisions

Separate known mechanical parameters from acoustic estimates; field recordings
have unknown microphone response, true RPM, load, and Doppler shift.

## Remaining work

Implement and measure the audio path, then obtain an owner listening review.

## Changelog

- 2026-12-05 — opened the engine-sound workstream.
- 2026-12-05 — added the player synth, JSON reader and legacy toggle.
