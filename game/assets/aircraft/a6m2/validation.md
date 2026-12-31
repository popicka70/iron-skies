# Mitsubishi A6M2 Model 21 Zero (`a6m2`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Mitsubishi A6M2b (Model 21) | `a6m2` | USN TAIC / Akutan Zero DI-106 |
| Wingspan | 12.00 m | 12.01 m (LOD0) / 12.00 m (FDM) | IJN Manual / TAIC |
| Length | 9.06 m | 9.06 m (LOD0) | IJN Manual / TAIC |
| Wing area | 22.44 m² | 22.44 m² | IJN Manual / NACA |
| Empty weight | 1,680 kg | 1,680 kg | TAIC / IJN |
| Combat loaded weight | 2,410 kg | 2,410 kg (375 kg fuel + 355 kg payload) | TAIC (518 L internal fuel) |
| Powerplant | Nakajima NK1C Sakae 12 (14-cyl radial) | 940 hp SL / 950 hp @ 4,200 m | TAIC / Akutan DI-106 |
| Propeller | 2.90 m 3-blade CW Sumitomo-Hamilton | 2.90 m CW, gear 0.6875 | IJN Manual |
| Armament | 2× 7.7 mm Type 97 (500 rpg) + 2× 20 mm Type 99 Mk 1 (60 rpg) | Exact (`ijn-77-type97`, `ijn-20-type99-mk1`) | TAIC / TM 9-1985-5 |
| Structural limits | $V_{ne} = 629\text{ km/h}$ IAS, light unarmoured ESD airframe | `vneIasMs = 174.7`, `structuralHealth = 860`, non-self-sealing tanks | TAIC / Akutan report |

## Performance Validation (Simulated vs Published)

| Regime | Published | Target Band | Notes |
| --- | --- | --- | --- |
| Max speed (SL) | 454 km/h (282 mph) | ±3% | Verified by `A6m2DataTests` |
| Max speed (4,550 m) | 533 km/h (331.5 mph) | ±3% | Peak speed at Sakae 12 critical altitude |
| Initial climb rate (SL) | 15.7 m/s | ±5% | Excess-power climb at best-climb IAS |
| Clean stall speed | 124–130 km/h | ±5% | `CLmax = 1.48`, gentle washout stall |
| Sustained turn | ~16–18 s | Noted | Low wing loading (`107.4 kg/m²`) |
| High-speed aileron stiffening | Heavy > 210 kt IAS | Modeled | `aileronStiffeningQPa = 8200.0` (Akutan finding) |

## Sources & Estimates

- Primary sources: USN Technical Air Intelligence Center (TAIC) & NACA Langley Akutan Zero (DI-106) flight evaluation reports, IJN A6M2 Model 21 pilot operating data.
- Estimated aerodynamic derivatives: `clP`, `cnR`, `cmQ`, `cmAlphaDot`, `ixx/iyy/izz`, and `aileronStiffeningQPa` calibrated to reproduce Akutan handling notes (agile low-speed roll, stiff ailerons above 210 kt IAS, tight turning circle, fragile unarmoured ESD structure).
