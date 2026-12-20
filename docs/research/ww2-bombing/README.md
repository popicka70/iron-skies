# WW2 Bombing Research Archive (Spec 0061)

Phase 1 historical, optical, geometric, and ballistic research supporting
[ADR-0030](../../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md) and
[Spec 0061](../../specs/0061-ww2-bombing-systems-sights-crew-and-ordnance.md) across all
**27** aircraft directories under `game/assets/aircraft/` (**25** bomb-capable types +
unarmed `c47` and `p47b`) and all **27** existing `game/assets/stores/stores.json` entries
(**+12** optional future IDs documented = **39** total).

- **Date:** 2026-12-20
- **Baseline audited:** `feature/0061-ww2-bombing` at `6ebed93a` (Phase 1 merged at `1691a203`)
- **Verification:** Cross-checked by `verifier-docs` against `StoreSystem.cs`, `Isa.cs`,
  `stores.json`, `loadouts.json`, `scheme.json`, `gunners.json`, `*_lod0.glb`, and
  `tools/blender/build_*.py`.

## Documents

| Document | Lines | Scope | Key Decisions Informed |
| --- | ---: | --- | --- |
| [`bombing-methods-and-approaches.md`](bombing-methods-and-approaches.md) | 381 | Historical doctrine across level, dive (`ju88-a4` *Sturzflugautomatik*), glide, masthead & skip bombing; wind-drift identity; `CdFreeFall` audit; water-skip ricochet (`α_crit = 12°`); arming vanes & delay fuzes; bomb-bay drag/transit (`11` internal-bay bombers); `RAB 14` / `B-2/B-3A` / `5D/656` intervalometers. | Wind-aware `StoreSystem`, selectable `BombFuzeMode`, water-skip bounce, bay interlock (`>= 0.90`) & `BayOpenDragAreaM2`, `ju88-a4` dive brakes. |
| [`bombsights-and-optics.md`](bombsights-and-optics.md) | 601 | Norden M-9/C-1, RAF Mk XIV/SABS, Lotfe 7C/7D/7H/7K, Stuvi 5B, Goerz GV 219d, Estoppey D-8, and fixed/gyro fighter gunsights (`K-14A`, `N-3B`, `Mk II`/`II*`, `G.G.S. Mk IID`, `Revi 16B`, `EZ 42`); dive mil depression tables (`10°–60°`); level benchmark table (`< 0.5 mrad` match to `StoreSystem.cs`); `BombsightModel.cs` contract. | Engine-free zero-alloc `BombsightModel.cs`, period optical eyepiece overlays, 27-aircraft sight map, clean-HUD rule. |
| [`crew-positions-and-stations.md`](crew-positions-and-stations.md) | 420 | Coordinate-frame contract (Blender/Body/Godot/ENU); GLB-validated nose/hatch station eyes (`inside=True`) and optical flats for all 12 multi-crew/bomber types; hardware panels; pilot-to-bombardier handoff (*"I've got the ship"*, PDI talk-on, *Kurssteuerung* `K 4ü` vs Patin PDS); solo autopilot ergonomics; shared-crew multiplayer hooks. | `bombing.json` station descriptors, `BombingAutopilot.cs` PD steering, honest nose-glazing policy (`b24j`, `ju52-3m`, `a20g`, `mosquito-fb6`). |
| [`ordnance-bays-and-attachments.md`](ordnance-bays-and-attachments.md) | 267 | PBR color swatches, primary-manual silhouettes & dimensions for all 27 existing + 12 new stores, bomb-bay layout/door matrix for all 11 internal-bay bombers (with `scheme.json` exterior colors), external rack/pylon/rail/tube persistence matrix (25 aircraft), and `stores.json` audit. | Procedural PBR `OrdnanceMeshBuilder` / `OrdnanceRackBuilder` / `OrdnanceTextureFactory`, persistent racks, `visual*` schema preserving physics goldens. |

## High-Value Repo Bugs Surfaced (Triaged in Spec 0061)

| Finding | Location | Spec 0061 Disposition |
| --- | --- | --- |
| `\|Y\| > 0.90` filter hides Halifax's 6 inner-wing bomb cells | `game/scripts/StoreVisual.BombBay.cs:42` | **In scope** (Wave 3B fix) |
| Rocket rails & drop-tank pylons fly away with released stores | `game/scripts/StoreVisual.cs:274-306` | **In scope** (Wave 3B fix — persistent rack node) |
| `b17g` / `b24j` bomb-bay doors painted Olive Drab vs `scheme.json` Neutral Gray / Aluminum; only 4/11 bays modelled | `game/scripts/BombBayVisual.cs:34-88` | **In scope** (Wave 3B — data-driven `bombing.json` covers all 11) |
| `stores.json` missing wind term in `StoreSystem.Step`, `cdFreeFall = 0.70` & bomb/tank length/volume/filler mismatches | `src/IronSkies.FlightModel/Combat/StoreSystem.cs`, `game/assets/stores/stores.json` | **Split:** wind term + optional `visual*` fields in Spec 0061; calibrated physics fields preserved (re-pin PR deferred) |
| `tank-30imp-slipper` unused while Spitfire `1x45gal-slipper` maps to `tank-45imp` | `game/assets/aircraft/spitfire-mk{9,14}/loadouts.json` | **Follow-up** (preserve existing loadout IDs/goldens; conformal mesh works when `tank-30imp-slipper`/`tank-90imp-slipper` selected) |
| `GunnerVisual.cs:145` missing minus sign on `pivot.X` (mirrored fore/aft defensive flashes) | `game/scripts/GunnerVisual.cs:145` | **Follow-up** (separate gunner bugfix PR — outside bombing scope) |
| `ju88-a4/gunners.json` stale nose pivot `[4.7, 0, 0]` (`0.72 m` past nose tip) | `game/assets/aircraft/ju88-a4/gunners.json` | **Follow-up** (paired with gunner fix) |
| `build_ju88_cockpit.py:177` placard `Stuvi 5B Fl.52950` vs `Fl. 52870` | `tools/blender/build_ju88_cockpit.py:177` | **Follow-up** (confirm Teil 9C before Blender re-bake) |
| `b24j_lod0.glb` opaque chin, `ju52-3m_lod0.glb` missing *Bodenluke* cutout, `ar234-b2` `ASK 234` horn side mismatch | `tools/blender/build_{b24j,ju52,ar234_cockpit}.py` | **Follow-up** (honest eyepiece/hatch camera in Spec 0061; Blender cutouts deferred) |
| `a20g` `ExteriorGlassClear` is gun-camera lens (`NoseCameraLens`), not bombsight | `tools/blender/build_a20g.py:1595` | **Documented** (`a20g` stays solid-nose pilot-aimed; no fabricated sight window) |

## Reading Order

1. Start with [ADR-0030](../../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md) for settled architecture.
2. Read [Spec 0061](../../specs/0061-ww2-bombing-systems-sights-crew-and-ordnance.md) for file ownership, API contracts, keybindings, and verification.
3. Dive into the four research docs above for primary-manual data, equations, swatches, and GLB coordinates.
