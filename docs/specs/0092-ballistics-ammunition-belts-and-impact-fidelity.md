# 0092 — Ballistics, Historical Ammunition Belts, Convergence and Payload-Typed Impacts

**Status:** done (pending merge)
**Updated:** 2026-12-24
**Area:** flight-model, combat, aircraft data, tools

> **Related:** [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md) (Pillar C),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [weapon fire & ballistics research](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [Spec 0093](0093-daylight-muzzle-flash-and-caliber-tracers.md).

## Goal

Ensure every fixed gun, defensive turret, and replay across the fleet simulates historically
calibrated WW2 ammunition belts, strictly invisible non-tracer rounds, drag-compensated wing-gun
convergence, full quadratic-drag + wind ballistics with distinct caliber trajectory separation,
normalized dispersion, and explicit payload-typed impact events (AP / Incendiary / HE /
*Minengeschoss* / *Zerleger* Airburst) — all deterministic and zero-allocation in `Step`.

## Current State

- **Ammunition & belt data (`game/assets/weapons/ammunition.json`, `aircraft.json`):**
  - `spitfire-mk2a` and `hurricane-mk2b` set `.303` `muzzleVelocity = 811 m/s` (ground Mk VIIIz)
    instead of aircraft Mk VII/VIIz `745 m/s`.
  - `30mm-mk108-minengeschoss` uses `dragFactorM2PerKg = 0.00140` (`0.00150` matches Luftwaffe
    *Schusstafel* `~202 m/s` & `~39 m` drop at `1,000 m`).
  - `lw-mg131-mix` is `100 %` tracers (`3/3`) and `lw-mg151-15` is `67 %` (`2/3`), producing
    unrealistic solid tracer beams instead of `1/3` belts with non-tracer HEI/API/AP.
  - `p38j` uses `raf-hispano-1944` instead of a USAAF `20 mm AN/M2` belt (`M97 HEI / M95 AP-T` red
    tracer); `bf110-g4` pairs night *Glimmspur* `MG 151/20` with bright day-tracer `lw-mk108-bomber`.
  - `50-m20-apit` burns out at `0.85 s` (`~560 m`) vs historical `~2.15 s` (`~1,350 m`, `0.060 s`
    dim ignition); `50-m21-headlight` is tagged `"orange"` instead of ultra-bright crimson-red.
- **Simulation gaps:**
  - `0 / 33` aircraft set `convergenceDistanceM` (all wing-armed fighters shoot parallel), and
    `WeaponSystem.cs:108-119` uses vacuum drop (`0.5 * g * (conv/V0)^2`), shooting `6.5–24.1 cm` low
    at `275 m`.
  - `GunnerSystem.cs:736-740` runs in a **vacuum** (zero drag, zero wind), ignores belt tracer
    color/burnout/*Zerleger*, and `DrainGunnerImpacts` hardcodes `12.7 mm, explosive: false`.
  - `Main.ResetFlight.cs:206-210` omits `ammoCatalogue: AmmoCatalog.Catalogue` in replay
    `AircraftSimulator` creation, silently reverting replays to vacuum scalar ballistics.
  - Dispersion is `0.010–0.018 rad` on Axis/early-RAF guns vs `0.0025–0.0035 rad` on late Allied
    guns, and `WeaponSystem` draws `±0.5 * spread` while `GunnerSystem` draws `±1.0 * sigma`.
  - `WeaponSystem.RecordImpact` (`WeaponSystem.cs:640-657`) stamps `slot.Explosive = caliberMm >= 20.0`,
    ignoring actual projectile `Kind`/`Incendiary`/`ExplosiveMassKg` (`20 mm AP-T` & `30 mm APCR`
    explode as HE; `13/15 mm HEI-T` & `.303`/`.50` Incendiaries emit no flash).
  - `WeaponSystem.cs:605,610,615` calls `System.Math.Abs` instead of `DeterministicMath.Abs`.

## Requirements and Constraints

- **Determinism & zero allocation (ADR-0007):** Engine-free `src/IronSkies.FlightModel` uses
  `DeterministicMath` exclusively and allocates **`0 B`** per tick in `WeaponSystem.Step` and
  `GunnerSystem.Step`.
- **File-size ratchet (`tools/file_size_baseline.json`):** `GunnerSystem.cs` sits at `1,129/1,200`
  lines (`71` headroom); place new gunner drag/lead/belt/impact logic in a partial file
  `src/IronSkies.FlightModel/Combat/GunnerSystem.Ballistics.cs`.
- **Non-regression:** All `33 / 33` takeoff goldens remain bit-identical; existing combat and
  `--gunner-test` goldens affected by drag/convergence are explicitly audited and re-pinned.
- **Parallel worktree ownership & merge-order seam (`0091 → 0092 → 0093`):**
  - *Exclusive files/keys owned by 0092:* `game/assets/weapons/ammunition.json`, `aircraft.json`
    ballistic/belt keys (`muzzleVelocity`, `beltId`, `convergenceDistanceM`, `dispersion`),
    `AmmunitionDefinition.cs`, `BallisticHitResolver.cs` / `GroundVehicleDamage.cs` (`Incendiary`
    kind support), `WeaponSystem.cs`, `GunnerSystem.Ballistics.cs`, `Main.ResetFlight.cs` (replay
    `ammoCatalogue`), and `WeaponBallisticsDivergenceTests.cs`.
  - *Shared seams:* Non-overlapping keys in `aircraft.json` and separate `GunnerSystem` partials
    (`GunnerSystem.Muzzles.cs` in 0091 vs `GunnerSystem.Ballistics.cs` in 0092) allow parallel
    authoring with a clean rebase onto 0091. Spec 0093 consumes 0092's `ProjectileImpactEvent`
    payload fields, `TracerColorKind` entries, and `GunnerSystem.ProjectileSlot` tracer/burnout
    fields at merge time.

## Plan

1. [x] **`ammunition.json` & fleet belt/velocity calibration:**
   - Update `AmmunitionDefinition.cs`: add `AmmunitionKind.Incendiary` and `"i"`/`"incendiary"` to
     `ParseKind` (`AmmunitionDefinition.cs:193-204`, preventing `InvalidDataException`), verify
     `AmmunitionKind.Incendiary` handling in `BallisticHitResolver.cs` and
     `GroundVehicleDamage.cs`, and extend `TracerColorKind` with `RedHeadlight` and `DimRed`.
   - Update `game/assets/weapons/ammunition.json`:
     - `30mm-mk108-minengeschoss` / `30mm-mk108-it`: raise `dragFactorM2PerKg` to `0.00150`.
     - `50-m20-apit`: `tracerIgnitionDelayS = 0.060`, `tracerBurnS = 2.15`.
     - `50-m21-headlight`: `tracerColor = "red_headlight"`, `tracerBurnS = 1.50`.
     - `50-m23-i`: migrate `"kind": "api"` to `"kind": "i"` (`AmmunitionKind.Incendiary`).
     - `303-tracer-red`: `tracerBurnS = 0.90`; add `303-de-wilde` explicit `"kind": "i"` incendiary
       cartridge into `raf-303-4to1`.
     - Add non-tracer `13mm-hei`, `13mm-api`, `15mm-hei` so `lw-mg131-mix` (`[13mm-hei, 13mm-api,
       13mm-hei-t]`) and `lw-mg151-15` (`[15mm-hei, 15mm-ap, 15mm-hei-t]`) fire `1/3` tracers.
     - Add `20mm-us-m97-hei`, `20mm-us-m95-apt` (`red`, `1.65 s` burn), and belt `usaaf-20mm-anm2`
       (`[M97 ×3, M95 AP-T]`) assigned to `p38j`.
     - Add `30mm-mk108-glimmspur` (`dim_glimmspur`, `0.160 s` dark ignition, `1.90 s` burn, `2.30 s`
       SD) and belt `lw-mk108-night-glimmspur` (`[M-Gesch ×2, Gl'spur]`) assigned to `bf110-g4`; raise
       `20mm-mg151-glimmspur` `tracerIgnitionDelayS` to `0.120`.
     - Set authentic national `tracerColor` values across Luftwaffe belts (`792-lspur` →
       `yellow_white`, `20mm-mg151-heit-sd` → `green` or `yellow_white` per research §3.2).
   - Update `spitfire-mk2a/aircraft.json` and `hurricane-mk2b/aircraft.json` `.303` `muzzleVelocity`
     from `811` to `745 m/s`.
2. [x] **Drag-compensated convergence & dispersion normalization:**
   - Replace `WeaponSystem.cs:108-119` vacuum convergence drop with a deterministic fixed-step
     drag-compensated harmonization solver executed once at `WeaponSystem` construction (`0 B` in
     `Step`) using sea-level/standard density and the slot's belt mean $k_d$ and $V_0$, so converged
     rounds cross the sight datum within `<= 2 cm` at `convergenceDistanceM`.
   - Populate historical wing-gun `convergenceDistanceM` (`250–300 m`) across wing-armed fighters
     (`spitfire-mk2a/9/14`, `hurricane-mk2b`, `p51d-25`, `p47b/d-25`, `typhoon-1b`, `tempest-v`,
     `fw190-a8/d9`, `me163-b1a`, `ho229-v3`), leaving nose-battery aircraft (`p38j`, `me262-a1a`,
     `bf110-g4`, `mosquito-fb6`, `a20g`) harmonized at `300–400 m` or boresighted.
   - Normalize angular dispersion semantics to consistent `±1 σ` across `WeaponSystem` and
     `GunnerSystem`, replace `System.Math.Abs` in `WeaponSystem.cs:605,610,615` with
     `DeterministicMath.Abs`, and harmonize Axis/early-RAF `aircraft.json` dispersion values
     (`0.010–0.018 rad` → historical `0.0030–0.0060 rad` by mount/caliber).
3. [x] **`GunnerSystem` ballistic parity & replay `ammoCatalogue` parity:**
   - Add `src/IronSkies.FlightModel/Combat/GunnerSystem.Ballistics.cs`: extend `ProjectileSlot`
     (`GunnerSystem.cs:126-143`, which already carries `Age`, `Kind`, `Incendiary`,
     `ExplosiveMassKg`, and `BlastRadiusM`) with the 5 missing fields: `DragFactorM2PerKg`,
     `TracerColor`, `TracerIgnitionDelaySeconds`, `TracerBurnSeconds`, and `SelfDestructSeconds`.
   - Apply ISA-density quadratic drag + deterministic wind in `GunnerSystem.StepProjectiles`,
     trigger `ProjectileImpactKind.Airburst` at `SelfDestructSeconds`, and update `ComputeLead` to
     account for mean drag flight time so AI gunners remain accurate at `300–800 m`.
   - Pass `ammoCatalogue: AmmoCatalog.Catalogue` in `Main.ResetFlight.cs:206-210` so replay
     simulations match live-flight ballistics bit-for-bit.
4. [x] **Explicit payload-typed `ProjectileImpactEvent`:**
   - Extend `ProjectileImpactEvent` (`WeaponSystem.cs:753`) with `AmmunitionKind RoundKind`,
     `bool Incendiary`, `double ExplosiveMassKg`, and `double BlastRadiusM` (keeping it a `readonly
     struct`, `0 B` alloc).
   - Populate these fields from the actual hitting `Projectile` in `WeaponSystem.RecordImpact` and
     from `ProjectileSlot` in `GunnerSystem` (`DrainGunnerImpacts` — removing hardcoded `12.7 mm,
     explosive: false`), setting `Explosive = explosiveMassKg > 0.0` (so `20 mm AP-T` & `30 mm APCR`
     have `Explosive == false`, while `13/15 mm HEI-T` have `Explosive == true` and `I`/`API` have
     `Incendiary == true`).
5. [x] **Deterministic ballistics tests & golden verification:**
   - Add xUnit test suite `tests/IronSkies.FlightModel.Tests/WeaponBallisticsDivergenceTests.cs`
     verifying:
     - Static SL and `3,000 m / 150 m/s` air-to-air drop & remaining velocity at `300 / 500 / 800 m`
       for `7.7 mm .303`, `12.7 mm .50 M2`, `20 mm Hispano`, `20 mm MG 151/20`, and `30 mm MK 108`
       (asserting monotonic separation: `drop_50 < drop_hispano < drop_303 < drop_mk108` and
       `bf109-k4` `13 mm` vs `30 mm MK 108` split `>= 3.0 m` at `500 m` air-to-air).
     - `GunnerSystem` `.50 M2` matches `WeaponSystem` `.50 M2` velocity/drop at `300/500/800 m`
       within `<= 0.05 m` under identical ISA + wind conditions.
     - Drag-compensated convergence crosses sight datum within `<= 0.03 m` at `275 m`.
     - Belt non-tracer ratio (`TracerColor == None` on `>= 50–80 %` of rounds) and payload-typed
       `ProjectileImpactEvent` routing (`20 mm AP-T` → `Explosive == false`; `13 mm HEI-T` →
       `Explosive == true`; `M23 I` → `Incendiary == true`; *Zerleger* → `Airburst`).
     - Replay `AircraftSimulator` with `ammoCatalogue` matches live projectile trajectories
       bit-for-bit.
   - Run `--gunner-test`, `--strike-test`, and `check_takeoffs.py`; re-pin any intentionally shifted
     combat/gunner goldens with documented before/after numbers.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh --changed main
```

**Measurable criteria:**
- `WeaponBallisticsDivergenceTests` passes all static & air-to-air `300 / 500 / 800 m` assertions.
- `GunnerSystem` and `WeaponSystem` agree on `.50 M2` drop/velocity at `800 m` (`~5.76 m`,
  `~542 m/s` SL) instead of vacuum `4.16 m / 870 m/s`.
- `20 mm AP-T` and `30 mm APCR` emit `Explosive == false`; `13/15 mm HEI-T` emit `Explosive == true`;
  `I`/`API`/`De Wilde`/`M23`/`B-Patrone` emit `Incendiary == true`.
- `0 B/frame` steady-state allocations (`--only alloc`); `33 / 33` takeoff goldens unchanged.

## Risks and Decisions

- **Combat/gunner golden drift:** Adding quadratic drag to `GunnerSystem`, fixing `.303` `V0` to
  `745 m/s`, and enabling wing-gun convergence will change projectile arrival times in `--gunner-test`
  and combat unit tests. Re-pin affected goldens transparently in Step 5 after verifying hits remain
  historically accurate; never weaken assertions.
- **Per-cartridge `muzzleVelocityScale`:** Optional follow-up hook for `MG 151/20` (`92 g`
  `790 m/s` vs `115 g` `705 m/s`) and `MK 103` (`APCR 940 m/s` vs `M-Geschoss 860 m/s`) — keep
  default `1.0` backward-compatible if added in Step 1.

## Remaining Work

1. Rebase and merge `feature/0092-ballistics-belts-impacts` into `main` after Spec `0091` verification/merge (then hand off payload-typed `ProjectileImpactEvent` and `GunnerSystem` tracer/impact ring buffer to Spec `0093`).
2. Update `docs/architecture/combat.md` on merge if needed.

## Changelog

- 2026-12-24 — proposed — Initial spec created from code/historical audits and ADR-0045 Pillar C.
- 2026-12-24 — done (pending merge) — Implemented Steps 1–5 on `feature/0092-ballistics-belts-impacts`: calibrated `ammunition.json` (`35` cartridges, `14` belts; `AmmunitionKind.Incendiary`; `RedHeadlight`/`DimRed`; `.303` `745 m/s`; `MK 108` `k_d = 0.00150`), added fixed-step drag-compensated convergence solver and normalized fleet `convergenceDistanceM`/`dispersion` (`±1 σ`) across all `23` armed aircraft, added `GunnerSystem.Ballistics.cs` (ISA quadratic drag + wind + drag-aware `ComputeLead` + *Zerleger* `Airburst` + payload-typed impact ring buffer + replay `ammoCatalogue`), extended `ProjectileImpactEvent` with payload fields, added `WeaponBallisticsDivergenceTests` (`13` tests), and re-pinned `--gunner-test` golden (`1283/4 -> 1355/4`, same `4` hits, `playerHealth=0.0`, `deterministic`).
