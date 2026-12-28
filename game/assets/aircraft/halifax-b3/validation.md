# Halifax B.III flight-model validation

The exterior is an extended-wing B.III with representative 1944 markings for
LV907, NP-F, No. 158 Squadron at RAF Lissett. Performance comparisons are for
the type at the source's weights, not a reconstruction of LV907's loading.

## References and model assumptions

- [Air Ministry Halifax III Aircraft Data Sheet, card 6, 15 January 1945](https://www.wwiiaircraftperformance.org/Halifax/Halifax_III_ADS.jpg):
  37,870 lb tare, 54,400 lb mean, 65,000 lb maximum, 1,275 ft² gross wing,
  1,986 Imperial gal standard long-range capacity and four Hercules XVI.
  Published maximum shaft powers: 1,675 bhp at 4,500 ft in M gear and
  1,455 bhp at 12,000 ft in S gear. The game interpolates between the two
  supercharger ranges and uses density fall-off above their ratings.
  [Aviation Gazetteer](https://airmuseums.co.uk/hangar/handley-page-halifax)
  supplies 1,615 hp per engine for take-off and overall dimensions of
  31.75 m span, 21.82 m length and 6.32 m three-point height.
- [AP 1480A recognition sheet](https://reddoorposters.com/product/aircraft-recognition-halifax-ii-small/)
  (`reference-photos/aircraft/halifax-b3/blueprints/halifax-b3-ap1480a.png`):
  engine stations, outer mold lines and main/tailwheel arrangement.
  The drawing gives no loading datum. Numerically integrating the loft plan
  gives 3.995 m MAC with its leading edge at s = 7.256 m; the datum is
  assumed at s = 8.20 m (23.6% MAC). The 3.95 m FDM chord is a rounded
  engineering estimate. Each propeller centre is located in that frame.
  Main contacts are 0.80 m ahead of the datum, at ±3.78 m; the tail contact
  is 11.66 m behind. Gear geometry is inferred, not a factory measurement.
- [USAAF Eng-47-1658-G, 8 December 1943, pp. 1–2](https://www.wwiiaircraftperformance.org/Halifax/Halifax_Eng-47-1658-G.pdf):
  Halifax II and III flown at approximately 53,000 lb and normal CG;
  handling and stall figures reported jointly. Clean power-off stall was
  100 mph IAS; 80 mph IAS with gear and flaps down.
- [Halifax flight engineer's notes](https://ibccdigitalarchive.lincoln.ac.uk/collections/document/33722):
  155 mph IAS in initial climb, then 145 mph above 16,000 ft. The reference
  card gives climb time but not its detailed power, cooling or IAS schedule.

The clean lift curve and drag polar are estimates calibrated to these anchors,
not factory polar data. Fuel conversion uses 0.72 kg/L; mass inertias,
propulsive efficiency, 3.96 m visual prop diameter, cooling drag, control
derivatives and ground-contact tuning are estimates. The climb solver uses
best available rated power and cowl gills open (`cdRadiator = 0.023`);
the aggregate 20,000-ft result does not validate intermediate climb rates.

## Measured comparisons

`dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~HalifaxB3 --logger 'console;verbosity=detailed'`
uses the game aero table and per-engine gearbox. Level and climb values
are steady/excess-power estimates, not instrument readings in a flight
test. Stall uses IAS ≈ sea-level EAS; no position-error curve was available.

| Metric and condition | Model | Published | Gate |
|---|---:|---:|---|
| Clean level TAS, 6,000 ft, 54,400 lb | 447.1 km/h | 278 mph (447.4 km/h), RAF card 6, M gear | −0.08%; ±3% |
| Clean level TAS, 13,500 ft, 54,400 lb | 453.6 km/h | 282 mph (453.8 km/h), RAF card 6, S gear | −0.05%; ±3% |
| Climb to 20,000 ft, 65,000 lb | 49.38 min | 50 min, RAF card 6 | −1.24%; ±5% |
| Clean power-off stall, 53,000 lb | 160.9 km/h | 100 mph IAS (160.9 km/h), joint USAAF II/III trial | <0.1%; ±5% |

With the port outboard prop feathered, a twenty-second 240 Hz scripted run
from 1,500 m, 80 m/s and 54,400 lb lost at most 6.9 m with 1.1° heading
error, 0.9° bank and 86.3 m/s final speed. Feathering both port engines
gave 7.1 m, 1.9°, 0.8° and 78.9 m/s. These are transient game checks, not
claims about minimum control speed, ceiling or engine-out take-off.

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft halifax-b3 --theatre normandy-1944 --start-location airfield`:
at 23,678 kg starting mass, initial ground hops settled before the sustained
lift-off flag at **309 m / 44.3 m/s**. The take-off gate completed at
**652 m / 20 s / 56.1 m/s**, bank ≤1.54°, heading error ≤0.90°,
tick 4848, hash `67444952666A9255`. Maximum-weight data card distance
is 1,000 yd over 50 ft; the in-game flight is lighter and not a matched
distance validation. No shared take-off logic was changed.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `319.2 km/h`) | `max|p| = 0.0044 °/s`, `max|phi| = 0.208°`, `max|beta| = 0.003°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `339.1 km/h`) | Dutch roll `ζ_d = 0.245` (`ζ_d·ω_nd = 0.542 rad/s`), short period `ζ_sp = 0.598` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`2.1 G` / `2.2 G` coord, `2.1 G` uncoord) | `3G` coord `|β_max| = 0.71°`, `p_p2p = 0.63 °/s`, `q_p2p = 0.12 °/s` (`2.2G`: `|β_max| = 0.71°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `27.5 / 34.9 / 31.5 / 26.7 °/s` (`700 km/h` = `26.7 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.5°` (`13.5°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 0.5/0.0 °/s`, spin `max|r| = 17.2 °/s`, recovery loss `134.6 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.06°`, flap+gear `maxUpVz = 2.57 m/s`, takeoff `822 m` (`tick 5922`, hash `FAB81A45EDDCAF0B`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Spec 0102 Non-Pilot Crew Stations & Turrets (ADR-0053)

- **Playable `CrewManifest` (`crew.json` + `gunners.json` + `bombing.json`):** 5 playable stations (`pilot`, `bombardier`, `nose`, `dorsal`, `tail`) with dual-role `crewMemberId = "bomb_aimer"` linking `bombardier` and `nose` inside the Series IA blown Perspex nose cone; zero ventral turret (mutually exclusive with H2S belly radome).
- **1944 `LV907` Defensive Armament (`gunners.json`):**
  - `nose` (Flexible `.303 Vickers K`, `950 rpm`, `feedKind = "drum"`, `magazineCapacity = 97`, `reserveMagazines = 3`, `388` rounds total, `reloadDurationSec = 4.5 s`, `[-35, 35]` az, `[-30, 25]` el, `50/45°/s` manual, `RingAndBead` sight).
  - `dorsal` (Boulton Paul Type A Mk VIII, 4× `.303 Browning Mk II`, `1,150 rpm`, `600 rpg` / `2,400` total, `[-180, 180]` az, `[0, 84]` el, `35/35°/s`, `computingSight = false` Mk II/III reflector, `startAzimuthDeg = 180`, 36-point `profileCamMinElDeg` + twin D-fin, forward cockpit, and downward fuselage cutouts).
  - `tail` (Boulton Paul Type E Mk II/III, 4× `.303`, `1,150 rpm`, `2,500 rpg` / `10,000` total, `[90, 270]` az, `[-45, 60]` el, `35/35°/s`, `computingSight = false` Mk III reflector, tailplane edge cutouts).
- **3D Assets:**
  - `halifax-b3_stations.glb` (`tools/blender/build_halifax_b3_stations.py`, Protected ADR-0015): `20,778` tris, `1,029.1 KB` (`<= 4.5 MB`), 4 hero interior stations (Series IA blown Perspex nose w/ animated 97-rd `MagazineDrum_nose` & spare pan rack, BP Type A dorsal w/ single-column handle, BP Type E tail w/ clear night-ops slot & sliding doors, unobstructed prone Mk XIV nose); `check_crew_stations.py` **0 missing nodes, 0 raycast obstructions**.
  - Exterior `halifax-b3_lod0/1/2.glb` (`64,127` geared tris LOD0, `51,081` Stage 1 pre-gear): articulated `ExteriorTurretYaw/Pitch_{nose,dorsal,tail}` and `ExteriorHideCap_{nose,dorsal,tail,bombardier}` preserving exact 4K airframe UV atlas and bounds (`31.75 × 21.831 × 6.55 m`).

## Spec 0138 & Spec 0136 Exterior Polish
- **Deepened inner nacelles & skin-cut main-gear doors (`build_halifax_b3.py`, `art/aircraft/halifax-b3/gear.toml`):** Deepened `NacelleL1/R1` via `asymmetric_nacelle_ring` (`Z_bot = -1.36 m` boat-hull belly), deleting all 68 bolt-on `GearFairing` / `GearDoor` belly plates and cutting flush twin clamshell doors directly from painted `airframe` skin around the authentic semi-retracted lower-tyre crescent (`audit_gear.py -- halifax-b3` PASS: `poke=0, clash_wheel/leg/door=0, bay_top_cm2=0, hollow_cm2=11, open_cm2=1968 -> 1113, struts=54/93 -> 0/0, exposed=0.25, contact_mm=0.4, track=7.56 m`).
- **Hercules XVI nose cases & Hydromatic hubs (`build_halifax_b3.py`):** Replaced exposed bare silver propeller shafts with sculpted conical cast-alloy Bristol Hercules XVI reduction-gear housings (`HerculesNoseCase`) meeting compact matte-black de Havilland Hydromatic propeller hubs (`PropellerHub`, matching AP 1480A tip) and dark gunmetal blade root cuffs.
- **Wing TE ripple & verification:** Smoothed outer wing TE station `(9.2, 11.18 -> 11.11)`: `measure_planform.py` TE ripple `3.3 -> 2.1 cm` (`<= 3.0 cm`, `LE 2.6 cm, L/R 0.0 cm, area 117.0 m² [-1.2%]`); `blueprint_score.py` `side 0.970`, `top 0.976` (mean `32.5 -> 30.9 cm`, p95 `240.8 -> 231.8 cm`), `front 0.776 -> 0.781` (mean `14.8 -> 14.5 cm`). `validate_aircraft.py` (`64,127` tris, `0` warnings/failures), `build_hit_volumes.py` (`worst 99%`), `check_airframe_skin` (`0` patches > 80 cm²), `check_normal_maps` (OK), `aircraft_texture_import` (`0` wrong), `check_gun_placement` / `check_gun_arcs` / `check_crew_stations` / `check_station_arcs` (OK), `measure_windscreen_geometry` (OK), and `check_takeoffs.py --only halifax-b3` (`815 m, tick 6152, hash 9CFFAF7560558E44 OK`, bit-identical).
