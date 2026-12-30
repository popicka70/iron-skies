# 0164 — AAA visuals, acoustics, multiplayer parity, Eastern Front/airfield coverage & bomber evasion AI

**Status:** done
**Updated:** 2026-12-30
**Area:** rendering, audio, net, world, ai, combat

> **Related:** [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) Pillar 4,
> [WW2 AAA Fire Control & Ballistics Research](../research/ww2-aaa-fire-control-and-ballistics.md) §1, §2.2, §2.6 & §3.4,
> [ADR-0004](../adr/0004-networking.md), [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md), [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md), [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md),
> [Spec 0065](0065-destructible-integrated-aaa-and-radars.md), [Spec 0067](0067-realistic-ai-tactical-flight-formations.md),
> [Spec 0094](0094-allocation-hunt.md),
> [Spec 0161](0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md),
> [Spec 0162](0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md),
> [Spec 0163](0163-light-aaa-human-tracking-range-error-and-mobile-mounts.md).

## Goal

Close every presentation, audio, networking, theatre-coverage, and AI-evasion gap for [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md): render real muzzle flashes, articulated slewing guns, curving ballistic tracers, and faction-tinted `flak_burst.gdshader` airburst puffs synchronized strictly to physical shell detonation (retiring fake teleporting cosmetic flak); add procedural AAA acoustics; fix server daytime/zero-wind bugs and deliver full multiplayer visual parity within `<= 2.5 KB/s` via `TypeAaaBallisticEvent = 58`; add authentic Soviet PVO / USN naval catalog entries and procedural airfield AAA rings; and upgrade AI bomber formations from a predictable `7 s` sine wave to historical aperiodic WW2 flak evasion.

## Current state

Forensic audit of `main` (`28a4dd226`) shows concrete presentation, network, catalog, and AI defects:

- **Duplicate fake flak & wrong burst visuals (`game/scripts/Main.FrameLoop.cs:813-935`, `Main.LivingWorld.cs:581-597`, `FlakAndSearchlightModel.cs:217-325`):** `FlakAndSearchlightFx` spawns `48` fake cosmetic bursts `55–220 m` around bombers even with zero ground batteries, while real `AaaBatteryModel` airbursts bypass `flak_burst.gdshader` and feed `8 kg TNT / 24 m` ground-bomb explosions into `_detonationFx`.
- **Static gun barrels & crude box tracers (`game/scripts/World/AaaSiteRenderer.cs:177-212,341-428`):** Heavy/light gun meshes stay frozen at static `HeadingDeg` with zero elevation or muzzle flash; light AAA tracers render as unshaded straight-line `0.45 × 65 m` boxes stepped at `20 Hz` instead of curving ballistic streaks.
- **Multiplayer AAA brokenness (`game/scripts/Net/NetworkServer.LivingWorld.cs:564`, `game/scripts/MultiplayerMain.LivingWorld.cs:93-114`):** Dedicated servers hardcode `sunElevationDeg = 35.0` (permanent daytime — night searchlights never run in MP!) and `windVelocity = Vec3.Zero`; MP clients discard `LightTracer` and `SearchlightLock` packets completely and spawn `_detonationFx` bomb fireballs for heavy flak.
- **Eastern Front & airfield coverage gaps (`game/assets/combat/aaa_sites.json:301-322`, `aaa_catalog.json`):** `kursk-vvs-pvo-ewr` uses British `QF 3.7-in`, `GL Mk II`, `Kerrison`, `Bofors`, and `Oerlikon` placeholders because Soviet PVO gear (`RUS-2`, `SON-2`, `PUAZO-3`, `85 mm 52-K`, `37 mm 61-K`, `25 mm 72-K`, `DShK`) is missing; unauthored airfields across `~1,030` continental fields have zero procedural point-defence AAA rings (deferred from [Spec 0065](0065-destructible-integrated-aaa-and-radars.md)).
- **Predictable bomber flak evasion (`src/IronSkies.FlightModel/Ai/FormationTacticsController.cs:465-514`):** `EvadingFlak` drives a fixed-period `7 s` sine wave (`±16°` heading and `±140 m` altitude every `3.5 s`), which heavy bombers cannot physically follow cleanly and which oscillates back onto the same ground track instead of historical WW2 aperiodic `15°–30°` / `100–300 m` turns timed to `t_dead + t_flight`.

## Requirements and constraints

- **Zero-alloc & frame-time budgets ([ADR-0007](../adr/0007-csharp-runtime.md), [Spec 0094](0094-allocation-hunt.md)):** Steady-state `0 B/frame` in flak puff, tracer, muzzle-flash, searchlight, and audio update loops (staying inside `<= 300 B/frame` global alloc gate); GPU cost **`<= 0.5 ms`** (`High`) for up to `256` active flak puffs, `256` curving ballistic tracers, `64` muzzle flashes, and articulated site mounts; `0 ms` idle cost when no AAA is active.
- **Multiplayer bandwidth & compatibility ([ADR-0004](../adr/0004-networking.md)):** Keep `TypeAaaSiteState = 32` (`<= 1,100 B`) and legacy `TypeAaaFireEvent = 33` (`18 B`) untouched; add standalone **`TypeAaaBallisticEvent = 58`** (`<= 24 B`, next free global ID after ADR-0068's `56` and `57`) on ENet **Channel 3** unreliable, interest-culled to `<= 20 km` around each peer, holding peak AAA fire-event bandwidth **`<= 2.5 KB/s` per client** in heavy combat.
- **Licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** All C# logic, protocol codecs, AI, and JSON data remain MIT (`LICENSE`). Changes to `game/assets/shaders/flak_burst.gdshader`, muzzle/tracer shaders, procedural AAA audio synths, and any new procedural gun meshes remain **Protected** (`LICENSE-ASSETS.md`, registered in `docs/assets-and-licensing.md`, passing `tools/check_licenses.py`).
- **File-size caps:** Keep baselined files (`NetworkServer.cs`, `NetProtocol.cs`, `Main.cs`) untouched; keep all new and modified C# files `<= 1,200` lines (`tools/check_file_sizes.py`).
- **Backward compatibility & benchmarks:** Preserve `--no-aaa` (and allow `--no-aaa --flak` for legacy visual-only showcase captures) while keeping all `47` aircraft + `default` `check_takeoffs.py` goldens and `IsLegacyAutomatedTestHarness()` untouched.

## Design

Full presentation, wire-format, catalog, and evasion-doctrine specifications live in [`../research/ww2-aaa-fire-control-and-ballistics.md`](../research/ww2-aaa-fire-control-and-ballistics.md) §2.2 & §3.4.

1. **Real Flak Puff Renderer (`FlakBurstPoolFx.cs` + Upgraded `flak_burst.gdshader`, ADR-0015 Protected):**
   - Extend `game/assets/shaders/flak_burst.gdshader` with a per-instance smoke-tint channel (`COLOR.b`: `0.0` charcoal-black Axis `88/105/128 mm` cordite soot, `0.5` slate-grey/tan Allied `90 mm / 3.7-in / 5-in`, `1.0` crisp light-grey/white *Zerleger* `20/37/40 mm` self-destruct) and extend puff persistence to **`25–40 s`** (drifting smoothly with altitude wind so pilots can visually read where batteries are aiming and confirm evasion!).
   - Feed every live `AirburstDetonation` and `LightSelfDestruct` event from `AaaBatteryModel` / `AaaProjectilePool` (SP and MP) into a pooled `256`-instance `MultiMeshInstance3D` using `flak_burst.gdshader` (removing `_detonationFx` bomb-fireball routing for flak completely).
   - **Retire Fake Cosmetic Flak:** In `Main.FrameLoop.cs:813-935`, disable `FlakAndSearchlightModel.EvaluateFlakBarrage` whenever live `_aaaModel` is active (`!_noAaaFlag`); drive night `FlakAndSearchlightFx` searchlight cones directly from real surviving `AaaBatteryModel` searchlight units (`GetUnitAimAngles`, extinguishing the exact beam when that lamp is suppressed or destroyed!).
2. **Articulated Gun Barrels, Muzzle Flashes & Curving Ballistic Tracers (`AaaSiteRenderer.cs` + `AaaBallisticVisuals.cs`):**
   - Split gun turret carriage + elevating barrel transforms (or oriented barrel MultiMesh batch) driven by `GetUnitAimAngles(s, u)` so players visibly see heavy guns rotating slowly and light flak whipping to track low passes.
   - On `MuzzleFire` (`t = 0`), spawn a brief daylight-visible muzzle flash + cordite dust puff (`0.08–0.18 s`, ADR-0045 daylight-flash parity) at the gun pit — giving pilots real historical `10–25 s` visual warning from ground flashes and visual cues for SEAD suppression.
   - Render live light/medium AA tracers (`<= 256` pooled instances) along true curving ballistic arcs using `tracer_streak.gdshader` parity (caliber-proportional width, nation-authentic colors: yellow-white/green-white Axis `20/37 mm`, red/orange Allied `40 mm / 20 mm / .50 cal`, burning out cleanly at `tracerBurnSec`).
3. **Procedural AAA Acoustics (`AaaAudioSynth.cs`, zero-alloc `"Weapons"` bus):**
   - Synthesize distinct, distance- and canopy-filtered WW2 AAA soundscapes:
     - **Near heavy airburst (`< 180 m`):** crisp supersonic crack + sharp pressure thump ("whoomp-CRACK!") with speed-of-sound arrival delay (`d / 340 m/s`), scaled by caliber (`88` vs `128 mm`).
     - **Fuselage shrapnel strikes:** sharp metallic hail-on-aluminum pings triggered by `AaaAirframeDamageEvent` fragment counts.
     - **Distant ground battery fire & light autocannons:** muffled rolling heavy battery thumps and characteristic rhythmic pom-pom (`40 mm Bofors`, `3.7 cm`) vs fast ripping bursts (`2 cm Flakvierling`, `M45 Quad .50`).
4. **Multiplayer Parity & `TypeAaaBallisticEvent = 58` (`AaaNetProtocol.Ballistic.cs`, `NetworkServer.LivingWorld.cs`, `MultiplayerMain.LivingWorld.cs`):**
   - Fix `NetworkServer.LivingWorld.cs:564` to compute true server solar elevation from session time/latitude (`GlobeOrigin` / `WeatherPreset`) and real wind velocity from server `_weather` instead of hardcoded `35.0` and `Vec3.Zero`.
   - Add standalone **`TypeAaaBallisticEvent = 58`** (`<= 24 B`, ENet **Channel 3** unreliable, interest-culled `<= 20 km` per peer):
     - `[0]=58`, `[1]=SubKind (MuzzleHeavy=0, MuzzleLightTracer=1, AirburstHeavy=2, SelfDestructLight=3, SearchlightBeam=4, CookOff=5) | Flags (IsEcef, FactionBits, CaliberCode)`, `[2..3]=SiteId (or MobileEntityId)`, `[4]=UnitIndex`, `[5]=Seed`, `[6..17]=Quantized Pos (0.25 m × 3 int32)`, `[18..23]=Packed Vel or AimDir (3 × int16)` (`18 B` for bursts, `24 B` for muzzle/tracer/beam events).
   - Wire `MultiplayerMain.LivingWorld.cs` + `NetworkClient.LivingWorld.cs` to decode `TypeAaaBallisticEvent = 58`, driving client-side muzzle flashes, client-extrapolated curving ballistic tracers (`AaaBallisticVisuals`), synchronized `flak_burst.gdshader` airburst puffs, searchlight cones, and AAA audio with **zero** client authority over damage.
5. **Soviet PVO / Naval Catalog Expansion, Procedural Airfield Rings & Aperiodic Bomber Evasion AI:**
   - Add `8` calibrated entries to `game/assets/combat/aaa_catalog.json`: `rus-2` (Redut EW radar), `son-2` (FC radar), `puazo-3` (optical director), `85mm-52k`, `37mm-61k`, `25mm-72k`, `dshk-12-7mm`, and `5in-38` (USN dual-purpose naval AA), and re-equip `kursk-vvs-pvo-ewr` in `aaa_sites.json` with authentic Soviet PVO equipment.
   - Add `AaaAirfieldRingGenerator.cs` generating deterministic seeded light/medium AAA point-defence rings (`2–4` light guns + `0–1` searchlight per Tier 1–2 airfield; `1–2` light guns per Tier 3 strip, faction from `FrontlineCatalog` / theatre + `MissionDate`, skipping airfields within `4 km` of a curated site) streamed lazily within the `25 km` active bubble (`0 B/tick` once built).
   - Upgrade `FormationTacticsController.cs:465-514` (`EvadingFlak`): replace the fixed `7 s` sine wave with a **deterministic seeded aperiodic WW2 evasion schedule** — discrete heading steps of `±15°..30°` (never reversing cleanly back onto the original course) and altitude steps of `±100..250 m` held for `12–22 s` intervals (matching heavy shell `t_dead + t_flight`), widening horizontal/vertical slot spacing by `+35%` when box-barrage bursts are detected, and enforcing strict steady-flight discipline during `FormationTactic.BombRun` (`IP -> Bombs Away`).

## Plan

1. [x] Upgrade `game/assets/shaders/flak_burst.gdshader` (faction/caliber cordite tinting, `25–40 s` drift lifecycle) and create `FlakBurstPoolFx.cs` + `AaaBallisticVisuals.cs` (curving `tracer_streak.gdshader` tracers, muzzle flashes, articulated gun barrel transforms in `AaaSiteRenderer.cs`); retire duplicate fake `FlakAndSearchlightModel` flak bursts when live `AaaBatteryModel` is enabled and slave searchlight beams to real searchlight units.
2. [x] Implement zero-alloc procedural AAA DSP (`AaaAudioSynth.cs`, `AaaAudio.cs`) for supersonic burst cracks, fuselage shrapnel pings, distant battery reports, and cyclic autocannon cadences.
3. [x] Fix `NetworkServer.LivingWorld.cs:564` real sun elevation & wind velocity, implement standalone `TypeAaaBallisticEvent = 58` (`<= 24 B`) in `AaaNetProtocol.Ballistic.cs` with `<= 20 km` interest culling, and wire full client-side rendering/audio parity in `NetworkClient.LivingWorld.cs` and `MultiplayerMain.LivingWorld.cs`.
4. [x] Add the `8` Soviet PVO & USN naval entries to `aaa_catalog.json`, update `kursk-vvs-pvo-ewr` in `aaa_sites.json`, implement `AaaAirfieldRingGenerator.cs` for deterministic procedural airfield rings, and upgrade `FormationTacticsController.cs` to authentic aperiodic WW2 flak evasion.
5. [x] Add unit/protocol/AI tests (`AaaNetBallisticTests.cs`, `AaaAirfieldRingTests.cs`, updated `TacticalFormationTests.cs`), run `--living-world-test`, allocation probe (`<= 300 B/f`), `net_smoke_test.sh`, and full `./tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Aaa|FullyQualifiedName~TacticalFormation|FullyQualifiedName~Flak"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
./tools/net_smoke_test.sh 7801
./tools/run_gates.sh
```

Quantitative pass thresholds:
- **Visual & audio synchronization:** Zero `t = 0` burst pops; ground muzzle flash appears at `t = 0`, heavy cordite puff appears at `t = FuzeTimeSec` via `flak_burst.gdshader` (zero `_detonationFx` bomb fireballs for flak), Axis puffs render dark charcoal while Allied puffs render lighter grey-tan and *Zerleger* renders compact white puffs; fake `FlakAndSearchlightFx` bursts are `0` whenever live AAA is active; destroying a searchlight unit extinguishes that exact beam.
- **Multiplayer parity & budgets:** Dedicated server runs live solar elevation (night searchlights activate at night in MP) and live wind; `TypeAaaBallisticEvent = 58` round-trips cleanly (`18–24 B`, `0 B` alloc), stays **`<= 2.5 KB/s` per client** under heavy battery fire, and drives visible heavy puffs, curving light tracers, and searchlight cones on remote clients.
- **Catalog, airfields & bomber AI:** `aaa_catalog.json` validates `31` equipment entries (`23 + 8` Soviet/USN); `kursk-vvs-pvo-ewr` uses Soviet PVO units; procedural airfield rings populate deterministically with `0` overlap against curated sites; `FormationTacticsController` aperiodic evasion cuts heavy-flak hit rate **`>= 4×`** vs steady flight while holding `0.0°` jink during `FormationTactic.BombRun`.
- **Performance & allocation:** Steady-state `<= 0.5 ms` GPU (`High`), `<= 300 B/frame` global allocation gate (`0 B/tick` sim/net), `0` license/doc/size errors.

## Risks and decisions

- **Architecture ([ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md)):** Transmitting launch position + packed velocity (`24 B`) once per burst/tracer rather than streaming projectile transforms every tick keeps MP Channel 3 traffic well inside `<= 2.5 KB/s` while giving clients smooth 60–160 FPS curving ballistic tracers.
- **Shader & audio licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** Register any modified/new shaders and procedural audio synths in `docs/assets-and-licensing.md` as Protected (`LICENSE-ASSETS.md`) before running `tools/check_licenses.py`.
- **Legacy showcase compatibility:** Keep `--no-aaa --flak` routed to `FlakAndSearchlightModel` so existing `FlakAndSearchlightTests.cs` and visual-only atmosphere captures remain green.

## Remaining work

- None — all steps `1–5` of Spec 0164 (completing [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) end-to-end across Specs `0161–0164`) are implemented and verified.

## Changelog

- 2026-12-30 — initial draft — Spec 0164 created under accepted [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md).
- 2026-12-30 — historical aircraft nationality — Added canonical `AircraftFactionResolver` covering all 47 installed aircraft (`Germany` / `UnitedKingdom` / `UnitedStates` / `SovietUnion` -> `AaaFaction`) plus `AreHostile` neutral-safe filtering across `AaaBatteryModel`, `AaaBatteryDirector`, and `AaaLightGunnerModel`; replaced hardcoded SP `Allied`/`Axis` target factions in `Main.LivingWorld.cs`, `Main.WorldBuild.cs` (adding `he111-h16`, `ju88-a4`, `ju52-3m`), `Main.LivingWorld.Air.Visuals.cs` (`Neutral` preservation), and non-operation MP fallback in `NetworkServer.OnlineOps.cs`.
- 2026-12-30 — perf pass — Eliminated mid-flight AAA and first-hit frame stalls across `FlakBurstPoolFx.cs`, `AaaBallisticVisuals.cs`, `AaaSiteRenderer.cs`, `FlakAndSearchlightFx.cs`, and `DamageSmoke.cs` by migrating all hot MultiMeshes to cached-RID `MultiMeshBulkUpload.Commit`, prewarming `flak_burst`, `tracer_streak`, `spitfire_muzzle_flash`, `aircraft_damage_smoke`, and `airframe_damaged` Vulkan pipelines during startup, prewarming `AaaCatalog.PrewarmAllBallisticsTables()` and AAA/damage types in `WarmDetonationAndDestructionJit()`, capping compact *Zerleger* wisps at `48` slots (`2.2–3.5 s`), and adding a `2.5 s` idle audio tail in `AaaAudio.cs` (Prague 4K `Ultra` `max 3,013 → 30.51 ms`, `judder 148.16 → 0.91 ms`; 1080p `High` `max 624.25 → 14.46 ms`, `judder 10.26 → 0.59 ms`).
- 2026-12-30 — done — upgraded `flak_burst.gdshader` (`COLOR.b` Axis/Allied/*Zerleger* tinting, `25–40 s` wind-drifting clouds), added `FlakBurstPoolFx.cs`, `AaaBallisticVisuals.cs` (`tracer_streak.gdshader` + daylight muzzle flashes), articulated elevating barrels in `AaaSiteRenderer.cs`, retired duplicate fake flak and slaved night searchlights to real surviving units, added zero-alloc `AaaAudioSynth.cs`/`AaaAudio.cs`, implemented `TypeAaaBallisticEvent = 58` (`18/24 B`, `<= 20 km` culling, `<= 2.5 KB/s/client`) with live server solar elevation & wind, added 8 Soviet PVO & USN `5in-38` entries (`31` total) + `kursk-vvs-pvo-ewr` Soviet PVO + `AaaAirfieldRingGenerator.cs`, and upgraded `FormationTacticsController.cs` to aperiodic `12–22 s` WW2 bomber flak evasion (`>= 4×` hit cut, `+35%` spread, `0.0°` during `BombRun`).
