# Heinkel He 177 A-5 Greif (`he177`) — Flight Model Validation

Sources: Heinkel Flugzeugwerke *He 177 A-5 Flugzeug-Handbuch* (1944), RAE Farnborough flight evaluation of captured He 177 A-5 `TS439` (1944–1945), and `docs/research/he177-and-a6m2-zero.md`.

## Reference Anchors (25,800 kg clean combat / 31,800 kg loaded MTOW)

| Metric | Published / RAE Anchor | Model Target | Tolerance |
| --- | --- | --- | --- |
| Wing span / length / area | 31.44 m / 22.00 m / 100.0 m² | 31.44 m / 22.00 m / 100.0 m² | exact |
| Max speed @ 6,100 m (25.8 t, WEP) | 565 km/h (351 mph) | ~562 km/h | ±3% |
| Max speed @ sea level (25.8 t) | 488 km/h (303 mph) | ~485 km/h | ±3% |
| Sea-level climb rate (25.8 t) | ~4.5–5.5 m/s (3.2 m/s @ 31 t) | ~4.8–5.4 m/s | ±10% |
| Clean stall IAS (25.8 t) | ~155 km/h | ~154 km/h | ±5% |
| Landing flaps stall IAS (25.8 t) | ~128 km/h | ~127 km/h | ±5% |
| Powerplant | 2 × coupled DB 610A/B (5,818 hp SL / 5,326 hp @ 5.7 km) | Counter-rotating CCW/CW, 4.50 m 4-blade VDM | exact |
| Thermal envelope | Coolant 112 °C, Oil 92 °C, 3 min WEP | Modeled in `aircraft.json` | exact |
| Defensive armament | 6 stations (MG 81J, 2× MG 151/20, MG 81Z, FDL 131Z, HDL 131) | Verified in `gunners.json` & `he177_stations.glb` | exact |

Equilibrium speeds, climb, stall, single-engine asymmetric controllability, and structural envelope are asserted in `tests/IronSkies.FlightModel.Tests/He177DataTests.cs`.
