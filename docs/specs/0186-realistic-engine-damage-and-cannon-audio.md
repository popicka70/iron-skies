# 0186 — Real-World-Calibrated Engine, Typed Damage & Caliber-Scaled Cannon Audio

**Status:** active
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
2. [ ] Upgrade `EngineSynth.cs` (piston, rotary, multi-engine, jet, and warm 2-pole cockpit acoustics when `roarEnabled == true`, keeping `roarEnabled == false` byte-identical) and validate against real recordings via `tools/audio/compare.py`, spectrograms, and direct listening.
3. [ ] Retire the `"ding"` across `SpitfireSoundscapeSynth.Damage.cs`, `AaaAudioSynth.cs`, `EngineAudio.Events.cs`, `DamageTarget`, `AirframeDamageState`, `BallisticHitResolver.Blast.cs`, and `AircraftSimulator.GroundContact.cs` with 9 typed physical damage voices (`LightBulletHit`, `HeavyBulletHit`, `CannonShellHit`, `ExplosionBlast`, `FlakShrapnel`, `GroundCrunch`, `WaterSmash`, `FuelUllageBlast`, `AmmoCookOffPop`) and zero fire-tick false triggers.
4. [ ] Upgrade `SpitfireSoundscapeSynth.Weapons.cs`, `SpitfireAudioMath.cs`, and `CrewStationAudio.cs` with continuous bore-caliber (`7.7 -> 12.7 -> 15 -> 20 -> 23 -> 30 -> 37 mm`) Friedlander muzzle-blast shockwaves, saturated gun-bay/recoil bodies, midband blast bark, and heavy cannon breech mechanics.
5. [ ] Add comprehensive quantitative + zero-alloc unit tests (`EngineSoundTests`, `SpitfireAudioTests`, `FleetSoundscapeTests`, `DamageAndCannonAudioTests`), regenerate engine reference spectrograms & docs (`docs/audio/engine-sound.md`, `docs/assets-and-licensing.md`, `docs/wiki/owner-preferences.md`), verify by listening, run full `tools/run_gates.sh`, merge PR, and rebuild main checkout.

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

Implement steps 2–5, verify by listening and spectral measurements, pass full release gates, merge PR, and rebuild main checkout.

## Changelog

- 2027-01-01 — Opened Spec 0186 after auditing baseline audio and analyzing `43` open-license real-world engine, weapon, and impact recordings.
