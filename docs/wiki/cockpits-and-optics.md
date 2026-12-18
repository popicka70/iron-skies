---
updated: 2026-12-14
covers:
  - "tools/blender/build_*cockpit*.py"
  - "tools/blender/gunsight_geometry.py"
  - "tools/blender/check_cockpit_geometry.py"
  - "tools/blender/cockpit_card_audit.py"
  - "tools/measure_windscreen_geometry.py"
  - "game/scripts/*Cockpit*.cs"
  - "game/scripts/ArmoredWindscreen*.cs"
  - "game/scripts/RearViewMirrorRig.cs"
  - "src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs"
  - "art/aircraft/*/cockpit_geometry.toml"
related_adrs:
  - "0009"
  - "0010"
  - "0015"
related_specs:
  - "0006"
  - "0016"
  - "0038"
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
- **Lancaster B.I pilot vs flight-engineer split (2026-12-18):** AP 2062A p24 places fuel contents, oil pressure, oil/coolant temperature, ammeter and engine controls on the flight-engineer board, separate from the port pilot blind-flying/gear/flap/trim station. Lancaster now uses a 7×7 atlas with a 5-row Merlin matrix (oil pressure added) and four tank-contents gauges; do not re-clone the Halifax panel list.
- **C-47 Skytrain main panel (2026-12-18):** TO 1C-47-1 has dual fuel-pressure, two-pilot flight instruments, RMI, separate autopilot attitude/directional indicators, fuel selector, brake pressure, free/carb-air temperature, flap position and engine fire/CHT/door warning lamps; the BC-348-N radio face belongs on the starboard console, not the main board. `Fit.Skytrain` now shares `TwinUtilityMovingNodes` (live `NeedleFuel`/`NeedleFlap`) with B-25J/B-26B/A-20G; other twin fits stay on `PistonTwinMovingNodes`.
- **A-20G Havoc panel (2026-12-18):** the 0–5 ×100 psi instrument is oxygen pressure (`OxygenPress`), with a separate `OxygenFlow` blinker; the A-20G also needs distinct gun-selector, bomb-control (release/door lamps), fuel-selector and upper/lower electrical panels rather than one generic armament box. `Fit.Havoc` joins `TwinUtilityMovingNodes` (live `NeedleFuel`/`NeedleFlap`); sight/armament placard remains unverified.
- **B-26B Fig. 55 gauges (2026-12-18):** AN 01-35EB-1 Fig. 55 gives 0–200 psi oil-pressure and 0–25 psi fuel-pressure faces plus a cowl-flap gauge; do not keep the inherited B-25 0–100 psi oil scale. The B-26B main panel key is still missing, so the auxiliary gauge/fuel/co-pilot arrangement is provisional pending that source, while `Fit.Marauder` uses `TwinUtilityMovingNodes` (live `NeedleFuel`/`NeedleFlap`) like the B-25J.
- **B-25J Fig. 18 panel (2026-12-18):** AN 01-60GE-1 Fig. 18 separates main/front/rear/auxiliary fuel indicators, brake-system pressure, free-air and carb-air temperatures, PDI, landing-gear/wing-flap indication and co-pilot flight duplicates. `Fit.Mitchell` uses `TwinUtilityMovingNodes` (adds live `NeedleFuel`/`NeedleFlap` on top of `PistonTwinMovingNodes`); do not add those nodes to shared twin fits until each builder authors them. The B-25J sight/armament placard remains unverified by Fig. 18.
- **B-17G / B-24J heavy-bomber panels (2026-12-18):** Do not clone the two four-engine panels. B-17G follows AN 01-20EF-1 Fig. 20: port pilot warning/AC-volt/emergency-oil/hydraulic/oxygen/gear/trim, central 4×6 R-1820 matrix (including engine oil & fuel pressure), co-pilot flight 6-pack with flap, fuel quantity/selector and co-pilot oxygen; B-24J follows the B-24D Fig. 9/10 fallback + photos: port pilot 6-pack with flap/oxygen/fuel/suction/hydraulic, central PDI + C-1 autopilot + supercharger warning, starboard 4×4 R-1830 matrix with paired oil/fuel-pressure and carb-air gauges; note the D→J source delta. Both builders use 7×7 atlases and share `UsBomberMovingNodes` (adds live `NeedleFlap` to `PistonQuadMovingNodes`, leaving Lancaster/Halifax untouched). New panel placards must be listed in `cockpit_geometry.toml` detail/penetration exceptions; B-24J's unglazed center windscreen gap exposes central panel parts to the skin gate.
- **P-51D-25 Fig. 2 panel (2026-12-18):** AN 01-60JE-1 Fig. 2 has one combined oil-temperature/fuel-pressure/oil-pressure engine gage, an oxygen-flow blinker and a gun-sight rheostat; `Fit.Mustang` keeps live `NeedleOilTemp`, `NeedleFuel` and `NeedleFuelRight`. P-51D's cockpit geometry gate still carries its recorded 54-defect backlog from Spec 0016; do not confuse that baseline with newly introduced defects.
- **P-38J-25 Fig. 8 panel (2026-12-18):** P-38 panels must stay inside the narrow central nacelle/canopy: avoid z≈0.44–0.51 at x≈0.24 (the skin narrows to almost zero there); the systems column uses z≈0.59/0.545 and z≈0.41/0.37/0.34/0.30. Fig. 8 has separate suction, carb-air, ammeter, front reserve and rear main fuel gauges plus a combined oil-temp/oil-pressure/fuel-pressure engine gage per engine; `NeedleFuel` is required by `FighterCockpit.cs` and must be authored live on the rear fuel face.
- **P-47D-25 Fig. 37 panel (2026-12-18):** AN 01-65BC-1A Fig. 37 has both a Turn Indicator and a Bank & Turn indicator, one combined Engine Gage Unit (oil temp + oil/fuel pressure), and no accelerometer/G-meter, ammeter or oxygen-flow blinker (ammeter/oxygen flow arrive with D-30). `Fit.Thunderbolt` omits `NeedleLoad`; `EngineGage` carries the live `NeedleOilTemp` needle and parked pressure pointers. Do not back-date D-30-only items onto the D-25 fit.
- **Ju 52/3m Fig. 22 panel (2026-12-18):** use Betriebsanleitung Fig. 22 as the panel contract (Kurszeiger/Kursgeber, fine altimeter, oil/fuel pressure, brake-air/brake L-R, outside-air temp, fire-extinguisher pressure, Düsenschauzeichen) and the 50–350 km/h Fahrtmesser — not generic fighter scales. `Fit.TanteJu` has no `DirectionCard`/boost/CHT moving nodes; `Ju52SpeedMarks/Angles` and the remaining `PistonTriMovingNodes` must stay in sync with the builder atlas.
- **Tempest V panel & split bubble hood (2026-12-18):** AP 2458C Fig. 1 has separate fuel-pressure and power-failure warning lights and a watch holder (not an 8-day clock); current `TempestCockpit.cs` binds the new lamps to engine-stopped/low-rpm proxies because the sim has no fuel-pressure/generator-failure channels. The Mk V `cockpit_geometry.toml` also needs `CanopyHoodGlass`, `CanopyHoodFrame` and `WindscreenFrame` alongside `Canopy` for the split bubble hood.
- **Spitfire Mk XIV panel & split bubble hood (2026-12-18):** AP 1565TW Fig. 1 has a fuel-pressure warning lamp (not a gauge), a voltmeter and an elevator-tab indicator, and the modelled sight is a G.G.S. Mk IID (not Mk IIE); keep the atlas, placards and `SpitfireMk14Cockpit.cs` warning-lamp binding aligned. Like the Bf 109 K-4, the Mk XIV `cockpit_geometry.toml` must include `CanopyHoodGlass`, `CanopyHoodFrame` and `WindscreenFrame` with `Canopy` so the split bubble-hood exterior is measured correctly.
- **Ar 234 B-2 tachometers & Borduhr (2026-12-18):** Jumo 004B tachometers are two-range switchable 400–2000 / 3000–15000 rpm; the main atlas scale is 3–15 ×1000 rpm with `FighterCockpit.cs` mapped 3000–15000 (low range noted on the face). The Bo-Uk 1 `Borduhr` mounts on the control-column yoke hub, not the centre panel. Gas pressure is 0–1 atü and injection pressure 0–60 atü (Teil 9A p168–169).
- **Bf 109 K-4 ASI & split Erla hood (2026-12-18):** K-4 Part 9A specifies a 100–900 km/h ASI (the G-6 uses 100–750), so `FighterCockpit.cs` has its own `Fit.Bf109K4` branch with `K4SpeedMarks/K4SpeedAngles` matching `build_bf109_k4_cockpit.py`'s atlas; never let the two share the G-6 sweep. The K-4 `cockpit_geometry.toml` must classify `CanopyHoodGlass` and `CanopyHoodFrame` alongside `Canopy` as exterior canopy/hull, otherwise the split-hood geometry gate reports false 900 mm glazing errors and an outside-hood pilot eye.
- **Cockpit instrument fit must be source-backed per type (2026-12-17 research audit):** Do not reuse a shared dial list across aircraft or assume a generic panel is "close enough". The 26-aircraft cockpit reference study found cloned panels (`b17g`/`b24j`, `lancaster-b1`/`halifax-b3`, `he111-h16`/`ju88-a4`, `b25j`/`b26b`/`c47`/`a20g`) plus concrete errors: wrong Bf 109 K-4 ASI range (100–750 vs 100–900 km/h), wrong Ar 234 tachometer ranges, missing B-17/B-24/B-25/B-26/C-47/Spitfire XIV/Tempest/Ju 52 instruments and warning lights, U.S. single-pilot sets in dual-pilot bombers, P-47 K-14A geometry labelled N-9, Spitfire XIV Mk IID/Mk IIE placard mismatch, and a Bf 110 G-4 radar scope placed on the pilot's panel. Check `docs/research/cockpit-reference-research/<id>.md` and the local `reference-photos/cockpit-research/manifest.json` before editing a cockpit; never commit `reference-photos/` or copy `reference-only/` material into assets (ADR-0015).
- **Secondary viewports pay the main view's fixed work (spec 0038):** the Spitfire rear-view mirror (a 192×64 `SubViewport` sharing the world) re-rendered at 15 Hz even with the mirror off screen and cost `3.2 ms` of GPU per render on `Ultra` over London — directional shadow cascades, volumetric-fog froxels, SSAO/SSIL and the city's vertex work do not shrink with the viewport. A 15 Hz train of `+2–3 ms` frames was the whole Spitfire-specific stutter looking sideways. Rules: re-render a cockpit viewport only while its glass is inside the camera frustum, from a node at the end of the idle pass (`CockpitMirrorDriver`), and on the frame it comes back into view; give it a lite environment and an empty compositor, an unshadowed copy of the sun (shadowed sun on its own layer) and a cull mask without the merged city blocks, `StructureStreamer.BlockLayer` (`RearViewMirrorRig`, `0.6 ms`; the building cells stay, so the mirror shows buildings only out to the 4–6 km LOD hand-over — none above ~1.4 km AGL; dropping the cells too is `0.2 ms` and an owner decision). Measure a viewport with `RenderingServer.ViewportSetMeasureRenderTime` on that viewport (`--mirror-exp every,gpu`); without it its GPU time reads 0.

## Key Entry Points

- Eye datums & cockpit motion: `game/scripts/SpitfireCockpitMotionModel.cs`, `game/scripts/FighterCockpit.cs`, `game/scripts/SpitfireCockpit.cs`
- Armoured windscreen optics: `src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs`, `game/scripts/ArmoredWindscreenView.cs`
- Builders & geometry checks: `tools/blender/gunsight_geometry.py`, `tools/blender/check_cockpit_geometry.py`, `tools/measure_windscreen_geometry.py`

## Verification

- `python3 tools/measure_windscreen_geometry.py` (`nose' <= -1.0°` on all 14 armoured fighters)
- `flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft <id>`
- Reimport (`godot --headless --path game --import`), run `./tools/cockpit_smoke_test.sh <id>`, and inspect zoomed A/B refraction captures in `docs/media/cockpits/windscreen-refraction/`.
