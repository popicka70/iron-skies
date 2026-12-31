# 0177 — WW1 Entente Wave 1 fighters: Nieuport 17 C.1, Sopwith Triplane & Sopwith F.1 Camel

**Status:** done
**Updated:** 2026-12-31
**Area:** aircraft art, flight-model, cockpit, combat, rendering, tools

## Goal

Integrate the first three Entente World War I fighter scouts — **Nieuport 17 C.1** (`nieuport-17`), **Sopwith Triplane** (`sopwith-triplane`), and **Sopwith F.1 Camel** (`sopwith-camel`) — into Iron Skies to full fleet fidelity: adapted CC0 `mgg8` exteriors with 100% original ADR-0015 4K PBR skins, articulated multi-wing control surfaces & spinning 9-cylinder rotary engine blocks, LOD0–2 meshes & impostors, historically validated 6-DOF flight/damage/gear/weapon models, open-cockpit 3D hero cockpits, and full gate/snapshot verification ([ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)).

## Current state

- **Done (2026-12-31):** All three Entente Wave 1 WW1 fighters (`nieuport-17`, `sopwith-triplane`, `sopwith-camel`) are integrated to full fleet fidelity (fleet expanded to **52 flyable aircraft**), with CC0 `mgg8` adapted exteriors (`38,809` / `40,459` / `39,389` tris LOD0), 100% original 4K BC7 PBR skins, spinning 9-cylinder rotary engine blocks, articulated 6-aileron (`sopwith-triplane`) and 4-aileron (`sopwith-camel`) rigs, 0-defect open-cockpit 3D hero cockpits (`14,704` / `15,348` / `14,672` tris), calibrated 6-DOF flight/gyroscopic models, measured `damage.json` hit volumes (`100%`), `side_profile.toml` (`0/27` off), takeoff goldens (`53/53 OK`), and visually verified Gallery exterior & cockpit renders.

## Requirements and constraints

- **ADR-0015 compliance:** Strip 100% of bundled donor materials/textures/UVs/decals; author original 4K PBR textures (French *Aéronautique Militaire* silver linen for `nieuport-17`, RNAS PC10 khaki-olive for `sopwith-triplane`, RFC PC10 olive/mahogany for `sopwith-camel`) and register in `docs/assets-and-licensing.md` and `docs/art/aircraft-references.md`.
- **Flight fidelity:**
  - `nieuport-17`: 110 hp Le Rhône 9J (`8.6 kg·m²`), sesquiplane upper-only ailerons, single-spar lower-wing dive limit (`vneIasMs = 65.3 m/s`), 1× synchronized `7.7 mm` Vickers (`400 rds`).
  - `sopwith-triplane`: 130 hp Clerget 9B (`11.4 kg·m²`), 6-aileron triple wings, in-flight variable-incidence stabilizer trim (`trim.elevator: true`), 1× synchronized `.303` Vickers Mk I (`500 rds`).
  - `sopwith-camel`: 130 hp Clerget 9B (`11.6 kg·m²`), 0° upper / 5° lower dihedral, 4-wing ailerons, concentrated forward mass / low $I_{yy}, I_{zz}$ producing authentic gyroscopic right-turn precession and stall/spin bite, 2× synchronized `.303` Vickers Mk I (`500 rpg`).
- **Full fleet gate compliance:** All 52 flyable aircraft pass `run_gates.sh`, takeoff goldens, damage audit, gun placement, side profiles, normal maps, cockpit geometry, and Gallery snapshots.

## Plan

1. [x] Build `nieuport-17` exterior (`tools/blender/build_nieuport17.py`, `build_nieuport17_skin.py`), LOD0–2, impostor, `side_profile.toml`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_nieuport17_cockpit.py`).
2. [x] Build `sopwith-triplane` exterior (`tools/blender/build_sopwith_triplane.py`, `build_sopwith_triplane_skin.py`), LOD0–2, impostor, `side_profile.toml`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_sopwith_triplane_cockpit.py`).
3. [x] Build `sopwith-camel` exterior (`tools/blender/build_sopwith_camel.py`, `build_sopwith_camel_skin.py`), LOD0–2, impostor, `side_profile.toml`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_sopwith_camel_cockpit.py`).
4. [x] Wire all three aircraft across runtime registries, 6-aileron kinematics (`AileronMidL/R`), audio, materials, C# data/gyroscopic/envelope tests (`Nieuport17DataTests.cs`, `SopwithTriplaneDataTests.cs`, `SopwithCamelDataTests.cs`), BC7 reimport, takeoff goldens, and Gallery + cockpit snapshots; run full `tools/run_gates.sh`, open PR, merge when green, and rebuild owner checkout.

## Acceptance and verification

- `python3 tools/check_takeoffs.py` (`53/53 OK` across `default` + 47 WW2 + 5 WW1 aircraft).
- `python3 tools/check_damage_data.py` (`52/52 PASS`), `check_gun_placement.py`, `check_side_profile.py`, `check_normal_maps.py --kind all`, `test_aircraft_model_integrity.py`.
- Full `tools/run_gates.sh` (`GATE PASSED`) + verified Sopwith Camel CW rotary right-turn precession test & inspected Gallery/cockpit renders.

## Risks and decisions

- `sopwith-camel` must feel genuinely exhilarating and demanding (authentic gyroscopic precession and short-coupled agility) while remaining take-off-stable for `TakeoffPilot` and controllable by human pilots who coordinate rudder and blip switch.

## Remaining work

- None (all Entente Wave 1 aircraft complete; WW1 SP adversary pairings wired `fokker-dr1 <-> sopwith-camel`, `albatros-dva <-> sopwith-triplane`, `nieuport-17 -> albatros-dva`).

## Changelog

- 2026-12-31 — Initial spec created under ADR-0072.
- 2026-12-31 — Implemented `nieuport-17`, `sopwith-triplane`, and `sopwith-camel` end-to-end (52 flyable aircraft), verified CW Clerget 9B right-turn gyroscopic precession, 6-aileron/4-aileron articulation, 0-defect hero cockpits, 53/53 takeoff goldens, and visually inspected exterior & cockpit Gallery renders.
