# ADR-0035: Destructible integrated air defence (AAA, radars, searchlights and fire-control equipment)

- **Status:** Accepted (§1–§5 extended and refined by [ADR-0069](0069-realistic-ww2-aaa-fire-control-and-ballistics.md))
- **Date:** 2026-12-20
- **Area:** combat, ai, world, rendering, audio, net
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic simulation),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0015](0015-open-code-protected-assets.md) (open code, protected art),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md) (ballistics & payloads),
  [ADR-0020](0020-inflight-structural-failure-and-damage-model.md) (32-part structural damage),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md) (tracers & combat visuals),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (airfields & `MissionDate`),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) (dams & bridges),
  [ADR-0031](0031-realistic-ai-tactical-flight-formations.md) (flak-evasion weaving),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md) (flak trains & SPAA),
  [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md) (naval AAA & *Flakschiff*),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (early-warning & Channel 3),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) (defended strategic complexes),
  [Spec 0034](../specs/0034-combat-simulation-and-structural-damage.md) (combat simulation),
  [Spec 0036](../specs/0036-learned-ai-pilots.md) (`CloudLineOfSightQuery`)

## Context

Currently, `FlakAndSearchlightModel` (`game/scripts/FlakAndSearchlightModel.cs`) and `FlakAndSearchlightFx` (`game/scripts/World/FlakAndSearchlightFx.cs`) provide purely cosmetic atmospheric flak bursts and night searchlight beams. There are no ground gun pits, radar stations, optical directors, destructible projector lamps, ballistic fire-control chains, or flak shrapnel lethality — players cannot suppress air defences, knock out radar directors to degrade accuracy, or face genuine AAA risk around airfields, cities, dams, and refineries.

Authentic 1940–1945 air defence requires a degradable **sensor-to-shooter network**: early-warning radars feed sector alerts, fire-control radars and optical directors compute ballistic lead solutions, searchlights illuminate night raiders, and individual pieces of equipment can be suppressed by machine guns or permanently destroyed by cannon, rocket, and bomb strikes.

## Decision

1. **Integrated Battery & Equipment Catalog (`game/assets/combat/aaa_catalog.json`, `aaa_sites.json`):**
   - Implement engine-free `AaaBatteryModel` in `src/IronSkies.FlightModel/Combat/` modeling individually targetable, destructible site units:
     - **Early-warning radars:** `Freya`, `Chain Home`, `Chain Home Low` (`80–200 km` horizon and DEM line-of-sight detection feeding sector alert state and [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) AI scramble/interceptor routing).
     - **Fire-control radars:** `Würzburg` / `Würzburg-Riese`, `SCR-584`, `GL Mk II` (`25–50 km` all-weather, cloud-penetrating, day/night target tracking).
     - **Optical directors & sound locators:** `Kommandogerät 40`, Kerrison Predictor (clear-day backup blocked by darkness or cloud decks via existing `CloudLineOfSightQuery`).
     - **Ground searchlight projectors:** `150 cm Flakscheinwerfer` / allied equivalents — upgrades `FlakAndSearchlightFx` anchors into real destructible emplacements; illuminating a target at night tightens flak dispersion, while strafing or bombing a lamp extinguishes that exact beam.
     - **Heavy timed-fuze AAA:** `8.8 cm Flak 36/37`, `10.5/12.8 cm`, `QF 3.7-in`, `90 mm M1` (`3–10 km` engagement ceiling, bursting shells).
     - **Medium/light automatic AAA:** `2 cm Flak 38` / `Flakvierling`, `3.7 cm`, `Bofors 40 mm`, `Oerlikon 20 mm`, `M45 Quadmount` (`<= 2.5 km` low-altitude envelope, tracer fire). The same unit definitions mount onto [ADR-0033](0033-destructible-ground-vehicles-and-trains.md) flak flatcars/SPAA and [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md) *Flakschiff*/destroyers.
     - **Barrage balloons (optional site units):** tethered cable hazards that can be severed or ignited by gunfire.

2. **Degradable Ballistic Tracking & Authentic Lethality (Zero Aimbot):**
   - Solve target intercepts with a deterministic 3D ballistic lead solver (`double` + `DeterministicMath`) accounting for gravity, wind velocity, shell muzzle velocity, and timed-fuze flight time (`8–18 s` for heavy AAA).
   - Scale burst dispersion strictly from surviving linked sensor quality:
     - **Fire-control radar active** (or night searchlight lock): `σ ≈ 18–35 m`.
     - **Clear-weather optical director only** (radar destroyed or jammed/absent): `σ ≈ 35–55 m`.
     - **Local degraded barrage** (all radars and directors destroyed): `σ ≈ 90–160 m` (predictable fixed-box pattern).
   - Because heavy shells fly for `8–18 s`, aircraft maneuvering during flight time naturally defeats the predicted burst point (coupling directly to [ADR-0031](0031-realistic-ai-tactical-flight-formations.md) `EvadingFlak` weaving).
   - Heavy airburst shrapnel (`<= 45 m` lethal/moderate, `<= 90 m` light fragmentation) and direct light-AAA tracer impacts feed directly into `AirframeDamageState` ([ADR-0020](0020-inflight-structural-failure-and-damage-model.md)) and `BallisticHitResolver` ([ADR-0019](0019-weapons-ballistics-and-payloads.md)), accompanied by directional cockpit shrapnel bangs and brief blast turbulence impulses.

3. **Unit Destructibility & Crew Suppression:**
   - Every gun pit, radar dish/hut, optical director, searchlight projector, and ready-ammo stack carries its own oriented hitbox, HP, revetment blast-shielding factor (reducing shallow fragmentation while leaving direct hits lethal), permanent wreck-mesh swap, and `8–15 s` MG crew-suppression timer.
   - Rifle-calibre and `20 mm` gunfire suppresses exposed crews immediately and destroys unarmoured radar dishes/mesh antennas, directors, projectors, and ready-ammo stacks (triggering minor secondary cook-offs); cannon, rocket, and bomb hits permanently knock out revetted gun mounts.

4. **Historical + Procedural Placement & Strict Performance Budgets:**
   - Author curated historical belts in `game/assets/combat/aaa_sites.json` (Atlantic Wall, Ruhr *Kammhuber* radar/flak belts, Dover/London batteries, [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) major dams, and [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) strategic refineries/depots), filtered dynamically by `MissionDate` ([ADR-0022](0022-continental-multi-runway-airfields.md)).
   - Fill unauthored airfields, rail yards ([ADR-0032](0032-continental-railway-network.md)), and ports with deterministic seeded procedural battery rings (zero hand-placement required across `~1,030` airfields).
   - Run active sensor acquisition and ballistic solvers at `2 Hz` only for sites within `25 km` of live aircraft (`<= 0.4 ms/tick` server CPU budget for `32` active batteries, `0 B/tick` allocations).
   - Author project-original multi-LOD emplacement/radar/projector meshes protected under [ADR-0015](0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`), rendered via `MultiMeshInstance3D` plus the upgraded `FlakAndSearchlightFx` pool (`<= 256` active flak puffs, `<= 0.5 ms` GPU). Retain `--no-aaa` to keep legacy visual-only atmospheric flak/searchlights available for benchmarks or relaxed sorties.

5. **Authoritative Multiplayer Sync (`AaaNetProtocol`):**
   - Keep `NetProtocol.cs`, `DestructionNetProtocol.cs`, and `NetworkServer.cs` untouched at their baseline line caps by introducing standalone `src/IronSkies.FlightModel/Net/AaaNetProtocol.cs`:
     - **`TypeAaaSiteState = 32`** on ENet **Channel 2** (unreliable, revision-acked, `2 bits/unit`: `Intact`, `Suppressed`, `Damaged`, `Destroyed`, `<= 1,100 B/packet`).
     - **`TypeAaaFireEvent = 33`** on ENet **Channel 3** (unreliable, `<= 18 B` per burst/tracer volley) driving synchronized client flak puffs, muzzle flashes, tracers, and audio while the server remains 100% authoritative for aircraft damage.
   - Operate identically in flat UTM and `--globe` WGS84 ([ADR-0014](0014-round-earth-world.md)).

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Visual-only flak with random dice-roll aircraft damage** | Feels unfair, ignores evasive flying and altitude/range physics, and makes attacking guns/radars pointless. |
| **Full raytraced electromagnetic radar & clutter simulation** | High CPU complexity across 4,000 km with minimal gameplay gain over DEM horizon LOS + `CloudLineOfSightQuery` + weather-independent radar flags. |
| **Per-gun Godot `Node3D` / script scene hierarchies** | Breaks engine-free simulation ([ADR-0001](0001-engine-and-language.md)), stalls streaming over defended cities, and balloons draw calls compared with `MultiMeshInstance3D`. |

## Consequences

- Turns ground attack and SEAD (*Flak-Bekämpfung*) into genuine tactical loops: suppress light guns, blind radar directors and searchlights, and weave out of timed-fuze predictions.
- Unifies fixed ground sites, flak trains/SPAA ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)), and naval AAA ([ADR-0034](0034-destructible-maritime-vessels-and-submarines.md)) under one ballistic and damage model.
- Keeps strict CPU (`<= 0.4 ms/tick`), GPU (`<= 0.5 ms`), allocation (`0 B/tick`), and wire (`Channel 2` sparse state + `<= 18 B` fire events) budgets.
- Cleanly defers electronic countermeasures (*Window*/chaff clouds, *Düppel*, airborne radar-homing receivers) to later specs reading `AaaBatteryModel` sensor state.

## Note (2026-12-30): Extended and refined by ADR-0069

[ADR-0069](0069-realistic-ww2-aaa-fire-control-and-ballistics.md) ([Specs 0161–0164](../specs/0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md)) preserves the destructible site/unit catalog, sensor-degradation tactical loop, crew suppression, `TypeAaaSiteState = 32`, and `--no-aaa` opt-out established here while replacing timer-only bursts and light-AAA hitscan rolls with physical 3-DOF ISA/G1 shell flight (`AaaProjectilePool`), mechanical/date-gated VT/*Zerleger* fuzes, Poisson $1/r^2$ OBB fragmentation, noisy-measurement director filters with `t_dead + t_flight` prediction and real turret slew/zenith limits, light-AAA human tracking/range-estimation error + mobile SPAA/train/naval mounts, synchronized `flak_burst.gdshader` visuals (retiring synthetic cosmetic flak), `TypeAaaBallisticEvent = 58`, Soviet PVO/USN catalog entries, procedural airfield rings, and aperiodic bomber flak-evasion AI.
