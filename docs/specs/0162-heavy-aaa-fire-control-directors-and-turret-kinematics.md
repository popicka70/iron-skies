# 0162 — Heavy AAA fire-control directors, turret kinematics & battery doctrine

**Status:** done
**Updated:** 2026-12-30
**Area:** combat, ai

> **Related:** [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) Pillar 2,
> [WW2 AAA Fire Control & Ballistics Research](../research/ww2-aaa-fire-control-and-ballistics.md) §1, §2.2–§2.4 & §3.2,
> [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [Spec 0065](0065-destructible-integrated-aaa-and-radars.md),
> [Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md),
> [Spec 0163](0163-light-aaa-human-tracking-range-error-and-mobile-mounts.md),
> [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md).

## Goal

Simulate authentic WW2 heavy anti-aircraft gunnery procedures from sensor acquisition through director smoothing, fuze-setting dead time, and mechanical gun laying: heavy batteries must never peek at ground-truth target velocity, must physically slew barrels within real traverse/elevation limits and zenith dead cones (making fast low-level targets untrackable), must account for `t_dead + t_flight` prediction horizons (making maneuvering aircraft at altitude impossible to track with predicted fire), and must doctrinally switch between *Continuously Pointed* fire, *Box Barrage* (*Sperrfeuer*), and *Friendly Deconfliction* (*Sperrhöhe*).

## Current state

Forensic audit of `main` (`28a4dd226`) reveals that heavy batteries behave like instantaneous, omniscient turrets:

- **Zero turret slew or dead zones (`src/IronSkies.FlightModel/Combat/AaaBatteryModel.cs:93-104`):** `RuntimeUnit` carries no live azimuth/elevation state; heavy `8.8 cm`, `10.5 cm`, `12.8 cm`, `90 mm`, and `QF 3.7-in` mounts snap `180°` in one tick, track `600 km/h` strafers at `25–50°/s`, and fire cleanly straight through the overhead zenith gimbal-lock cone.
- **Omniscient instantaneous velocity peeking (`AaaBatteryModel.cs:453-465`):** `SolveIntercept` consumes exact `target.Velocity` on the first `0.5 s` tick inside range — zero acquisition delay, zero analog director smoothing time constant ($\tau_{\text{track}}$), zero fuze-setting/ramming dead time ($t_{\text{dead}}$), and zero noisy sensor estimation.
- **Missing sensor physics (`AaaBatteryModel.cs:285-351`):** Radars (`Würzburg`, `GL Mk II`, `SCR-584`) have zero low-altitude ground-clutter blind floor (tracking aircraft at `20 m` AGL cleanly); optical directors (`Kommandogerät 40` + `Em 4m R`) use a flat linear dispersion interpolation instead of quadratic stereoscopic range error $\sigma_R \propto R^2/(B \cdot M)$; night searchlights erroneously upgrade dispersion to `FireControlRadar` tier (`:347`) and lock instantaneously without slewing.
- **Blind target selection & uncoordinated fire (`AaaBatteryModel.cs:384-416`):** Each site locks solely onto `closestTargetIdx`, allowing a single low fighter to distract a heavy `12.8 cm` battery away from a high-altitude bomber formation; guns fire independently with zero central director salvo coordination or friendly-fighter airspace deconfliction.

## Requirements and constraints

- **Engine-free, deterministic & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** All director filters, sensor measurement generators, and per-gun slew integrators live in `src/IronSkies.FlightModel/Combat/` using `double`, `DeterministicMath`, and `DeterministicRandom` with `0 B/tick` heap allocation.
- **CPU budget:** Stepping `32` active batteries (directors + sensors + gun kinematics + salvo scheduling) must stay **`<= 0.20 ms/tick`**.
- **True procedural realism:** Heavy directors must NEVER read `target.Velocity` to form their firing solution — velocity $\hat{\mathbf{v}}$ must be estimated exclusively by filtering noisy sensor position observations over time.
- **Schema compatibility & file sizes:** Add optional kinematics/director/sensor metadata fields (`maxTraverseDegSec`, `maxElevationDegSec`, `minElevationDeg`, `maxElevationDeg`, `zenithDeadConeDeg`, `deadTimeSec`, `directorSmoothSec`, `acquisitionSec`, `radarMinElevDeg`, `radarMinAglM`, `radarRangeSigmaM`, `radarAngleSigmaDeg`, `stereoBaseM`, `stereoMagnification`, `gunDispersionMil`) to `aaa_catalog.json` with calibrated defaults; keep every C# file `<= 1,200` lines.

## Design

Full WW2 doctrine, sensor error equations, and mount traverse tables live in [`../research/ww2-aaa-fire-control-and-ballistics.md`](../research/ww2-aaa-fire-control-and-ballistics.md) §2.2–§2.4 & §3.2.

1. **Per-Gun Turret Kinematics & Zenith Gimbal Lock (`AaaTurretKinematics.cs`):**
   - Extend `RuntimeUnit` with `CurrentAzimuthRad`, `CurrentElevationRad`, `CommandedAzimuthRad`, `CommandedElevationRad`, `SlewRateUtil01`, `LoadedFuzeSec`, `DeadTimeRemainingSec`, `SalvoCommitted`, and `LaidToleranceMet`.
   - Step azimuth and elevation smoothly every tick (`dt`), clamping angular displacement to `maxTraverseRadSec * dt` and `maxElevationRadSec * dt` (degraded `0.55×` when `Damaged`; halted when `Suppressed` or `Destroyed`), clamping elevation to `[minElevationRad, maxElevationRad]`.
   - Enforce **zenith dead cone** (`el > maxElevationRad`, typically `80°–88°`, plus azimuth rate saturation when `|Δaz/dt| > maxTraverseRadSec`): if the required intercept azimuth rate exceeds the gun's physical traverse speed (e.g., a fast crossing fighter at low range or overhead pass), `LaidToleranceMet` becomes `false` and the gun **cannot fire an aimed shot**.
   - Expose read-only `GetUnitAimAngles(siteIdx, unitIdx, out azRad, out elRad)` so [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md) animates real gun barrels and radar/searchlight slewing.
2. **Realistic Sensor Measurements, Ground Clutter & Searchlight Slewing (`AaaSensorTracker.cs`):**
   - **Fire-Control Radar Clutter Floor:** Reject radar lock whenever elevation `< radarMinElevDeg` or target AGL `< radarMinAglM` (`Würzburg`: `6° / 350 m AGL`, `Würzburg-Riese`: `5° / 300 m AGL`, `GL Mk II` / `SON-2`: `10° / 500 m AGL`, `SCR-584`: `2.5° / 150 m AGL`).
   - **Noisy Position Observation:** Generate deterministic per-sample measurement $\tilde{\mathbf{p}}_k = \mathbf{p}_{\text{true}} + \boldsymbol{\varepsilon}$:
     - *Fire-control radar:* radial $\sigma_R$ (`22–45 m`) + angular $\sigma_\theta$ (`0.06°–0.8°`).
     - *Stereoscopic optical director (`Em 4m R` / M1):* quadratic slant-range error $\sigma_R(R) = R^2 \epsilon_{\text{field}} / (B \cdot M)$ (`~11 m @ 3 km`, `~44 m @ 6 km`, `~98 m @ 9 km`), degraded by haze/low-sun glare (`<= 15°` off solar vector) and blocked by night or `CloudLineOfSightQuery`.
     - *Night Searchlight (`150 cm Flakscheinwerfer`):* Slew beam physically (`~10°/s`) cued by EW/FC radar or acoustic sweep; requires `2–6 s` beam capture before illuminating target and restoring **`OpticalDirector`** (not `FireControlRadar`) tracking accuracy at night.
3. **Stateful Battery Director (`AaaBatteryDirector.cs`, Zero Velocity Peeking):**
   - **Target Priority Scoring:** Extend `AaaAircraftTarget` with `WingspanM`, `AltitudeAglM`, and `IsMultiEngine` (defaulted safely for callers). Heavy directors score hostile targets in range by `(altitudeInHeavyEnvelope ? 1 : 0) * (isMultiEngine ? 2.5 : 1.0) * (1 / (1 + angularRateRatio^2))`, naturally locking onto high/medium-altitude bombers rather than low crossing fighters.
   - **$\alpha\text{–}\beta$ Velocity Filter & Acquisition Delay:** On new target lock, enter `Acquiring` for `t_acq` (`5–10 s`, halved if cued by surviving EW radar). Update smoothed $(\hat{\mathbf{p}}, \hat{\mathbf{v}})$ at `2 Hz` with filter gains derived from $\tau_{\text{track}}$ (`5 s` `SCR-584 + M9`, `8 s` `Kdo.Gr. 40`, `11 s` `GL Mk II` / `PUAZO-3`). Track exponentially smoothed maneuver innovation $\nu = \text{EMA}(\|\tilde{\mathbf{p}}_k - (\hat{\mathbf{p}}_{k-1} + \hat{\mathbf{v}}_{k-1}\Delta t)\|)$.
   - **Doctrinal Firing Mode State Machine (`AaaHeavyFireMode`):**
     - `PredictedContinuous` (*Kommandoverfahren*): Active when FC radar or clear optical director is tracking AND normalized innovation $\nu / \sigma_{\text{sensor}} < 2.2$ AND angular rate `< 0.75 * batteryTraverseLimit`. Solves ballistic intercept ([Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md)) for the **full prediction horizon** $T_{\text{pred}} = t_{\text{dead}} + t_{\text{flight}}$ (`2–3` fixed-point iterations coupling $t_{\text{flight}}$ to $\hat{\mathbf{p}} + \hat{\mathbf{v}}(t_{\text{dead}} + t_{\text{flight}})$).
     - `BoxBarrage` (*Sperrfeuer*): Triggered automatically when maneuver innovation spikes (`>= 2.2`, i.e., target jinking/evading), when clouds block optics without FC radar, or when all directors/radars are destroyed. Projects a fixed `360 × 360 × 220 m` barrage box ahead of the coarse raid heading/altitude (or over the site's paired strategic facility) and assigns each surviving heavy gun a staggered point inside the box.
     - `HoldFireFriendly` (*Sperrhöhe*): Suppresses predicted fire (or caps burst altitude `400 m` below the lowest friendly fighter within `800 m` of the target) whenever friendly aircraft are dogfighting inside the target airspace.
4. **Fuze-Setter Dead-Time Commit & Coordinated Battery Salvos:**
   - Once a heavy gun slews within `1.5°` of the director's parallax-corrected command angles, the crew commits a round to the fuze setter/breech (`DeadTimeRemainingSec = spec.DeadTimeSec`, `2.0–3.5 s`), locking the computed `LoadedFuzeSec` and `CommandedAz/El`.
   - When `DeadTimeRemainingSec` expires (and gun remains unsuppressed and intact), the gun fires through `AaaProjectilePool` ([Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md)) with realistic gun-to-gun mechanical scatter (`1.5–3.0 mil`), emits `MuzzleFire`, and begins its reload cycle (`60 / FireRateRpm`, staggered `0.05–0.18 s` across battery guns for authentic rippled 4–6 gun salvos).

## Plan

1. [x] Add optional heavy kinematics, director smoothing, dead-time, and radar clutter metadata fields to `AaaEquipmentSpec` / `AaaCatalog` and populate historical values in `game/assets/combat/aaa_catalog.json`.
2. [x] Implement `AaaTurretKinematics.cs` (azimuth/elevation slew integration, dead cones, zenith saturation, and `GetUnitAimAngles` API) + unit tests proving heavy mounts cannot track fast low-altitude crossers.
3. [x] Implement `AaaSensorTracker.cs` (radar ground-clutter blind floor, stereoscopic quadratic $R^2$ error, searchlight slew/capture locking to `OpticalDirector` tier, and sun-glare/cloud checks).
4. [x] Implement `AaaBatteryDirector.cs` (bomber/trackability target priority, `5–10 s` acquisition, $\alpha\text{–}\beta$ noisy velocity filter with zero velocity peeking, `T_pred = t_dead + t_flight` coupling, `PredictedContinuous` / `BoxBarrage` / `HoldFireFriendly` mode machine, and `t_dead` fuze-setter commit + coordinated salvos).
5. [x] Integrate into `AaaBatteryModel.Step` and add `AaaHeavyFireControlTests.cs` validating maneuvering fighter immunity, bomber evasion vs steady bomb run, heavy-gun low/fast impossibility, radar clutter floor, dead-time lag, friendly deconfliction, determinism, and `0 B/tick`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Aaa"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
```

Quantitative pass thresholds (`AaaHeavyFireControlTests.cs`):
- **Maneuvering fighter untrackable at altitude:** Single fighter weaving at `6,000 m` (`±25°` turns every `8–12 s` at `1.8–2.5 g`) over a 4-gun `8.8 cm Flak 36` + `Würzburg` + `Kdo.Gr. 40` battery for `300 s` forces the director out of `PredictedContinuous` into `BoxBarrage` and yields **`< 1%` hit rate (`0` aimed lethal hits)**.
- **Bomber evasion vs bomb run:** Steady straight-and-level `B-17G` at `6,500 m` sustains **`>= 4×` higher** fragment hits than an identical `B-17G` executing `20°` heading + `150 m` altitude changes every `16 s`.
- **Heavy gun cannot track low/fast fighter:** `8.8 cm Flak 36` battery against a `560 km/h` fighter crossing at `400 m` slant range / `250 m` AGL records **`0` aimed shots fired** (slew saturated + Würzburg ground-clutter floor + below minimum fuze arming).
- **Zenith dead cone & radar clutter:** Target passing within `5°` of zenith triggers azimuth saturation; target at `200 m` AGL breaks `Würzburg` radar lock while `SCR-584` holds down to `150 m` AGL.
- **Friendly deconfliction, determinism & alloc:** Friendly fighter within `500 m` of enemy bomber suppresses heavy predicted bursts (`HoldFireFriendly`); `0 B/tick` allocation; `<= 0.20 ms/tick` for `32` batteries.

## Risks and decisions

- **Architecture ([ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md)):** Using a true noisy-measurement $\alpha\text{–}\beta$ director filter instead of adding noise on top of ground-truth velocity ensures that turning, climbing, and diving *naturally* break prediction solutions without brittle scripted "isTurning" hacks.
- **Barrage tuning vs gameplay feel:** Pure random barrage over a huge sky would look empty; centering `BoxBarrage` on the coarse raid corridor ahead of the formation produces dramatic, historically authentic walls of black bursts that formations must spread around or punch through without unfair sniper tracking.

## Remaining work

- None — all acceptance checks pass; follow-on light-AAA human tracking and mobile mounts continue in [Spec 0163](0163-light-aaa-human-tracking-range-error-and-mobile-mounts.md).

## Changelog

- 2026-12-30 — implemented — Landed `AaaTurretKinematics.cs`, `AaaSensorTracker.cs`, `AaaBatteryDirector.cs`, `AaaBatteryModel.HeavyFireControl.cs`, calibrated heavy kinematics/sensor fields in `aaa_catalog.json`, wingspan-aware `AaaFragmentationModel.EstimateProjectedAreaM2`, and `AaaHeavyFireControlTests.cs` (`0 B/tick`, `<= 0.20 ms/tick` for 32 active batteries).
- 2026-12-30 — initial draft — Spec 0162 created under accepted [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md).
