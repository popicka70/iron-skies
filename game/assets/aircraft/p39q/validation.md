# Bell P-39Q-15 Airacobra (`p39q`) — Validation Report

## Historical Baseline
- **Role:** VVS Lend-Lease Eastern Front single-engine mid-engined tricycle-gear fighter (Guards Fighter Regiment `"White 42"`, 1944; Olive Drab 41 over Neutral Gray 43 with Soviet red stars overpainted on USAAF wing/fuselage markings, red spinner and tail tip).
- **Powerplant:** 1× Allison V-1710-85 liquid-cooled 60° V-12 (single-stage single-speed gear-driven supercharger, 1,200 hp takeoff / 1,420 hp WEP / 1,125 hp at 4,724 m), 3-blade Aeroproducts 3.54 m constant-speed propeller (`propellerGearRatio: 0.448`, CW from pilot).
- **Dimensions & Mass:** Span `10.36 m` (model `10.317 m`, −0.4 %), length `9.19 m` (model `9.335 m`, +1.6 % including spinner/37 mm hub barrel), wing area `19.79 m²`, mean chord `1.91 m`, empty `2,560 kg`, internal wing fuel `327 kg` (120 US gal), fixed payload `583 kg`, combat loaded `3,470 kg`.
- **Armament & Stores:**
  - `37 mm M4` hub cannon (`30` rds, `150 rpm`, `610 m/s`, belt `usaaf-37mm-m4`, archetype `D` prop-hub Motorkanone).
  - `2× .50 M2` synchronized nose machine guns (`200 rpg`, `650 rpm`, `880 m/s`, belt `usaaf-50-late`, archetype `C`).
  - `2× .50 M2` underwing gun pods (`300 rpg`, `800 rpm`, `880 m/s`, belt `usaaf-50-late`), at `y = ±3.05 m` (pods centred at `|X| = 3.03 m` on the flap/aileron joint), matching visual gun pods and passing `tools/check_gun_placement.py`.
  - Centreline belly shackle (`loadouts.json`, `bombing.json` with N-3B `ReflectorDive`): `1xFAB-250` (`fab-250sv`), `1x500lb` (`an-m64-500`), `1x75gal` (`tank-75us`).
- **Sources:** USAAF AN 01-110FP-1 Pilot's Flight Operating Instructions (P-39N/Q), Bell P-39Q-15 Characteristics Summary, NACA/VVS Lend-Lease flight-test figures. Aero polar (`aero.csv`) is estimated from published aspect ratio and speed/climb/stall anchors.

## Flight Model & Measured vs. Published Performance
Test mass `3,470 kg` combat loaded (`cd0 = 0.0172`, `oswaldEfficiency = 0.78`, `AR = 5.42`, `aero.csv` from `tools/gen_p39q_aero.py`).

| Quantity | Condition | Model | Published | Delta |
| --- | --- | ---: | ---: | ---: |
| Max level speed | Sea level | 517.7 km/h | 505 km/h | +2.5 % |
| Max level speed | 2,900 m | 594.3 km/h | — | — |
| Max level speed | 3,660 m | 609.5 km/h | 605 km/h | +0.7 % |
| Max level speed | 4,724 m | 578.3 km/h | — | — |
| Initial climb rate | Sea level | 17.42 m/s | 17.5 m/s | −0.5 % |
| Climb rate | 3,000 m | 19.70 m/s | — | — |
| Climb rate | 4,724 m | 13.85 m/s | — | — |
| Clean stall | 3,470 kg (`CLmax = 1.560`) | 152.7 km/h | 150 km/h | +1.8 % |
| Landing-flap stall | 3,470 kg | 134.5 km/h | — | — |

- **Cruise rigging (2,000 m, 80 % Vmax, 60 s hands-off):** `finOffsetDeg = 1.1865`, `wingWashInDiffDeg = 0.1274`, `fixedElevatorTabBias = -0.02787` → `max|p| = 0.00563 deg/s`, `max|phi| = 0.180 deg`, `max|beta| = 0.0017 deg`.
- **Tricycle landing gear stance:** Main `[-0.551, ±1.666, 1.77]`, steerable nose `[+2.417, 0.0, 2.07]` (unbraked, spring `53,000 N/m`), `5.8 deg` nose-up as on the three-view; settles at `pitch = +6.91 deg`, `cgZ = 1.692 m` (verified in `P39qDataTests.TricycleGear_SettlesNoseUpOnRunwayWithNosewheelContact`). Parked aircraft measured on photographs stand `2.4` to `7.0 deg` nose-up, none level. `takeoffPitchDeg = 8.0` keeps the former lift-off attitude: the default in `TakeoffPilot` takes the ground pitch of a tricycle with the wrong sign when nose and main contacts differ in height.
- **Recorded trajectory hash (`MultiEngineTests`):** `0x7799EE5C276247BAUL`.

## 3D Exterior & Hero Cockpit Validation
- **Exterior LOD0 (`p39q_lod0.glb`):** `56,079` tris (`10.6 MB` GLB), bounds `10.3173 × 9.3347 × 3.8415 m`, `45` meshes / `66` objects, `validate_aircraft.py` **0 missing nodes, 0 warnings, 0 failures**. Authored LOD1 (`973 KB`), LOD2 (`431 KB`), and `951 × 951` side silhouette `imposter.png` (`32 KB`).
- **Exterior details & paint (`tools/blender/build_p39q.py`, `build_p39q_skin.py`, Protected ADR-0015):** Adapted from forensically vetted CC0 1.0 `mgg8` Airacobra base mesh (Sketchfab `15a589ee57774a389a8bd832574a2c5b`, SHA-256 `db9adf3f50849b64`) with all 9 bundled third-party materials/textures/UVs and floating USAAF decal polygons stripped, levelled `−3.07°` to flight datum, bisected control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder` with `Pivot = Zero` in `ProfileP39q`), 12 mid-fuselage Allison exhaust stacks, dorsal carburettor intake scoop, wing-root radiator intakes, 37 mm hub barrel, twin underwing `.50` pods, tricycle gear (`GearMainL/R`, `GearTail` nose leg), and 100 % original 4K procedural PBR VVS `"White 42"` skin (upright left-to-right `"42"` both flanks, 6 red stars over fresh-green USAAF overpaint patches, mid-fuselage Allison exhaust soot).
- **Refine stage (`tools/blender/refine_p39q.py`, spec 0118 P39-1..P39-5):** runs on the frozen `art/aircraft/p39q/p39q_base.blend`. One closed wing-root skin replaces the donor's through-wing plate and separate fillet body; two recessed radiator inlets per side in the leading edge; mast at `Y = -2.56 m`, top `1.15 m`; blunt-faced gun pods at `|X| = 3.03 m`; fin and rudder lofted from one tapered section; diagonal elevator cut-out; nose leg `0.14 m` longer, main legs `0.16 m` shorter. `check_airframe_skin.py`: `0` patches (before: `2`, about `150 cm²` each).
- **Hero 3D Cockpit (`p39q_cockpit.glb`, `tools/blender/build_p39q_cockpit.py`, Protected ADR-0015):** `54,170` tris (`6.2 MB` GLB), car-door cabin with curved outer windscreen + `SeparateInternal` `38.1 mm` flat `ArmourPane` (rake `56.1°`, roof `120.6 mm`, over-nose `-4.66° → -5.65°` / `+0.99°` gain, `W 0° = W -2° = 1.000`), N-3B reflector sight (`refl Δy = 0.0 mm`, reticle on glass), USAAF Bell P-39Q instrument panel (`Fit.Airacobra`), Allison mid-engine firewall, central 37 mm cannon/driveshaft tunnel, live needles and animated flight controls. Authoritative hero eye: Blender `(0.000, +0.160, +0.635)`, Godot `(0.0, 0.635, -0.160)`, Sim Body `[0.16, 0.0, -0.635]`. Passes `cockpit_card_audit` (`64` cards, `0` problems), `check_cockpit_geometry.py --aircraft p39q --strict-controls` (`0` authored-part defects across all 8 checks, `glazing_fit 0.82 mm`, `frames_hug_glass 27.93 mm`), `check_cockpit_parts.py` (`_PART_ID` stripped, `428` part names, `0` unknown), `measure_windscreen_geometry.py --check p39q` (`1/1` pass), and `cockpit_smoke_test.sh p39q`.
- **Licensing:** `LICENSE` marks all original project models, 4K PBR textures, hero cockpit, and builder scripts Protected (`LICENSE-ASSETS.md`, ADR-0015), documenting the CC0 1.0 `mgg8` base geometry notice. Zero swastikas.

## Takeoff Golden
- `distance_m = 813.0`, `tick = 5517`, `hash = E3345DC7E2FFC548` (15 m AGL at `813 m` / `22 s` / `67.1 m/s`), with the nose-up stance.
- Before the stance change (level gear): `813.0 m / 5501 / D58CE5AEF038E156`.
- Existing `spitfire-mk9` golden verified unchanged (`648.0 m / 5483 / 61A9FB5739948190`).
