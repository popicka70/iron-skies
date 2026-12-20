# 0059 — Realistic bomb blast-shock acoustics

**Status:** done
**Updated:** 2026-12-20
**Area:** audio

## Goal

Replace the hissing, white-noise-dominated Spec 0057 bomb audio synth with a physically grounded, shock-first `44.1 kHz` procedural blast synthesizer where a modified Friedlander shockwave dominates arrival, broadband hiss is eliminated by steep `-24 dB/oct` atmospheric low-pass rolling thunder, yield/distance/medium signatures remain clearly differentiated, and the cockpit canopy acts as a physical acoustic low-pass barrier.

## Current state

Before this workstream, `game/scripts/World/DetonationAudioSynth.cs` ran at `22,050 Hz` using an unfiltered white-noise `crack` (`95–129 ms` decay constant), a shallow `-6 dB/oct` 1-pole LPF (`~2.5 kHz` cutoff at `300 m`), a slow `9 ms` pure-sine sub-bass wave, and flat canopy gain attenuation, routed via a missing `"SFX"` bus (falling back to `"Master"`). Baseline analysis in [`../research/bomb-blast-acoustics.md`](../research/bomb-blast-acoustics.md) measured `gp500-300m` at `tPkMs = 47.9 ms`, `E:L-H = +1.5 dB`, `T:L-H = +5.5 dB`, and `E:Cent = 2,207 Hz`.

## Requirements and constraints

- **Zero heap allocations & determinism:** flat value-type `struct Voice` state, deterministic xorshift PRNG, `0 B` allocated across `Trigger` and `Next`.
- **Headroom & file size:** soft master limiter keeps 12-bomb sticks within `[-1, 1]` with `0` clipped samples; `DetonationAudioSynth.cs` stays well under the `1,200`-line cap (`615` lines).
- **Audio bus parity:** `44,100 Hz` sample rate matching `EngineSynth` / `WeatherAudioSynth`, routed to `"Weapons"` bus in `game/default_bus_layout.tres` (fallback `"Master"`).
- **Existing invariants preserved:** speed-of-sound `d / 343 m/s` arrival delay, directional extreme stereo panning (`sumR > sumL * 4`), `12 km` range culling, and termination before `6.0 s` for a `204 kg` water burst.
- **Licensing (ADR-0015):** pure procedural DSP code only (MIT); no external audio samples.

## Plan

1. [x] Capture objective BEFORE acoustic baseline across 15 ordnance/distance/medium/canopy WAV clips (`85a5d59b`).
2. [x] Overhaul `DetonationAudioSynth.cs` (`44.1 kHz` 5-stage Friedlander shock + nonlinear steepening + brief distance-gated air snap + 4-pole rolling thunder + medium/warhead models + 2-pole canopy LPF) and route `DetonationAudio.cs` to `"Weapons"` (`c9a0a509`).
3. [x] Expand `DetonationAudioSynthTests.cs` (`3 -> 9` unit tests) locking shock arrival, anti-hiss spectral ratios, distance HF rolloff, yield scaling, canopy LPF physics, medium signatures, and zero-alloc 12-bomb stick headroom (`1f911e48`).
4. [x] Record research findings, Spec 0059, and L2 wiki delta (`owner-preferences.md`).
5. [x] Merge `--no-ff` to `main`, run full `./tools/run_gates.sh`, and push.

## Acceptance and verification

- `dotnet run --project tools/audio/RenderEngine.csproj -c Release -- detonation build/gates/detonation-audio/after`
- `python3 tools/audio/analyze_detonation_audio.py build/gates/detonation-audio/after --baseline build/gates/detonation-audio/before --plot build/gates/detonation-audio/comparison.png`
  - `gp500-300m`: `tPkMs 47.9 → 1.7 ms`, `E:L-H +1.5 → +43.8 dB`, `T:L-H +5.5 → +74.3 dB`, `E:Cent 2207 → 83 Hz`.
  - `hc4000-300m`: `Peak -0.3 dBFS`, `tPkMs 2.7 ms`, `E:L-H +33.5 dB`, `T:L-H +79.8 dB`, `E:Cent 51 Hz`.
  - `gp500-300m` closed vs open canopy: `+35.2 dB` extra HF attenuation while preserving fuselage shock thump.
  - `stick12-350m`: `Peak -1.8 dBFS`, `0` clipped samples.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter DetonationAudioSynthTests` (`9/9` passed, `810 ms`).
- `dotnet build game/IronSkies.Game.csproj` (`0` warnings, `0` errors).
- `python3 tools/check_docs.py`, `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`.
- Full `./tools/run_gates.sh` on merged `main`.

## Risks and decisions

- **4-pole LPF noise energy loss:** Cascading 4 poles at `~100 Hz` out of `44.1 kHz` attenuates white noise by `~23 dB`; compensated via `min(6.8, sqrt(Nyquist / fc) * 0.30)` bandwidth makeup gain so rolling thunder retains physical weight without hissing.
- **Pure-sine drum ringing vs shock transient:** Initial pass (`bodyGain = 0.62`, long decay) looked slightly sinusoidal in `hc4000-300m`; tuned down to `0.34` with tighter decay and stronger Friedlander waveshaping + brief air snap so the shock impulse dominates cleanly.
- **Stereo panning test compatibility:** Rumble decorrelation scales with `1.0 - 0.85 * |pan|` so centered blasts bloom wide while hard-panned blasts preserve strict L/R separation.

## Remaining work

None. Owner subjective listening in live flight can refine gain balance against engine/guns mix (`Weapons` bus) if desired.

## Changelog

- 2026-12-20 — `85a5d59b` — Added `detonation` matrix renderer to `tools/audio/Program.cs` and `analyze_detonation_audio.py` analyzer; captured BEFORE baseline.
- 2026-12-20 — `c9a0a509` — Implemented `44.1 kHz` 5-stage Friedlander blast-shock DSP in `DetonationAudioSynth.cs` and routed `DetonationAudio.cs` to `"Weapons"` bus.
- 2026-12-20 — `1f911e48` — Expanded `DetonationAudioSynthTests.cs` from 3 to 9 deterministic acoustic tests (`9/9` green).
