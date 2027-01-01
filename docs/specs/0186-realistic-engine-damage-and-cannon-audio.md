# 0186 — Real-World-Calibrated Engine, Typed Damage & Caliber-Scaled Cannon Audio

**Status:** done
**Updated:** 2027-01-01
**Area:** audio, combat, tools, docs

> **Related:** [Spec 0020](0020-engine-sound.md), [Spec 0059](0059-realistic-bomb-blast-acoustics.md),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md),
> [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md),
> [Engine Sound Study](../audio/engine-sound.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Close the perceptual and spectral gap between Iron Skies' procedural audio and real-world WW1/WW2 aircraft recordings across all three owner-identified weaknesses:
1. **Engines (`EngineSynth`, `SpitfireSoundscapeSynth`):** replace sterile periodic-table + flat-hiss synthesis with real-world-calibrated physical piston, rotary, and axial turbojet acoustics (per-cylinder combustion dispersion, asymmetric blowdown pressure shaping, dual-formant exhaust body, rich propeller blade-loading harmonics, pulsed steep-rolloff exhaust turbulence, organic multi-engine drift, billowing jet efflux, and 2-pole warm cockpit transmission).
2. **Damage audio (`SpitfireSoundscapeSynth.Damage`, `AaaAudioSynth`, `EngineAudio.Events`, `AirframeDamageState`, `DamageTarget`):** completely retire the comical metallic bell `"ding"` (both `TriggerAirframeHit`'s 4-sine bell and `AaaAudioSynth.TriggerShrapnelPing`'s 3-sine chime, plus `EngineAudio`'s generic health-drop fallback that fired a `"ding"` on explosions and fire burn ticks) and replace it with distinct, physically grounded sounds per damage mechanism.
3. **Machine gun vs. cannon differentiation (`SpitfireSoundscapeSynth.Weapons`, `CrewStationAudio`, `SpitfireAudioMath`):** give autocannons (`15 / 20 / 23 / 30 / 37 mm`) a true Friedlander muzzle-blast shockwave, saturated low-mid gun-bay/recoil punch, rolling blast bark, and heavy breech slam that scales monotonically deeper and heavier with bore diameter, starkly separated from crisp rapid `7.62–7.92 mm` and punchy `12.7–13 mm` machine guns.

## Current state

Measured from baseline renders and `43` strictly open-license real-world recordings (`6` existing `compare.py` references + `37` newly audited CC0 / CC BY / Public Domain references across Freesound & Wikimedia Commons):

- **Engines (`EngineSynth.cs`):**
  - Baseline `compare.py` wide-band (`35–12,000 Hz`) Hellinger distances: Merlin `0.466`, DB 605 `0.558`, BMW 801 `0.547`, R-2800 `0.449`, R-2600 `0.540`, Jet proxy `0.430`.
  - Perceptual and spectral defects: static periodic wavetable concentrates `79–95%` of power in the top `3%` of FFT bins (vs `22–74%` in recordings), `1×` prop sine dumps `28–65%` of power into `60–120 Hz` (vs `1–32%` real), constant unmodulated exhaust-roar hiss leaks `4.4%` into `4–10 kHz` on Merlin (vs `0.2%` real), and the jet puts `41.5%` into `4–10 kHz` (static hiss + single `4.3 kHz` sine beep vs `0–6%` real).
- **Damage (`SpitfireSoundscapeSynth.cs:421`, `AaaAudioSynth.cs:183`, `EngineAudio.cs:510`):**
  - `TriggerAirframeHit` plays four pure exponential sines (`385/880/1710/3140 Hz`, `55 ms` decay) sounding like a reception-desk bell `"ding"` (`0.1%` sub-120 Hz, `95.2%` narrow mid partials).
  - `EngineAudio.cs:510` triggers `TriggerAirframeHit` on *any* `> 1.5 HP` health drop without a ballistic hit point — firing `"ding"` on bomb/flak explosions, ground crashes, and continuous fire burns.
  - `AaaAudioSynth.TriggerShrapnelPing` plays three high-pitched pure sine chimes (`1350–8832 Hz`).
- **Weapons (`SpitfireSoundscapeSynth.cs:253`, `CrewStationAudio.cs:536`):**
  - All calibers share the same pure pitch-sweeping sine + 1-pole bandpassed noise formula, leaving a `0.1–8.6%` midband (`350–1500 Hz`) hole (vs `19–44%` in real recordings) and making `30 mm` cockpit shots sound like a `48 Hz` electronic 808 kick drum (`99.7%` energy `< 120 Hz`, `0.0%` punch, `0.1%` mid). `37 mm` cannons (`p39q` M4, NS-37, BK 3.7) share the exact same voice as `30 mm`.

## Requirements and constraints

- **Zero allocations & determinism ([ADR-0007](../adr/0007-csharp-runtime.md)):** `0 B` managed heap allocations in all steady-state audio loops (`EngineSynth`, `SpitfireSoundscapeSynth`, `AaaAudioSynth`, `CrewStationAudio`) and combat/damage simulation paths (`DamageTarget`, `BallisticHitResolver`, `AirframeDamageState`).
- **CPU budget:** Release `bench` p95 `<= 0.12 ms` (`spitfire-mk9`, `me262-a1a`) and `<= 0.35 ms` (`lancaster-b1`) per 735-sample frame; `bench-soundscape` p95 `<= 0.30 ms`, `0` clipped samples.
- **Backward compatibility:** `--engine-roar-off` (`roarEnabled: false`) remains byte-identical to the merged 0020 SHA-256 (`EngineSoundTests.RoarOffMatchesMerged0020FixedSeed`); `--legacy-engine-audio` preserved; no third-party audio recordings shipped in the game package ([ADR-0015](../adr/0015-open-code-protected-assets.md)).
- **File-size caps (`tools/check_file_sizes.py`):** keep all edited/new C# files `<= 1,200` lines (and `SpitfireSoundscapeSynth.cs <= 1,716`) by extracting `SpitfireSoundscapeSynth.Weapons.cs`, `SpitfireSoundscapeSynth.Damage.cs`, and `EngineAudio.Events.cs` (with committed `.uid` files).

## Plan

1. [x] Audit baseline engine/weapon/damage audio and assemble `37` license-verified (CC0 / CC BY / PD) real-world recordings outside git for spectral and listening analysis.
2. [x] Upgrade `EngineSynth.cs` (piston, rotary, multi-engine, jet, and warm 2-pole cockpit acoustics when `roarEnabled == true`, keeping `roarEnabled == false` byte-identical) and validate against real recordings via `tools/audio/compare.py`, spectrograms, and direct listening.
3. [x] Retire the `"ding"` across `SpitfireSoundscapeSynth.Damage.cs`, `AaaAudioSynth.cs`, `EngineAudio.Events.cs`, `DamageTarget`, `AirframeDamageState`, `BallisticHitResolver.Blast.cs`, and `AircraftSimulator.GroundContact.cs` with 9 typed physical damage voices (`LightBulletHit`, `HeavyBulletHit`, `CannonShellHit`, `ExplosionBlast`, `FlakShrapnel`, `GroundCrunch`, `WaterSmash`, `FuelUllageBlast`, `AmmoCookOffPop`) and zero fire-tick false triggers.
4. [x] Upgrade `SpitfireSoundscapeSynth.Weapons.cs`, `SpitfireAudioMath.Combat.cs`, and `CrewStationAudio.cs` with continuous bore-caliber (`7.7 -> 12.7 -> 15 -> 20 -> 23 -> 30 -> 37 mm`) Friedlander muzzle-blast shockwaves, saturated gun-bay/recoil bodies, midband blast bark, and heavy cannon breech mechanics.
5. [x] Add comprehensive quantitative + zero-alloc unit tests (`EngineSoundTests`, `DamageAndCannonAudioTests`), regenerate engine reference spectrograms & docs (`docs/audio/engine-sound.md`, `docs/assets-and-licensing.md`, `docs/wiki/owner-preferences.md`), verify by listening, and pass full `tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet run -c Release --project tools/audio -- bench
dotnet run -c Release --project tools/audio -- bench-soundscape
dotnet run -c Release --project tools/audio -- audit-sfx "$HOME/.cache/iron-skies/0186-audio-research/after/sfx"
python3 tools/audio/compare.py "$HOME/.cache/iron-skies/0186-audio-research/after" --refs "$HOME/.cache/iron-skies/engine-sound/refs"
./tools/run_gates.sh
```

Quantitative targets:
- All 6 `compare.py` references improve wide-band (`35–12,000 Hz`) Hellinger distance and spectral balance over baseline, with `4–10 kHz` hiss reduced sharply on Merlin (`4.4% -> < 1.5%`) and Jet (`41.5% -> < 8%`), and `Top3` laser-line tonality reduced into real-world organic ranges.
- Zero musical bell `"ding"` partials on airframe damage or flak shrapnel; explosions, ground/water crashes, fire burn, bullets, and cannon hits all produce distinct, physically accurate acoustic signatures.
- Weapons exhibit a clear monotonic caliber progression (`7.7 < 12.7 < 15 < 20 < 23 < 30 < 37 mm`) in sub-bass (`25–120 Hz`) blast weight, total RMS energy, blast duration, and downward-shifting spectral centroid with filled `350–1500 Hz` muzzle bark.
- `0 B` allocation across all synthesis & simulation hot paths; full `tools/run_gates.sh` PASS.

## Risks and decisions

- **Pure procedural DSP calibrated from real recordings vs. shipping WAV samples:** keeping 100% zero-alloc procedural DSP preserves continuous response to RPM, MAP, tip Mach, canopy slide, Doppler, multi-engine phasing, and damage roughness with `0 B` package bloat and clean ADR-0015 / MIT licensing.
- **Preserving `roarEnabled == false` SHA-256:** gating all v2 engine improvements on `roarEnabled == true` keeps `--engine-roar-off` as an exact historical A/B baseline without breaking `RoarOffMatchesMerged0020FixedSeed`.

## Remaining work

None.

## Measured results

- **Engine synthesis v2 (`compare.py`, 35–1,600 Hz / 35–12,000 Hz Hellinger distance vs baseline):**
  - Merlin: `0.498 / 0.466` -> **`0.393 / 0.391`** (centroid `1,103 -> 812 Hz`, real `966 Hz`)
  - DB 605: `0.563 / 0.558` -> **`0.287 / 0.295`** (centroid `373 -> 497 Hz`, real `515 Hz`)
  - BMW 801: `0.551 / 0.547` -> **`0.346 / 0.347`** (centroid `194 -> 354 Hz`, real `387 Hz`)
  - R-2800: `0.396 / 0.449` -> **`0.406 / 0.413`** (centroid `316 -> 578 Hz`, real `1,130 Hz`)
  - R-2600: `0.479 / 0.540` -> **`0.276 / 0.378`** (centroid `655 -> 1,215 Hz`, real `2,833 Hz`)
  - Jet proxy: `0.316 / 0.430` -> **`0.307 / 0.292`** (centroid `2,788 -> 1,185 Hz`, real `1,478 Hz`)
  - All 4 harmonic anchors (`prop`, `2×prop`, `fire`, `blower`) detected on all 5 piston refs; `RoarOffMatchesMerged0020FixedSeed` remains bit-identical.
- **Typed damage audio (9 zero-bell voices + dry `AaaAudioSynth` shrapnel):**
  - Legacy `"ding"` (`40.7 dB` narrowband tonality in `300–6,000 Hz`, `0.2%` `<120 Hz`) completely retired.
  - `ExplosionBlast` delivers `91.6%` `<120 Hz` concussive cabin shock (`0.6%` `>1.5 kHz`); `LightBulletHit` / `FlakShrapnel` deliver crisp `3–14 ms` dry broadband skin punctures (`16.8 dB` tonality); `GroundCrunch`, `WaterSmash`, `FuelUllageBlast`, `AmmoCookOffPop`, and `CannonShellHit` each have distinct verified signatures with zero fire-tick triggers.
- **Caliber-scaled weapon audio (`7.7 -> 12.7 -> 15 -> 20 -> 23 -> 30 -> 37 mm`):**
  - Exterior centroid drops monotonically `2,914 -> 1,565 -> 997 -> 361 -> 307 -> 193 -> 129 Hz`; `<120 Hz` blast share rises monotonically `1.6% -> 7.7% -> 23.1% -> 64.2% -> 69.4% -> 81.7% -> 86.0%`; cockpit & `CrewStationAudio` turret ladders match.
- **Performance & allocation:**
  - `bench-soundscape`: `735 samples p50=0.255 ms p95=0.284 ms; peak=0.8887 (-1.03 dBFS) clipped=0; allocated=0 B`.

## Changelog

- 2027-01-01 — Opened Spec 0186 after auditing baseline audio and analyzing `43` open-license real-world engine, weapon, and impact recordings.
- 2027-01-01 — Implemented and verified Engine Synth v2, 9 typed physical damage impact voices + overhauled AAA shrapnel (retiring `"ding"`), and 7-tier caliber-scaled cannon vs. MG acoustics (`7.7–37 mm`), with full unit tests, refreshed spectrograms, and zero managed allocations.
