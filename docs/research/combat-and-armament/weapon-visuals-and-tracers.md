# Weapon Visuals, Tracers & Multi-Simulator Comparison

- **Date:** 2026-12-13
- **Scope:** How leading combat flight simulators (*IL-2 Sturmovik: Great Battles*, *DCS World*, *War Thunder*, *IL-2 Cliffs of Dover Blitz*) render onboard gun fire and tracers, historical WW2 tracer pyrotechnics, and concrete upgrades for Iron Skies (`CombatVisual.cs`, `spitfire_tracer.gdshader`, `combat_tracer.gdshader`).

## 1. Existing Iron Skies Baseline

[`CombatVisual.cs`](../../../game/scripts/CombatVisual.cs) already has an allocation-free foundation:
- Two pooled `MultiMesh` batches (`MaxTracers = 4096`): `spitfire_tracer.gdshader` for showcase-FX aircraft (`FleetCombatFxModel.ClassifyTracer`, 1-in-4 cannon yellow-white and 1-in-5 MG crimson-orange) and `combat_tracer.gdshader` for legacy/gunner rounds.
- Crossed-quad geometry oriented along projectile velocity with `TailSeconds` (`0.032–0.046 s`), `NightBoost` scaling under low sun elevation (`CombatLightingModel`), and C-wing barrel-to-trajectory smoothing (`ComputeMuzzleBlendWeight`, 65 ms) on `spitfire-mk9`.
- **Current visual gaps:**
  1. **No screen-space minimum pixel thickness:** Beyond ~350–500 m (especially at 1080p/1440p), thin `0.068–0.115 m` crossed quads become sub-pixel, flickering or vanishing in bright daylight.
  2. **Hard-coded world-space thickness & uniform burnout (`2.6–3.8 s`):** Real `.50` M1/M20 tracers burn out at ~500–600 yd (~0.6–0.8 s), whereas German 20 mm *Zerleger* rounds self-destruct with a visible grey-white airburst puff at ~1,100 m (~2.5–3.0 s).
  3. **No tracer smoke trails:** Continuous incandescent streaks lack the thin grey-white pyrotechnic smoke ribbons visible in gun-camera footage and *IL-2*/*DCS*.
  4. **Fixed-gun muzzle flashes & barrel smoke:** `spitfire_muzzle_flash.gdshader` / `SpitfireCombatFxModel` are only wired on `spitfire-mk9` showcase anchors rather than fleet-wide across all gun-armed aircraft and bomber turrets.

## 2. Simulator Comparison Matrix

| Visual Aspect | *IL-2 Sturmovik: Great Battles* | *DCS World* (WW2) | *War Thunder* (Dagor) | *IL-2 Cliffs of Dover Blitz* | Iron Skies Today |
| --- | --- | --- | --- | --- | --- |
| **Tracer geometry & scaling** | Luminous capsules/ribbons with distance-compensated width so convergence remains readable at 400–800 m | Physically small chemical-burn cores; subtle in bright noon sky; strict ballistic burnout times | High-contrast neon-core streaks with strong screen-space clamping for maximum multiplayer readability | Distance-scaled billboard streaks updated in Blitz shader passes for VR/4K clarity | World-space crossed quads (`0.068–0.40 m`), no screen-space pixel floor |
| **Tracer smoke & trails** | Persistent thin smoke wisps behind tracers + lingering dogfight smoke | Atmospheric smoke ribbons reacting to wind and lighting | Rolling particle trails; uniform at scale for FPS budget | Multi-stage tracer smoke + propellant puffs | None on tracers (only impact plumes & damage smoke) |
| **Muzzle flash & cockpit lighting** | Punchy multi-petal flash + dynamic warm illumination on nose/cowling/canopy frame | Restrained propellant flame & cordite puff; varies by module | Dramatic multi-layered flash + heat haze distortion | Sharp gun-port flashes + cowling glow at dusk/night | `spitfire_muzzle_flash` on showcase aircraft only; no fleet dynamic light |
| **Self-destruct & burnout** | Real pyrotechnic burn-out; German 20/30 mm *Zerleger* mid-air airburst puffs | Per-cartridge tracer burnout + self-destruct puffs on timed fuzes | Visual fade by time/range; flak & HE self-destruct bursts | Nation-accurate belt burnout + flak puffs | Uniform `smoothstep(2.6, 3.8, age)` fade only |

## 3. Historical WW2 Tracer Pyrotechnics by Nation

| Nation / Weapon | Common Belt Ratio | Tracer Designations | Daylight Color | Night Variant | Ignition & Burnout | Self-Destruct (*SD*) |
| --- | --- | --- | --- | --- | --- | --- |
| **USAAF `.50 M2`** | 4 : 1 (e.g. 2× API, 2× I, 1× API-T; late war M20) | M1 Tracer, M20 API-T, M21 "Headlight" (3× bright bomber deterrent) | Bright red / crimson-orange | Same (bright; dimmed only via belt mix) | ~15–25 m dark delay; **500–600 yd** (~0.6–0.85 s) burnout | None on `.50` |
| **RAF `.303` / `20 mm Hispano`** | 4 : 1 (`.303` G-type Mk VIz) / 1 : 3 or 1 : 4 (`Hispano` HEI + SAPI + AP-T) | Mk VIz (`.303`), 20 mm HE/T & AP/T | Bright red or white-yellow-gold (20 mm) | Reduced-tracer night belts | Immediate / short delay; **600–800 yd** (~0.9–1.3 s) burnout | None on standard RAF 20 mm |
| **Luftwaffe `7.92` / `13` / `20` / `30 mm`** | `MG 151/20`: 2× M-Geschoss, 1× HEI-T, 1× AP-I; `MK 108`: 1× M-Geschoss, 1× I-T | *Leuchtspur* (L'spur) daylight; *Glimmspur* (Gl'spur) night-fighter glow | Red, orange-red, yellow, or bright white-green depending on lot | ***Glimmspur*** dim orange-amber (preserves pilot dark adaptation) | Electric primer (near-zero lock time); **800–1,100 m** (~2.0–3.0 s) burnout | ***Zerleger*** base fuze detonates missed 20 mm shells at **~1,100 m / ~2.8–3.2 s** |

## 4. Recommended Godot 4.7 Visual Architecture for Iron Skies

1. **Unified Data-Driven Tracer Shader (`tracer_streak.gdshader`):**
   - Consolidate `spitfire_tracer.gdshader` and `combat_tracer.gdshader` onto one camera-aligned ribbon shader driven by `ammunition.json` parameters packed into `INSTANCE_CUSTOM` + per-instance color.
   - **Screen-space minimum pixel clamp (vertex shader):** project the projectile head/tail into clip space and clamp half-width to $\max(w_{\text{world}}, \text{px}_{\min} \cdot w_{\text{clip}} / \text{VIEWPORT\_SIZE.y})$ with $\text{px}_{\min} \approx 1.3\text{ px}$ (day) / `1.6 px` (night boost). This eliminates sub-pixel flicker at 500–1,200 m without turning close-range tracers into cartoon lasers.
   - **Shutter-exposure streak length:** $\ell = \text{clamp}(v \cdot \tau_{\text{exp}}, 0.4\text{ m}, 14\text{ m})$ where $\tau_{\text{exp}} \approx 1/55\text{ s}$ (`0.018 s`), never extending backward past `muzzle + v * 0.002` at spawn.
   - **Pyrotechnic envelope:** 15–25 m dark-ignition ramp (matches real tracer delay so guns don't blind the cockpit), smooth burnout at the cartridge's historical `tracerBurnSeconds`, and optional `Glimmspur` dim intensity for night-fighter belts (`bf110-g4`).
2. **Tracer Smoke Ribbons & *Zerleger* Self-Destruct Puffs:**
   - Reuse a single pooled `MultiMesh` (`MaxTracerSmoke = 2048` camera-facing faded wisps) emitted sparsely along active tracer segments and faded by `alpha * smoothstep(...)` over `0.4–0.9 s` (daytime only; negligible visibility at night).
   - When a `Zerleger`-flagged shell reaches its `selfDestructSeconds` (`~2.8 s`) without striking a target, emit a compact grey-white airburst puff into the existing `BallisticImpactPlumes` pool (`0 B` new allocation).
3. **Fleet-Wide Muzzle Flashes, Barrel Smoke & Cockpit Bounce Light:**
   - Derive muzzle-flash & casing-ejection anchors for every gun in `aircraft.json` (`MuzzleOffsetBody`) and every mount in `gunners.json`, preserving `spitfire-mk9` MH434 exact overrides.
   - Add one subtle pooled `OmniLight3D` near the player nose/wings during active bursts (`night_boost`-scaled) so gun flashes illuminate the windscreen frame, cowling, and propeller disc at dusk/night (matching *IL-2*'s high immersion feel).
4. **Online Multiplayer Sync (`0 B/s` Extra Wire Cost):**
   - Never replicate individual bullets over ENet. The server/local predictor derives visual tracers deterministically from `NetControlFrame` fire bits + `WeaponSlot` cadence + `RoundIndex` belt pattern, plus existing `GunnerShot` events for AI turrets.
   - Target GPU budget: `<= 0.40 ms` total for tracers + smoke ribbons + muzzle flashes in heavy bomber-box combat (`4,096` max tracer instances, `VisibleInstanceCount = 0` when idle).
