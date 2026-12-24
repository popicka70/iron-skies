# ADR-0045: Realistic weapon fire visualization, fleet placement and caliber-separated ballistics

- **Status:** Accepted (extends [ADR-0019](0019-weapons-ballistics-and-payloads.md), [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md), and [ADR-0038](0038-realistic-friendly-fire-and-advanced-damage.md); preserves [ADR-0002](0002-flight-model.md), [ADR-0004](0004-networking.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0014](0014-round-earth-world.md), and [ADR-0015](0015-open-code-protected-assets.md))
- **Date:** 2026-12-24
- **Area:** combat, flight-model, rendering, aircraft data, net, tools
- **Related:** [ADR-0019](0019-weapons-ballistics-and-payloads.md),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
  [ADR-0038](0038-realistic-friendly-fire-and-advanced-damage.md),
  [weapon fire & ballistics research](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md),
  [spec 0091](../specs/0091-fleet-gun-placement-audit-and-alignment.md),
  [spec 0092](../specs/0092-ballistics-ammunition-belts-and-impact-fidelity.md),
  [spec 0093](../specs/0093-daylight-muzzle-flash-and-caliber-tracers.md)

## Context

[ADR-0019](0019-weapons-ballistics-and-payloads.md), [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
and [ADR-0038](0038-realistic-friendly-fire-and-advanced-damage.md) established quadratic projectile drag,
`ammunition.json` belts, and a pooled combat-FX pipeline. A forensic audit across all **33 aircraft**
(`117` fixed forward weapon slots, `45` defensive gunner mounts / `73` barrels), shaders, simulation
code, and primary WW2 ordnance tables revealed four systemic realism and correctness failures:

1. **Widespread gun & turret misplacement (`27 / 33` aircraft defective):** Legacy `aircraft.json`
   and `gunners.json` coordinates drift `0.15–5.26 m` from the `*_lod0.glb` barrels/ports/turrets
   (including inverted Body `Z` signs on `4` fighters, swapped upper/lower or inboard/outboard bays
   on `bf110-g4`, `p38j`, and `spitfire-mk9`, `b17g` radio turret firing forward through the cockpit,
   and unsynchronized wing guns inside the propeller arc on `p51d-25` and `spitfire-mk14`). In C#,
   `SpitfireCombatFx.MaxMuzzleNodes = 8` silently drops slots `8–11` on 12-gun `hurricane-mk2b`,
   `SpitfireCombatFxModel` hardcodes a divergent 6-port override for `spitfire-mk9`, and
   `GunnerSystem`/`GunnerVisual` offset multi-barrel shots along fixed aircraft Body `+Y` at the
   turret pivot without barrel-length projection or `b24j` `BallTurretLift` tracking.
2. **Unrealistic daylight fireball muzzle flashes:** Fixed-gun flashes persist `50–78 ms` with a
   concave `pow(norm, 0.45)` decay (`67–100 %` continuous blowtorch duty cycle at WW2 ROF), stretch
   `0.93–1.92 m` at fixed HDR `(2.35, 2.15, 1.45)` with zero daylight suppression and zero slipstream
   shearing, and fire an active `0.65`-energy `OmniLight3D` at noon. Bomber turrets display a static
   `1.2 m` additive disc for `60 ms` with zero decay, caliber scaling, or smoke.
3. **Ballistics, belt, and impact-signature gaps:** `0 / 33` aircraft configure wing-gun convergence
   (and `WeaponSystem`'s harmonization solver uses a vacuum drop formula); `GunnerSystem` runs in a
   vacuum with zero wind, ignores `ammunition.json` tracer colors/burnout/*Zerleger*, and hardcodes
   `12.7 mm` non-explosive impacts; replay playback (`Main.ResetFlight.cs`) omits `ammoCatalogue`;
   gun dispersion varies `4–6×` inconsistently across Axis vs Allied data; `WeaponSystem.RecordImpact`
   ignores actual cartridge payload (so `20 mm AP-T` and `30 mm APCR` detonate like HE while
   `13/15 mm HEI-T` and `I`/`API` rounds emit no flash); and *Zerleger* mid-air self-destructs render
   as upright `10–15 m` vertical dirt fountains in mid-air (`BallisticImpactFxModel`).
4. **Caliber-blind tracers & multiplayer FX parity:** `tracer_streak.gdshader` **adds** a
   caliber-blind, viewport-blind `px_expand = clamp(dist * 0.0038, 0.04, 1.15)` to both sides rather
   than performing ADR-0021's `max()` screen-space clamp, making `7.7 mm` tracers `90–96 %` as wide
   as `30 mm` shells (`~8 px` at `100 m`) and longer (`20.9 m` vs `15.0 m` on `MK 108`), while
   double-applying `night_boost`. Flat multiplayer renders zero remote fixed-gun tracers/flashes,
   globe multiplayer replicates arbitrary every-5th rounds without caliber/color/age, and
   `MultiplayerMain` omits `SetSurfaceQueries` so MP water hits render as dirt.

## Decision

Adopt a four-pillar weapon-fire architecture spanning data validation, daylight/night muzzle-flash
physics, caliber-separated ballistics & payload-typed impacts, and caliber-proportional multi-color
tracers with SP/MP parity.

### Pillar A — Single-source geometry-verified fleet gun & turret placement

1. **Single source of truth in data (`aircraft.json` + `gunners.json`):** Every fixed muzzle offset
   and defensive turret pivot/barrel layout across all 33 aircraft is authored directly from
   measured `*_lod0.glb` geometry in Sim Body frame `(X_fwd, Y_right, Z_down)`. Retire the divergent
   hardcoded `SpitfireCombatFxModel` 6-port override so simulation ballistics, recoil, muzzle flashes,
   shell chutes, and tracers share one canonical coordinate source per gun slot.
2. **16-gun muzzle capacity & turret-local multi-barrel kinematics:**
   - Raise `SpitfireCombatFx.MaxMuzzleNodes` from `8` to `>= 16` (supporting 12-gun `hurricane-mk2b`
     and future heavy batteries with `0 B/frame` steady-state allocations).
   - Extend `gunners.json` with optional per-mount `barrelLengthM` and `barrelLateralOffsetsM[]`
     (supporting non-uniform quad-turret spacing such as `halifax-b3` `±0.30/±0.37 m` and
     `lancaster-b1` `±0.18/±0.30 m`). Both `GunnerSystem` projectile spawns and `GunnerVisual`
     muzzle FX compute barrel tips by projecting `barrelLengthM * curDirBody` plus lateral offsets
     **perpendicular to `curDirBody`** (never fixed along aircraft Body `+Y`).
   - Synchronize `GunnerVisual` vertical offset on retractable turrets (`b24j` `BallTurretLift`), and
     correct invalid firing arcs (`b17g` radio `[120, 240]` aft; `he111-h16` and `ju88-a4` dorsal/ventral
     rearward arcs).
3. **Propeller-arc clearance & automated CI placement gate:**
   - Unsynchronized wing guns (`p51d-25` inner `.50 M2`, `spitfire-mk14` inboard `.50 M2`) must
     clear the propeller disc radius (`|Y| > R_prop` + margin) in both Blender/GLB geometry and
     `aircraft.json` (or carry an explicit historical synchronized flag for true prop-arc mounts such
     as `fw190-a8/d9` inner wing-root `MG 151/20`s and cowl guns).
   - Add `tools/check_gun_placement.py` as an automated Python gate verifying every `aircraft.json`
     muzzle and `gunners.json` pivot against `*_lod0.glb` hull/wing bounds, Body `Z` sign conventions,
     firing-arc sanity, and unsynchronized propeller-arc clearance.

### Pillar B — Physics-based airflow-sheared daylight-suppressed muzzle flash & cordite puff

1. **Seven physical mount archetypes (A–G):** Classify every fixed and defensive weapon mount into
   one of seven physical archetypes — **(A)** Recessed wing/nose port, **(B)** Protruding wing
   cannon, **(C)** Synchronized cowl/wing-root, **(D)** Prop-hub *Motorkanone*, **(E)** Exposed nose
   or cheek battery, **(F)** Open/glazed bomber turret, and **(G)** Night-fighter flash hider
   (*Mündungsfeuerdämpfer*) — encoding daylight/night flash scales, plume length caps, cordite smoke
   weight, and bounce-light coupling. `MuzzleFlashVisualModel` derives the archetype
   deterministically from weapon/turret metadata (`MuzzleOffsetBody`, `Synchronized`, `CaliberMm`,
   turret flag, night *Glimmspur* belt), with an optional `muzzleArchetype` schema override in
   `WeaponDefinition` / `GunnerDefinition` so fleet JSON files need no redundant archetype tags.
2. **Slipstream TAS quenching & photopic ambient attenuation:**
   - Normalize slipstream airspeed $s = \text{clamp}(V_{\text{TAS}} / 150.0,\; 0.0,\; 1.4)$, scaling
     forward flash reach by $(1.0 - 0.55\,s)$ and shearing flame skirts and cordite smoke aft along
     $-\mathbf{v}_{\text{air,local}}$ (including crossflow shearing on broadside bomber turrets).
   - Scale flash visibility and duration smoothly by scene photopic/scotopic lighting (`night_factor`
     derived from sun elevation / ambient exposure):
     - **Bright daylight (`sun > +12°`):** near-invisible `<= 1` frame (`~16 ms`) steep-decay lip
       glint (`0.04–0.12` on recessed ports, `0.15–0.30` on exposed/heavy barrels), **`0.0`
       `OmniLight3D` bounce energy**, and a **prominent aft-swept grey-white cordite smoke puff** as
       the primary visual cue.
     - **Dusk / night (`sun < -4°`):** compact slipstream-sheared flash (`20–32 ms`, `0.18–0.70 m`
       max — muted `0.28–0.35×` deep amber on Archetype G flash hiders), warm `2,400–2,800 K` pulsed
       `OmniLight3D` cowling/cockpit/wing bounce light, and trailing incandescent powder embers.
3. **Turret FX parity:** Upgrade `GunnerVisual` to share the same daylight/night attenuation,
   caliber scaling, per-barrel tip anchoring, crossflow-sheared cordite smoke puffs, and decay curve
   as fixed weapons (retiring the static `1.2 m / 60 ms` additive disc).

### Pillar C — Historically authentic belts, dark non-tracers, caliber-separated ballistics & payload-typed impacts

1. **Calibrated `ammunition.json` & historical belt mixes:**
   - Correct historical muzzle/drag/burnout/color parameters: `.303` aircraft `V0 = 745 m/s` on
     `spitfire-mk2a`/`hurricane-mk2b`; `30 mm MK 108` `k_d = 0.00150 m²/kg`; `50-m20-apit` burnout
     `2.15 s` with `0.060 s` dim ignition; `50-m21-headlight` high-brilliance crimson-red
     (`red_headlight`); `lw-mg131-mix` and `lw-mg151-15` reduced from `100 %`/`67 %` tracer ratios to
     historical `1/3` belts containing non-tracer HEI/API/AP; new `usaaf-20mm-anm2` belt for `p38j`
     and `lw-mk108-night-glimmspur` belt for `bf110-g4`.
   - Non-tracer rounds (`Ball`, `AP`, `I`, `API`, `SAPI`, `HE`, `HEI`, standard `Minengeschoss`)
     remain **strictly invisible in flight** across both fixed weapons and defensive turrets,
     revealing themselves exclusively via terminal impacts.
2. **Drag-compensated convergence, `GunnerSystem` ballistic parity, replay & dispersion:**
   - Populate historical wing-gun `convergenceDistanceM` (`250–300 m`) across wing-armed fighters and
     replace `WeaponSystem`'s vacuum drop estimate with a deterministic drag-compensated
     harmonization solver evaluated once at construction (`0 B` in `Step`).
   - Bring `GunnerSystem` to full ballistic parity with `WeaponSystem`: quadratic ISA-density drag
     ($k_d$ from `ammunition.json`), deterministic wind, per-round belt tracer color / ignition delay /
     burnout / *Zerleger* self-destruct, and drag-aware AI lead compensation.
   - Pass `AmmoCatalog.Catalogue` into replay `AircraftSimulator` construction (`Main.ResetFlight.cs`)
     so live flight and replay trajectories are bit-identical.
   - Normalize dispersion semantics (`±1 σ` consistent definition between `WeaponSystem` and
     `GunnerSystem`) and harmonize Axis vs Allied `aircraft.json` dispersion values to historical
     WW2 aircraft-mount spread (`~2.5–6.0 mrad` by mount rigidity/caliber).
3. **Explicit payload-typed `ProjectileImpactEvent`:**
   - Carry `AmmunitionKind`, `Incendiary`, `ExplosiveMassKg`, and `BlastRadiusM` from the actual
     `Projectile` (and `GunnerSystem` round) on `ProjectileImpactEvent`, replacing slot-level
     `caliberMm >= 20.0`.
   - Differentiate five distinct visual impact signatures in `BallisticImpactFxModel`:
     - **AP / Ball / APCR:** crisp metallic spark shower (never an HE fireball on `20 mm AP-T` or
       `30 mm APCR`).
     - **Incendiary (`I`, `API`, `API-T`):** bright white-blue / white-amber hit flash + crisp white
       smoke tuft (*De Wilde* / *M23* / *B-Patrone* visual confirmation).
     - **HE / HEI / SAPI (`13/15/20 mm`):** orange-yellow detonation flash + dark grey-black explosive
       smoke burst on both airframe and ground hits.
     - **30 mm *Minengeschoss*:** high-energy blast flash + large dark blast cloud + debris.
     - ***Zerleger* Airburst (`ProjectileImpactKind.Airburst`):** compact mid-air grey-white cottony
       smoke puff + millisecond flash (eliminating floating ground dirt fountains).

### Pillar D — Caliber-proportional multi-color tracers, multiplayer parity & engineering constraints

1. **True screen-space `max()` clamp & monotonic caliber scaling (`tracer_streak.gdshader`, `tracer_smoke.gdshader`, `TracerVisualModel`):**
   - Replace the broken additive `px_expand` in `tracer_streak.gdshader` and `tracer_smoke.gdshader`
     with a true viewport-normalized floor `max(w_world, px_min * w_clip / VIEWPORT_SIZE.y)` driven
     by per-instance caliber attributes packed into `INSTANCE_CUSTOM` / `COLOR`.
   - Scale all six visual channels monotonically with projectile caliber (`7.7 → 12.7/13 → 15 → 20 →
     23 → 30 → 37 mm`, grounded in tracer pellet area $\propto d_{\text{bore}}^2$): world core width
     (`0.028 → 0.165 m`), `px_min` day/night floor (`0.85/1.05 → 2.55/3.10 px`), HDR emissive
     multiplier (`1.00× → 3.60×`, with `M21 Headlight` at `2.40×` and *Glimmspur* at `0.35×`), halo
     radius, smoke ribbon width (`0.045 → 0.260 m`) and daylight/night smoke lighting, and virtual
     shutter exposure ($\tau_{\text{exp}} \approx 0.015\text{ s}$) so slow `30 mm MK 108` rounds read
     as thick, short glowing comets while `7.7 mm` rounds read as delicate needle streaks.
   - Apply `night_boost` **exactly once** (eliminating double CPU+shader multiplication) and retire
     divergent legacy `spitfire_tracer.gdshader` / `combat_tracer.gdshader` paths for gunners and MP
     so all combat tracers share the single calibrated `tracer_streak.gdshader` pipeline.
   - Adopt authentic national pyrotechnic RGB palettes (USAAF/RAF `.303`/VVS crimson-red; RAF Hispano
     yellow-white; Luftwaffe `MG 17/81` yellow-white, `MG 131`/`MK 108`/`MK 103` amber-orange,
     `MG 151/20` green or yellow-white *L'spur*; night-fighter *Glimmspur* dim ember with `85–100 m`
     dark ignition).
2. **Flat + globe multiplayer parity at `0 B/s` extra bullet packets:**
   - Carry a compact fixed-gun fire state bit on existing player state sync (`0 B/s` per-bullet
     snapshots, fulfilling ADR-0019/ADR-0021) so flat and `--globe` MP clients drive remote
     `SpitfireCombatFx` muzzle flashes, cordite smoke, and deterministic belt-calibrated tracers
     without replicating raw bullet arrays (`GlobeEntities` `i -= 5` hack retired).
   - Upgrade remote defensive-gunner FX to pass mount/belt identity and fire from turret barrel tips
     along aim direction (fixing the backwards `muzzle - dir * 25.0` static segment), and wire
     `_combat.SetSurfaceQueries(...)` in `MultiplayerMain` so MP water impacts render water plumes.
3. **Zero-allocation, file-size ratchet & ADR-0015 licensing boundaries:**
   - **Determinism & `0 B/frame`:** All simulation changes in `src/IronSkies.FlightModel` remain
     engine-free, `DeterministicMath`-only (replacing stray `System.Math.Abs` in `WeaponSystem`),
     and `0 B` steady-state allocation (`--only alloc` `0 B/f` sim/combat/HUD, `0` GCs). Total combat
     VFX GPU cost stays within ADR-0021's `<= 0.40 ms` budget at 1080p High.
   - **File-size compliance (`<= 1,200` lines):** Because `CombatVisual.cs` (`1,561`),
     `SpitfireCombatFx.cs` (`1,769`), `NetProtocol.cs` (`1,833`), and `NetworkServer.cs` (`1,692`)
     sit at `0` headroom in `tools/file_size_baseline.json` (and `GunnerSystem.cs` at `1,129/1,200`),
     all new code is implemented in dedicated `partial class` files or pure-math helper models
     (`<= 1,200` lines each), never growing ratcheted baselines.
   - **ADR-0015 licensing:** All `.gdshader` files (`spitfire_muzzle_flash.gdshader`,
     `tracer_streak.gdshader`, `tracer_smoke.gdshader`, `ballistic_impact_fx.gdshader`) and Blender
     builder scripts remain **Protected project-original art** (`LICENSE-ASSETS.md`); engine-free C#
     simulation code, visual math models, and `tools/check_gun_placement.py` remain **MIT**.

## Alternatives considered

| Option | Why rejected |
| --- | --- |
| Keep hardcoded per-aircraft muzzle overrides in C# (extending `SpitfireCombatFxModel` to 33 types) | Splits simulation ballistics from visual FX, duplicates coordinates across JSON and C#, and already caused `spitfire-mk9` tracer-vs-flash drift. Fixing `aircraft.json`/`gunners.json` + CI gate keeps one source of truth. |
| Tune flash visibility solely by lowering global shader alpha | Makes night flashes too dim while leaving `60–78 ms` static daylight cones un-sheared; coupling mount archetypes (A–G), TAS slipstream shearing, and photopic/scotopic attenuation matches both daytime gun-camera and night-fighter reality. |
| Uniform screen-space `px_min` across all calibers | Collapses `7.7 mm` rifle bullets and `30 mm` cannon shells into visually identical ribbons past `100 m`, destroying immediate tactical readability on mixed-battery aircraft (`bf109-k4`, `spitfire-mk9`, `mosquito-fb6`). |
| Full per-bullet ENet replication for remote caliber/color/smoke parity | Violates ADR-0019/0021 bandwidth budgets and adds jitter; firing-state bits + deterministic `ammunition.json` belt indexing give exact caliber/color/burnout parity at `0 B/s` extra bullet traffic. |
| Keep `GunnerSystem` in vacuum to avoid touching AI lead & gunner goldens | Leaves bomber `.50 M2` rounds retaining `870 m/s` at `800 m` (2× kinetic penetration vs fighters) and breaks tracer burnout/drop consistency across defensive turrets; explicit golden re-pinning is cleaner and honest. |

## Consequences

- **Immediate visual & tactical realism:** Bright daylight firing reads primarily as crisp aft-swept
  cordite smoke puffs with fleeting `<= 1` frame glints; dusk/night bursts illuminate cowlings and
  wings with compact sheared flashes and embers; `7.7 / 12.7 / 15 / 20 / 30 mm` tracers separate
  visibly in both trajectory drop and physical/luminous weight; non-tracers stay dark until distinct
  AP spark, Incendiary flash, HE blast, or mid-air *Zerleger* smoke bursts reveal hits.
- **Fleet accuracy locked by CI:** All 33 aircraft (`190` barrels) align with `*_lod0.glb` geometry
  and stay regression-proof via `tools/check_gun_placement.py`.
- **Expected golden re-pins:** Enabling fleet wing-gun convergence, `.303` `745 m/s` velocity,
  `MK 108` `k_d = 0.00150`, and `GunnerSystem` quadratic drag will intentionally shift combat and
  `--gunner-test` hit trajectories while leaving all `33 / 33` takeoff goldens bit-identical; affected
  combat/gunner goldens are explicitly re-verified and re-pinned in Spec `0092`.
- **Phased delivery:** Execution splits cleanly into three incremental specs — Spec `0091` (fleet
  placement, turret kinematics & CI gate), Spec `0092` (ballistics, belts, convergence, gunner/replay
  parity & payload-typed impacts), and Spec `0093` (daylight/night muzzle flashes, caliber-scaled
  tracers, impact FX & MP parity).
