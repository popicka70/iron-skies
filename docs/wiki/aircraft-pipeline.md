---
updated: 2026-12-20
covers:
  - "art/aircraft/**"
  - "tools/blueprint_score.py"
  - "tools/capture_aircraft_snapshots.sh"
  - "tools/blender/build_*aircraft*.py"
  - "game/scripts/AircraftVisual*.cs"
  - "game/scripts/Ordnance*.cs"
  - "game/scripts/StoreVisual*.cs"
  - "game/scripts/BombBayVisual*.cs"
  - "docs/aircraft-playbook.md"
related_adrs:
  - "0009"
  - "0010"
  - "0012"
  - "0015"
  - "0030"
related_specs:
  - "0006"
  - "0011"
  - "0061"
---

# Aircraft Geometry, Paint & Review Pipeline

Compact L2 guide for aircraft lofting, paint schemes, LODs, and gallery snapshot verification. **Read [`docs/aircraft-playbook.md`](../aircraft-playbook.md) for the full recipe.**

## Non-Negotiable Invariants

- **Data-driven lofts & paint (ADR-0010):** Aircraft primary shapes loft from PD/CC0 3-view drawings (`art/aircraft/<id>/blueprint.json` -> `profiles.json`), gated by `tools/blueprint_score.py` (side/top IoU `>= 0.93`). Markings, camo, and squadron codes live in data (`scheme.json`), never hardcoded silhouettes.
- **Mandatory reimport before visual claims (ADR-0009):** After any GLB rebuild, run `XDG_DATA_HOME=build/gates/xdg godot --headless --path game --import` before capturing Gallery screenshots (`./tools/capture_aircraft_snapshots.sh`).
- **ADR-0015 asset boundary:** All project-original models, textures, sounds, and single-asset builder scripts (`tools/blender/**/build_*.py`) are all-rights-reserved (`LICENSE-ASSETS.md`). Never label new art CC BY, never feed share-alike/NC/ND assets, and never commit `reference-photos/`.

## Owner Feedback & Lessons Learned

- **Discard cartoonish source silhouettes:** Owner rejected old exaggerated/bubble-canopy `tempest-v` imagery in favor of verified 3-view blueprints and accurate 3D geometry.
- **Control-surface & spinner proportionality:** Verify ailerons, canopies, gear doors, and spinners against 3D views (Gallery multi-angle captures) — several early fighters (`spitfire`, `p38j`, `p51d`) needed re-measured aileron chords and canopy rails.
- **Mask flood-fill traps (`docs/agent-orchestration.md`):** Always inspect regenerated masks-on-source overlays, not just final IoU numbers; blueprint dimension lines touching outlines can leak into masks and fool naive IoU checks.
- **Fin/rudder continuity (B-17G, 2026-12-16):** Build the fixed fin and rudder from the digitised outline as one continuous airfoil split at the drawing's slanted hinge; keep the cap overhang seam, close the top raster row with a dome, update the skin curves and `FleetExteriorKinematicsModel` hinge axis together, and keep fin markings forward of the gap. Erase cap extension lines back to the drawn arc before trusting the mask (side IoU 0.932 -> 0.957).
- **FuselageFront cockpit cut-line alignment (P-47B, 2026-12-20):** Keep `FuselageFront` extending aft to the windscreen bow arch (`FUSELAGE_CUT_FRONT_Y`) so when `AircraftVisual.CockpitView` hides `FuselageCenter` in hero cockpit view, the open backface-culled rear cut rim of `FuselageFront` is never exposed ahead of the windscreen corners.
- **Procedural PBR ordnance, persistent racks & 11 bomb bays (Spec 0061, ADR-0015, ADR-0030):** `OrdnanceMeshBuilder.cs`, `OrdnanceRackBuilder.cs` (persistent `_persistentRacksRoot` keeps pylons/rails/combs out of `_released[]` so released stores tumble clean), and `OrdnanceTextureFactory.cs` (`256×512` anti-aliased procedural PBR, `22` schemes) render all `39` stores with zero external downloads or GLB re-bakes. `BombBayVisual.cs`/`.Variants.cs` drive all `11` internal bays (`Clamshell`/`RollUp`/`VerticalCells`/`WingCells`, `b17g` `#707068` / `b24j` `#bfc5c8`), `StoreVisual.BombBay.cs` removes the `|Y| > 0.90` filter (exposing Halifax's 6 wing cells + `vertical-nose-up` cells), and `AircraftVisual.BombBay.cs` drives `ju88-a4` perforated slatted dive brakes. All external station mount points (`PVC 1006`, `ETC 504/503`, `WGr 21`, `RP-3`, `HVAR`, `R4M`) and bay cutaways must be measured from exact `*_lod0.glb` vertex slices, never eyeballed.
- **Variant-accurate armoured windscreens (P-47B & P-47D-25, 2026-12-20):** Match each variant's real framing from reference photos — P-47D-25 bubble-top uses an arch-topped integral flat pane inside a continuous horseshoe bow (`41.9°` rake), whereas P-47B razorback mounts a flat rectangular internal armour slab (`36.6°` rake, declared via `internal_objects = ["ArmourPane"]` and `internal_mounts` in `cockpit_geometry.toml`) behind a curved wrap-around outer windscreen and curved upper brow. Always inspect from pilot-eye perspective so raked windscreen mullions/rebates taper gently inward rather than flaring outward.

## Key Entry Points

- Full L3 playbook: [`docs/aircraft-playbook.md`](../aircraft-playbook.md)
- Blueprint scorer & snapshots: `tools/blueprint_score.py`, `tools/capture_aircraft_snapshots.sh`
- Procedural ordnance, racks & bays: `game/scripts/{OrdnanceMeshBuilder,OrdnanceRackBuilder,OrdnanceTextureFactory,StoreVisual,StoreVisual.BombBay,BombBayVisual,BombBayVisual.Variants,AircraftVisual.BombBay}.cs`
- Asset metadata & licences: [`docs/assets-and-licensing.md`](../assets-and-licensing.md), `tools/check_licenses.py`

## Verification

- `python3 tools/blueprint_score.py <aircraft_id>` (`IoU >= 0.93`)
- `godot --headless --path game --import && ./tools/capture_aircraft_snapshots.sh`
- `python3 tools/check_licenses.py` and `./tools/run_gates.sh --quick`.
