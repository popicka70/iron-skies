# ADR-0030: WW2 bombing systems, optical sights, bombardier stations and procedural ordnance

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** combat, flight-model, cameras, UI, rendering, aircraft data, net, localization
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic 6-DOF),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0015](0015-open-code-protected-assets.md) (open code, protected art),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md) (ballistics & payloads),
  [ADR-0029](0029-multilingual-localization-and-radio-comms.md) (29-locale parity),
  [WW2 bombing research](../research/ww2-bombing/README.md),
  [Spec 0054](../specs/0054-train-bombing-bombbay-and-promo-set.md),
  [Spec 0061](../specs/0061-ww2-bombing-systems-sights-crew-and-ordnance.md)

## Context

Phase 1 research ([`docs/research/ww2-bombing/`](../research/ww2-bombing/README.md)) audited all
27 aircraft directories (`25` bomb-capable + unarmed `c47`/`p47b`) and all 27 `stores.json`
entries against primary WW2 manuals. Six structural gaps prevent authentic WW2 bombing:

1. `StoreSystem.Step` applies free-fall drag against ground velocity rather than air-relative
   velocity `v - v_wind`, omits selectable fuze delays / arming vanes / water-skip ricochet, and
   releases internal bay stores directly through closed doors with zero drag or interlock.
2. No engine-free bombsight solver exists, so level (`Norden M-9`, `Mk XIV`, `Lotfe 7/7K`,
   `Goerz GV 219d`), dive (`Stuvi 5B`), and fighter-bomber reflector runs have no sight model.
3. No aircraft carries bombardier station metadata, bay door/transit/drag specs, or
   pilot-to-bombardier autopilot coupling (`C-1`, `K 4ü`, `Patin PDS`, RAF PDI talk-on).
4. `BombBayVisual.cs` hard-codes only 4 of 11 internal-bay bombers (with Olive Drab door colour
   mismatches on `b17g` and `b24j`); `StoreVisual.BombBay.cs:42` filters `|Y| > 0.90`, hiding
   Halifax's 6 inner-wing cells; `StoreVisual.cs` attaches rails/pylons to released projectile
   nodes so launch hardware flies away with fired stores.
5. `stores.json` uses calibrated physics fields (`cdFreeFall = 0.70`, `massKg`, `explosiveMassKg`)
   tied to existing goldens while omitting full overall visual dimensions (e.g., bomb tail length
   and drop-tank volume).
6. Three baseline files sit at their `tools/file_size_baseline.json` caps (`AircraftSimulator.cs`
   `1,695`, `NetProtocol.cs` `2,397`, `NetworkServer.cs` `1,714`); `StoreSystem.cs` is `915 / 1,200`.

## Decision

1. **Engine-free zero-alloc bombsight solver (`BombsightModel.cs`):**
   - Implement `BombsightModel` in `src/IronSkies.FlightModel/Combat/` using `double` and
     `DeterministicMath` only (`0 B` per step). Integrate the exact same `Isa.Sample`,
     `StoreDefinition` `(MassKg, ReferenceAreaM2, CdFreeFall)`, and `v_rel = v - v_wind`
     equations as `StoreSystem.Step` via fixed-step RK2 (`dt = 0.05 s`, max `2,400` steps =
     `120 s`), guaranteeing `< 5 m` predicted-vs-actual impact error from `6,000 m` with wind.
   - Store internal angles in radians; convert to true `mrad`, US `6400`-mil, or German
     `6000`-Strich only at reticle/UI boundaries. Never substitute small-angle `θ ≈ tan(θ)`.
   - **Backward-compatible `stores.json` physics policy:** Preserve existing calibrated physics
     fields (`massKg`, `referenceAreaM2`, `cdAttached`, `cdFreeFall`, `explosiveMassKg`,
     `damageRadiusM`, `motor*`, `fuelCapacityKg`) on all 27 existing IDs so `--strike-test`,
     `check_takeoffs.py`, and Spec 0057 blast goldens remain intact. Add optional `visual*`
     fields (`visualLengthM`, `visualBodyLengthM`, `visualDiameterM`, `visualWarheadDiameterM`,
     `visualFinSpanM`, `visualProfile`, `visualKopfringM`, `visualPaintScheme`, `visualLugSpacingM`)
     falling back to `lengthM`/`diameterM` when absent. Any future `cdFreeFall` or TNT-filler
     recalibration ships in its own dedicated PR with explicit golden re-pinning.

2. **Wind-aware free-fall, selectable fuzes, arming vane & water-skip bounce (`StoreSystem.Bombing.cs`):**
   - Keep `StoreSystem.cs` under `1,200` lines by marking `StoreSystem` `partial` and placing new
     logic in `StoreSystem.Bombing.cs`.
   - Extend `StoreSystem.Step(..., Vec3 wind = default)` — passing `WindVelocityEnu` from
     `AircraftSimulator` (matching `WeaponSystem.Step` on line 1249). Default `Vec3.Zero` stays
     bit-identical to pre-0061 zero-wind behaviour.
   - Add `BombFuzeMode` (`Safe`, `Instant`, `ShortDelay` `0.12 s`, `LowLevel` `4.5 s`,
     `Skip` `8.0 s`, plus store-default `Auto`/legacy `StoreDefinition.FuzeDelaySeconds`).
     Default arming-vane minimum flight time is `0.0 s` unless explicitly enabled on a store or
     fuze safety preset, preventing regressions in existing close-range `--strike-test` drops.
   - Add deterministic water-skip bounce for `SkipCapable` bombs hitting `ImpactMediumKind.Water`
     with graze angle `α = atan2(|v_z|, v_h) <= 12.0°` and horizontal speed `>= 75.0 m/s`:
     up to `3` bounces with tangential retention `k_t = 0.76` and vertical restitution
     `k_n = 0.42`, arming the delay fuze on first impact. Direct hits on structures/dams/ships
     always register immediately via `IStructureImpactHandler`.

3. **Bomb-bay state, aerodynamics, dive brakes & release interlock (`BombBayState.cs`):**
   - Track bay door fraction `0..1` driven by `bombing.json` `transitSeconds` (`2–12 s`, default
     instant in `--bomb-bay-open` test/promo flags). Add `OpenFraction * BayOpenDragAreaM2`
     parasite drag (plus mild nose-down pitching cue when specified) inside
     `AircraftSimulator.Bombing.cs` (`0.0` when closed or absent `bombing.json`).
   - Enforce safe-release interlock: normal `Release` skips `Internal` stations until
     `OpenFraction >= 0.90`. External stations release independently. `Jettison` releases
     external stations immediately while commanding the bay open and releasing internal stores
     once `>= 0.90` (safe/unarmed when `FuzeMode == Safe`).
   - Add `StationGroupFilter` (`All`, `InternalBay`, `ExternalRacks`) and runtime actions:
     `CycleReleaseMode`, `AdjustTrainInterval`, `CycleFuzeMode`, `ToggleBombBay`,
     `ToggleDiveBrakes` (for `ju88-a4` perforated wing dive brakes `ΔCd0 ≈ +0.065` and
     *Sturzflugautomatik* `4.2 g` trim-tab pull-out recovery below preset contact altitude).

4. **Data-driven `bombing.json` per aircraft + extended `stores.json`:**
   - Optional `game/assets/aircraft/<id>/bombing.json` parsed by engine-free
     `BombingSpecLoader.cs` (`System.Text.Json` source-gen context, zero runtime reflection).
     Absent file = exact legacy behaviour (no bay drag, no interlock, no nose station, no sight).
   - Schema fields: `sight` (`None`, `NordenM9`, `RafMk14`, `RafSabs`, `Lotfe7`, `Lotfe7K`,
     `Stuvi5B`, `GoerzGv219`, `ReflectorDive`), `secondarySight`, `sightVariantId` (canonical
     string e.g. `"k14a"`, `"revi-16b"`), `optics` (`magnification`, `fovDeg`, `maxForwardDeg`,
     `trailMaxMrad`), `station` (`eyeBody`, `lookDirBody`, `freeLookFovDeg`, `opticalFlatBody`,
     `isGlazedNose`, `posture`), `autopilot` (`None`, `LevelHold`, `C1`, `KurssteuerungK4u`,
     `PatinPds`, `VirtualPilotPdi`), `bombBay` (`style`: `None | Clamshell | RollUp |
     VerticalCells | WingCells`, Godot/body bounds, `hasCenterCatwalk`, `interiorColor`,
     `exteriorColor`, `transitSeconds`, `openDragAreaM2`, `cameraPosBody`, `cameraLookBody`,
     `cameraFovDeg`, `wingCells[]`), `diveBrakes` (`cd0Increment`, `transitSeconds`,
     `hasAutoPullout`, `pulloutG`, `defaultReleaseAglM`), `defaultApproach`, `defaultFuze`, and
     `rackProfile` hints.
   - **Honest airframe geometry & deferred Blender fixes:**
     - `a20g` and `mosquito-fb6` stay honestly **solid-nose, pilot-aimed** (no invented glass
       noses; `a20g` `NoseCameraLens` is never treated as a bombsight).
     - `b24j` (opaque chin GLB) and `ju52-3m` (no *Bodenluke* cutout yet) ship honest eyepiece
       camera views positioned slightly outside/below the hull optical plane in sight mode and
       clear metadata flags (`hasExteriorCutout: false`); Blender cutouts are follow-up work.
     - `ar234-b2` maps `Lotfe 7K` (down/forward nadir lean) and `BZA 1` (shallow dive) — **never**
       rearward-looking `RF 2C`.
     - Existing `spitfire-mk9`/`mk14` `1x45gal-slipper` → `tank-45imp` mapping (with unused
       `tank-30imp-slipper`) is preserved unchanged so loadouts don't shift unexpectedly; the
       procedural conformal slipper mesh attaches to `tank-30imp-slipper` / `tank-90imp-slipper`.
     - Non-bombing bugs (`GunnerVisual.cs:145` missing `-pivot.X`, `ju88-a4/gunners.json` stale
       `[4.7, 0, 0]`, `build_ju88_cockpit.py:177` `Stuvi 5B` `Fl.52950` vs `Fl.52870` placard,
       `build_ar234_cockpit.py:1422` `ASK 234` horn side) are documented as explicit follow-ups
       outside Wave 3 so no unrequested Blender re-bakes or gunner regressions enter this PR.

5. **Bombardier station & pilot-to-bombardier autopilot handoff (`BombingAutopilot.cs`):**
   - Implement real aerodynamic PD steering (`Controls` elevator/aileron/rudder commands + trim
     bias — **never** kinematic rails or frozen physics) in engine-free `BombingAutopilot.cs`.
   - Modes: `C1` (Norden course-knob heading rate + altitude/wings hold + auto-release contact),
     `KurssteuerungK4u` (`he111-h16`), `PatinPds` (`ju88-a4`, `ar234-b2` high-Mach hold),
     `LevelHold`, and `VirtualPilotPdi` (`lancaster-b1`/`halifax-b3` lightly damped human-lag
     `~0.8 s` virtual pilot tracking the Mk XIV PDI needle).
   - **Breakout safety invariant:** Switching back to the pilot seat, moving stick/rudder past
     `15%`, or toggling disconnect immediately returns full manual control to the pilot.

6. **Procedural high-detail PBR ordnance, persistent racks & 11-bomber bays (ADR-0015):**
   - Ship 100% original code-generated `ArrayMesh` + procedural weathered PBR `ImageTexture`
     builders (`OrdnanceMeshBuilder.cs`, `OrdnanceRackBuilder.cs`, `OrdnanceTextureFactory.cs`)
     with zero external downloads and zero GLB re-bakes (negligible package footprint).
   - Distinct silhouettes: US square box-fin shroud + spinning arming vanes + dual lugs; RAF
     conical neck + cylindrical drum tail, flat `Cookie` drum, rectangular `SBC` box, bulbous
     `RP-3` head; Luftwaffe cigar + *Kopfring* + *Leitwerkkranz* ring + lateral `El.AZ` pocket +
     vertical nose-up bay stowage (`he111-h16`/`ju52-3m`); conformal D-section Spitfire slipper
     tank and 3-piece paper `tank-108us`/`tank-90imp`.
   - Fix `StoreVisual.cs` rail/pylon persistence: build persistent pylons, sway braces, `ETC`/
     `PVC`/`ER 4`/`B-7`/`RP-3` rails/`HVAR` stubs/`R4M` combs on a **non-released** child node
     so released projectiles tumble clean (optional jettisonable `WGr 21` tubes supported).
   - Fix `StoreVisual.BombBay.cs:42` by removing the `|Y| > 0.90` filter (keying bay membership
     from `station.Internal` + `wingCells[]`) so Halifax's 6 wing-cell bombs render properly.
   - Extend `BombBayVisual` to load all 11 internal-bay bombers from `bombing.json`, fixing
     `b17g` (`neutral_gray` `#707068`) and `b24j` (`aluminum` `#bfc5c8`) door colours and adding
     `VerticalCells` + `WingCells` styles.

7. **Period optical bombsight overlays, clean HUD & 29-locale parity (ADR-0029):**
   - Render authentic optical eyepiece UI (`BombsightOverlay.cs`) — `NordenM9`, `RafMk14`,
     `Lotfe7`, `Lotfe7K`, `Stuvi5B`, `GoerzGv219`, `ReflectorDive` — **exclusively** inside
     bombardier/sight views (and subtle cockpit PDI / `Stuvi 5B` pip where fitted). Zero arcade
     3D floating CCIP markers in external views or hero fighter cockpits (`owner-preferences.md`).
   - Period dial markings remain historically authentic (`ABDRIFT`, `VORHALT`, `HÖHE`, `TRAIL`,
     `WIND SPEED`); all controls/keybinding labels and HUD status captions use `input.action.*` /
     `bombing.*` keys mirrored across all **29** locale JSON files (`tools/check_locales.py`).
   - Every new `FlightAction` has a verified conflict-free default binding (`N`, `V`, `P`, and
     `Shift`/`Ctrl` modifiers — zero clash with `M` map, `H` HUD, `F1–F5`, `F7–F12`) and a
     1-to-1 `HotasButton` mapping in `HotasInput.TryGetHotasButton`.

8. **Multiplayer & `--globe` compatibility:**
   - Add `TypeInputBombing = 30` in a standalone `public static class BombingNetProtocol`
     (`src/IronSkies.FlightModel/Net/BombingNetProtocol.cs`, matching `DestructionNetProtocol` /
     `GlobeNetProtocol` — zero edits to `NetProtocol.cs` at its `2,397`-line cap), carrying
     optional flags (`bayOpen`,
     `diveBrake`, `fuzeMode`, `releaseMode`, `stationGroup`, `autoRelease`, `apCoupled`).
     Legacy clients using `TypeInputBrakes` (`15`) continue decoding cleanly with defaults.
     Server remains authoritative for `StoreSystem` and `BombBayState`.
   - `BombsightModel` and skip-bounce surface checks accept `ICombatFrame` so `--globe` WGS84
     flights use the same solver and local vertical normal as flat-ENU sorties.
   - Multi-crew seat ownership hooks (`PilotSeat` / `BombardierSeat` breakout authority) are
     kept clean in data contracts; full networked shared-crew UI stays deferred.

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| Re-authoring all 27 stores + 11 bomb bays + bombardier interiors in Blender GLBs | Multi-week art pass, `+100+ MiB` GLB/texture bloat, and unnecessary churn across 26 ship-verified airframes when procedural `ArrayMesh` + PBR textures add `< 0.5 MiB` code and zero asset bloat. |
| Immediately changing `stores.json` `cdFreeFall` from `0.70` to `0.35` and TNT filler masses | Breaks existing `--strike-test`, Spec 0057 detonation goldens, and `StoreReleaseTests` inside the same change as adding bombsights; decoupling physics re-tuning keeps regressions isolatable. |
| Kinematic/rail autopilot while in bombardier seat | Violates iron-clad 6-DOF fidelity (ADR-0002) and feels disconnected under flak, wind, or battle damage. |
| Arcade 3D floating CCIP impact diamond in external/cockpit views | Directly violates owner taste (`docs/wiki/owner-preferences.md`). |
| Adding `TypeInputBombing` / bay logic directly inside `NetProtocol.cs` / `AircraftSimulator.cs` | Both files sit at their exact `tools/file_size_baseline.json` caps (`2,397` / `1,695`); partial/companion files keep every file strictly within budget. |

## Consequences

- Complete, authentic WW2 bombing loop across level, dive, glide, low-level, and skip profiles
  with exact sight-to-bomb ballistic parity (`< 5 m` from `6,000 m` with wind) and `0 B/step`.
- Existing take-off, strike, blast, and multiplayer smoke tests stay green by default.
- Package size impact is tiny (`< 1 MiB` compiled C# + 27 `bombing.json` files + 29 locale
  deltas; zero new binary textures or GLBs).
- Deferred follow-ups (`cdFreeFall`/TNT golden re-pin, Blender nose cutouts for `b24j`/`ju52-3m`,
  `GunnerVisual.cs:145`, `ju88-a4/gunners.json`, `Stuvi 5B` placard, shared-crew MP UI, and the
  12 optional new ordnance IDs) have crisp, non-blocking extension points.

### Implementation alignment note (2026-12-20)

- The 12 new WW2 ordnance IDs (`uk-tallboy-12000`, `uk-hc-2000`, `uk-ti-250`, `an-m47-100-inc`,
  `an-m59-1000-sap`, `an-mk1-1600-ap`, `sd-50`, `sd-250`, `pc-500`, `pc-1000`, `ab-250`, `sc-1800`)
  shipped additively in `3e8ecf20` alongside the 27 physics-preserved original IDs (**39 stores**
  total in `game/assets/stores/stores.json`), leaving only the remaining deferred follow-ups above
  open.
- Client-side `TypeInputBombing = 30` emission is wired in
  `game/scripts/MultiplayerMain.Bombing.cs` (`031b555f`), complementing `BombingNetProtocol.cs` and
  `game/scripts/Net/NetworkServer.Bombing.cs` (`NetworkServer.cs` at `1,712 / 1,714` lines).
