# 0061 — WW2 Bombing Systems, Optical Sights, Bombardier Stations & Procedural Ordnance

**Status:** proposed
**Updated:** 2026-12-20
**Area:** flight-model, combat, cameras, UI, rendering, aircraft data, net, localization

> **Related:** [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md),
> [WW2 Bombing Research](../research/ww2-bombing/README.md),
> [Spec 0054](0054-train-bombing-bombbay-and-promo-set.md).

## Goal

Deliver authentic WW2 bombing end-to-end across all 27 fleet aircraft (25 bomb-capable types +
unarmed `c47`/`p47b`): wind-aware free-fall physics, selectable fuzes, water-skip ricochet,
animated/drag-coupled bomb bays with release interlocks for all 11 internal-bay bombers, `ju88-a4`
dive brakes & *Sturzflugautomatik*, engine-free bombsight solver + PD autopilot handoff,
period-authentic optical eyepiece overlays, procedural weathered PBR ordnance with persistent
racks/pylons/rails, conflict-free key/HOTAS bindings, and 29-locale parity — with zero regressions
to existing take-off, strike, blast, or net smoke tests.

## Current State

- `src/IronSkies.FlightModel/Combat/StoreSystem.cs` (`915 / 1,200` lines): `Single`/`Pairs`/
  `Salvo`/`Train`, no wind term, no water-skip bounce, no selectable fuze, no bay interlock.
- `game/scripts/StoreVisual.cs` (`489` lines): flat nation tint + single yellow band; rails and
  pylons are children of released projectile nodes (fly off on release).
- `game/scripts/StoreVisual.BombBay.cs` (`127` lines): line 42 filters `|Y| > 0.90`, hiding
  Halifax's 6 inner-wing bomb cells (`Y = ±1.80..±2.90 m`).
- `game/scripts/BombBayVisual.cs` (`316` lines): only 4/11 internal-bay bombers; `b17g` and
  `b24j` exterior doors use Olive Drab instead of `scheme.json` Neutral Gray / Aluminum.
- Baseline line caps (`tools/file_size_baseline.json`): `AircraftSimulator.cs` **`1,695`**,
  `NetProtocol.cs` **`2,397`**, `NetworkServer.cs` **`1,714`** — all at exact cap (must use
  partial/companion files).
- `game/assets/locale/en.json`: `707` keys across `29` locales (`tools/check_locales.py`).

## Requirements and Constraints

- **Determinism & zero allocation:** `src/IronSkies.FlightModel/` uses `double` +
  `DeterministicMath` only; `0 B/step` in `AircraftSimulator.Step`, `StoreSystem.Step`,
  `BombsightModel.Solve`, and `BombingAutopilot.Step`.
- **File-size ratchet (`tools/check_file_sizes.py`):** New C#/Python files `<= 1,200` lines;
  grandfathered files (`AircraftSimulator.cs`, `NetProtocol.cs`, `NetworkServer.cs`) must not grow.
- **ADR-0015 & package size:** 100% original procedural `ArrayMesh` + PBR `ImageTexture`
  (`0` external downloads, `0` GLB re-bakes; target `< 1 MiB` total repo delta).
- **Clean HUD (`owner-preferences.md`):** Optical reticles appear **only** inside bombardier /
  sight views (and cockpit PDI / `Stuvi 5B` combiner). Zero arcade 3D floating CCIP markers.
- **Backward compatibility:** Absent `bombing.json` = legacy behaviour; default `wind = Vec3.Zero`
  and arming-vane delay off preserves existing `--strike-test`, `check_takeoffs.py`, and Spec 0057
  goldens; `TypeInputBrakes` (`15`) still decodes cleanly.
- **29-locale parity (ADR-0029):** Every new `FlightAction` and HUD string is mirrored in all 29
  locale bundles and passes `python3 tools/check_locales.py`.

## Wave 3 File-Ownership Blueprint & Contracts

Zero overlapping file edits between parallel workers:

| Wave / Worker | Owned Files (Exclusive) |
| --- | --- |
| **3A `fm-core`** | `src/IronSkies.FlightModel/Combat/{BombsightModel.cs,BombingAutopilot.cs,BombBayState.cs,BombingSpec.cs,BombingSpecLoader.cs,StoreSystem.Bombing.cs,DiveBrakeState.cs}` (NEW); minimal edits to `StoreDefinition.cs`, `StoreLoader.cs`, `StoreSystem.cs` (add `partial` to `public sealed class StoreSystem`, `915/1,200`), `LoadoutDefinition.cs`, `LoadoutLoader.cs`; new `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.Bombing.cs` (`AircraftSimulator` is already `partial`) + `<= 10`-line hook in `AircraftSimulator.cs` (trim comments to stay `<= 1,695`); new standalone `public static class BombingNetProtocol` in `src/IronSkies.FlightModel/Net/BombingNetProtocol.cs` (`TypeInputBombing = 30`, zero edits to `NetProtocol.cs`); unit tests in `tests/IronSkies.FlightModel.Tests/{BombsightModelTests,BombingAutopilotTests,BombBayStateTests,StoreBombingPhysicsTests,BombingSpecLoaderTests}.cs`. |
| **3A `data-catalog`** | `game/assets/stores/stores.json` (add optional `visual*` fields only — **preserve** all calibrated physics fields on all 27 existing IDs); 27× `game/assets/aircraft/<id>/bombing.json` (NEW; `c47` & `p47b` marked `sight: "None"`, bay `None`). |
| **3B `visual-ordnance`** | `game/scripts/{OrdnanceMeshBuilder.cs,OrdnanceRackBuilder.cs,OrdnanceTextureFactory.cs}` (NEW); update `StoreVisual.cs`, `StoreVisual.BombBay.cs` (fix line 42 `\|Y\| > 0.90` bug!), `BombBayVisual.cs` (all 11 bays + `b17g`/`b24j` door colours + `VerticalCells`/`WingCells`), `AircraftVisual.BombBay.cs` (drive from `BombingSpec`, add wing-cell doors + `ju88-a4` dive-brake flaps). |
| **3B `visual-stations-sights`** | `game/scripts/{BombsightOverlay.cs,BombingHudStrip.cs,BombardierCameraRig.cs}` (NEW); `game/assets/locale/*.json` (29 files: new `input.action.*` + `bombing.*` keys verified by `check_locales.py`). |
| **3B `gameplay-wiring`** | `game/scripts/FlightInput.cs`, `game/scripts/Input/HotasInput.cs` (1-to-1 `HotasButton` parity), `game/scripts/StoreHudState.cs`, `game/scripts/Main.Bombing.cs` (NEW), minimal hooks in `Main.{InputAndMenu,PhysicsLoop,FrameLoop,Camera,CliOptions,ResetFlight,Hud}.cs`, `game/scripts/Net/NetworkClient.cs`, `game/scripts/Net/NetworkServer.Bombing.cs` (NEW; keep `NetworkServer.cs <= 1,714`), `game/scripts/Main.TestBombing.cs` (`--bombing-test`). |

### Key Shared Contracts (Frozen for Wave 3A/3B)

```csharp
// src/IronSkies.FlightModel/Combat/
public enum BombsightKind : byte {
    None = 0, NordenM9 = 1, RafMk14 = 2, RafSabs = 3,
    Lotfe7 = 4, Lotfe7K = 5, Stuvi5B = 6, GoerzGv219 = 7, ReflectorDive = 8
}
public enum BombFuzeMode : byte {
    Auto = 0, Safe = 1, Instant = 2, ShortDelay = 3, LowLevel = 4, Skip = 5
}
public enum StationGroupFilter : byte { All = 0, InternalBay = 1, ExternalRacks = 2 }
public enum BombingAutopilotMode : byte {
    None = 0, LevelHold = 1, C1 = 2, KurssteuerungK4u = 3, PatinPds = 4, VirtualPilotPdi = 5
}
public enum BombBayStyle : byte {
    None = 0, Clamshell = 1, RollUp = 2, VerticalCells = 3, WingCells = 4
}

// StoreSystem.Step — backward-compatible default wind = default
public void Step(bool release, bool jettison, Quat orientation, Vec3 position, Vec3 velocity,
    IGroundSurface ground, double dt, ICombatFrame? frame = null, Vec3 wind = default);

// StoreSystem runtime controls (StoreSystem.Bombing.cs)
public ReleaseMode CycleReleaseMode();
public double AdjustTrainInterval(double deltaSeconds);   // clamped [0.10, 2.50] s
public BombFuzeMode CycleFuzeMode();
public StationGroupFilter CycleStationGroup();

// BombsightModel (zero-alloc, RK2 dt = 0.05 s, max 2,400 steps; --globe via optional frame)
public static void Solve(in BombsightInput input, StoreDefinition store, out BombsightSolution sol, ICombatFrame? frame = null);

// BombingNetProtocol.cs — standalone static class, TypeInputBombing = 30 (flags byte: bayOpen, diveBrake, apCoupled,
// autoRelease, plus packed fuzeMode[3b]/releaseMode[2b]/stationGroup[2b])
```

**Optional `stores.json` visual fields** (all nullable, fall back to `lengthM`/`diameterM`):
`visualLengthM`, `visualBodyLengthM`, `visualDiameterM`, `visualWarheadDiameterM`, `visualFinSpanM`,
`visualProfile`, `visualKopfringM`, `visualPaintScheme`, `visualLugSpacingM`, `skipCapable` (`bool`,
default `true` for GP/MC/SAP/SC), `armingVaneMinSeconds` (`double`, default `0.0`).

**Verified conflict-free `FlightAction` defaults** (checked against `FlightInput.cs`,
`Main.InputAndMenu.cs`, `MultiplayerMain.InputAndMenu.cs`, `ScreenshotKey.cs`, `PacingTraceProbe.cs`;
`M` = Map, `H` = HUD, `F1–F5`/`F7–F12` taken; `N`/`V`/`P` are free unshifted letters):

| `FlightAction` | Default Key + Mod | `HotasButton` | Purpose |
| --- | --- | --- | --- |
| `BombBayToggle` | `N` | `BombBayToggle` | Open/close internal bomb-bay doors |
| `BombAutopilotToggle` | `Shift+N` | `BombAutopilotToggle` | Engage/disengage C-1 / K 4ü / Patin / PDI pilot |
| `BombAutoReleaseToggle` | `Ctrl+N` | `BombAutoReleaseToggle` | Toggle auto-release contact vs manual pickle |
| `BombsightStation` | `V` | `BombsightStation` | Cycle Pilot ↔ Bombardier nose ↔ Bomb-bay view |
| `BombsightView` | `Shift+V` | `BombsightView` | Toggle stabilized eyepiece / Lotfe 7K lean / Stuvi |
| `DiveBrakeToggle` | `P` | `DiveBrakeToggle` | Extend/retract dive brakes (`ju88-a4`) |
| `ReleaseModeCycle` | `Shift+T` | `ReleaseModeCycle` | Cycle `Single` / `Pairs` / `Train` / `Salvo` |
| `StationGroupCycle` | `Ctrl+T` | `StationGroupCycle` | Cycle `All` / `InternalBay` / `ExternalRacks` |
| `FuzeModeCycle` | `Shift+Y` | `FuzeModeCycle` | Cycle `Auto` / `Safe` / `Instant` / `Short` / `Low` / `Skip` |
| `TrainIntervalDown` / `Up` | `Shift+[` / `Shift+]` | same | Decrease / increase stick interval (`0.05 s` step) |
| `BombsightCourseLeft` / `Right` | `Shift+A` / `Shift+D` | same | Adjust sight course / drift / wind-dir knob |
| `BombsightRateDown` / `Up` | `Shift+S` / `Shift+W` | same | Adjust sight rate / dialed target altitude |

*Note: `FlightInput.Pressed` requires exact modifier match, so `Shift+A/D/W/S` never trigger
`Rudder`/`Throttle`, and avoid X11/Windows `Alt` menu mnemonics. `Gallery.cs` uses `V` only inside
the standalone viewer.*

## 27-Aircraft Coverage Matrix

| # | Aircraft | Primary Sight (`Secondary`) | Bay Style (`Transit` / `CdA` m²) | Racks / Dive Brakes | Autopilot | Station / Cutout Honesty |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | `b17g` | `NordenM9` | `Clamshell` (`10 s` / `1.45`) | Internal only | `C1` | Glazed nose, `hasExteriorCutout: true`; fix OD→`neutral_gray` |
| 2 | `b24j` | `NordenM9` | `RollUp` (`10 s` / `0.75`) | Internal only | `C1` | Turreted chin, `hasExteriorCutout: false`; fix OD→`aluminum` |
| 3 | `lancaster-b1` | `RafMk14` (`RafSabs`) | `Clamshell` (`7 s` / `1.55`) | Internal only | `VirtualPilotPdi` | Glazed blister, `hasExteriorCutout: true`; night-black bay |
| 4 | `halifax-b3` | `RafMk14` | `Clamshell`+`WingCells` (`7 s` / `1.40`) | 6 wing cells | `VirtualPilotPdi` | Glazed nose; fix `\|Y\| > 0.90` filter |
| 5 | `b25j` | `NordenM9` (`ReflectorDive` `n-3b`) | `Clamshell` (`5 s` / `0.65`) | Internal only | `C1` | Glazed nose (pilot deck also mounts `N-3B`/PDI) |
| 6 | `b26b` | `NordenM9` (`ReflectorDive` `n-3b`) | `Clamshell` (`5 s` / `0.75`) | Internal only | `C1` | Glazed nose (`0.90 m` compact cone) |
| 7 | `he111-h16` | `Lotfe7` (`7c`) | `VerticalCells` (`5 s` / `0.85`) | `ESAC 250/IX` + `PVC 1006` | `KurssteuerungK4u` | Glazed *Bugkanzel*, starboard prone (`Y=+0.22`) |
| 8 | `ju88-a4` | `Lotfe7` (`Stuvi5B`) | `VerticalCells` (`4 s` / `0.60`) | 4× `PVC 1006` + **dive brakes** | `PatinPds` | Glazed *Steilkanzel*; *Sturzflugautomatik* `4.2 g` |
| 9 | `ar234-b2` | `Lotfe7K` (`ReflectorDive` `bza-1`) | `None` (external) | `ETC 504`/`503` | `PatinPds` | Single-seat yoke lean; `RF 2C` stays rear lookout |
| 10 | `a20g` | `ReflectorDive` (`n-3b`) | `Clamshell` (`4 s` / `0.55`) | 4× wing `B-7` | `None` | **Solid 6-gun nose** (pilot-aimed; no invented glass) |
| 11 | `mosquito-fb6` | `ReflectorDive` (`mk2*`) | `Clamshell` (`3 s` / `0.35`) | Wing racks + `RP-3` | `None` | **Solid FB nose** (pilot-aimed; no Mk XIV) |
| 12 | `ju52-3m` | `GoerzGv219` (`gv-219d`) | `VerticalCells` (`4 s` / `0.45`) | Vertical `DSAC` | `None` | Solid nose engine; *Bodenluke* (`hasExteriorCutout: false`) |
| 13 | `p47d-25` | `ReflectorDive` (`k14a`) | `None` | US pylons + `HVAR` stubs | `None` | Pilot only (`FIXED` mode) |
| 14 | `p51d-25` | `ReflectorDive` (`k14a`) | `None` | US pylons + `HVAR` stubs | `None` | Pilot only (`FIXED` mode) |
| 15 | `p38j` | `ReflectorDive` (`n-3b`) | `None` | Lockheed pylons + `HVAR` | `None` | Pilot only |
| 16 | `typhoon-1b` | `ReflectorDive` (`mk2`) | `None` | RAF carriers + `RP-3` rails | `None` | Pilot only |
| 17 | `tempest-v` | `ReflectorDive` (`ggs-mk2d`) | `None` | Hawker pylons + `RP-3` rails | `None` | Pilot only |
| 18 | `spitfire-mk9` | `ReflectorDive` (`mk2*`) | `None` | RAF carriers / flush slipper | `None` | Pilot only |
| 19 | `spitfire-mk14` | `ReflectorDive` (`ggs-mk2d`) | `None` | RAF carriers / flush slipper | `None` | Pilot only |
| 20 | `bf109-g6` | `ReflectorDive` (`revi-16b`) | `None` | `ETC 500/IXb`, `ER 4`, `BR 21` | `None` | Pilot only |
| 21 | `bf109-k4` | `ReflectorDive` (`revi-16b`) | `None` | `ETC 500/IXb` / `501` | `None` | Pilot only |
| 22 | `bf110-g4` | `ReflectorDive` (`revi-16b`) | `None` | `ETC 500`/`503`, `BR 21` | `None` | Pilot only (rear gunner/radar only) |
| 23 | `fw190-a8` | `ReflectorDive` (`revi-16b`) | `None` | `ETC 501`, `BR 21` | `None` | Pilot only |
| 24 | `fw190-d9` | `ReflectorDive` (`ez42`) | `None` | `ETC 503` | `None` | Pilot only (`FIXED` mode) |
| 25 | `me262-a1a` | `ReflectorDive` (`revi-16b`) | `None` | *Wikingerschiff*, `R4M` comb | `None` | Pilot only |
| 26 | `c47` | `None` | `None` | Unarmed | `None` | No `loadouts.json` |
| 27 | `p47b` | `None` | `None` | Unarmed | `None` | No `loadouts.json` |

## Repo Bugs Triaged (from Phase 1 Audit)

- **Fixed in Spec 0061:** `StoreVisual.BombBay.cs:42` (`|Y| > 0.90` hiding Halifax wing cells);
  `StoreVisual.cs` rail/pylon persistence; `BombBayVisual.cs` `b17g`/`b24j` door colours & 7 missing
  bays; missing wind term in `StoreSystem.Step`; `stores.json` visual dimensions (`visual*` fields).
- **Explicit follow-ups (out of scope):** `GunnerVisual.cs:145` missing `-pivot.X`;
  `ju88-a4/gunners.json` stale nose pivot `[4.7, 0, 0]`; `build_ju88_cockpit.py:177` `Stuvi 5B`
  `Fl.52950` vs `Fl.52870`; `build_ar234_cockpit.py:1422` `ASK 234` horn side; `b24j` chin &
  `ju52-3m` *Bodenluke* Blender cutouts; `spitfire-mk{9,14}` `1x45gal-slipper` → `tank-45imp`
  mapping (`tank-30imp-slipper`); `cdFreeFall` / TNT-filler golden re-pin; 12 new ordnance IDs;
  shared-crew multiplayer seat UI.

## Plan (Ordered Checklist)

1. [x] **Phase 1 — Research:** Four primary-source WW2 bombing docs merged (`1691a203`).
2. [x] **Phase 2 — Architecture & Spec:** `docs/research/ww2-bombing/README.md`, ADR-0030, Spec 0061, and indexes.
3. [ ] **Wave 3A — `fm-core`:** `BombsightModel`, `BombingAutopilot`, `BombBayState`, `DiveBrakeState`, `BombingSpecLoader`, `StoreSystem.Bombing` (add `partial` to `StoreSystem`), `AircraftSimulator.Bombing`, standalone `BombingNetProtocol`, and unit tests (`0 B/step`).
4. [ ] **Wave 3A — `data-catalog`:** Add optional `visual*` / `skipCapable` fields to `stores.json` (zero physics diffs) and author all 27 `bombing.json` files.
5. [ ] **Wave 3B — `visual-ordnance`:** `OrdnanceMeshBuilder`, `OrdnanceRackBuilder`, `OrdnanceTextureFactory`, persistent racks, Halifax wing-cell fix, all 11 animated bomb bays, `ju88-a4` dive brakes.
6. [ ] **Wave 3B — `visual-stations-sights`:** `BombsightOverlay`, `BombingHudStrip`, `BombardierCameraRig`, and 29-locale `input.action.*` / `bombing.*` translations.
7. [ ] **Wave 3B — `gameplay-wiring`:** `FlightInput`/`HotasInput` bindings, `StoreHudState`, `Main.Bombing.cs`, `NetworkServer.Bombing.cs`, and `--bombing-test`.
8. [ ] **Wave 4 — Visual QA, Wiki Delta & Gates:** Reimport, capture & inspect downscaled (`<= 1200 px`) screenshots (Norden, Mk XIV, Lotfe 7, Lotfe 7K, Stuvi 5B, GV 219, Halifax wing cells, B-17G/B-24J doors, He 111 vertical bay, Ju 88 dive brakes, persistent empty `RP-3`/`HVAR`/`ETC` racks), update L2 wiki (`cockpits-and-optics.md`, `flight-and-landing-physics.md`, `camera-and-hud.md`, `multiplayer-and-globe.md`, `pitfalls-and-gotchas.md`), merge `--no-ff`, and run full `tools/run_gates.sh`.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_locales.py
python3 tools/check_takeoffs.py
./tools/net_smoke_test.sh 7801
# Headless bombing verification (added in Wave 3B):
godot --headless --path game -- --bombing-test
# Final merged-tree sweep:
./tools/run_gates.sh
```

Visual QA (wrapped in `flock /tmp/iron-skies-gpu.lock` after `godot --headless --path game --import`,
reverting stray `game/default_bus_layout.tres` / `game/assets/terrain/*.import`):
- `< 5 m` solver-vs-actual impact error at `6,000 m` with `15 m/s` crosswind in `BombsightModelTests`.
- `ju88-a4` dive brake holds `50°–60°` dive below `670 km/h` IAS and *Sturzflugautomatik* recovers
  at `~4.2 g` without hitting ground.
- Water-skip hits at `<= 12°` & `>= 75 m/s` ricochet `1–3` times; steeper dives plunge.
- Bomb-bay doors block internal release below `0.90` and add cruise drag when open.
- Downscaled screenshot review confirms zero floating CCIP markers, colour-matched `b17g`/`b24j`
  doors, Halifax wing cells visible, persistent empty racks/rails post-release, and legible reticles.

## Risks and Decisions

- All trade-offs and rejected alternatives live in [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md).
- Key risk: `BombBayVisual` belly cutaway coordinates for the 7 newly added bays (`b25j`, `b26b`,
  `he111-h16`, `ju88-a4`, `a20g`, `mosquito-fb6`, `ju52-3m`) must be checked against each `*_lod0.glb`
  during Wave 4 visual QA so no gaps or z-fighting appear.

## Remaining Work

Execute Wave 3A (`fm-core`, `data-catalog`), Wave 3B (`visual-ordnance`, `visual-stations-sights`,
`gameplay-wiring`), and Wave 4 (Visual QA, Wiki delta, full gates).

## Changelog

- 2026-12-20 — `1691a203` — Merged all four Phase 1 WW2 bombing research documents.
- 2026-12-20 — Phase 2 — Authored `docs/research/ww2-bombing/README.md`, ADR-0030, and Spec 0061.
