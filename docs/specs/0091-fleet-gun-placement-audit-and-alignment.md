# 0091 — Fleet Gun & Turret Placement Audit, Kinematics Alignment and CI Gate

**Status:** done (pending merge)
**Updated:** 2026-12-24
**Area:** aircraft data, combat, rendering, tools

> **Related:** [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md) (Pillar A),
> [ADR-0009](../adr/0009-aircraft-visual-review-loop.md),
> [ADR-0010](../adr/0010-blueprint-driven-aircraft.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [weapon fire & ballistics research](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0092](0092-ballistics-ammunition-belts-and-impact-fidelity.md),
> [Spec 0093](0093-daylight-muzzle-flash-and-caliber-tracers.md).

## Goal

Align every fixed forward gun and defensive turret across all **33 aircraft** (`117` fixed slots,
`45` turret mounts / `73` barrels) with measured `*_lod0.glb` exterior geometry from a single
canonical data source (`aircraft.json` + `gunners.json`), fix multi-barrel turret kinematics and the
8-gun muzzle-FX truncation bug, resolve unsynchronized propeller-arc penetrations, and lock placement
accuracy permanently with an automated CI validator (`tools/check_gun_placement.py`).

## Current State

Per the forensic 33-aircraft audit in
[`weapon-fire-visualization-and-ballistics.md`](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md)
(§1):

- **27 of 33 aircraft** have material placement errors (`0.15–5.26 m`) between `aircraft.json` /
  `gunners.json` and `*_lod0.glb` (`4 OK`: `ar234-b2`, `c47`, `ho229-v3`, `p47b`; `2 minor`:
  `halifax-b3`, `ju52-3m`):
  - **Inverted Body `Z` (`-Z` UP instead of `+Z` DOWN):** `hurricane-mk2b`, `mosquito-fb6` (nose
    `.303`), `p51d-25`, `spitfire-mk2a`, `spitfire-mk9`.
  - **Swapped weapon bays:** `bf110-g4` (upper `MK 108` vs lower `MG 151/20`), `p38j` (lower `.50`
    above upper `.50`), `spitfire-mk9` (Hispano vs `.50` swapped inboard/outboard vs C-wing GLB).
  - **Propeller-arc penetrations in BOTH GLB & data:** `p51d-25` inner `.50 M2` (`|Y|=1.25 m <
    R_prop=1.70 m`) and `spitfire-mk14` inboard `.50 M2` (`|Y|=1.15 m < R_prop=1.59 m`).
  - **Severe bomber turret displacement & invalid arcs:** `lancaster-b1` mid-upper (`+5.26 m` fwd),
    `b26b` dorsal (`+4.95 m` fwd), `b25j` waist (`-2.5 m` aft), `b17g` radio (`+2.03 m` fwd AND
    `az=[-60, 60]` fires forward through the cockpit), `he111-h16` ventral (`+1.94 m` fwd, 360° arc,
    twin `MG 81Z` modeled vs `count: 1`), `ju88-a4` nose (`+0.68–1.05 m` ahead of nose in empty air)
    and ventral (`+1.32 m` below belly in empty air, 360° arc, twin modeled vs `count: 1`).
- **C# FX & kinematics bugs:**
  - `SpitfireCombatFx.cs:35` `MaxMuzzleNodes = 8` silently drops slots `8–11` on 12-gun
    `hurricane-mk2b` (`R3–R6` emit zero flashes, smoke, or spent cases).
  - `SpitfireCombatFxModel.cs:22-35` hardcodes 6 C-wing ports for `spitfire-mk9`, diverging from
    `spitfire-mk9/aircraft.json`; `CombatVisual.cs:659` skips the 65 ms muzzle-blend block because
    `SlotHasBelt == true`, leaving Spitfire tracers `0.6–1.2 m` off the muzzle flashes.
  - `GunnerSystem.cs:677-679` offsets multi-barrel shots by fixed `0.30 m` along aircraft Body `+Y`
    regardless of turret azimuth, spawns at `PivotBody` with zero barrel-length projection, and
    cannot represent split quad-turret spacing (`halifax-b3` `±0.30/±0.37`, `lancaster-b1`
    `±0.18/±0.30`).
  - `GunnerVisual.cs:150-156` places one static flash at turret pivot and ignores `b24j`
    `BallTurretLift` vertical displacement.

## Requirements and Constraints

- **Coordinate invariant:** Sim Body `(X_fwd, Y_right, Z_down)` matches Godot model local via
  `godot = (body.Y, -body.Z, -body.X)` within `<= 0.05 m` for all modeled barrels/ports and
  `<= 0.10 m` for modeled turret breeches/tips.
- **Zero-allocation & determinism (ADR-0007):** All turret-local barrel math in `GunnerSystem` uses
  `DeterministicMath` and `0 B` in `Step`. `MaxMuzzleNodes = 16` preallocates fixed arrays at init.
- **File-size ratchet (`tools/file_size_baseline.json`):** `SpitfireCombatFx.cs` (`1,769/1,769`) and
  `CombatVisual.cs` (`1,561/1,561`) have `0` lines of headroom; `GunnerSystem.cs` (`1,129/1,200`)
  has `71`. Any new C# code must live in new `partial class` files (`<= 1,200` lines each).
- **Art & licensing (ADR-0009, ADR-0015):** Blender edits (`build_p51d.py`, `build_spitfire_mk14.py`)
  remain Protected (`LICENSE-ASSETS.md`) and require reimport + Gallery snapshot check;
  `tools/check_gun_placement.py` and C# changes are MIT.
- **Non-regression:** All `33 / 33` takeoff goldens remain bit-identical.
- **Parallel worktree ownership & merge-order seam (`0091 → 0092 → 0093`):**
  - *Exclusive files/keys owned by 0091:* `aircraft.json` geometry/placement keys (`muzzle`,
    `synchronized`, `chute`, `visualMuzzles`, optional `muzzleArchetype`), `gunners.json`
    geometry/arc keys (`pivot`, `barrelLengthM`, `barrelLateralOffsetsM`, `retractNode`,
    azimuth/elevation limits), `tools/check_gun_placement.py`, `tools/blender/build_p51d.py` &
    `build_spitfire_mk14.py`, `SpitfireCombatFx.Muzzles.cs`, `GunnerSystem.Muzzles.cs`, and
    gun-port/chute cleanup in `SpitfireCombatFxModel.cs` / `CombatVisual.cs`.
  - *Shared seams:* `aircraft.json` ballistic keys belong to Spec 0092; `GunnerSystem.Ballistics.cs`
    belongs to Spec 0092; `SpitfireCombatFx.cs` / `GunnerVisual.cs` / `CombatVisual.cs` visual
    upgrades belong to Spec 0093 (which rebases after `0091 → 0092`).

## Plan

1. [x] **Schema & C# muzzle/turret foundation (no behavior drift yet):**
   - Raise `SpitfireCombatFx.MaxMuzzleNodes` from `8` to `16` (extracting fixed-gun muzzle setup into
     a partial file `game/scripts/SpitfireCombatFx.Muzzles.cs` so `SpitfireCombatFx.cs` shrinks).
   - Extend `GunnerDefinition` (`gunners.json`) with optional `barrelLengthM`,
     `barrelLateralOffsetsM[]`, `retractNode` (e.g., `"BallTurretLift"` for `b24j`), and optional
     `muzzleArchetype`; add optional `synchronized: bool`, `chute`, `visualMuzzles[]`, and optional
     `muzzleArchetype` fields on `WeaponDefinition` (`aircraft.json`).
   - Implement turret-local orthonormal right-axis calculation (`right = normalize(cross(curDirBody,
     upRef))`) in `GunnerSystem` (`GunnerSystem.Muzzles.cs` partial) so every turret projectile and
     `GunnerVisual` flash spawns at `pivot + curDirBody * barrelLengthM + right * lateralOffset`,
     and track `BallTurretLift` vertical offset in `GunnerVisual`.
2. [x] **Fighter fixed-gun alignment (16 aircraft, `aircraft.json`) & Spitfire override retirement:**
   - Update all defective single- and twin-engine fixed-gun `aircraft.json` muzzle coordinates to the
     measured `*_lod0.glb` coordinates in [`weapon-fire-visualization-and-ballistics.md`](../research/combat-and-armament/weapon-fire-visualization-and-ballistics.md)
     §1.3: `bf109-f2`, `bf109-g6`, `bf109-k4`, `bf110-g4` (swap upper `MK 108` / lower `MG 151/20`),
     `fw190-a8`, `fw190-d9`, `hurricane-mk2b` (12× Z-flip fix), `me163-b1a`, `me262-a1a`,
     `mosquito-fb6` (nose Z-flip + belly X), `p38j` (fix inverted lower `.50` Z + stagger),
     `p47d-25`, `spitfire-mk2a` (8× Z-flip + X), `tempest-v`, `typhoon-1b`, `a20g`, `b25j`, `b26b`.
   - Mark true synchronized prop-arc guns (`bf109-f2/g6/k4` cowl & hub, `fw190-a8/d9` cowl & inner
     wing-root) with `"synchronized": true`.
   - Align `spitfire-mk9/aircraft.json` to the MH434 C-wing GLB while preserving its **4-slot
     combat balance**: slots `0/1` (`2× Hispano`) move to `(+2.718, ±1.830, +0.120)` and slots `2/3`
     remain `2× .50 M2` slots declaring `visualMuzzles[]` at `(+2.099, ±2.580, +0.047)` / `(+2.075,
     ±2.900, +0.015)` with data-authored `chute` offsets. Retire **only** the gun-port and
     ejection-chute constants from `SpitfireCombatFxModel.cs` (keeping its wingtip, radiator,
     engine, and contrail anchors intact) and delete the dead `ComputeMuzzleBlendWeight` branch from
     `CombatVisual.cs`.
3. [x] **Bomber turret placement, barrel metadata & firing-arc fixes (11 `gunners.json` files):**
   - Correct pivots, `barrelLengthM`, and `barrelLateralOffsetsM[]` across all defective and minor
     bombers from §1.3: `b17g` (all 9 mounts + staggered waists + **fix `radio` arc `[-60, 60]` →
     `[120, 240]`, `el=[0, 60]`**), `b24j` (all 6 mounts + staggered waists + `BallTurretLift`),
     `b25j` (dorsal `-1.8 m` fwd, staggered waists, tail), `b26b` (dorsal `-4.95 m` aft, waists,
     tail), `bf110-g4` (rear `MG 81Z`), `halifax-b3` (`±0.30/±0.37` quad offsets), `he111-h16` (all
     5 mounts, restrict dorsal/ventral arcs aft, reconcile ventral twin `MG 81Z`), `ju52-3m`
     (B-Stand pintle), `ju88-a4` (pull nose inside nose tip, lift dorsal/ventral into fuselage/Bola,
     restrict aft arcs, reconcile twin `MG 81Z`), `lancaster-b1` (mid-upper `-5.26 m` aft, nose,
     tail `±0.18/±0.30`), `wellington-bx` (nose Z down `0.55 m`).
   - Add `a20g/gunners.json` for its already-modeled dorsal twin-`.50` Martin 250CE & ventral `.50`
     tunnel gun (or explicitly gate and track in remaining work if deferred to Spec 0011).
4. [x] **Propeller-arc clearance on `p51d-25` and `spitfire-mk14`:**
   - Update `p51d-25` (`tools/blender/build_p51d.py` + `p51d-25/aircraft.json`) to shift the 6× `.50`
     wing ports outboard of `R_prop = 1.70 m` (`|Y| ≈ 1.88, 2.12, 2.35 m`) and fix the Z-flip
     (`Z ≈ +0.52..+0.60`), and update `spitfire-mk14` (`tools/blender/build_spitfire_mk14.py` +
     `spitfire-mk14/aircraft.json`) to place its inboard E-wing `.50 M2` bay at historical `|Y| ≈
     1.83 m` (clearing `R_prop = 1.59 m`). Re-export LODs, run `godot --headless --path game
     --import`, revert stray `.import`/bus diffs, and verify via Gallery snapshots (ADR-0009).
   - *(Fallback rule if Blender rebuild is split into a follow-up art commit: align `aircraft.json`
     to current GLB tips first with an explicit allowlist entry in `check_gun_placement.py` citing
     this step, then remove the allowlist entry once the GLBs are rebuilt.)*
5. [x] **Automated CI placement validator (`tools/check_gun_placement.py`) & xUnit tests:**
   - Implement `tools/check_gun_placement.py` parsing all 33 `aircraft.json`, `gunners.json`, and
     `*_lod0.glb` meshes to verify: (a) every fixed muzzle sits within the aircraft/wing bounding
     envelope (`<= 0.12 m` of surface/barrel cluster), (b) no Body `Z` sign inversion on low-wing
     aircraft, (c) unsynchronized fixed guns clear `R_prop + 0.05 m`, (d) every turret pivot sits
     inside/on the fuselage hull (`<= 0.25 m` tolerance) and has valid non-self-intersecting firing
     arcs (`b17g` radio aft, dorsal/ventral non-cockpit), and (e) `SlotCount <= MaxMuzzleNodes`.
   - Wire `check_gun_placement.py` into `tools/run_gates.sh` (`python` tier) and add unit tests in
     `tests/IronSkies.FlightModel.Tests/` covering turret-local multi-barrel perpendicular offsets,
     `barrelLengthM` tip projection, quad-turret asymmetric spacing, and `b17g` radio aft arc.

## Acceptance and Verification

```bash
python3 tools/check_gun_placement.py
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh --changed main
```

**Measurable criteria:**
- `python3 tools/check_gun_placement.py` exits `0` across all `33` aircraft (`0` errors).
- `hurricane-mk2b` emits muzzle FX and spent cases on all `12 / 12` slots (unit-verified).
- `b17g` radio turret azimuth range is aft-only (`[120, 240]`), never firing forward through the
  cockpit.
- Broadside-aimed multi-barrel turrets (`b17g` top/ball, `lancaster-b1` tail, `halifax-b3` dorsal)
  space barrels perpendicular to `curDirBody` and spawn at `barrelLengthM` tip (unit-verified).
- `spitfire-mk9` has zero hardcoded muzzle coordinates in C# (`SpitfireCombatFxModel` port table
  removed).
- All `33 / 33` takeoff goldens pass unchanged; all modified/new C# files pass
  `tools/check_file_sizes.py`.

## Risks and Decisions

- **Missing 3D barrels on 4 legacy models** (`bf109-f2` MG 17 troughs, `wellington-bx` tail FN.20 &
  beam guns, `hurricane-mk2b` & `spitfire-mk2a` painted wing-LE patches): Spec 0091 aligns their
  JSON coordinates to the verified hull/wing-LE surfaces and records adding optional 3D bores/turret
  glazing as art polish under [Spec 0011](0011-aircraft-roster.md).
- **Re-pinning `--gunner-test` goldens:** Shifting severely displaced turret pivots (`b17g`,
  `lancaster-b1`, `ju88-a4`) by `1–5 m` may slightly alter AI gunner sightlines; verify
  `--gunner-test` before committing Step 3 and document any expected delta.

## Remaining Work

1. Optional art polish tracked under [Spec 0011](0011-aircraft-roster.md): re-bake `p51d-25` wing
   cordite soot streaks in `tools/blender/build_p51d_skin.py` (`(1.25, 1.70, 2.15)` → `(1.88, 2.12,
   2.35)`), and add optional 3D barrels/bores on the 4 legacy models (`bf109-f2`, `wellington-bx`,
   `hurricane-mk2b`, `spitfire-mk2a`).

## Changelog

- 2026-12-24 — done (pending merge) — Completed Steps 1–5: raised `SpitfireCombatFx.MaxMuzzleNodes`
  to 16 (`SpitfireCombatFx.Muzzles.cs`), added turret-local perpendicular multi-barrel kinematics
  (`GunnerSystem.Muzzles.cs`) and `BallTurretLift` tracking (`GunnerVisual.cs`), aligned fixed guns
  across 21 aircraft and retired `SpitfireCombatFxModel` gun-port overrides, aligned all 11 bomber
  `gunners.json` files (fixing `b17g` radio aft arc `[120, 240]`, `he111-h16`/`ju88-a4` aft arcs &
  twin barrels) and added `a20g/gunners.json`, shifted `p51d-25` and `spitfire-mk14` wing gun ports
  outboard of their propeller discs in Blender/LOD0-2, and wired `tools/check_gun_placement.py` into
  `tools/run_gates.sh` (`python` tier) with `GunPlacementAndMuzzleTests`.
- 2026-12-24 — proposed — Initial spec created from 33-aircraft forensic audit and ADR-0045 Pillar A.
