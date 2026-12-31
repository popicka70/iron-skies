# 0177 — WW1 Entente Wave 1 fighters: Nieuport 17 C.1, Sopwith Triplane & Sopwith F.1 Camel

**Status:** proposed
**Updated:** 2026-12-31
**Area:** aircraft art, flight-model, cockpit, combat, rendering, tools

## Goal

Integrate the first three Entente World War I fighter scouts — **Nieuport 17 C.1** (`nieuport-17`), **Sopwith Triplane** (`sopwith-triplane`), and **Sopwith F.1 Camel** (`sopwith-camel`) — into Iron Skies to full fleet fidelity: adapted CC0 `mgg8` exteriors with 100% original ADR-0015 4K PBR skins, articulated multi-wing control surfaces & spinning 9-cylinder rotary engine blocks, LOD0–2 meshes & impostors, historically validated 6-DOF flight/damage/gear/weapon models, open-cockpit 3D hero cockpits, and full gate/snapshot verification ([ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)).

## Current state

- Clean CC0 1.0 `mgg8` donor meshes are verified and cached (`nieuport-17.glb` SHA-256 `226b5f41d6a5d21a`, `sopwith-triplane.glb` SHA-256 `f32ab6d0434a620e`, `sopwith-camel.glb` SHA-256 `1681d8b55c0afd5e`).
- Historical specifications, Martlesham Heath / S.T.Aé. trials, Clerget 9B & Le Rhône 9J polar inertias, and handling characteristics are documented in [`docs/research/ww1-aircraft-and-rotary-physics.md`](../research/ww1-aircraft-and-rotary-physics.md).
- Depends on [Spec 0175](0175-ww1-core-era-rotary-physics-and-weapons.md) (and [Spec 0176](0176-ww1-central-powers-fokker-dr1-and-albatros-dva.md) for WW1 SP adversary targets).

## Requirements and constraints

- **ADR-0015 compliance:** Strip 100% of bundled donor materials/textures/UVs/decals; author original 4K PBR textures (French *Aéronautique Militaire* silver linen for `nieuport-17`, RNAS PC10 khaki-olive for `sopwith-triplane`, RFC PC10 olive/mahogany for `sopwith-camel`) and register in `docs/assets-and-licensing.md` and `docs/art/aircraft-references.md`.
- **Flight fidelity:**
  - `nieuport-17`: 110 hp Le Rhône 9J (`8.6 kg·m²`), sesquiplane upper-only ailerons, single-spar lower-wing dive limit (`vneIasMs = 65.3 m/s`), 1× synchronized `7.7 mm` Vickers (`400 rds`).
  - `sopwith-triplane`: 130 hp Clerget 9B (`11.4 kg·m²`), 6-aileron triple wings, in-flight variable-incidence stabilizer trim (`trim.elevator: true`), 1× synchronized `.303` Vickers Mk I (`500 rds`).
  - `sopwith-camel`: 130 hp Clerget 9B (`11.6 kg·m²`), 0° upper / 5° lower dihedral, 4-wing ailerons, concentrated forward mass / low $I_{yy}, I_{zz}$ producing authentic gyroscopic right-turn precession and stall/spin bite, 2× synchronized `.303` Vickers Mk I (`500 rpg`).
- **Full fleet gate compliance:** All 52 flyable aircraft pass `run_gates.sh`, takeoff goldens, damage audit, gun placement, side profiles, normal maps, cockpit geometry, and Gallery snapshots.

## Plan

1. [ ] Build `nieuport-17` exterior (`tools/blender/build_nieuport17.py`, `build_nieuport17_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_nieuport17_cockpit.py`).
2. [ ] Build `sopwith-triplane` exterior (`tools/blender/build_sopwith_triplane.py`, `build_sopwith_triplane_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_sopwith_triplane_cockpit.py`).
3. [ ] Build `sopwith-camel` exterior (`tools/blender/build_sopwith_camel.py`, `build_sopwith_camel_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_sopwith_camel_cockpit.py`).
4. [ ] Wire all three aircraft across runtime registries, kinematics, audio, materials, export presets, C# data/gyroscopic/envelope tests (`Nieuport17DataTests.cs`, `SopwithTriplaneDataTests.cs`, `SopwithCamelDataTests.cs`), BC7 reimport, takeoff goldens, and Gallery + cockpit snapshots; run full `tools/run_gates.sh`, open PR, merge when green, and rebuild owner checkout.

## Acceptance and verification

- `python3 tools/check_takeoffs.py` (`53/53 OK` across `default` + 47 WW2 + 5 WW1 aircraft).
- `python3 tools/check_damage_data.py` (`52/52 PASS`), `check_gun_placement.py`, `check_side_profile.py`, `check_normal_maps.py --kind all`, `test_aircraft_model_integrity.py`.
- Full `tools/run_gates.sh` (`GATE PASSED`) + verified Sopwith Camel CW rotary right-turn precession test & inspected Gallery/cockpit renders.

## Risks and decisions

- `sopwith-camel` must feel genuinely exhilarating and demanding (authentic gyroscopic precession and short-coupled agility) while remaining take-off-stable for `TakeoffPilot` and controllable by human pilots who coordinate rudder and blip switch.

## Remaining work

- Implement after [Spec 0175](0175-ww1-core-era-rotary-physics-and-weapons.md) and [Spec 0176](0176-ww1-central-powers-fokker-dr1-and-albatros-dva.md) land on `main`.

## Changelog

- 2026-12-31 — Initial spec created under ADR-0072.
