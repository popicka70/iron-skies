---
updated: 2026-12-12
covers:
  - "tools/blender/build_*cockpit*.py"
  - "tools/blender/gunsight_geometry.py"
  - "tools/blender/check_cockpit_geometry.py"
  - "tools/blender/cockpit_card_audit.py"
  - "tools/measure_windscreen_geometry.py"
  - "game/scripts/*Cockpit*.cs"
  - "game/scripts/ArmoredWindscreen*.cs"
  - "src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs"
  - "art/aircraft/*/cockpit_geometry.toml"
related_adrs:
  - "0009"
  - "0010"
  - "0015"
related_specs:
  - "0006"
  - "0016"
---

# Cockpits, Gunsights & Armoured Windscreen Optics

Distilled spatial conventions, optical periscope rules, and owner review standards across all 26 flyable aircraft.

## Non-Negotiable Invariants

- **Single authoritative hero eye datum:** `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(aircraftId)` is the single source of truth shared by `Main.cs`, `MultiplayerMain.cs`, `FighterCockpit.cs`, and synced with `art/aircraft/<id>/cockpit_geometry.toml`, `cockpit_card_audit.py`, and `measure_windscreen_geometry.py`. Never duplicate per-aircraft eye coordinates in parallel `switch` tables.
- **Clear 0° boreline over the cowling crown (`nose' <= -1.0°`):** On every armoured-windscreen fighter, the gunsight reticle (`ReflectorPane` + crosshair `+`) must look cleanly **above** the engine cowling crown into distant airspace when armoured glass refraction is enabled (`Weight == 1.000` along level `0°` and `-2°` over-nose aim).
- **Refraction moves exterior relative to cockpit:** `ArmoredWindscreenView` displaces the cockpit camera (`eye += cockpitBasis * glassOffset`) and translates the cockpit interior by the same offset (`SetCockpitPanelOffset`), so instruments and gunsight stay fixed to the pilot while distant terrain, targets, and the low cowling shift downward through the sloped `ArmourPane`.
- **Shared gunsight primitives:** Author new/updated gunsight assemblies (`K-14A`, `EZ 42`, `Revi 16 B`, `N-3B`, `Mk II*` / `Mk IID`) via `tools/blender/gunsight_geometry.py` rather than ad-hoc primitives.

## Owner Feedback & Lessons Learned

- **Fw 190 D-9 / A-8 cowling occlusion root cause (owner report 2026-12-12):** Generic fallback `Y = 0.720 m` sat below the `0.758 m` (`A-8`) / `0.778 m` (`D-9`) cowling crown and grazed the bottom `0.696 m` edge of `ArmourPane` inside `DefaultEdgeBlendM`, killing refraction and aiming the EZ 42 `+` straight into solid grey cowling. Historical seated eye height (`~0.76–0.78 m`) restores `Weight = 1.0` and crisp periscopic clearance over the nose.
- **Dashboard height vs sightline (P-51D, P-47D):** Owner rejected high instrument coamings obstructing forward view over the nose and corner canopy bars intruding into bubble glazing (`52a831ce`, `ea4dadeb`). Always compare rendered forward views against `reference-photos/il2-bos-cockpits/<aircraft>/` (keeping `reference-photos/` read-only and uncommitted).
- **Dial orientation & textures:** On tilted sub-panels (P-51D floor/side consoles), dial needles rotate about their local face normal via `_tiltedRest`, not world Z — prevents mirrored/flipped bitmaps.

## Key Entry Points

- Eye datums & cockpit motion: `game/scripts/SpitfireCockpitMotionModel.cs`, `game/scripts/FighterCockpit.cs`, `game/scripts/SpitfireCockpit.cs`
- Armoured windscreen optics: `src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs`, `game/scripts/ArmoredWindscreenView.cs`
- Builders & geometry checks: `tools/blender/gunsight_geometry.py`, `tools/blender/check_cockpit_geometry.py`, `tools/measure_windscreen_geometry.py`

## Verification

- `python3 tools/measure_windscreen_geometry.py` (`nose' <= -1.0°` on all 14 armoured fighters)
- `flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft <id>`
- Reimport (`godot --headless --path game --import`), run `./tools/cockpit_smoke_test.sh <id>`, and inspect zoomed A/B refraction captures in `docs/media/cockpits/windscreen-refraction/`.
