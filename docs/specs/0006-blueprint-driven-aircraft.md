# 0006 — Blueprint-driven aircraft geometry and data-authored paint

**Status:** active
**Updated:** 2026-11-28
**Area:** rendering, art, tools

## Goal

Make the four shipped aircraft read as their real counterparts at normal viewing
distances, measured rather than judged by eye. "Done" means each aircraft's primary
shapes loft from a CC0/public-domain 3-view, score side and top IoU ≥ 0.93 against it
(≥ 0.90 for a low-resolution drawing), and carry a period paint scheme authored as data
and baked into a non-overlapping UV atlas. The decision record is
[ADR-0010](../adr/0010-blueprint-driven-aircraft.md); the gallery review loop of
[ADR-0009](../adr/0009-aircraft-visual-review-loop.md) still applies.

## Current state

- Tools: `tools/blueprint_extract.py` (drawing → masks + `art/aircraft/<id>/profiles.json`),
  `tools/blueprint_score.py` (GLB vs drawing: IoU, outline error, overlays in
  `build/blueprint/<id>/`), `tools/blender/aircraft_blueprint.py` (profiles → model
  frame curves), `tools/blender/aircraft_paint.py` (shared atlas, normal/AO/paint
  bakes), `tools/textures/gen_paint_scheme.py` and `weather_albedo.py`.
- Data per aircraft: `art/aircraft/<id>/blueprint.json` (drawing, crops, scale,
  stretch), `profiles.json` (generated, committed), `scheme.json` (paint).
- Drawings live in the git-ignored `reference-photos/<id>/blueprints/` with a
  `manifest.json`; the register is `docs/art/aircraft-references.md`.

| Aircraft | Drawing (licence) | Side IoU before → after | Top IoU before → after | LOD0 tris |
| --- | --- | --- | --- | --- |
| Spitfire LF Mk IX | Marek Cel Mk Vb 3-view (CC0), nose +0.35 m | 0.786 → 0.961 | 0.621 → 0.976 | 21,248 |
| Bf 109 G-6 | pending | — | — | — |
| Ju 88 A-4 | pending | — | — | — |
| P-51D-25 | US military 3-view (PD) | — | — | — |

## Requirements and constraints

- Traced outlines only from CC0/public-domain drawings (models are CC BY 4.0). CC BY-SA
  drawings are visual references; a fallback to one sets `licence_flag` in
  blueprint.json and needs an owner decision.
- Model frame unchanged for the sim: CoG at the origin, cockpit eye at (0, +0.05,
  0.72) m (`Main.cs`), wheels on the gear contacts in `aircraft.json`. Each builder
  picks spinner-tip Y and thrust-line Z to satisfy them.
- Contract node names, LOD0 ≤ ~22k tris, LOD1/LOD2 via `build_lods.py`.
- Determinism and the flight model are untouched; takeoff test stays 832 m.
- Package size is recorded: the 4K normal map now covers the airframe (Spitfire LOD0
  4.1 → 11 MB); AO is 2K and denoised.

## Plan

1. [x] Tooling: extractor, scorer, profile module, paint/atlas module. *(4ea3ae1)*
2. [x] Spitfire LF Mk IX pilot: rebuilt from the CC0 Mk Vb drawing with a 0.35 m Mk IX
       nose stretch, painted Day Fighter Scheme. *(e63fd1c)*
3. [ ] P-51D-25 from the public-domain US 3-view; natural-metal scheme.
4. [ ] Bf 109 G-6: find a PD/CC0 drawing or get an owner decision on the CC BY-SA
       Huber 3-view; RLM 74/75/76 scheme.
5. [ ] Ju 88 A-4 from the public-domain NAN 1943 plate (low resolution); RLM 70/71/65.
6. [ ] Regenerate the gallery snapshots, update spec 0005 / the register / the skills.
7. [ ] Follow-ups (see Remaining work).

## Acceptance and verification

```bash
python3 tools/blueprint_extract.py --aircraft <id> --profiles
blender --background --python tools/blender/build_<builder>.py
blender --background --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb --id <id> --span <s> --length <l>
python3 tools/blueprint_score.py --aircraft <id>        # side/top IoU >= 0.93
blender --background --python tools/blender/build_lods.py -- --aircraft <id>
godot --headless --path game --import && ./tools/capture_aircraft_snapshots.sh
dotnet build game/IronSkies.Game.csproj && dotnet test && python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 832 m
```

Spitfire verified 2026-11-28: validator OK (21,248 tris), side IoU 0.961 / outline mean
2.3 cm, top IoU 0.976 / 10.3 cm (p95 is the cannon barrels), 115/115 tests, licences
clean, takeoff 832 m, atlas coverage 77 % (was 9 % with overlapping islands).

## Risks / decisions

- Drawing accuracy bounds model accuracy. Marek Cel's Mk Vb plan view is consistent
  with the 11.23 m span and the 2.54 m root chord, but ~4 % long against the published
  9.12 m length; lengths are scaled to the published figure.
- **Sim frame vs real geometry.** With the cockpit eye fixed at the origin, the
  Spitfire's real main-wheel position is ~0.85 m forward of the sim gear contact. The
  visual gear stays on the contact; moving the contacts (and validating takeoff) or
  making the eye point per-aircraft data are follow-ups.
- Paint patterns are original approximations of the official schemes, not traced
  from any profile artwork.
- The tileable `*_camo_albedo.png` generators remain only as first-build placeholders.

## Remaining work

1. Steps 3–6 above.
2. Per-aircraft cockpit eye point and gear contacts in `aircraft.json` that match the
   real geometry (needs a takeoff/landing validation number).
3. Squadron codes/serials in the scheme (font rasterisation) and C1 fin flash variants.
4. Gallery lighting reads bright (upper surfaces wash out); compare against a
   neutral-exposure reference before tuning paint values.
5. Front-view drawings: add a front-view score where the drawing has one (dihedral,
   wing height, nacelle placement are currently only checked in the gallery).

## Changelog

- 2026-11-28 — spec created with ADR-0010; tooling and the Spitfire pilot landed
  (4ea3ae1, e63fd1c).
