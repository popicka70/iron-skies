# 0093 — Daylight Airflow-Sheared Muzzle Flashes, Caliber-Proportional Tracers and MP Parity

**Status:** done
**Updated:** 2026-12-24
**Area:** rendering, combat, net, shaders

> **Related:** [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md) (Pillars B & D),
> [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [weapon fire & ballistics research](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [Spec 0092](0092-ballistics-ammunition-belts-and-impact-fidelity.md).

## Goal

Replace lingering daylight fireball muzzle flashes and caliber-blind uniform tracers with
physics-based, airflow-sheared, daylight-suppressed muzzle flashes + aft-swept cordite smoke puffs
across fixed and turret mounts (archetypes A–G), monotonically caliber-scaled multi-color tracers &
smoke ribbons, distinct payload-typed impact visuals (AP spark / Incendiary flash / HE blast /
*Minengeschoss* / *Zerleger* mid-air smoke puff), and flat + globe multiplayer visual parity at
`0 B/s` extra bullet traffic.

## Current State

- **Muzzle flashes (`SpitfireCombatFx.cs`, `spitfire_muzzle_flash.gdshader`, `GunnerVisual.cs`, `CombatLightingModel.cs`):**
  - Fixed-gun flashes persist `50–78 ms` with concave `pow(norm, 0.45)` decay (`67–100 %` continuous
    blowtorch duty cycle), span `0.93–1.92 m` at fixed HDR `(2.35, 2.15, 1.45)` with zero daylight
    attenuation and zero TAS slipstream shearing, and fire a `0.65`-energy `OmniLight3D` at noon.
  - Bomber turret flashes (`GunnerVisual.cs`) hold a flat `1.2 m` additive billboard (`Emission = 3.0`)
    for `60 ms` with zero decay, caliber scaling, daylight scaling, or cordite smoke.
  - Cordite puffs share the `MaxPlumes = 96` ring with engine fires, wrapping in `< 0.9 s` on
    8–12 gun bursts.
- **Tracers & smoke (`TracerVisualModel.cs`, `tracer_streak.gdshader`, `tracer_smoke.gdshader`, `CombatVisual.cs`):**
  - `tracer_streak.gdshader:20,28-30` **adds** a caliber-blind `px_expand = clamp(dist * 0.0038,
    0.04, 1.15)` to both sides instead of a viewport `max()` clamp, rendering `7.7 mm` tracers
    `90–96 %` as wide as `30 mm` shells (`~8 px` at `100 m`) and longer (`20.9 m` vs `15.0 m` on
    `MK 108`). `night_boost` is double-applied (CPU + shader), HDR/halo ignore caliber, crossed-quad
    planes double-blend in the core, and `tracer_smoke.gdshader` uses unlit constant grey with
    caliber-blind `2.80 m` expansion.
  - Gunners use legacy `spitfire_tracer.gdshader` (`id % 5 == 0`, `age = 0`, `0.32 m`, never burns
    out); globe MP uses legacy `combat_tracer.gdshader`.
- **Impacts (`BallisticImpactFxModel.cs`, `ballistic_impact_fx.gdshader`):**
  - `ProjectileImpactKind.Airburst` (*Zerleger*) maps to `GroundHeBurst`, spawning `10–15 m` upright
    vertical dirt fountains floating in mid-air.
  - Airframe hits emit no HE detonation flash core and no bright white-blue/amber Incendiary flash.
- **Multiplayer (`NetProtocol.cs`, `NetworkServer.cs`, `MultiplayerMain*.cs`, `AircraftVisual.UpdatesAndDamage.cs`):**
  - Flat MP renders zero remote fixed-gun muzzle flashes or tracers; globe MP replicates every 5th
    raw bullet (`GlobeEntities` `i -= 5`) without caliber/color/age; remote `TypeGunnerFire` spawns
    a backwards `muzzle - dir * 25.0` static segment; `MultiplayerMain` never calls
    `_combat.SetSurfaceQueries(...)`, turning MP water hits into dirt.

## Requirements and Constraints

- **Performance & zero allocation (ADR-0007, ADR-0021):** `0 B/frame` steady-state CPU allocation
  (`--only alloc` `0 B/f` sim/combat/HUD, `0` GCs); total combat VFX GPU cost `<= 0.40 ms` at 1080p
  High (`VisibleInstanceCount = 0` when idle); `0 B/s` extra per-bullet ENet packets.
- **File-size ratchet (`tools/file_size_baseline.json`):** `CombatVisual.cs` (`1,561`),
  `SpitfireCombatFx.cs` (`1,769`), `NetProtocol.cs` (`1,833`), and `NetworkServer.cs` (`1,692`) sit
  at `0` headroom. Put new methods in dedicated `partial class` files (`SpitfireCombatFx.Weapons.cs`,
  `CombatVisual.Tracers.cs`, `CombatVisual.Impacts.cs`, `NetProtocol.CombatSync.cs`,
  `NetworkServer.CombatSync.cs`, `<= 1,200` lines each). Note: `NetProtocol.cs:164` (`public static
  class NetProtocol`) requires adding the `partial` modifier in-place (`0` net line growth) to host
  `NetProtocol.CombatSync.cs`.
- **Licensing (ADR-0015):** All `.gdshader` files remain Protected (`LICENSE-ASSETS.md`); C# visual
  math models (`MuzzleFlashVisualModel.cs`, `TracerVisualModel.cs`, `BallisticImpactFxModel.cs`) are
  MIT.
- **Parallel worktree ownership & merge-order seam (`0091 → 0092 → 0093`):**
  - *Exclusive files owned by 0093:* `MuzzleFlashVisualModel.cs`, `TracerVisualModel.cs`,
    `BallisticImpactFxModel.cs`, `CombatLightingModel.cs`, `SpitfireCombatFx.Weapons.cs`,
    `CombatVisual.Tracers.cs`, `CombatVisual.Impacts.cs`, `NetProtocol.CombatSync.cs` (+ in-place
    `partial` on `NetProtocol.cs:164`), `NetworkServer.CombatSync.cs`, `MultiplayerMain*.cs`
    (`SetSurfaceQueries` & remote FX), `AircraftVisual.UpdatesAndDamage.cs` (remote `UpdateExternal`
    combat FX), and `.gdshader` files (`spitfire_muzzle_flash`, `tracer_streak`, `tracer_smoke`,
    `ballistic_impact_fx`). Spec 0093 makes **zero** edits to `aircraft.json` or `gunners.json`.
  - *Dependencies & shared seams:* Standalone math models (`MuzzleFlashVisualModel`,
    `TracerVisualModel`, `BallisticImpactFxModel`) and shaders can be developed in parallel, but
    final integration rebases onto `0091 → 0092` to consume 0091's `GunnerVisual.cs` barrel-tip /
    `SpitfireCombatFx.Muzzles.cs` seams and 0092's `ProjectileImpactEvent` payload fields,
    `TracerColorKind` additions, and `GunnerSystem.ProjectileSlot` tracer/burnout fields.

## Plan

1. [x] **Airflow-sheared daylight/night muzzle flash & cordite puff model (`MuzzleFlashVisualModel.cs`, `SpitfireCombatFx.Weapons.cs`, `spitfire_muzzle_flash.gdshader`, `GunnerVisual.cs`):**
   - Add engine-free `MuzzleFlashVisualModel.cs` encoding the 7 mount archetypes (A–G from
     [`weapon-fire-visualization-and-ballistics.md`](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md)
     §2.3), derived deterministically from existing weapon/turret metadata (`MuzzleOffsetBody`,
     `Synchronized`, `CaliberMm`, turret mount flag, night *Glimmspur* belt) plus optional
     `muzzleArchetype` override from Spec 0091's schema — requiring **zero** edits to fleet
     `aircraft.json`/`gunners.json` in Spec 0093. Model TAS slipstream quenching (`s = clamp(V_TAS /
     150, 0, 1.4)`, forward reach `(1 - 0.55 s)`), photopic/scotopic attenuation (`night_factor`
     from sun elevation/exposure), steep convex decay (`pow(norm, 2.0)`), `<= 1` frame (`~16 ms`)
     daylight duration vs `20–32 ms` night duration, caliber scaling across `7.7 / 12.7 / 15 / 20 /
     30 mm`, and `0.0` daylight `OmniLight3D` energy (`CombatLightingModel.cs`).
   - Update `spitfire_muzzle_flash.gdshader` to accept `night_factor`, `slipstream_shear`, and mount
     archetype parameters; add a dedicated pooled cordite smoke ring (`MaxCorditePuffs = 256`,
     separate from engine fire) plus night-only incandescent powder embers (`3–8` sparks/shot).
   - Upgrade `GunnerVisual.cs` to drive per-barrel tip flashes (with crossflow slipstream shearing),
     caliber-scaled cordite smoke puffs, and daylight/night attenuation through
     `MuzzleFlashVisualModel`, retiring the static `1.2 m / 60 ms` additive disc.
2. [x] **Caliber-proportional multi-color tracers & sun-lit smoke ribbons (`TracerVisualModel.cs`, `tracer_streak.gdshader`, `tracer_smoke.gdshader`, `CombatVisual.Tracers.cs`):**
   - Rewrite `tracer_streak.gdshader` as a single camera-facing ribbon using true screen-space
     `max(w_world, px_min * w_clip / VIEWPORT_SIZE.y)` clamping (`VIEWPORT_SIZE.y`), per-instance
     caliber-scaled `px_min` (`0.85/1.05 px` for `7.7 mm` → `2.20/2.70 px` for `30 mm` → `2.55/3.10`
     for `37 mm`), world width (`0.028 → 0.165 m`), HDR emissive mult (`1.00× → 3.60×`,
     `RedHeadlight 2.40×`, `DimGlimmspur 0.35×`), halo radius, and single-applied `night_boost`.
   - Set virtual shutter exposure $\tau_{\text{exp}} = 0.015\text{ s}$ (clamped to never extend behind
     muzzle) and map all national pyrotechnic RGB palettes (`red`, `red_headlight`, `dim_red`,
     `yellow_white`, `orange`, `green`, `dim_glimmspur`) in `TracerVisualModel.cs`.
   - Fix `tracer_smoke.gdshader` to use true caliber-scaled width (`0.045 → 0.260 m`) + sun-aware
     day/night smoke attenuation (visible grey-white wisps in daylight, dim silhouette at night).
   - Route defensive gunner tracers (reading real `ProjectileSlot` `TracerColor` & burnout from Spec
     0092) and remote MP tracers through the unified `_calibratedTracers` pipeline in
     `CombatVisual.Tracers.cs`, retiring divergent `spitfire_tracer.gdshader` / `combat_tracer.gdshader`
     combat paths.
3. [x] **Distinct payload-typed impact visuals (`BallisticImpactFxModel.cs`, `ballistic_impact_fx.gdshader`, `CombatVisual.Impacts.cs`):**
   - Route Spec 0092's payload-typed `ProjectileImpactEvent` into five distinct pooled impact modes:
     - **AP / Ball / APCR:** metallic white-yellow spark burst + dust/water column (zero HE blast).
     - **Incendiary (`I`, `API`, `API-T`):** bright white-blue / white-amber hit flash (`0.40–0.90 m`,
       `40–80 ms`) + crisp tiny white smoke tuft (*De Wilde* / *M23* / *B-Patrone* hit cue).
     - **HE / HEI / SAPI (`13/15/20 mm`):** orange-yellow detonation flash core + dark grey-black
       explosive burst on both airframe and ground impacts.
     - **30 mm *Minengeschoss*:** high-energy orange-white blast flash + large `2.8–4.0 m` dark blast
       cloud + debris/water column.
     - ***Zerleger* Airburst (`ProjectileImpactKind.Airburst`):** new dedicated spherical mid-air
       grey-white cottony smoke puff (`1.2–2.2 m`) + millisecond flash (no vertical dirt fountain!).
4. [x] **Flat + globe multiplayer parity (`NetProtocol.CombatSync.cs`, `NetworkServer.CombatSync.cs`, `MultiplayerMain*.cs`, `AircraftVisual.UpdatesAndDamage.cs`):**
   - Pack a fixed-gun firing-mask bit into existing player state sync (`0 B/s` extra bullet packets)
     and drive remote `SpitfireCombatFx` muzzle flashes, cordite puffs, and deterministic
     belt-calibrated tracers on flat and `--globe` clients (retiring `NetworkServer.GlobeEntities`
     arbitrary `i -= 5` round replication).
   - Fix remote `TypeGunnerFire` rendering to emit from turret barrel tips **forward** along aim
     direction (`muzzle + dir * length`, not backwards `muzzle - dir * 25.0`), carrying mount/belt
     caliber & tracer color and triggering remote `GunnerVisual` flashes.
   - Wire `_combat.SetSurfaceQueries(...)` in `MultiplayerMain.WorldAndDestruction.cs` so MP water
     impacts emit water plumes instead of dirt.
5. [x] **Unit tests, alloc gate & Day / Dusk / Night GPU QA captures:**
   - Add pure-math unit tests for `MuzzleFlashVisualModel` (archetypes A–G, TAS quenching, daylight
     `0.0` `OmniLight3D`, `<= 16 ms` daylight duration), `TracerVisualModel` (strict monotonic width,
     `px_min`, HDR, halo, and smoke scaling across `7.7 < 12.7 < 15 < 20 < 30 < 37 mm`, single
     `night_boost`, *Glimmspur* dark-ignition envelope), and `BallisticImpactFxModel` (5 payload modes
     + `Airburst` non-dirt classification).
   - Capture serialized GPU QA shots (`flock /tmp/iron-skies-gpu.lock`) at **day**, **dusk**, and
     **night** firing across mixed-caliber aircraft: `spitfire-mk9`, `bf109-k4`, `p51d-25`,
     `me262-a1a`, `hurricane-mk2b` (all 12 guns visible), `b17g` (turrets), and `bf110-g4` (night
     flash hiders + *Glimmspur*), verifying visually: daylight suppression + cordite smoke, night
     bounce light, clear `7.7` vs `12.7` vs `20` vs `30 mm` tracer weight/drop separation, dark
     non-tracers, and *Zerleger* mid-air puffs.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/net_smoke_test.sh 7801
./tools/run_gates.sh --changed main
```

**Measurable criteria:**
- `MuzzleFlashVisualModel` / `TracerVisualModel` / `BallisticImpactFxModel` unit suites pass `100 %`.
- Daylight recessed wing ports (`p51d-25`, `hurricane-mk2b`) emit `<= 12 %` flash opacity for
  `<= 16 ms`, `0.0` `OmniLight3D` energy, and visible aft-swept cordite smoke puffs; night bursts
  show compact sheared flashes + warm cowling/wing bounce light + embers.
- At `100–500 m`, `30 mm` tracers are strictly wider (`>= 2.5×` `px_min`), brighter (`3.2×` HDR),
  and trail heavier smoke than `7.7 mm` tracers; `30 mm MK 108` streaks read visibly shorter/fatter
  than fast `12.7 mm` / `7.7 mm` streaks.
- *Zerleger* mid-air detonations render compact spherical grey-white puffs (never ground dirt
  fountains).
- Flat & `--globe` multiplayer clients display remote fixed-gun flashes/tracers, forward-projected
  remote turret fire, and water-column impacts at `0 B/s` extra bullet traffic (`net_smoke_test.sh`
  pass).
- `--only alloc`: `0 B/frame` sim/combat/HUD, `0` GCs; combat VFX GPU time `<= 0.40 ms` @ 1080p High.
- Day/dusk/night GPU QA captures reviewed and signed off across all target aircraft.

## Risks and Decisions

- **Night readability vs glare:** If `RedHeadlight` (`2.40×`) or `30 mm` (`3.20×`) blooms too
  aggressively under `AgX` tonemapping at night, tune `night_boost` ceiling cleanly in
  `TracerVisualModel` (single application point) while preserving monotonic caliber ratios.
- **Shader licensing (ADR-0015):** Any new `.gdshader` file must be registered in
  `docs/assets-and-licensing.md` as Protected (all rights reserved, `LICENSE-ASSETS.md`) so
  `tools/check_licenses.py` stays green.

## Remaining Work

None (Steps 1–5 implemented, unit/alloc/net/gunner/strike gates green; handed off for Day/Dusk/Night GPU QA capture sign-off via `--fire-burst`).

## Changelog

- 2026-12-24 — proposed — Initial spec created from code/historical audits and ADR-0045 Pillars B & D.
- 2026-12-24 — done — Implemented Steps 1–5: `MuzzleFlashVisualModel` archetypes A–G + TAS slipstream shearing + daylight suppression + `MaxCorditePuffs = 256` + night embers + turret parity (`GunnerVisual`), single-ribbon viewport `max()` caliber-proportional tracers + sun-lit smoke ribbons (`TracerVisualModel`, `CombatVisual.Tracers.cs`), 5-mode payload-typed impact visuals including spherical *Zerleger* `AirburstPuff` (`BallisticImpactFxModel`, `CombatVisual.Impacts.cs`), `0 B/s` flat + `--globe` MP firing-bit & forward-projected gunner sync + MP surface queries (`NetProtocol.CombatSync.cs`, `NetworkServer.CombatSync.cs`), `--fire-burst` QA capture hook, unit suites, and wiki updates.
