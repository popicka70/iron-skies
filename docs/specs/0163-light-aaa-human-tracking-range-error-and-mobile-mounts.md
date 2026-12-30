# 0163 — Light & medium AAA human tracking, range-estimation error & mobile mounts

**Status:** done
**Updated:** 2026-12-30
**Area:** combat, ai, vehicles, maritime

> **Related:** [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) Pillar 3,
> [WW2 AAA Fire Control & Ballistics Research](../research/ww2-aaa-fire-control-and-ballistics.md) §1, §2.4–§2.5 & §3.3,
> [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
> [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [Spec 0063](0063-destructible-ground-vehicles-and-trains.md),
> [Spec 0064](0064-destructible-maritime-vessels-and-submarines.md),
> [Spec 0065](0065-destructible-integrated-aaa-and-radars.md),
> [Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md),
> [Spec 0162](0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md),
> [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md).

## Goal

Give light and medium automatic AAA (`12.7 mm`, `20 mm`, `25 mm`, `37 mm`, `40 mm`) the true low-altitude defence role they held in WW2 — while faithfully simulating why hitting fast, low-flying aircraft was still extremely difficult for human gunners: neuromuscular tracking lag, mount slew caps, visual/stadiametric slant-range estimation error under rapid closing rates, aspect foreshortening, initial-burst tracer walk-in with parallax bias, realistic burst/magazine/clip reload cycles, and unified mobile mounting on SPAA, flak trains, and naval vessels.

## Current state

Forensic audit of `main` (`28a4dd226`) exposes four light and mobile AAA gaps:

- **Shared heavy radar dispersion & hitscan resolution (`src/IronSkies.FlightModel/Combat/AaaBatteryModel.cs:453-508`):** Light mounts inherit the site's heavy `FireControlRadar` sigma (`18–35 m`), never simulate human tracking or range-estimation error, and roll instant hits inside `missDist <= 14.0 m` without firing bullets.
- **Rate-of-fire throttling & missing feed cycles (`AaaBatteryModel.cs:471-472`):** `FireCooldownSec = Max(stepDt, 60 / FireRateRpm)` caps every light gun at `2 Hz` (`120 RPM`) — reducing an `1,800 RPM` `M45 Quad .50` by `15×` and an `800 RPM` `Flakvierling` by `6.7×` — while omitting real `20-rd` magazine swaps, `60-rd` Oerlikon drum swaps, `4/5/8-rd` clip feeds, and barrel heat pauses.
- **Zero sight-tier differentiation:** Unassisted ring-and-bead sights (`Oerlikon`, `DShK`), mechanical course-speed sights (`Linealvisier 21` / `Flakvisier 38`), gyro lead-computing sights (`USN Mark 14`), and powered light directors (`Kerrison Predictor` / `Mk 51` + `Bofors 40 mm`) all behave identically.
- **Dormant mobile and naval AAA (`ground_vehicles.json:571,600`, `trains.json:355,419`, `vessels.json:154-1127`):** `Flakpanzer IV Wirbelwind`, `M16 Halftrack`, `Flakwagen 2 cm Flakvierling`, `BP-42`, and armed coastal/naval vessels declare and validate `aaaMountId` / `deckAaaMountIds` and track `MaritimeDamageModel.DeckAaaActive`, yet **none of them ever aim or fire a single shot**.

## Requirements and constraints

- **Engine-free, deterministic & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** All light-gunner human tracking, range-error, burst/reload, and mobile-host logic lives in `src/IronSkies.FlightModel/Combat/` using `double`, `DeterministicMath`, and `DeterministicRandom` with `0 B/tick` steady state.
- **CPU budget:** Stepping up to `128` active light ground/mobile/naval guns at `10–20 Hz` (emitting sub-tick burst rounds into `AaaProjectilePool`) must stay **`<= 0.15 ms/tick`**.
- **Anti-aimbot human fidelity:** First bursts against fast crossing or rapidly closing targets must carry realistic human range/lead errors; gunners must walk tracer streams onto steady targets over `2–5 s` and lose walk-in immediately when the target maneuvers sharply (`> 1.5 g` or `> 15°`).
- **Schema compatibility & file sizes:** Optional light-gun fields (`sightTier`, `barrelCount`, `magazineCapacity`, `reloadSec`, `burstMinSec`, `burstMaxSec`, `maxHeatRounds`, `cooldownSec`, `coarseTraverseDegSec`, `fineTraverseDegSec`, `humanLagSec`, `rangeErrorFrac`, `dispersionMil`, `tracerInterval`) in `aaa_catalog.json` carry calibrated defaults; all new C# files stay `<= 1,200` lines; code/JSON are MIT ([ADR-0015](../adr/0015-open-code-protected-assets.md)).

## Design

Full NDRC Division 7 human-tracking findings, sight tiers, reload cycles, and angular-rate tables live in [`../research/ww2-aaa-fire-control-and-ballistics.md`](../research/ww2-aaa-fire-control-and-ballistics.md) §2.4–§2.5 & §3.3.

1. **Per-Mount Human Gunner & Sight State (`src/IronSkies.FlightModel/Combat/AaaLightGunnerModel.cs`):**
   - **Target Acquisition & Priority:** Light mounts prioritize low-altitude threats inside `[engagementMinRangeM, engagementMaxRangeM]` (scoring closing strafers threatening the site highest, gated by clear `CloudLineOfSightQuery`, daylight or searchlight/muzzle-flash visibility at night, and `<= 15°` sun-glare penalty). Acquisition delay `t_acq = 1.0–2.5 s` (`0.6–1.2 s` if site is `SectorAlert`).
   - **Mount Slew & 2-Speed Handwheels:** Slew `CurrentAzimuthRad`/`CurrentElevationRad` via `AaaTurretKinematics` ([Spec 0162](0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md)) at historical rates (`Oerlikon`/`DShK` `65°/s` free-swing, `M45 Quad .50` `60°/s` electric, `Bofors 40 mm` `50°/s` when linked to surviving `kerrison-predictor` else `28°/s` manual, `2 cm Flak 38` `42°/s` coarse / `24°/s` fine, `3.7 cm` `26°/s`). Crew suppression slows slew by `0.4×` for `2 s` after recovery.
   - **Human Tracking Bandwidth & Angular-Rate Saturation:** Track the target's sightline angle with first-order neuromuscular lag ($\tau_{\text{human}} = 0.35\text{–}0.65\text{ s}$) plus small zero-mean handwheel tremor (`2–5 mil` OU process). Whenever sightline angular rate $\omega > 0.65\,\omega_{\max}$, add trailing lag proportional to $(\omega / \omega_{\max} - 0.65)^2$, naturally reproducing trailing tracer streams behind fast `550–620 km/h` crossing fighters.
   - **Visual / Stadiametric Slant-Range Estimation Model:**
     - Maintain estimated range $\hat{R}$ updated toward biased perceived range $R_{\text{perc}}$ with human range-estimation time constant $\tau_R \in [2.0, 3.5]\text{ s}$ (gunner lags behind rapidly changing distance during dives/strafes!):
       $$R_{\text{perc}} = R_{\text{true}} \cdot \bigl(1 + \beta_R + k_{\text{fore}} \cdot \max(0, |\cos\alpha_{\text{aspect}}| - 0.78)\bigr)$$
     - Here $\beta_R$ is a per-engagement slowly drifting Gaussian bias (`±28%` `RingSight`, `±16%` `CourseSpeedSight` like `Flakvisier 38`, `±13%` `GyroSight` like `Mark 14`, `±8%` `LightDirector` like `Kerrison`/`Mk 51`), and $k_{\text{fore}} \approx 0.45$ models nose-on wingspan foreshortening overestimate (causing slight high/over-lead errors on head-on diving strafers!).
     - Solve firing lead using $\hat{R}$ and estimated angular rate $\hat{\boldsymbol{\omega}}$ (from the tracked sightline derivative, NEVER raw `target.Velocity`!), then apply `AaaBallisticsTable` gravity drop for $\hat{R}$.
   - **Tracer Walk-In & Optical Parallax Bias:**
     - On opening fire against a target, initial burst carries `1.8×` sight error + a subtle `8–15%` tracer-chasing under-lead bias on high-crossing-angle tracks (`sin α_aspect > 0.6`).
     - While the target maintains steady flight (`|a_target| < 1.5 g` and heading drift `< 15°`), `WalkInSec` increases toward `4.0 s`, smoothly shrinking initial bias down to `1.0×` (the gunner walks tracers onto the steady airplane!).
     - Any sharp jink, breakaway pull (`>= 1.5 g`), or target switch immediately resets `WalkInSec = 0`, forcing the gunner to re-estimate range and walk fire back in.
2. **True Cyclic Bursts, Magazines, Clips & Barrel Heat:**
   - Replace `2 Hz` single-shot throttling with sub-tick burst emission: during an active burst (`1.0–2.5 s` trigger pull separated by `0.5–1.5 s` observation pauses to read tracers), accumulate `dt * (FireRateRpm / 60.0)` and spawn exact individual rounds (or staggered multi-barrel rounds for `Flakvierling` / `M45 Quad .50`) into `AaaProjectilePool` ([Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md)) with accurate per-round time offsets, `tracerInterval` flags (`1-in-1` to `1-in-5`), and ballistic dispersion (`3–6 mil`).
   - Track `RoundsInMagazine` and `BarrelHeat`: empty magazines pause for `reloadSec` (`2.5 s` `20-rd` `Flak 38`, `4.8 s` `60-rd` `Oerlikon`, `0.6 s` continuous `4/5/8-rd` clip dip on `Bofors`/`3.7 cm`, `6.0 s` `200-rd` `M45` box reload); sustained firing above `maxHeatRounds` enforces a `4–7 s` cooling pause.
3. **Unified Mobile SPAA, Flak Train & Naval Deck AAA (`AaaMobileMountManager.cs`):**
   - Create a preallocated, zero-alloc `AaaMobileMountManager` (`MaxMobileMounts = 128`) driven from the same `AaaLightGunnerModel` + `AaaProjectilePool` (and `AaaBatteryDirector` for destroyer/cruiser heavy `QF 4-in` / `5-in/38` mounts!).
   - Each tick, sync active Tier-0 SPAA (`GroundVehicleSim` vehicles with non-empty `AaaMountId`, alive & unsuppressed), flak flatcars (`TrainConsistSim` cars with `AaaMountId`, intact), and armed ships (`MaritimeVesselSim` vessels with `DeckAaaActive && DeckAaaMountIds.Length > 0`) into pooled mount slots.
   - Inherit platform velocity $\mathbf{v}_{\text{platform}}$ onto spawned projectile velocity, apply `±2°–4°` sea-state pitch/roll aim disturbance on unstabilized small craft (reduced on heavy director-stabilized warships), and clamp deck firing arcs to avoid shooting through ship superstructure.

## Plan

1. [x] Add optional sight-tier, human-tracking, range-error, burst, magazine/clip, barrel-heat, and tracer-interval fields to `AaaEquipmentSpec` / `AaaCatalog` and populate all light/medium weapons in `game/assets/combat/aaa_catalog.json`.
2. [x] Implement `AaaLightGunnerModel.cs` (mount slew, human tracking lag, angular-rate saturation, stadiametric/foreshortening range estimation $\hat{R}$, tracer walk-in & jink reset, and sub-tick cyclic burst/magazine/heat emission into `AaaProjectilePool`).
3. [x] Wire `AaaLightGunnerModel` into `AaaBatteryModel.Step` for all `LightGun` units (eliminating heavy-radar sigma leakage and `2 Hz` RPM throttling).
4. [x] Implement `AaaMobileMountManager.cs` and wire Tier-0 SPAA (`GroundVehicleSim`), flak trains (`TrainConsistSim`), and armed vessels (`MaritimeVesselSim`) in `Main.LivingWorld.cs` and `NetworkServer.LivingWorld.cs` (respecting `DeckAaaActive`, vehicle destruction, and crew suppression).
5. [x] Add `AaaLightAndMobileTests.cs` verifying human range-error lead misses, initial burst miss -> steady walk-in -> jink reset, fast-crosser angular lag, clip/magazine reload pauses, mobile platform velocity inheritance, naval suppression silence, determinism, and `0 B/tick`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Aaa"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
```

Quantitative pass thresholds (`AaaLightAndMobileTests.cs`):
- **Human range error & fast-crosser difficulty:** A single `2 cm Flak 38` engaging a `550 km/h` fighter crossing at `600 m` slant range misses the opening burst (`> 90%` opening bursts miss) and trails behind on high angular velocity; a steady target flying straight at `700 m` for `5 s` sees burst CEP tighten by `>= 35%` via tracer walk-in, while a `4 g` jink cuts hit rate **`>= 5×`**.
- **Sight-tier progression:** Against an identical steady `1,000 m` target, powered `Kerrison + Bofors 40 mm` achieves significantly tighter steady-state hit density than `Mark 14` gyro `Oerlikon`, which outperforms iron-sight `DShK`.
- **True RPM & reload cycles:** `M45 Quad .50` spawns authentic high-rate bursts (`~25–30 rds/s` across 4 barrels, not `2 rds/s`), and `2 cm Flak 38` pauses for `2.5 s` after every `20` rounds.
- **Mobile & naval AAA parity:** `Wirbelwind`, `flak_flatcar_20mm`, and an armed coastal boat fire real curving tracers into `AaaProjectilePool`, inherit platform velocity, and fall silent immediately when suppressed (`AaaSuppressedTimerSec > 0`) or destroyed.
- **Determinism & alloc:** Bit-identical across repeated runs, `0 B/tick` steady-state heap allocation, `<= 0.15 ms/tick` for `128` active light/mobile mounts.

## Risks and decisions

- **Architecture ([ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md)):** Modeling human range lag $\hat{R}$ + sightline tracking lag directly produces natural, physically readable misses (tracers curving visibly behind or above a diving fighter) instead of artificial random scatter cones around a perfect aimbot.
- **Projectile pool saturation from `M45 Quad .50` (`1,800 RPM`):** To prevent a single quad `.50` from consuming `1,024` pool slots during sustained fire, cap simultaneous live `.50 cal` rounds per mount via burst cadence (`1.2–1.8 s` bursts + `1.0 s` pause) and pack `2`-round paired slugs only if total pool occupancy exceeds `75%` (preserving full damage and tracer cadence cleanly inside `MaxProjectiles = 1,024`).

## Remaining work

- None — all acceptance checks pass; follow-on visuals, audio, MP `TypeAaaBallisticEvent = 58`, Soviet/USN catalog, procedural airfield rings, and aperiodic bomber evasion AI continue in [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md).

## Changelog

- 2026-12-30 — rebalanced — Wired full rotated 32-part OBB hitboxes (`LivingWorldCatalogs.CreateAaaTarget`) and non-stacking caliber-authentic direct-hit damage (`LivingWorldCatalogs.ApplyAaaDamageEvent`, calibrated `AaaProjectilePool.PopulateScratchProjectile`, aligned `aaa_catalog.json` light-gun ranges & `directDamage`); gated `AaaLightGunnerModel` tracer walk-in strictly to active bursts with realistic human residual range error, NDRC Div 7 tracking RMS, slant-range visual degradation, dive stress, and full-auto carriage recoil dispersion; added FW 190 A-8 diving-ingress survival vs. close-loiter lethality tests in `AaaLightAndMobileTests.cs`.
- 2026-12-30 — implemented — Landed `AaaLightGunnerModel.cs`, `AaaMobileMountManager.cs`, light-gun sight/feed/heat metadata in `AaaCatalog.cs` & `aaa_catalog.json`, `AaaBatteryModel.StepMobileMounts` wired in `Main.LivingWorld.cs` & `NetworkServer.LivingWorld.cs`, O(1) saturated `AaaProjectilePool.Spawn`, and `AaaLightAndMobileTests.cs` (`0 B/tick`, `<= 0.15 ms/tick` for 128 light mounts).
- 2026-12-30 — initial draft — Spec 0163 created under accepted [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md).
