# ADR-0072: WW1 era foundation, rotary-engine physics & Wave 1 fighter integration

- **Status:** Accepted (owner approval 2026-12-31)
- **Date:** 2026-12-31
- **Extends:** [ADR-0002](0002-flight-model.md), [ADR-0012](0012-multi-engine-propulsion.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0017](0017-airframe-damage-and-ground-contact.md), [ADR-0019](0019-weapons-ballistics-and-payloads.md), [ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md)
- **Evidence:** [`docs/research/ww1-aircraft-and-rotary-physics.md`](../research/ww1-aircraft-and-rotary-physics.md)
- **Specs:** [0175](../specs/0175-ww1-core-era-rotary-physics-and-weapons.md), [0176](../specs/0176-ww1-central-powers-fokker-dr1-and-albatros-dva.md), [0177](../specs/0177-ww1-entente-nieuport17-sopwith-triplane-and-camel.md)

## Context

Iron Skies currently models 47 flyable WW2 aircraft (1939–1945) across European and North African theatres. The owner wants to introduce **World War I (1914–1918)** into the simulator, starting immediately with five iconic Western Front scouts — **Fokker Dr.I**, **Albatros D.Va**, **Nieuport 17 C.1**, **Sopwith Triplane**, and **Sopwith F.1 Camel** — while establishing clean engine, era, physics, audio, weapon, and asset boundaries so WW1 can grow into full theatres, frontlines, observation balloons, and online operations later without contaminating WW2 gameplay or breaking any of the 48 existing takeoff goldens.

Adding WW1 aircraft exposes five structural assumptions baked into the WW2 codebase:
1. **No era separation or French nationality:** `AircraftFactionResolver` only enumerates WW2 Germany/UK/US/USSR, `Main.WorldBuild.EnemyAircraftFor` pairs every unknown fighter against a Bf 109 G-6, and nothing prevents WW1 fighters from colliding with WW2 planesets or ambient 1944 traffic.
2. **Rotary engine mechanics:** Four of the five scouts use 9-cylinder air-cooled rotary engines (Le Rhône 9J, Oberursel Ur.II, Clerget 9B) whose entire heavy steel cylinder block spins with the propeller (`8.6–11.6 kg·m²` polar inertia, vs. `~2.2 kg·m²` on an inline wooden prop), controlled on approach via a momentary **blip switch** (*coupe-contact*) that cuts and instantaneously refires ignition while windmilling without triggering a 4.2 s WW2 electric-starter crank, burning total-loss castor oil, and producing a distinct 9-cylinder open-port rotary voice.
3. **Brakeless undercarriage & wooden tail skids:** WW1 scouts had no wheel brakes and used high-drag non-steerable ash tail skids. Today `AirframeContactModel`, `TakeoffPilot`, `AirTrafficPilot`, and `AircraftSimulator.GroundContact` infer "main gear vs. auxiliary tail/nose gear" directly from `GearLeg.Braked` — setting `braked: false` on main wheels currently misclassifies the entire undercarriage.
4. **WW1 weaponry & open cockpits:** Period combat requires 1916–1918 rifle-caliber synchronized machine guns (`7.92 mm lMG 08/15`, `.303 Vickers Mk I`, `.303 Lewis Mk II/III`) with historical S-Patrone / Buckingham / SPG tracer belts and open-cockpit 3D hero cockpits (tachometer, ASI, altimeter, inclinometer, castor-oil pulsometer, compass, Aldis tube / ring-and-bead sights).
5. **Forensic 3D provenance:** Two originally supplied Sketchfab downloads (`mudroljub` Fokker Dr.I and `42manako` Albatros D.V) carried SketchUp 3D Warehouse signatures and `"Not my model."` admissions from previously excluded uploaders and cannot be ingested under ADR-0015 / repo provenance rules.

## Decision

### Pillar 1 — Multi-Era Architecture & WW2 Isolation

1. Add `AircraftEra` (`Ww2 = 0`, `Ww1 = 1`) and `AircraftNationality.France = 5` to `src/IronSkies.FlightModel/Combat/AircraftFactionResolver.cs`, backed by optional `"era": "ww1"` (`"ww2"` default) in `aircraft.json` and `AircraftDefinition.Era`.
2. Keep `ResolveAaaFaction` mapping WW1 Central Powers (`Germany`) -> `Axis` and WW1 Entente (`UnitedKingdom`, `France`) -> `Allied` for unified SP/AAA hostility until dedicated WW1 ground/AA theatres ship.
3. Pair WW1 fighters strictly against historical WW1 adversaries in `Main.WorldBuild.EnemyAircraftFor` (`fokker-dr1` ↔ `sopwith-camel`, `albatros-dva` ↔ `sopwith-triplane` / `nieuport-17`), clamp WW1 airborne spawn speeds cleanly below WW1 $V_{\text{NE}}$ (`SingleMissionScenarioModel` already respects `VneIasMs * 0.80`), keep WW1 aircraft strictly excluded from 1944 WW2 `AirTrafficPlan` and WW2 online operations unless explicitly listed, and surface era badges (`WW1`) in `AircraftCatalog` / Launcher / Gallery.

### Pillar 2 — Rotary Engine Physics, Blip Switch & Rotary Audio

1. **Exact rigid-body gyroscopics:** Reuse `AircraftSimulator`'s existing Euler precession solver ($I\dot{\omega} = M - \omega \times (I\omega + L_{\text{prop}})$) with `rotation: "cw"` and physically calculated `propellerInertiaKgM2` (`8.6–11.6 kg·m²` for 9-cyl rotaries, `2.2 kg·m²` for Mercedes D.IIIaü). Zero scripted turn cheats; Sopwith Camel right-turn snap and left-turn pitch-up stall emerge from first principles.
2. **Rotary flag & Blip Switch (`IsRotary`, `Controls.BlipSwitch`):**
   - Add optional `isRotary` (`bool`, default `false`) on `EngineDefinition` / `AircraftDefinition` and `BlipSwitch` (`bool`, default `false`) on `Controls` (rebindable via `FlightAction.BlipSwitch` / `HotasButton.BlipSwitch`, default `Shift+E` — conflict-free across European keyboard layouts, paired with `Ctrl+E` Engine Start/Stop, localized across all 29 locales).
   - While `IsRotary && BlipSwitch` is held, combustion cuts immediately (`PowerWatts = 0`, `FuelBurnKgPerSecond = 0`, `EngineBurning = false` for instant audio cut/cough) while the heavy rotating assembly coasts smoothly against airflow/friction; releasing `BlipSwitch` while windmilling (`Rpm >= 180`) restores combustion **instantaneously** with zero 4.2 s electric-starter crank delay. On non-rotary engines, `BlipSwitch` is a no-op.
   - Rotary engines consume total-loss castor oil gradually (~`0.0016 kg/s` scaled by RPM) and mark `tractorNoseEngineIndices: [0]` so oil-tank battle damage sprays castor oil onto the windscreen/goggles.
   - Rotary builders parent the 9-cylinder rotary engine mesh inside the `Propeller` contract node so the entire cylinder star visibly spins in Godot at shaft RPM with zero extra runtime nodes.
3. **Engine audio (`rotary9` & 6-cyl `inline`):** Add `"rotary9"` (`cylinders: 9`) alongside `"inline"` (`cylinders: 6`) in `EngineSoundData.cs`, `EngineSynth.cs`, `SpitfireAudioMath.cs`, and `tools/check_damage_data.py` so rotary engines synthesize their signature open-port 9-cylinder cadence and blip-switch ignition cuts/backfires cleanly.

### Pillar 3 — Brakeless Main Gear & High-Drag Tail Skid

1. Add `GearLegRole` (`Auto = 0`, `Main = 1`, `Tail = 2`, `Nose = 3`, JSON `"role": "main" | "tail" | "nose"`) and `GearLeg.IsMainLeg => Role == GearLegRole.Main || (Role == GearLegRole.Auto && Braked)`.
2. Update `AirframeContactModel`, `TakeoffPilot`, `AirTrafficPilot`, and `AircraftSimulator.GroundContact` to classify main vs. auxiliary struts via `leg.IsMainLeg` while applying wheel brake torque strictly when `leg.Braked` is true.
3. Every existing WW2 aircraft leaves `role` omitted (`Auto`), keeping all 48 existing takeoff goldens **100% bit-identical**. WW1 aircraft set `"role": "main", "braked": false` on main wheels and `"role": "tail", "braked": false, "steerable": false, "rollingFriction": 0.22` on the wooden ash tail skid.

### Pillar 4 — WW1 Armament, Structural Damage & Open-Cockpit Hero Cockpits

1. Add five historical WW1 rifle-caliber cartridges (`792-s-patrone`, `792-smk-ww1`, `792-phosphor-ww1`, `303-buckingham-ww1`, `303-spg-tracer-ww1`) and three WW1 belts (`imperial-792-lmg0815`, `entente-303-vickers-ww1`, `entente-303-lewis-ww1`) to `game/assets/weapons/ammunition.json` without modifying any WW2 cartridge or belt.
2. Author full ADR-0068 damage metadata (`tools/aircraft_damage_metadata.json`, `damage.json`, `StructuralArchetype = WoodMonocoque` / `GeodeticFabric`, `vneIasMs`, `limitLoadPositiveG/NegativeG`, `extinguisherType = "none"`) capturing historical Albatros D.Va and Nieuport 17 lower-wing dive-flutter limits.
3. Build dedicated open-cockpit 3D hero cockpits (`<id>_cockpit.glb`, open-cockpit see-through exempt alongside `po2` and `i16`) with authentic WW1 instruments, spade/stick control columns, rudder bars, Aldis/ring-and-bead sights, and period windscreens.

### Pillar 5 — Clean CC0 1.0 Donor Provenance & ADR-0015 Protected Outputs

1. Reject `mudroljub`'s Fokker Dr.I and `42manako`'s Albatros D.V permanently in `art/reference-models/README.md` (SketchUp 3D Warehouse provenance).
2. Ingest all five Wave 1 fighters exclusively from `mgg8` ("airmuseums") **CC0 1.0 Public Domain** donor meshes (`fokker-dr-i`, `albatros-d-va`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`), stripping 100% of bundled materials/textures/UVs/floating 3D decals and authoring 100% project-original 4K PBR skins, articulated control surfaces, LOD0–2 meshes, impostors, and hero cockpits under `LICENSE-ASSETS.md` (Protected per ADR-0015, zero swastikas).

## Alternatives Considered

- **Separate WW1 binary / forked flight model:** Rejected — Iron Skies' data-driven 6-DOF core already solves rigid-body Euler gyroscopics, fixed-pitch propellers, wood/fabric structural archetypes, and ballistic belts; extending it cleanly with backward-compatible opt-in flags avoids duplicating physics, rendering, audio, and multiplayer.
- **Scripted gyroscopic turn assist or arcade rotary throttle:** Rejected — breaks ADR-0002 engineering-grade physics; real polar inertia + blip switch produces authentic Camel/Dr.I handling naturally.
- **Using `bradacvojtech`'s CC BY Camel or blueprint-lofting Dr.I/Albatros from scratch:** Rejected by owner (Option A, 2026-12-31) in favor of uniform, 1:1 metric CC0 1.0 `mgg8` donors across all 5 Wave 1 aircraft.

## Consequences

- **Zero regressions:** All 47 WW2 aircraft and 48 takeoff goldens stay bit-identical (`0 B/tick` allocation budget preserved).
- **Clear path to full WW1 theatre:** Era tagging, French nationality, rotary physics, brakeless tail skids, and WW1 weapons provide the exact foundation needed for future WW1 waves (Fokker D.VII, SPAD XIII, S.E.5a, Bristol F.2B, Western Front 1917–1918 trench maps, observation balloons, Zeppelins, WW1 flak, and WW1 online operations — tracked in [`docs/ROADMAP.md`](../ROADMAP.md)).
- **Fleet gate updates:** `tools/check_damage_data.py`, `tools/check_gun_placement.py`, `tools/check_flap_kinematics.py`, `tools/check_side_profile.py`, `tools/check_takeoffs.py`, `tools/check_normal_maps.py`, and `tests/IronSkies.FlightModel.Tests` expand cleanly from 47 to 52 flyable aircraft as Wave 1 specs 0176 and 0177 land.
