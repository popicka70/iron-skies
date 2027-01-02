# Fiat CR.42 Falco (`cr42`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Fiat CR.42 Falco (Regia Aeronautica / CAI / ANR / ICBAF, 1939–1944) | `cr42` | *Ministero dell'Aeronautica* / RAF Farnborough MM 5701 |
| Wingspan | 9.70 m (upper) / 6.50 m (lower) sesquiplane | 9.7000 m (LOD0) / 9.70 m (FDM) | Fiat GA / Rosatelli Spec |
| Length | 8.27 m | 8.2700 m (LOD0) | Fiat GA |
| Wing area | 22.40 m² (combined sesquiplane) | 22.40 m² | Fiat GA (`AR = 4.2005`, `e = 0.56`) |
| Empty weight | 1,720 kg | 1,720 kg | Regia Aeronautica Manual |
| Normal loaded weight | 2,295 kg (MTOW 2,495 kg w/ AS bombs) | 2,295 kg (331 kg fuel + 244 kg payload) | Regia Aeronautica (460 L self-sealing Semape tanks) |
| Powerplant | Fiat A.74 RC.38 (14-cyl twin-row air-cooled radial, 31.25 L) | 870 hp TO / 840 hp rated @ 3,800 m, `coolingType: "air"` | Fiat A.74 RC.38 Data |
| Propeller | 2.90 m 3-blade CW Fiat-Hamilton constant-speed | 2.90 m CW, gear `0.655`, `counterweight_hydraulic` | Fiat-Hamilton Manual |
| Armament | 2× 12.7 mm Breda-SAFAT (400 rpg, synchronized) + optional 2× 50/100 kg AS bombs | Exact (`it-127-breda-safat`, `it-50t`, `it-100m`) | TM 9-1985-6 / RA Manual |
| Undercarriage | Fixed cantilever oleo main legs in wheel spats + fixed tailwheel | `retractable: false`, `gear.toml` -> `gear.json` (13.4° ground stance) | Fiat GA / ADR-0065 |
| Structural limits | $V_{ne} = 550\text{ km/h}$ IAS, `+8.0 / -3.5 g`, Warren-truss alloy + doped linen | `vneIasMs = 152.8`, `structuralHealth = 790`, `GeodeticFabric` | Fiat Structural Spec |

## Performance & Gate Validation (Simulated vs Published)

| Regime / Gate | Published / Budget | Measured Model Result | Verification |
| --- | --- | --- | --- |
| Max speed (SL) | 342 km/h (213 mph) | Within ±3% (`CD0 = 0.0312`) | `Cr42DataTests.MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf342Kmh` |
| Max speed (5,300 m) | 430 km/h (267 mph) | Within ±3% (peak TAS above 3,800 m rated alt) | `Cr42DataTests.MaxLevelSpeed_At5300Metres_IsWithinThreePercentOf430Kmh` |
| Initial climb rate (SL) | 11.8 m/s (~2,320 ft/min) | Within ±5% | `Cr42DataTests.InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf11Point8Ms` |
| Clean stall speed (2,295 kg) | ~105 km/h (no flaps, wing loading 102.5 kg/m²) | ~106.3 km/h (+1.2%, `CLmax = 1.88`) | `Cr42DataTests.CleanStallSpeed_At2295Kg_MatchesHistoricalSesquiplaneWingLoading` |
| Hands-off 2 km cruise (60 s) | `|p| <= 0.055 deg/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` | `|p| = 0.0084 deg/s` (end `0.0012`), `|phi| = 0.03°`, `|beta| = 0.004°`, `dAlt = -0.2 m` | `CruiseStabilityTests` / `FleetEnvelopeTests.Category1` |
| Takeoff golden (airfield) | Deterministic roll & liftoff | `544 m`, `23 s`, `42 m/s` (tick `5555`, hash `CD139110DA1CCBA3`) | `tools/check_takeoffs.py --only cr42` |
| Step allocation | `0 B/step` | `0 B/step` (`AllocationProbe.MinAllocatedBytes`) | `Cr42DataTests.StepLoop_ZeroAllocations_ViaAllocationProbe` |
| Exterior LOD0 / Pilot | `<= 60,000` tris LOD0 | `57,393` tris LOD0 (`0` warnings), `4,118` tris pilot (`1,564` LOD1) | `validate_aircraft.py`, `build_fleet_pilots.py` |
| Fixed spatted gear | `0` clashes / holes / errors | `0` wing holes, `0.0 mm` tyre contact, `13.4°` tail-down stance | `audit_gear.py --aircraft cr42` |
| Side profile & skin | `0` off-profile / `0` patches | `0 of 48` points off (`285 mm`), `0` patches, fin tip `0.5 mm`, spine slits `0.00 deg²`, normal curl `+0.99` | `check_side_profile`, `check_airframe_skin`, `check_normal_maps`, `check_fin_tip`, `check_spine_slits` |
| Damage hitboxes | `>= 98%` wing/tail/fin coverage | `100.0%` (`WingInnerR`, `WingOuterR`, `TailplaneR`, `Fin`), 32 break pieces | `build_hit_volumes.py`, `check_damage_data.py` |
| Open hero 3D cockpit | `0` authored-part defects | `46,496` tris, `0` defects, `0` of `49` cards, `0` of `80` layout, `glazing_fit 2.20 mm`, `bar_ends 0`, `unlined 0.000%` (21/21 views), `hull 0.000%` forward/side/up/lean-fwd-up (`<= 0.188%` aft) | `check_cockpit_geometry.py --strict-controls`, `cockpit_smoke_test.sh`, `--cockpit-audit` |

## Cockpit & Operational Notes

- **Open-Cockpit Sesquiplane Ergonomics:** Welded steel-tube Warren-truss interior painted *Grigio Azzurro Chiaro*, padded chestnut-brown leather horseshoe coaming, swept wraparound windscreen (`ArmourPane` + `HoodPane`), centered **San Giorgio Tipo B** optical reflector gunsight on hero eye `(0.000, -1.560, 0.873)`, and 14 authentic Italian OMI/Salmoiraghi metric gauges (`km/h`, `m`, `m/s`, `ata`, `0–300 °C` radial CHT, `°C` oil, `460 L` fuel) unobstructed below the glare-deck eyebrow lip.
- **Italian Pull-Back Throttle:** Authentic Regia Aeronautica reversed-sense throttle quadrant (*INDIETRO = MASSIMO / AVANTI = MINIMO*) depicted in `cr42_cockpit.glb`, while Iron Skies preserves uniform throttle bindings across the fleet.
- **Flapless Upper-Wing Ailerons & Modular Markings:** Authentic flapless sesquiplane (`clFlapsPerUnit = 0.0`, `FlapMaxDeg = 0.0`, upper-wing `AileronL/R` only) paired with ADR-0073 modular `livery.json` (`ra-1940` / `ra-90-4`, `anr-1944`, `icbaf-1944`) and zero prohibited political symbols.

## Sources & Estimates

- Primary sources: *Ministero dell'Aeronautica — Aeroplano Fiat CR.42 Falco* flight & rigging manuals (1939–41), RAF Farnborough flight trials of captured MM 5701 (1940–41), and US War Dept. TM 9-1985-6 (*Italian and French Explosive Ordnance*).
- Calibrated aerodynamic rigging (`finOffsetDeg = 2.0882`, `wingWashInDiffDeg = 0.1289`, `fixedElevatorTabBias = -0.00214`, `engineSideCantDeg = 0.6`) and stability derivatives (`clBetaPerRad = -0.115`, `cnR = -0.48`, `clR = 0.025/0.10`, `cmAlpha = -0.60`, `cmQ = -17.0`, `iyy = 3100`) tuned for MIL-F-8785C Level 1 modal damping, smooth biplane stall progression, and hands-off cruise/90%-throttle stability.
