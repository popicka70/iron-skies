# Bomb Blast-Shock Acoustics — Research & Quantitative DSP Audit

- **Date:** 2026-12-20
- **Status:** Complete (implemented in [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md))
- **Related:** [Spec 0059 — Realistic bomb blast-shock acoustics](../specs/0059-realistic-bomb-blast-acoustics.md), [Spec 0057 — Realistic bomb explosions](../specs/0057-realistic-bomb-explosions.md), [WW2 bomb explosion realism](bomb-explosions-realism.md), [Engine sound](../audio/engine-sound.md)

---

## 1. Real-World Blast-Wave Physics

Unlike steady broadband noise, a real high-explosive (HE) detonation generates an impulsive **modified Friedlander pressure wave** propagating spherically at supersonic speed near the charge before relaxing to the acoustic speed of sound ($c_0 \approx 343\text{ m/s}$):

$$P(t) = P_s \left(1 - \frac{t - t_a}{t_d^+}\right) e^{-b \left(\frac{t - t_a}{t_d^+}\right)}$$

Key physical properties from Kinney & Graham (*Explosives Shocks in Air*, 1985), Hopkinson–Cranz cube-root scaling ($Z = R / W_{\text{eq}}^{1/3}$), ISO 9613-1 atmospheric absorption, and physical-modeling synthesis literature (Farnell, *Designing Sound*; SDT):

1. **Instantaneous shock discontinuity:** Close-to-medium range blasts rise in sub-millisecond to low-millisecond timescales (`0.18–2.5 ms`), producing an unmistakable physical slam well before turbulent debris or rolling thunder builds. Over long distance, nonlinear broadening lengthens the rise time.
2. **Yield-scaled positive phase & negative rarefaction:** Positive phase duration scales as $t_d^+ \propto W_{\text{eq}}^{1/3}$ (`~15–25 ms` for `50 kg`–`500 lb`, `~55–60 ms` for a `4,000 lb` HC Cookie at `300 m`), plunging cleanly into a negative suction trough lasting longer than the positive lobe, followed by secondary fireball-implosion rebound and ground/Mach-stem reflections (`+18..120 ms`).
3. **Steep spectral rolloff & air absorption (no sustained white hiss):** While an ultra-brief supersonic N-wave slap occurs near the charge (`~5–20 ms`), outdoor propagation absorbs high frequencies steeply (`-18` to `-24 dB/oct`). After the initial shock transient, nearly all acoustic energy sits below `250 Hz` as turbulent, amplitude-modulated rolling atmospheric thunder (`~50–180 Hz`).
4. **Nonlinear punch harmonics:** Near-field shock steepening introduces asymmetric distortion that populates `40–300 Hz` punch harmonics — physically audible on normal headphones and speakers, unlike a pure `35–50 Hz` sine wave.
5. **Acoustic barriers (cockpit canopy):** A closed Perspex/armoured cockpit canopy blocks high-frequency crack and hiss far more strongly than low-frequency pressure thump transmitted through the fuselage structure.

---

## 2. Root-Cause Audit of Spec 0057 Implementation

Inspection of `game/scripts/World/DetonationAudioSynth.cs` and `game/scripts/World/DetonationAudio.cs` prior to Spec 0059 revealed five concrete defects explaining why explosions sounded like "hissing":

1. **Unfiltered white-noise "crack" lasting `200–450 ms`:** `white * exp(-t * 16 / c^0.3) * 0.90` emitted flat broadband white noise (`0–11 kHz`) for hundreds of milliseconds — and got *longer* with larger bomb yield.
2. **Shallow 1-pole (`-6 dB/oct`) LPF with high cutoff (`1.6–2.5 kHz`):** At `300 m`, `-3 dB` cutoff sat near `2,520 Hz` at only `-6 dB/oct`, passing continuous loud `2.5–10 kHz` static throughout the `2–5 s` tail.
3. **Slow, weak pure-sine sub-bass:** `sin(SubPhase) * min(1, t * 110) * 0.65` lagged `9 ms` behind unfiltered white noise and lacked `80–300 Hz` upper-bass harmonics.
4. **Flat canopy gain damping (`0.42 + 0.58 * open`):** Attenuated sub-bass and hiss identically instead of acting as a physical low-pass barrier.
5. **Sample rate & bus mismatch:** Ran at `22,050 Hz` (half of `EngineSynth.Rate` / `WeatherAudioSynth.Rate` `44,100 Hz`) and looked up non-existent bus `"SFX"`, falling back to `"Master"` instead of `"Weapons"` in `game/default_bus_layout.tres`.

---

## 3. Spec 0059 Five-Stage Physical DSP Architecture

- **Rate & bus:** Upgraded to `44,100 Hz` (`_buffer = new Vector2[6144]`), routed onto `"Weapons"` bus (fallback `"Master"`).
- **Stage 1 — Friedlander shock + reflections:** Primary Hopkinson–Cranz/Kinney–Graham wave + secondary fireball-implosion rebound (`2.15 × t_d^+`) + two deterministic early ground/Mach-stem reflections -> `22 Hz` DC blocker -> asymmetric `tanh` air-steepening waveshaper -> tight phase-aligned chest/body resonance (`30–160 Hz`).
- **Stage 2 — Brief distance-gated N-wave air snap:** `6.5–28 ms` decay (`tau = 6.5 ms + 2.0 ms * c`), 2-pole LP (`3,400 * exp(-d / 580)` Hz) + `240 Hz` HP, attenuated by `exp(-d / 520)`.
- **Stage 3 — Cascaded 4-pole (`-24 dB/oct`) stereo rolling thunder:** Independent L/R noise through 4-pole cascaded LPFs with dynamic cutoff sweeping from `~90–720 Hz` down to `~48–115 Hz`, physical bandwidth makeup gain (`sqrt(Nyquist / fc)`), dual-LFO atmospheric refraction modulation, and pan-attenuated stereo decorrelation.
- **Stage 4 — Medium & warhead differentiation:** Water hydro-thump + gas-bubble pulse + `135–390 Hz` surge + band-limited (`280–720 Hz`) rain-down; urban discrete masonry rubble bursts; buried `8×` slower rise & seismic heave; fuel slow deflagration *whoomp* (`~293 ms` peak) + flame flutter; thermite discrete metallic spark pops; kinetic dull thud.
- **Stage 5 — Physical cockpit canopy LPF & soft limiter:** 2-pole canopy low-pass (`260 Hz` closed -> `18 kHz` open) + smooth master `tanh(sum * 0.95)` limiting.

---

## 4. Measured BEFORE vs AFTER Acoustic Metrics

Measured via `tools/audio/Program.cs detonation` and `tools/audio/analyze_detonation_audio.py` (all clips aligned at shock arrival after `0.05 s` silent lead-in; `E:L-H` = `20–350 Hz` minus `2.5–10 kHz` in `0–150 ms`; `T:L-H` = same in `0.25–2.0 s`; `tPkMs` = time from onset to peak).

| Clip | Peak (dBFS) Before → After | `tPkMs` Before → After | `E:L-H` (dB) Before → After | `T:L-H` (dB) Before → After | `E:Cent` (Hz) Before → After | Clipping |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sc50-150m.wav` | `-7.8 → -3.3` | `54.8 → 1.7` | `+2.0 → +38.0` | `+4.5 → +73.7` | `2097 → 142` | `0 → 0` |
| `gp500-80m.wav` | `-4.6 → -1.4` | `47.9 → 1.7` | `+1.1 → +35.0` | `+4.9 → +76.8` | `2314 → 107` | `0 → 0` |
| `gp500-300m.wav` | `-8.3 → -3.8` | `47.9 → 1.7` | `+1.5 → +43.8` | `+5.5 → +74.3` | `2207 → 83` | `0 → 0` |
| `gp500-1000m.wav` | `-15.3 → -10.4` | `41.4 → 2.1` | `+2.4 → +60.2` | `+6.8 → +68.6` | `2004 → 88` | `0 → 0` |
| `gp500-3500m.wav` | `-25.8 → -22.6` | `41.4 → 2.4` | `+4.7 → +67.5` | `+9.8 → +59.6` | `1478 → 60` | `0 → 0` |
| `gp500-300m-cockpit-closed.wav` | `-15.5 → -6.9` | `47.9 → 2.8` | `+1.5 → +79.0` | `+5.5 → +71.9` | `2204 → 65` | `0 → 0` |
| `gp500-300m-cockpit-open.wav` | `-8.3 → -3.8` | `47.9 → 1.7` | `+1.5 → +43.8` | `+5.5 → +74.3` | `2207 → 83` | `0 → 0` |
| `hc4000-300m.wav` | `-1.7 → -0.3` | `44.3 → 2.7` | `+0.8 → +33.5` | `+7.0 → +79.8` | `2390 → 51` | `0 → 0` |
| `hc4000-1500m.wav` | `-7.8 → -3.6` | `44.3 → 3.0` | `+2.2 → +70.6` | `+8.9 → +78.9` | `2048 → 42` | `0 → 0` |
| `gp500-250m-water.wav` | `-10.7 → -3.2` | `49.0 → 1.9` | `+11.1 → +27.3` | `+13.2 → +11.8` | `540 → 90` | `0 → 0` |
| `gp500-250m-urban.wav` | `-7.5 → -3.1` | `47.9 → 1.7` | `+1.4 → +40.1` | `+3.0 → +43.2` | `2241 → 87` | `0 → 0` |
| `gp500-250m-buried.wav` | `-11.9 → -4.0` | `47.7 → 2.1` | `+27.4 → +81.0` | `+24.2 → +74.0` | `87 → 57` | `0 → 0` |
| `fuel-200m.wav` | `-16.3 → -8.9` | `291.3 → 292.7` | `+1.7 → +58.1` | `+2.8 → +70.8` | `1423 → 101` | `0 → 0` |
| `thermite-200m.wav` | `-14.4 → -16.3` | `44.2 → 164.2` | `-11.4 → +15.7` | `-11.0 → +15.6` | `4588 → 1170` | `0 → 0` |
| `stick12-350m.wav` | `-3.8 → -1.8` | `461.4 → 421.7` | `+1.5 → +43.2` | `+3.1 → +33.2` | `2217 → 84` | `0 → 0` |

### Highlights
- **Hissing eliminated:** On `gp500-300m`, low-over-hiss ratio improved by **`+42.3 dB`** during the shock phase (`+1.5 → +43.8 dB`) and **`+68.8 dB`** during the rolling thunder tail (`+5.5 → +74.3 dB`).
- **Shock front dominates arrival:** Peak arrival collapsed from `47.9 ms` (random noise burst) to `1.7 ms` (sharp Friedlander shock spike with negative rarefaction trough and secondary fireball-implosion rebound).
- **Physical canopy barrier:** Closing the cockpit adds **`+35.2 dB`** extra high-frequency attenuation (`E:L-H +43.8 → +79.0 dB`) while dropping overall peak by only `3.1 dB`, keeping the fuselage pressure thump visceral.
- **Distance & yield scaling:** `gp500` `E:L-H` climbs monotonically with distance (`+35.0 → +43.8 → +60.2 → +67.5 dB`); `hc4000` centroid (`51 Hz`) drops well below `sc50` (`142 Hz`).
- **Headroom-safe:** `stick12-350m.wav` peaks at `-1.8 dBFS` with `0` clipped samples and `0 B` managed allocation.
