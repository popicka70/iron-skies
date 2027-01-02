# Macchi C.202 Folgore (`mc202`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Macchi C.202 Folgore Serie VII–XII | `mc202` | *Ministero dell'Aeronautica* / Allied Trials |
| Wingspan | 10.58 m (**port 5.39 m / stbd 5.19 m**, +20 cm Castoldi asymmetry) | 10.580 m (`-5.390 / +5.190 m` LOD0) / 10.58 m (FDM) | Macchi GA / Castoldi Spec |
| Length | 8.85 m | 8.860 m (LOD0) | Macchi GA |
| Wing area | 16.82 m² | 16.82 m² | Macchi GA |
| Empty weight | 2,350 kg | 2,350 kg | Regia Aeronautica Manual |
| Combat loaded weight | 2,930 kg (early Serie I–VI 2-gun: ~2,870 kg, -60 kg delta) | 2,930 kg (310 kg fuel + 270 kg payload) | Regia Aeronautica (430 L self-sealing fuel) |
| Powerplant | Alfa Romeo RA.1000 RC.41-I *Monsone* (DB 601Aa inverted V-12) | 1,159 hp (1,175 PS) SL / 1,085 hp @ 4,000 m, liquid glycol `95 kPa` | Alfa Romeo / DB 601Aa Data |
| Propeller | 3.05 m 3-blade CW Piaggio P.1001 electric constant-speed | 3.05 m CW, gear 0.645 | Piaggio P.1001 Manual |
| Armament | 2× 12.7 mm Breda-SAFAT (400 rpg) + 2× 7.7 mm Breda-SAFAT (500 rpg) | Exact (`it-127-breda-safat`, `it-77-breda-safat`) | TM 9-1985-6 / RA Manual |
| Structural limits | $V_{ne} = 750\text{ km/h}$ IAS, `+8.0 / -3.5 g`, twin-spar metal | `vneIasMs = 208.3`, `structuralHealth = 1040`, `MultiSparMetal` | Macchi Structural Spec |

## Performance Validation (Simulated vs Published)

| Regime | Published | Target Band | Notes |
| --- | --- | --- | --- |
| Max speed (SL) | 500–505 km/h (311–314 mph) | ±3% | Verified by `Mc202DataTests` (`CD0 = 0.0204`, `cdRadiator = 0.0032`) |
| Max speed (5,600 m) | 600 km/h (373 mph) | ±3% | Peak TAS at RA.1000 fluid-coupled supercharger optimum |
| Initial climb rate (SL) | 18.1 m/s (~3,560 ft/min) | ±5% | Excess-power climb at best-climb IAS (~270 km/h) |
| Clean stall speed (2,930 kg) | ~152 km/h (wing loading 174.2 kg/m²) | ±5% | `CLmax = 1.56`, clean stall `152.2 km/h` (+0.1%) |
| Flaps stall speed | ~130 km/h | ±5% | `clFlapsPerUnit = 0.58`, landing stall `130.0 km/h` (0.0%) |
| Asymmetric torque trim | Castoldi +20 cm port wing | Calibrated | `wingWashInDiffDeg = 0.0920`, `finOffsetDeg = 1.3309`, `fixedElevatorTabBias = -0.02899` (`|p| = 0.0053 deg/s`, `|phi| = 0.082 deg`, `|beta| = 0.0012 deg` over 60 s hands-off 2 km cruise) |

## Cockpit & Operational Notes

- **Italian Pull-Back Throttle:** Authentic Regia Aeronautica fighters used a reversed-sense throttle quadrant (*INDIETRO = MASSIMO / AVANTI = MINIMO*). The 3D hero cockpit (`mc202_cockpit.glb`) preserves authentic Italian quadrant placards while Iron Skies retains uniform throttle bindings across all aircraft.
- **2D Overlay Units:** The optional legacy 2D overlay (`CockpitPanel.cs`) displays MPH/FT globally; the hero 3D cockpit uses authentic Italian OMI/Salmoiraghi metric dials (`km/h`, `m`, `m/s`, `ata`, `°C`, `L`) and a collimated **San Giorgio Tipo B** reflector gunsight behind the sloped armoured windscreen (`ArmourPane`).
- **Early Serie I–VI Mass Delta:** Early Serie I–VI Folgores omitted the twin wing `7.7 mm Breda-SAFAT` MGs and 1,000 rounds (~`60 kg` lighter). Shipped `mc202` models the canonical 1942–43 Serie VII–XII 4-gun combat fit.

## Sources & Estimates

- Primary sources: *Ministero dell'Aeronautica — Velivolo Macchi C.202* maintenance/flight notes, US War Dept. TM 9-1985-6 (*Italian and French Explosive Ordnance*), and Allied captured Folgore flight evaluations.
- Estimated aerodynamic derivatives: `clP`, `cnR`, `cmQ`, `cmAlphaDot`, `ixx/iyy/izz`, and high-speed control stiffening (`aileronStiffeningQPa = 18500`) calibrated to match Macchi's crisp roll, steady dive tracking, and rapid climb.
