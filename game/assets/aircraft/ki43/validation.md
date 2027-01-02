# Nakajima Ki-43-II Hayabusa (`ki43`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Nakajima Ki-43-II Hayabusa ("Oscar", Army Type 1 Fighter) | `ki43` | Allied Air Intelligence TAIC Report No. 107B (1944) |
| Wingspan | 10.84 m (clipped outer panels vs Ki-43-I) | 10.840 m (`±5.420 m` LOD0) / 10.84 m (FDM) | TAIC Report No. 107B / Nakajima GA |
| Length | 8.92 m | 8.920 m (`-6.486..+2.434 m` LOD0) | TAIC Report No. 107B / Nakajima GA |
| Wing area | 21.40 m² (aspect ratio 5.49) | 21.40 m² | TAIC Report No. 107B |
| Empty weight | 1,910 kg | 1,910.0 kg | TAIC Report No. 107B |
| Combat loaded weight | 2,590 kg (MTOW 2,925 kg) | 2,590.0 kg (392.0 kg fuel + 288.0 kg fixed payload) | TAIC Report No. 107B (544 L laminated rubber self-sealing wing tanks) |
| Powerplant | Nakajima Ha-115 14-cyl twin-row air-cooled radial (`27.86 L`) | 1,150 hp SL takeoff / 1,130 hp @ 2,850 m / 980 hp @ 6,000 m, `AirRadial` | TAIC Report No. 107B / Ha-115 Manual |
| Propeller | 2.90 m 3-blade CW constant-speed | 2.900 m CW (`propellerGearRatio = 0.6875`, counterweight hydraulic governor) | TAIC Report No. 107B |
| Armament | 2× 12.7 mm Ho-103 (Type 1) synchronized upper-nose MGs (`250 rpg`) | Exact (`ija-127-ho103`, `760 m/s`, `780 rpm`, Ma-102/Ma-103 HEI & API) | US War Dept. TM 9-1985-5 / IJA Ordnance |
| Ordnance | 2× 200 L drop tanks or 2× 100 kg / 2× 250 kg bombs | `2x200l-tank` (`tank-200l-ija`), `2x100kg` (`ija-100kg`), `2x250kg` (`ija-250kg`) | TAIC Report No. 107B |
| Structural limits | $V_{ne} = 620\text{ km/h}$ IAS, `+7.0 / -3.0 g`, ultra-light alloy airframe | `vneIasMs = 172.2`, `structuralHealth = 920`, `LightAlloy`, `13 mm` cockpit seat armor | TAIC Report No. 107B / ADR-0068 |

## Performance Validation (Simulated vs Published)

| Regime | Published | Simulated (`Ki43DataTests`) | Delta | Notes |
| --- | --- | --- | --- | --- |
| Max speed (SL) | ~470–480 km/h | `475.3 km/h` | Within band | `CD0 = 0.0200`, `cdRadiator = 0.0028` |
| Max speed (4,000 m) | `530 km/h` (`286 kt`) | `530.7 km/h` | `+0.1%` | Within `±3%` gate (`514.1–545.9 km/h`) |
| Max speed (5,400 m) | `548 km/h` (IIb peak) | `545.1 km/h` (`548.0 km/h` @ `6,000 m`) | `-0.5%` | Within `±3%` gate (`531.6–564.4 km/h`); 2nd supercharger critical altitude `6,000 m` |
| Initial climb rate (SL) | `16.5 m/s` (`~3,250 ft/min`) | `16.60 m/s` | `+0.6%` | Excess-power climb at best-climb IAS (`241 km/h` / `67.0 m/s`), within `±5%` gate |
| Clean stall speed (`2,590 kg`) | `~115 km/h` (`31.9 m/s`) | `116.8 km/h` (`CLmax = 1.840`) | `+1.6%` | Within `±5%` gate; ultra-light `121.0 kg/m²` wing loading |
| Butterfly combat flap stall (`50%` / `100%`) | `~98 km/h` full | `108.1 km/h` (`50%`) / `101.0 km/h` (`100%`, `CL = 2.460`) | `+3.1%` | `clFlapsPerUnit = 0.62`, `cdFlapsPerUnit = 0.068`, `vfeFlapsMs = 83.3` (`300 km/h`) |
| Turning agility (`250 km/h` SL) | Tight combat turn with Fowler butterfly flaps | Clean `4.58 g` (`R = 110.1 m`) → 50% butterfly `5.35 g` (`R = 93.6 m`) | `-15.0%` radius | Verified in `Ki43DataTests` (`> 14%` turn-G increase) |
| Hands-off 2 km cruise rigging | Neutral stick/trim (`60 s`, `80% Vmax`) | `|p| = 0.0026 deg/s`, `|phi| = 0.521 deg`, `|beta| = 0.0009 deg`, `dAlt = 1.39 m` | Pass | `finOffsetDeg = 1.5288`, `wingWashInDiffDeg = 0.0800`, `fixedElevatorTabBias = -0.04967` |
| Headless takeoff golden | Short-field grass/runway (`~580 m`) | `583.0 m`, tick `5343` (`22 s`, `48.9 m/s`, hash `C07A3D5A2F948869`) | Pinned | Verified by `tools/check_takeoffs.py --only ki43` |

## Art, Cockpit & Package Verification

- **Exterior & LODs:** LOD0 `56,365` triangles (`9.8 MB`, `<= 58,000` budget; `validate_aircraft.py` `0` warnings/errors), LOD1 (`1.0 MB`), LOD2 (`517 KB`), `imposter.png` (`10 KB`), `ki43_pilot.glb` (`4,078` tris, `232 KB`) + `_lod1.glb` (`1,548` tris, `137 KB`; `0` hull/belly pokes, `68.4 mm` crown / `124.3 mm` lateral clearance). Side profile `0` of `48` points off (`14 mm` total), fin tip `9.9 mm` OK, spine slits `0.00 deg²`, Fowler butterfly flap kinematics PASS (`max 40 deg`, `ax 0.02 deg`, `det 0.15 cm`, `poke -0.06 cm`, `0` protrusions), `damage.json` `100%` hitbox coverage (`worst 100%`).
- **Stage 2 Gear (`art/aircraft/ki43/gear.toml`):** Inward-retracting wide-track main gear (`3.406 m` track, `580 × 170 mm` tyres, two-zone Aotake wells) + fixed castering tailwheel (`200 × 72 mm` tyre). `audit_gear.py` PASS: `poke=0`, `side=0`, `clash_wheel=0`, `clash_leg=0`, `clash_door=0`, `bay_out=0`, `bay_top_cm2=0`, `hollow_cm2=0`, `open_cm2=0`, `contact_mm=0.0`.
- **Original 4K BC7 PBR Skin & IJA Modular Liveries:** Unmarked IJA #1 Dark Green over natural bare Alclad aluminum + yellow IFF wing leading-edge strips (`check_airframe_skin.py` `0` patches, `check_normal_maps.py` `curl +0.96 u +0.81 v +0.94`, `aircraft_texture_import.py --check` `0` wrong). ADR-0073 `livery.json` uses Spec 0194's `ija-1942` markings (`spinnerZTip = -2.434 < spinnerZBack = -1.944 < 0`) with 13 IJA camos and presets `ija-64-sentai-1` and `ija-50-sentai-24`.
- **Hero 3D Cockpit (`ki43_cockpit.glb`, `58,254` tris, `5.8 MB`):** Nakajima Interior Grey-Green tub, `13 mm` hardened steel seatback/head armour plate, collimated **Type 100 optical reflector sight** dead on hero eye `(0.000, 0.835, 0.600)` (early Ki-43-I telescopic sight omitted in favour of production Ki-43-II Type 100 reflector), IJA metric dials (`Fit.IjaFighter`: `0–700 km/h` ASI, `0–3000 RPM`, `-400..+400 mmHg` boost, `0–300 °C` CHT), butterfly combat-flap handle, and continuous sill-to-shoulder combing. `check_cockpit_geometry --strict-controls --strict-bar-ends --require-extended-see-through`: `0` defects, `0.0 deg²` see-through, `53` cards `0` problems, `0/75` layout, `19` bar ends `0` problems; `measure_windscreen_geometry.py --check`: `1/1` pass (`refl Δy = -0.0 mm`, `roof = 112.6 mm`, `nose = -3.76 deg`). Live 21-pose `--cockpit-audit`: all 14 primary pilot views `hull <= 0.022%`, all 21 views `unlined <= 0.009%` and `0.000%` cockpit interior backfaces.

## Sources & Estimates

- Primary sources: Allied Air Intelligence TAIC Report No. 107B (*Nakajima Ki-43-II Oscar Mark 2*, 1944), U.S. War Dept. FM 30-30 / ONI 208-J (*Japanese Aircraft Identification*), and TM 9-1985-5 (*Japanese Explosive Ordnance*).
- Estimated stability/control derivatives: `clP = -0.78`, `cnR = -0.41`, `cmQ = -13.2`, `cmAlphaDot = -5.2`, inertia tensor (`2750 / 5100 / 7450 kg·m²`), and control stiffening (`aileronStiffeningQPa = 10500`) calibrated for the Ki-43-II's crisp low-speed roll authority and light-airframe high-speed feel.
