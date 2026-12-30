# 0160 — Damage multiplayer sync, OBB blasts, visuals, cockpit, audio, AI & fleet rollout

**Status:** done
**Updated:** 2026-12-30
**Area:** net, combat, rendering, audio, ui, ai, aircraft data

> **Related:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 5,
> [Research Archive](../research/combat-damage-flight-and-fire.md),
> [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md),
> [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md),
> [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md),
> [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md);
> extends [Spec 0034](0034-combat-simulation-and-structural-damage.md), [Spec 0071](0071-advanced-damage-and-friendly-fire.md), and [Spec 0137](0137-online-multiplayer-smoothness-and-reconciliation.md).

## Goal

Close every end-to-end synchronization, blast-resolution, visual, cockpit/HUD, audio, AI, and fleet-data gap for [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md): replicate extended damage state compactly off ENet Channel 0 within `<= 1.5 KB/s` in 64-player combat, eliminate reconciliation double-stepping, route bomb/rocket and AAA flak bursts through real 32-part OBB hitboxes, deliver physically accurate plumes, windscreen oil splatter, cockpit smoke, 3D instrument failures, unlatched audio, damage-aware AI, and validated archetype data across all `47` flyable aircraft.

## Current state

Forensic audit of `main` (`47` flyable aircraft) confirmed concrete gaps across all five integration surfaces:

- **Multiplayer wire & reconciliation gaps:**
  - `NetProtocol.TypeAirframeDamage = 29` (`src/IronSkies.FlightModel/Net/NetProtocol.cs:255`, `44 B`, `<= 45 B` ADR-0020 cap; `1,801 / 1,801` file-size baseline) omits `JammedDeflection[]`, leak/wear rates, continuous fire intensities (`ApplyWireState` hardcodes remote fire to `0.65`), spar thermal/fatigue, tank fractions, dead cylinders, windscreen oil, and extinguisher charges.
  - `AirframeDamageState.TickSystems` (`AirframeDamageState.cs:469-476`) drains `_engineCoolant`/`_engineOil` without incrementing `_revision`, so `NetworkServer.cs:1556` never re-broadcasts dropping fluid nibbles until an unrelated event bumps `_revision`.
  - `NetworkServer.cs:1553-1571` broadcasts `TypeAirframeDamage` to *all* peers on ENet Channel 0 with zero relevance culling and zero per-tick coalescing (Channel 0 HoL risk under 64-player combat).
  - `MultiplayerMain.Reconciliation.cs:229-258` replays `StepLocal` up to `MaxReplaySubStepsPerSnapshot` without snapshotting/restoring `AirframeDamageState`, `IEngineModel` thermal/wear, or `State.FuelKg`, double-stepping leaks, fires, and wear on every snapshot correction.
  - `Controls` / `TypeInputBrakes = 15` (`NetProtocol.cs:221`) has no fuel-selector, per-engine shutoff/feather, or per-engine extinguisher fields; global highest assigned packet ID across `*NetProtocol*.cs` is `55` (`OnlineNetProtocol.Logbook.cs:55`), leaving **`56`** as the exact next free byte.
- **OBB blast bypass:** `StoreSystem.Detonate` (`src/IronSkies.FlightModel/Combat/StoreSystem.cs:1080-1109`) only subtracts scalar `target.Health`; `AaaBatteryModel.cs:869-880` and `game/scripts/World/LivingWorldCatalogs.cs:236-284` use a crude 4-quadrant/8-part picker that always leaks `Engine0` coolant+oil and never punctures fuel tanks or ignites fires.
- **Visuals, cockpit & HUD gaps:** `SpitfireCombatFx.DamagePlumes.cs:252` emits white glycol steam on air-cooled radials and jets; zero windscreen oil splatter (`CanopyWeatherRig` in `SpitfireCockpit.cs:490` only renders rain/ice); `EquipmentFailureFlags.CockpitSmoke` has zero rendering anywhere; no extinguisher discharge plume; `AircraftVisual.DamageFracture.cs:272` loses remote jammed deflections; 3D hero cockpits (`SpitfireCockpit.cs`, `FighterCockpit.cs`, `SpitfireMk14Cockpit.cs`, `TempestCockpit.cs`) never check `EquipmentFailureFlags.Instruments`; `FighterCockpitMotionModel.ComputeBf109Pressures` (`:118-151`) fakes oil pressure from RPM/`oilC` instead of `EngineOilPressurePsiAt(0)`; `HudEnginePanel.cs:1009-1070` and `CockpitPanel.cs:110-245` lack `CockpitSmoke`, `Wounded`, flutter/overstress, per-engine fault ID, tank selector, and extinguisher cues.
- **Audio gaps (`EngineAudio.cs:486-684`):** `:565` checks `sim.Damage.EngineSeized` instead of `sim.EngineFailedAt(0)`, so thermal self-seizure produces no seizure audio; fire audio reads latched `sim.Damage.Fire`; sputtering ignores `ThermalWear`/`OilPressurePsi`; no structural snap, cable snap, flutter buzz, or extinguisher hiss DSP.
- **AI & fleet data gaps:** `PursuitPilot.cs` and `BomberPilot.cs` are 100% damage-blind; `LearnedPilot.cs`/`TacticalIntentLayer.cs:188` only inspect `EngineIntegrityAt(0)` and hold fixed `0.85` throttle / `0.5` radiator in `RtbDamaged`, seizing wounded engines. `0/47` `damage.json` files declare armor/HP/self-sealing overrides, `27/47` `aircraft.json` omit `fuelTanks[]`, and `10/47` misclassify liquid vs air cooling.

## Requirements and constraints

- **Wire compatibility & budget:** Keep `TypeAirframeDamage = 29` (`44 B <= 45 B`) and `NetProtocol.cs` (`1,801 / 1,801`) byte-identical. New `TypeAirframeDamageExt = 56` must stay `<= 28 B`, move off ENet Channel 0 HoL, and hold combined damage traffic to **`<= 1.5 KB/s` per client in 64-player combat**.
- **Zero-alloc & determinism ([ADR-0007](../adr/0007-csharp-runtime.md)):** `0 B/tick` in simulation, reconciliation snapshots, OBB blast resolution, AI policies, and ENet encode/decode (`Span<byte>`). `0 B/frame` in HUD/cockpit/plume/audio update loops; stay within Spec `0094` `<= 300 B/frame` allocation gate.
- **Licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** C# code and Python tools are MIT (`LICENSE`); any new/edited shaders (`canopy_oil.gdshaderinc` / `canopy_rain.gdshaderinc`, `cockpit_smoke` shader, `spitfire_condensation.gdshader`) are Protected project-original assets (`LICENSE-ASSETS.md`, registered in `docs/assets-and-licensing.md`, passing `tools/check_licenses.py`).
- **File-size caps:** Keep baselined files within `tools/file_size_baseline.json` (`NetProtocol.cs <= 1,801`, `NetworkServer.cs <= 1,626`, `SpitfireCockpit.cs <= 1,451`, `SpitfireCombatFx.cs <= 1,483`) using standalone protocol classes and partial modules (`<= 1,200` lines each).
- **Archetype-driven data (IL-2 BoX lesson):** Parameterize all `47` aircraft via clean archetype defaults + compact JSON overrides — never hand-author bespoke per-aircraft plumbing graphs.

## Design

### 1. Multiplayer sync (`DamageExtNetProtocol.cs`), off-Ch0 routing & snapshot-safe reconciliation

- **Standalone `src/IronSkies.FlightModel/Net/DamageExtNetProtocol.cs` (`0 B` `Span<byte>` encode/decode):**
  - **`TypeAirframeDamageExt = 56` (`<= 28 B` worst-case, dirty-flagged variable sections; `10–18 B` typical):**

| Section | Mask Bit | Size | Packed Fields (`0 B` `Span<byte>` encode/decode) |
| --- | --- | ---: | --- |
| Header | always | `4 B` | `[0]=56`, `[1]=PlayerId (1..127)`, `[2]=RevLo`, `[3]=SectionMask (bits 0..4)` |
| Jammed controls | bit `0` | `5 B` | 7 movable surfaces (`AilL/R, ElevL/R, Rud, FlapL/R`) × signed 5-bit `[-15..+15]` (`~2°` step) + 5-bit trim-tab/cable-redundancy flags |
| Wear & leaks | bit `1` | `6 B` | 4 engines × `1 B` (`4-bit ThermalWear` + `2-bit CoolantLeakTier` + `2-bit OilLeakTier`) + 3 × `4-bit TankLeakAreaCm2` (`0..18 cm²`) + `4-bit WindscreenOil` |
| Fire & agent | bit `2` | `6 B` | 7 fire slots (4 eng + 3 zones) × (`2-bit FireClass` + `4-bit Intensity`) + `4-bit ExtinguisherDischargingMask` + `2-bit FirewallBreached/CookOff` |
| Spar & cabin | bit `3` | `3 B` | `4-bit` L/R `SparTempC` (`100..450 °C`), `4-bit` L/R `WingFatigue` (`0..0.65`), `4-bit FlutterFatigue` + `4-bit CockpitSmoke/Heat` |
| Tanks, cyls, ext | bit `4` | `4 B` | 3 × `4-bit TankFuelFraction`, 4 × `3-bit DeadCylinders`, 4 × `2-bit ExtinguisherCharges` (`0..3`) |
| **Worst-case total** | `0x1F` | **`28 B`** | Strictly within `<= 28 B` ceiling (`<= 1.5 KB/s` combined in 64-player combat) |

  - **`TypeInputSystems = 57` (`10 B`, client -> server on change / input cadence):** `[0]=57`, `[1..4]=Sequence (uint32)`, `[5]=FuelTankSelector (4-bit) | Crossfeed (1-bit) | BoostPumpMask (3-bit)`, `[6]=EngineFuelShutoffMask (4-bit) | EngineFeatherMask (4-bit)`, `[7]=EngineExtinguishMask (4-bit) | Reserved (4-bit)`, `[8..9]=Flags/CRC`. Leaves `TypeInputBrakes = 15` unchanged and records cleanly in `ReplayData`.
- **Off-Channel-0 routing, relevance culling & bandwidth budget (`game/scripts/Net/NetworkServer.DamageSync.cs`):**
  - Move `TypeAirframeDamage = 29` (`44 B`) off Channel 0 onto **Channel 2 reliable** (discrete detach/mask/fluid-nibble transitions, coalesced `<= 1` packet/source/tick, interest-culled to `<= 15 km` with full catch-up on join or entering interest radius).
  - Send `TypeAirframeDamageExt = 56` on **Channel 1 unreliable** (latest-wins dirty-flagged: `self` up to `4 Hz`, `< 3 km` `2 Hz`, `3–8 km` `1 Hz`, `> 8 km` `0 Hz`). For 12 actively damaged aircraft within `8 km` in a 64-player battle, steady bandwidth is `~0.6–1.0 KB/s` (`< 1.5 KB/s` peak), with `0 B/s` damage traffic on Channel 0.
  - **Fluid-drain dirty tracking:** `AirframeDamageState.TickSystems` (`AirframeDamageState.cs:469-476`) caches the packed 4-bit coolant/oil nibble per engine and bumps `_revision` / sets the Section `1` dirty bit whenever a nibble decrements.
- **Snapshot-safe reconciliation (`MultiplayerMain.Reconciliation.cs:229-258`):** Add preallocated zero-alloc `AirframeAndPropulsionSnapshot` (`Capture`/`Restore` on `AirframeDamageState`, each `IEngineModel` thermal/oil/coolant/wear state, and `State.FuelKg`/per-tank fractions) wrapping `ApplyPredictedReplayWithSmoothing` so replaying unacknowledged ticks advances kinematics cleanly with **zero** double-stepping of leaks, fires, or thermal wear.

### 2. OBB blast & flak integration

- Add engine-free `BallisticHitResolver.ApplyBlastShrapnel(AirframeHitboxLayout, AirframeDamageState, Vec3 blastPosBody, double explosiveMassKg, double distanceM, double radiusM, ref DeterministicRandom rng)` casting directional blast pressure and deterministic fragment rays into the aircraft's real 32-part OBB volumes (including newly added radiator, oil-cooler, prop, gear, and tank volumes from [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md)).
- Wire both `StoreSystem.Detonate` (`StoreSystem.cs:1080-1109`) and `AaaBatteryModel.cs:869-880` / `LivingWorldCatalogs.cs:236-284` into `ApplyBlastShrapnel`, respecting `CoolingType` (no coolant leak on air-cooled/jet hits), puncturing exposed wing/fuselage tanks, and igniting fires via [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md). Legacy scalar-only targets (buildings, non-OBB props) preserve their existing `Health` falloff.

### 3. Visuals, 3D cockpits, HUD & procedural audio

- **Plumes & remote articulation (`SpitfireCombatFx.DamagePlumes.cs`, `AircraftVisual.DamageFracture.cs`):** Gate white glycol steam strictly on `CoolingType.Liquid`; emit pressurized dark oil mist, `kind == 4` fuel-leak mist, and `CO2`/Graviner white extinguisher puffs (`ExtinguisherDischargingMask`); drive remote fire tongues from quantized continuous `FireIntensity` (removing `0.65` binary fallback) and pass replicated `JammedDeflection[]` into `ApplyRemoteDetachedAndSurfaceOverrides`.
- **Windscreen oil splatter & cockpit smoke (ADR-0015 Protected):** Extend `canopy_rain.gdshaderinc` (or add `canopy_oil.gdshaderinc`) with dark translucent amber-black viscous oil streaks driven by `AirframeDamageState.WindscreenOil` through `CanopyWeatherRig`; render `EquipmentFailureFlags.CockpitSmoke` interior haze + subtle sting/vignette in cockpit view when `CockpitTempC`/`CockpitSmoke` is active (zero effect in chase view or when clear).
- **3D hero cockpits & HUD:** Gate 3D gauge needle updates across `SpitfireCockpit.cs`, `FighterCockpit.cs`, `SpitfireMk14Cockpit.cs`, and `TempestCockpit.cs` on `(af.EquipmentFailures & EquipmentFailureFlags.Instruments) == 0` (freezing/dropping needles cleanly on `INST FAIL`); replace faked Bf 109 oil pressure in `FighterCockpitMotionModel.ComputeBf109Pressures` (`:118-151`) with real `sim.EngineOilPressurePsiAt(0) * 0.070307` (`kg/cm²`); expand `HudEnginePanel.cs` / `CockpitPanel.cs` tags for `SMOKE`, `WOUNDED`, `FLUTTER`/`OVERSTRESS`, per-engine `ENG 1..4` fault IDs, active fuel tank, and remaining extinguisher bottles (`EXT 2/2`), with `FIRE` lamp unlatched via [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md).
- **Audio (`EngineAudio.cs:486-684`, `SpitfireSoundscapeSynth.cs`):** Fix `:565` to check `sim.EngineFailedAt(0)` (and `anySeized` across `0..EngineCount-1`), feed fire crackle/roar from unlatched `MaxFireIntensity()`, drive misfire/knock from `EngineThermalWearAt(i)` & low `EngineOilPressurePsiAt(i)`, and synthesize zero-alloc procedural DSP cues for structural spar snap/detachment, control-cable snap, aeroelastic flutter buzz, and extinguisher hiss.

### 4. Damage-aware AI & fleet-wide 47-aircraft data rollout

- **Damage-aware AI (`PursuitPilot.cs`, `BomberPilot.cs`, `LearnedPilot.cs`, `TacticalIntentLayer.cs`, `PolicyObservationBuilder.cs`):** All AI pilots act strictly through `Controls` (Spec `0036` invariant). Add deterministic damage-response policies: throttle back (`0.35–0.55`) and open radiator/cowl flaps (`1.0`) when coolant/oil leaks or temps climb (fixing `TacticalIntentLayer.cs:188` fixed `0.85`/`0.5`), cut fuel + feather failed/burning nacelles on multi-engine aircraft, trigger finite extinguishers when fitted, cap commanded G and IAS below damaged `n_ult,eff` / `V_f`, monitor all engines `0..EngineCount-1` and active fires/jams for `RtbDamaged`, and bail out when unrecoverable or cockpit breached.
- **47-aircraft archetype data rollout & automated CI gate (`tools/check_damage_data.py`):** Populate `aircraft.json` + `damage.json` across all `47` flyable aircraft (`game/assets/aircraft/*/`) from the 7 structural/propulsion archetypes in [research §3.3 & §4](../research/combat-damage-flight-and-fire.md) + historical overrides, and add `tools/check_damage_data.py` + `tests/python/test_damage_data.py` wired into `tools/run_gates.sh` enforcing:
  1. `47/47` explicit `coolingType` with zero misclassified radials or Sabres and valid `propGovernorType`.
  2. `47/47` `fuelTanks[]` (`"arm"`, `"capacityKg"`, optional `"initialKg"`) with `sum(initialKg ?? capacityKg) == fuelMassKg ± 0.1 kg` and zero phantom wing-tank hitboxes on fuselage-only fighters.
  3. `47/47` `structuralArchetype`, armor/HP/self-sealing fields, and required `Propeller*`/`Gear*`/cooler hitbox presence.
  4. `47/47` historical `extinguisherType`/`extinguisherCharges` bounds (`0` on single-engine fighters without bottles; `1–2` on bombers/Mosquito/Ar 234) and `hasUllageInerting` flags.
  5. Finite non-negative aero decomposition ratios (`cmaWingBody`, `cnbFuselage`) and valid ADR-0015 shader registrations.

## Plan

1. [x] Create standalone `src/IronSkies.FlightModel/Net/DamageExtNetProtocol.cs` (`TypeAirframeDamageExt = 56 <= 28 B`, `TypeInputSystems = 57 = 10 B`), add quantized fluid-nibble dirty tracking in `AirframeDamageState.TickSystems`, and add unit tests (`DamageExtNetProtocolTests.cs`) verifying round-trip quantization, size bounds, and `0 B` encode/decode.
2. [x] Move `TypeAirframeDamage` (Ch2 reliable) and `TypeAirframeDamageExt` (Ch1 unreliable) off Channel 0 with relevance culling & per-tick coalescing (`NetworkServer.DamageSync.cs`, `NetworkClient.cs`, `MultiplayerMain.Network.cs`), wire `TypeInputSystems` + `ReplayData` systems recording, and add preallocated snapshot/restore around `MultiplayerMain.Reconciliation.cs:229-258` with a reconciliation non-double-step test.
3. [x] Add `BallisticHitResolver.ApplyBlastShrapnel` and wire `StoreSystem.Detonate` (`StoreSystem.cs:1080-1109`), `AaaBatteryModel.cs:869-880`, and `LivingWorldCatalogs.cs:236-284` into directional OBB blast/fragment resolution with unit tests.
4. [x] Fix cooling-type plumes (`SpitfireCombatFx.DamagePlumes.cs:252`), add extinguisher discharge plumes and remote jammed deflection / continuous fire sync, author ADR-0015 Protected windscreen oil splatter and `CockpitSmoke` interior haze (registering in `docs/assets-and-licensing.md`), wire `Instruments` failure into all 3D hero cockpits and real `EngineOilPressurePsiAt(0)` into `FighterCockpitMotionModel.cs`, expand HUD/cockpit warnings, and fix `EngineAudio.cs:565` + new structural/cable/flutter/extinguisher DSP.
5. [x] Upgrade `PursuitPilot.cs`, `BomberPilot.cs`, `TacticalIntentLayer.cs`, `LearnedPilot.cs`, and `PolicyObservationBuilder.cs` for damage-aware throttle/radiator/feather/extinguisher/G-cap/RTB/bailout behavior without regressing existing `LearnedPilot` arena gates.
6. [x] Roll out archetype-driven `aircraft.json` + `damage.json` across all `47` flyable aircraft, add `tools/check_damage_data.py` + `tests/python/test_damage_data.py` to `tools/run_gates.sh`, run headless MP smoke/soak tests (`net_smoke_test.sh`, `net_wreck_test.sh`, 64-client bandwidth bench) and `--damage-showcase-dir` GPU QA captures.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_damage_data.py
python3 -m unittest tests/python/test_damage_data.py -v
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
python3 tools/check_takeoffs.py
./tools/net_smoke_test.sh 7801
./tools/net_wreck_test.sh 7802 --globe
./tools/run_gates.sh
```

Quantitative pass thresholds:
- **Wire & bandwidth:** `TypeAirframeDamage == 44 B` unchanged; `TypeAirframeDamageExt <= 28 B` worst-case; `0` damage packets on Channel 0; 64-player combat soak measures combined damage bandwidth **`<= 1.5 KB/s` per client**; fluid-drain nibble sync arrives on remote client within `<= 2 s` of each `1/15` drop.
- **Reconciliation parity:** 50 consecutive snapshot corrections during active coolant/oil/fuel leak and fire produce `< 0.5%` cumulative fluid/wear drift vs authoritative server (zero replay double-stepping, `0 B` heap alloc).
- **OBB blast & flak:** Bomb proximity detonation and AAA flak bursts damage aspect-facing OBB parts, puncture exposed tanks, ignite fires, and produce `0` glycol leaks on air-cooled radials (`fw190-a8`, `b17g`).
- **Visuals, cockpit & audio:** `fw190-a8` and `ar234-b2` emit zero white glycol steam; nose oil leak progressively coats windscreen in cockpit view; `CockpitSmoke` renders visible interior haze; `INST FAIL` freezes 3D needles in Spitfire/Bf 109/Fw 190/Tempest; `FighterCockpitMotionModel` drops oil pressure to `0 kg/cm²` on oil exhaustion; Spitfire thermal self-seizure triggers seizure audio; steady render allocation stays `<= 300 B/frame`.
- **AI & 47-aircraft gate:** Damaged `PursuitPilot`, `BomberPilot`, and `LearnedPilot` throttle back/open radiators (surviving `>= 2×` longer than full-throttle baseline), feather burning multi-engine nacelles, and trigger onboard extinguishers; `tools/check_damage_data.py` reports `47/47 PASS, 0 errors`.

## Risks and decisions

- Architectural trade-offs and wire-protocol choices are recorded in [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) and [research §1.7, §2.2–§2.3 & §5](../research/combat-damage-flight-and-fire.md).
- **Channel migration safety:** Moving `TypeAirframeDamage = 29` from Channel 0 to Channel 2 reliable requires updating both `NetworkServer` send and `NetworkClient` receive/version checks together in one atomic PR; packet byte `56` (`TypeAirframeDamageExt`) and byte `57` (`TypeInputSystems`) avoid all existing IDs `1..55`.
- **`LearnedPilot` observation compatibility:** Preserve the existing 40-dim `ISPN` v1 `.ispn` tensor layout (`fighter_*.ispn`) by handling engine-cooling/feather/extinguisher/G-cap mitigations in `TacticalIntentLayer` / `LearnedPilot` deterministic safety wrapper until a dedicated RL retrain bumps policy format.

## Remaining work

None — all 6 steps and every [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 1–5 acceptance criterion (`Specs 0156–0160`) are implemented and verified.

## Changelog

- 2026-12-30 — Proposed as Pillar 5 of [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md).
- 2026-12-30 — Implemented and integrated all 6 steps (`feature/0160-damage-mp-blasts-vfx-audio-ai`): `DamageExtNetProtocol` (`TypeAirframeDamageExt = 56 <= 28 B`, `TypeInputSystems = 57 = 10 B`, off-Ch0 Ch2/Ch1 `DamageSyncScheduler` `1,441.8 B/s <= 1.5 KB/s` in 64-player soak, `0` Ch0 damage packets, `0.000 s` fluid-nibble sync latency, `AirframeAndPropulsionSnapshot` `< 0.5%` reconciliation drift across 50 replays, `ReplayData` v9, and MP `FlightAction.Feather` wiring), `BallisticHitResolver.ApplyBlastShrapnel` across `StoreSystem`/`AaaBatteryModel`/`LivingWorldCatalogs`, cooling-correct plumes & remote `SpitfireCombatFx.UpdateRemoteDamagePlumes` / `ApplyRemoteDetachedAndSurfaceOverrides` / `ExtRevision` sync, ADR-0015 `canopy_oil.gdshaderinc` + `cockpit_smoke.gdshader`, 3D cockpit `Instruments` freeze & live `FighterCockpitMotionModel` oil pressure, zero-alloc HUD/CockpitPanel tags & `EngineAudio` seizure/fire/snap/cable/flutter/extinguisher DSP, `AiDamageResponse` (`4.77x–4.94x` radiator-breach survival, multi-engine fire drills, G/flutter capping, `0 B` alloc), `47/47` `tools/check_damage_data.py` CI gate, `5,213 / 5,213` unit tests, `48/48` takeoffs, `net_smoke_test.sh` + `net_wreck_test.sh --globe`, and `5/5` `--damage-showcase-dir` GPU QA captures (`6/6` runtime assertions PASS, `0` shader errors).
