# 0096 — Boeing B-17G Flying Fortress Non-Pilot Crew and Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, rendering, art, camera, tools

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0047](../adr/0047-b17g-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [`b17g/gunners.json`](../../game/assets/aircraft/b17g/gunners.json),
> [`b17g/bombing.json`](../../game/assets/aircraft/b17g/bombing.json),
> [`b17g/validation.md`](../../game/assets/aircraft/b17g/validation.md),
> [`tools/blender/build_b17g.py`](../../tools/blender/build_b17g.py).

## Goal

Deliver historically accurate, fully playable first-person 3D interiors, physical/collimated sights,
articulated exterior turrets, corrected fire-control/kinematics data, and automatic Spec 0069 level
autopilot handoff across all **10 non-pilot stations** (`9` defensive gun mounts / `13 × .50 AN/M2`
barrels plus the glazed-nose **Norden M-9** bombardier compartment) on the Boeing B-17G-30-BO
Flying Fortress (`42-31909` *"Nine-O-Nine"* in 1944 ETO Cheyenne/staggered-waist fit).

## Current State

Measured from the codebase audit (#8), live 37-shot Godot visual audit (#11), and primary USAAF
historical manuals (ADR-0047):

- **Data defects in [`b17g/gunners.json`](../../game/assets/aircraft/b17g/gunners.json):**
  - `chin` (`Bendix Model D`): wrongly sets `computingSight: true` (historically non-computing
    `N-6A` reflector on remote handlebar), clips azimuth to `[-70, 70]` vs `[-86, 86]`, overspeeds
    slew at `60/60°/s` vs `12/33°/s`, and under-loads ammo (`200` vs `365 rpg`).
  - `cheek_l` & `cheek_r`: both declare `azimuth: [-35, 35]` (firing forward through the nose cone
    instead of outboard port/starboard!), lack inner nacelle/prop occlusion, and carry `200` vs
    `305 rpg`.
  - `top` (`Sperry A-1A`): overspeeds slew nearly `3×` (`90/90°/s` vs T.O. 11-45C-1 `34/28°/s`),
    lacks cockpit/propeller interrupters, and caps at `400` vs `500 rpg` std combat load.
  - `ball` (`Sperry A-2`): **omits `computingSight: true`** (historically **Sperry K-4** gyro
    computing sight!), overspeeds slew (`60/60°/s` vs AN 11-45G-1 `45/30°/s`), lacks tailwheel/prop
    occlusion, and under-loads ammo (`200` vs `500 rpg`).
  - `waist_l` & `waist_r` (`K-6`): tight `±60..120°` arcs vs `±45..135°`, zero tailplane/wing-TE
    occlusion, `200` vs `600 rpg`.
  - `tail` (`Cheyenne`): conflates Cheyenne/Stinger with `N-6A` sight (Cheyenne used `N-8`) and
    overstated `±80°`/`-40..+70°` vs `±60°`/`±45°`; ammo `400` vs `565 rpg`.
  - `radio` (`K-5`): **`occlusion: []` lets the gunner aim and fire straight through the vertical
    tail fin with a green bore pip!** Ammo `200` vs `300 rpg`.
  - [`b17g/validation.md`](../../game/assets/aircraft/b17g/validation.md) claims standard *"Stinger"*
    tail while [`build_b17g.py`](../../tools/blender/build_b17g.py) builds the Cheyenne tail and
    staggered waist windows.
- **Visual & 3D defects in `b17g_lod0.glb` and runtime cameras:**
  - All `9` exterior turrets/guns are baked static into `ExteriorGunMetal` (`0` animated `Turret_*`/
    `Gun_*` nodes); `GunnerCameraRig` floats `+0.87–2.31 m` outside the hull in empty air (`chin`,
    `cheek_l/r`, `tail` show 100% empty sky; `ball`, `top`, `waist_l/r`, `radio` show bare hull skin
    with zero guns/interiors).
  - Single-sided (`doubleSided=False`) `BallTurret` (`metal_hub`) is backface-culled from inside
    (`0.38 m BACK CULLED`); `ChinTurret` is a solid opaque closed loft; `CheekWinBack*`/`WaistWinBack*`
    are uncarved 8-tri glass stickers over solid skin with 24–28 tri gun tubes; `RadioRoomSides` is a
    solid dark wedge over an uncarved spine.
  - Bombardier view (`--camera bombardier`) renders a primitive 3-cylinder Norden dummy + floating
    torus + hovering box over crude exterior Perspex ribs.
- **Pinned test sensitivity:** `--gunner-test` (`gate_gunner` in `tools/run_gates.sh`) currently
  pins `b17g` at `rounds=1248 hits=2 deterministic`; fixing `b17g/gunners.json` and AI rear-arc logic
  will deterministically change this golden.

## Requirements and Constraints

- Implements [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and
  [ADR-0047](../adr/0047-b17g-non-pilot-stations.md) on top of
  [Spec 0095](0095-non-pilot-crew-stations-core.md) core infrastructure.
- **Licensing (ADR-0015):** `tools/blender/build_b17g_stations.py`, `b17g_stations.glb`, and edits to
  `tools/blender/build_b17g.py` remain **Protected project-original art** (`LICENSE-ASSETS.md`);
  JSON data and C# hookups remain MIT.
- **Zero-allocation & file-size ratchet (ADR-0007 / Spec 0039):** Zero steady-state per-frame heap
  allocations; every touched C# / Python tool file (excluding `build_b17g*.py`) stays `<= 1,200`
  lines.
- **Hardware locks & isolation:** Wrap Blender builds in `flock /tmp/iron-skies-blender.lock` and
  windowed Godot GPU captures in `flock /tmp/iron-skies-gpu.lock` with isolated `XDG_DATA_HOME`.
  Never touch `~/.local/share/godot/app_userdata/Iron Skies/settings.cfg`.
- **Placement & visual gates:** Must pass `tools/check_gun_placement.py`, Godot headless `--import`
  (reverting stray `.import` / `default_bus_layout.tres`), and `33/33` unchanged takeoff goldens.

## Target Configuration and 3D Assets

### Target `b17g/gunners.json` & Crew Manifest (`10` Crew, `10` Non-Pilot Stations)

All `9` mounts use `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
`feedKind: "belt"`). Every non-pilot station sets `RequiresLeavingPilotSeat = true`.

| Station | `CrewMemberId` | Pivot (Body m) | Count | Ammo (rpg) | Az / El (deg) | Slew (°/s) | Powered | Computing Sight | Sight Type | Key Occlusion Cones |
| --- | --- | --- |---:|---:| --- | --- | --- | --- | --- | --- |
| `bombardier` | `bombardier` | `[5.86, 0.0, 0.86]` | — | — | Norden M-9 / C-1 | — | — | — | `norden-m9` | Glazed nose flat optical panel |
| `chin` | `bombardier` | `[4.57, 0.0, 2.06]` | 2 | `365` | `[-86, 86]` / `[-46, 26]` | `33 / 33` | `true` | `false` | `n-6a` (remote) | Aft belly `[-1,0,0]` 25°; nose overhead `[0.35,0,-0.94]` 22°; own nose at full elevation: spec 0119, values in `gunners.json` |
| `cheek_l` | `navigator` | `[4.41, -1.13, 0.99]` | 1 | `305` | `[-75, -10]` / `[-25, 25]` | `45 / 45` | `false` | `false` | `ring-bead` | Port inner nacelle `[-0.55,-0.83,0]` 16° |
| `cheek_r` | `bombardier` | `[4.41, 1.13, 0.99]` | 1 | `305` | `[10, 75]` / `[-25, 25]` | `45 / 45` | `false` | `false` | `ring-bead` | Stbd inner nacelle `[-0.55,0.83,0]` 16° |
| `top` | `flight_engineer` | `[0.61, 0.0, -0.74]` | 2 | `500` | `[-180, 180]` / `[0, 85]` | `34 / 28` | `true` | **`true`** | **`sperry-k3`** | Down `[0,0,1]` 55°; fin `[-1,0,-0.12]` 12°; cockpit/props `[0.92,±0.35,0.18]` 14° |
| `ball` | `ball_gunner` | `[-4.13, 0.0, 2.18]` | 2 | `500` | `[-180, 180]` / `[-89, 0]` | `45 / 30` | `true` | **`true`** | **`sperry-k4`** | Up `[0,0,-1]` 55°; tailwheel `[-0.99,0,0.10]` 10°; props `[0.85,±0.50,-0.10]` 12° |
| `waist_l` | `waist_gunner_l` | `[-7.53, -1.17, 0.89]` | 1 | `600` | `[-135, -45]` / `[-30, 40]` | `45 / 45` | `false` | `false` | `ring-bead` | Port tailplane `[-0.86,-0.50,0]` 14°; wing TE `[0.78,-0.62,0]` 14° |
| `waist_r` | `waist_gunner_r` | `[-7.98, 1.15, 0.88]` | 1 | `600` | `[45, 135]` / `[-30, 40]` | `45 / 45` | `false` | `false` | `ring-bead` | Stbd tailplane `[-0.86,0.50,0]` 14°; wing TE `[0.78,0.62,0]` 14° |
| `tail` | `tail_gunner` | `[-15.81, 0.0, 0.73]` | 2 | `565` | `[120, 240]` / `[-45, 45]` | `55 / 50` | `false` | `false` | `n-8` | Tailplane tips `[0.45,±0.89,0]` 14° |
| `radio` | `radio_operator` | `[-4.33, 0.0, -0.37]` | 1 | `300` | `[135, 225]` / `[5, 65]` | `45 / 45` | `false` | `false` | `ring-bead` | **Vertical fin `[-0.97,0,-0.24]` 14°** |

### 3D Assets & Runtime Hookup

- **Interior builder (`tools/blender/build_b17g_stations.py` → `game/assets/aircraft/b17g/model/b17g_stations.glb`):**
  Constructs all 10 first-person interior stations using `tools/blender/gunner_station_kit.py` and
  [Spec 0095](0095-non-pilot-crew-stations-core.md)'s canonical hierarchy (`Station_<id>_Root`,
  `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`,
  shaded with `cockpit_rigid.gdshaderinc`):
  1. Shared nose compartment (ANA 611 green, blown Perspex cone + flat bomb glass, detailed Norden
     M-9 pedestal replacing primitive dummy, swing-down Bendix handlebar + collimated N-6A for `chin`,
     recessed cheek ports + M2 breeches/spade grips/brass bags for `cheek_l/r`).
  2. Sperry A-1A upper turret (ribbed dome, twin M2 breeches, 375-rd saddle cans, dual-axis yoke,
     live collimated **Sperry K-3** gyro reticle).
  3. Sperry A-2 cast-aluminum 44-in ball turret (inward-facing sphere, armored viewing disc, foot
     stirrups, twin M2 breeches, dual grips, live collimated **Sperry K-4** gyro reticle, gimbal-safe
     upside-down pitch basis).
  4. Staggered K-6 waist bay (unpainted Alclad stringers, framed enclosed Plexiglas windows, K-6
     rail/swivel, M2 breeches, ring-and-bead sights, brass chutes).
  5. Radio room dorsal hatch (opened overhead Plexiglas frame + wind deflector, BC-348/BC-375 radio
     racks below, K-5 M2 + ring-and-bead sight).
  6. Cheyenne tail compartment (adjustable seat, thick sloped bulletproof front glass + wrap-around
     sides, lower armour plate, counterbalanced twin M2 gimbal, overhead linked **N-8** reflector).
- **Exterior articulation & cutaways (`tools/blender/build_b17g.py` + `AircraftVisual`):**
  Export separate `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 9 mounts on
  `b17g_lod0.glb`, carve true cheek, waist, and radio-hatch skin openings, make ball sphere
  double-sided, and tag `ExteriorHideCap_<id>` so `SetActiveCrewStation` hides only the occupied
  exterior dome/dummy head while driving all exterior turrets from live `GunnerSystem` angles.

## Plan

1. [x] **Update `b17g` data & docs (`gunners.json`, optional `crew.json`, `bombing.json`, `validation.md`):**
   - Apply the exact target crew manifest, arcs, slew rates, `computingSight` fixes (`chin=false`,
     `top=true`, `ball=true`), ammo capacities, sight types, and occlusion cones (including `radio`
     tail-fin cone and outboard `cheek_l/r` arcs) in `game/assets/aircraft/b17g/gunners.json` (plus
     `crew.json` for `bombardier` dual-role `crewMemberId`/`planformNormPos`).
   - Reconcile `game/assets/aircraft/b17g/validation.md` to document the 1944 ETO Cheyenne tail &
     staggered K-6 waist fit matching `build_b17g.py`.
   - Re-verify and re-pin the deterministic `--gunner-test` golden in `Main.TestGunnerAndFormation.cs`
     / unit tests (recording exact old vs new `rounds`/`hits` delta).
2. [x] **Upgrade exterior `tools/blender/build_b17g.py` (`b17g_lod0.glb`) & `AircraftVisual`:**
   - Separate articulated `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes and
     `ExteriorHideCap_<id>` tags for all 9 mounts, carve cheek/waist/radio skin openings, fix
     single-sided ball sphere, rebuild LOD0/LOD1/LOD2 under `flock /tmp/iron-skies-blender.lock`,
     reimport via Godot headless, and verify `validate_aircraft.py`, `check_gun_placement.py`, and
     `check_crew_stations.py`.
3. [x] **Build hero first-person stations (`tools/blender/build_b17g_stations.py` → `b17g_stations.glb`):**
   - Author all 6 compartment interiors covering all 10 non-pilot stations (including detailed Norden
     M-9 nose replacing `BombardierCameraRig`'s primitive dummy), bake PBR textures, and reimport.
4. [x] **Wire `b17g` station views, K-3/K-4 sights, exterior cutaways & autopilot handoff:**
   - Hook `b17g_stations.glb` into `GunnerVisual`, `GunnerCameraRig`, `BombardierCameraRig`, and
     `AircraftVisual.SetActiveCrewStation`; verify gimbal-safe ball turret pitch, live K-3/K-4 gyro
     deflection, `bombardier` dual-role linkage (`bombardier` + `chin` + `cheek_r`), and Spec 0069
     auto-level handoff on leaving the pilot seat.
5. [x] **Live GPU visual verification across all 10 stations + ADS + chase & gate sweep:**
   - Capture and inspect live screenshots of every station (compartment + ADS sight view), bombardier
     nose, and exterior chase with slewing turrets; verify zero floating cameras, zero un-occluded
     tail-fin fire, zero 2D HUD crosshairs, and passing `run_gates.sh`.

## Acceptance and Verification

```bash
# 1. Rebuild exterior & interior station GLBs (Blender lock)
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b17g.py
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b17g_stations.py

# 2. Mandatory Godot headless reimport (revert stray default_bus_layout.tres / terrain *.import)
XDG_DATA_HOME=/tmp/iron-skies-reimport-xdg godot --headless --path game --import
git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true

# 3. Data, placement, build & deterministic unit tests
python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/validate_aircraft.py --aircraft b17g
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Gunner|FlightAssist|Bombing|B17g"
dotnet build game/IronSkies.Game.csproj

# 4. Live GPU visual verification (every station + ADS + bombardier + exterior articulated chase)
flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME=/tmp/iron-skies-qa-b17g \
  godot --path game scenes/Main.tscn -- --aircraft b17g --crew-station-test --screenshot-dir /tmp/iron-skies-qa-b17g/shots

# 5. Full integration gate sweep (incl. re-pinned --gunner-test)
./tools/run_gates.sh --changed origin/main
```

Expected:
- `check_gun_placement.py`: `0` errors across all 9 `b17g` mounts (`13` barrels).
- All `10` non-pilot stations render complete 3D compartments/turrets + 3D sights (zero empty-sky
  floating cameras, zero 2D arcade crosshairs, zero backface-culled ball interior, zero radio tail-fin
  shoot-through).
- Entering any of the 10 stations while airborne auto-engages Spec 0069 level autopilot (or preserves
  `C-1` in bombardier mode); returning to `F1` keeps smooth stick-breakout recovery.

## Risks and Decisions

- **Golden re-pin (`--gunner-test`):** Changing `b17g/gunners.json` (ammo, slew, arcs, `K-4` ball
  computing sight, `N-6A` chin non-computing sight) and Spec 0095's AI rear-arc fix will change the
  `rounds=1248 hits=2` golden in `Main.TestGunnerAndFormation.cs`. Re-pin transparently after unit
  and visual verification.
- **Bendix remote chin UX:** Player views the target from the bombardier's remote N-6A sight column
  inside the Plexiglas nose cone rather than floating inside the unmanned exterior chin pod
  ([ADR-0047](../adr/0047-b17g-non-pilot-stations.md)).
- **File size budget:** Keep `b17g_stations.glb` compact via shared `gunner_station_kit.py` meshes
  and texture atlases (ADR-0013).

## Remaining Work

- None (all 10 non-pilot stations delivered, `b17g_stations.glb` = `1.74 MiB` / `35,760` tris, `b17g_lod0.glb` = `49,913` tris, `--gunner-test` re-pinned at `rounds=682 hits=0 deterministic`, Round 2 live GPU QA PASS across `ball` Track/`-90°` ADS, `top` Track/ADS clear of offset mast, `bombardier` Norden M-9, `chin` + clean 11-station schematic, carved `waist_l`/`waist_r`/`cheek_l`, `radio`, and `tail`). Low-priority cosmetic polish: widen rectangular interior waist-wall flanges slightly to seal thin extreme-edge peripheral sky slivers.

## Changelog

- 2026-12-25 — proposed — Initial per-aircraft non-pilot crew & gunner stations spec for `b17g` implementing ADR-0046 and ADR-0047.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed all 10 stations (`b17g_stations.glb`, carved exterior apertures, articulated turrets, ADR-0047 data/crew manifest, `--gunner-test` golden `682/0`, Round 2 live GPU QA PASS); marked **done**.
