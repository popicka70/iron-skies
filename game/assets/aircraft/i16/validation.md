# Polikarpov I-16 Type 24 ("Ishak") Flight Model Validation

Production 1940–42 Polikarpov I-16 Type 24 early-war Soviet fighter powered by a
Shvetsov M-63 9-cylinder single-row air-cooled radial (two-speed single-stage
supercharger, 2.30 m 2-blade AV-1 variable-pitch propeller).

## Reference Data Sources

- NII VVS State Acceptance Trials of production I-16 Type 24 (1939–40).
- Maslov, M., *Polikarpov I-16* (Osprey / Exprint, 2004).
- Gordon, Y. & Dexter, K., *Polikarpov's I-16 Fighter: Its Forerunners and Progeny* (Midland, 2001).

## Geometry & Mass

| Parameter | Published | Modeled | Source |
|---|---:|---:|---|
| Wing span | 9.00 m | 9.00 m | NII VVS |
| Length | 6.13 m | 6.14 m | LOD0 mesh (`9.000 × 6.139 × 3.073 m`) |
| Wing area | 14.54 m^2 | 14.54 m^2 | NII VVS |
| Empty weight | ~1,490 kg | 1,490 kg | Production Type 24 |
| Internal fuel | 192 kg (255 L) | 192 kg (forward fuselage tank) | Type 24 TO |
| Normal loaded mass | 1,912 kg | 1,912 kg | NII VVS |
| Engine | Shvetsov M-63 | 1,100 hp takeoff SL / 1,000 hp @ 1,800 m / 900 hp @ 4,500 m | M-63 manual |
| Propeller | 2-blade AV-1, 2.30 m | 2.30 m, `propRatio = 1.0`, CW | Type 24 TO |
| Armament | 2x wing 20 mm ShVAK (120 rpg) + 2x cowl 7.62 mm ShKAS (650 rpg, sync) | 2x `vvs-shvak` (800 rpm, 800 m/s) + 2x `vvs-shkas` (1,600 rpm sync, 825 m/s) | Type 24 production |
| Optional stores | 6x RS-82 on RO-82 rails, 2x FAB-50sv, 2x FAB-100 | `loadouts.json` (`6x-rs82`, `2x-fab50sv`, `2x-fab100`) | Type 24 production |

## Performance Anchors (`I16DataTests.cs`)

| Metric | Published Anchor | Target Band | Modeled Result |
|---|---:|---:|---:|
| Max level speed (SL) | 440 km/h | +/-3% (426.8–453.2 km/h) | **448.6 km/h** (+1.95%) |
| Max level speed (4,500 m) | 489 km/h | +/-3% (474.3–503.7 km/h) | **484.9 km/h** (-0.83%) |
| Initial climb rate (SL, 68 m/s) | 14.7 m/s | +/-5% (13.97–15.44 m/s) | **15.05 m/s** (+2.38%) |
| Clean stall speed (1,912 kg) | 130 km/h | +/-5% (123.5–136.5 km/h) | **130.0 km/h** (-0.02%) |
| Sustained 360 deg turn (1,000 m) | ~15–17 s | 13.5–17.5 s | **17.04 s** |

## Notes

- Thick low-aspect-ratio TsAGI R-II wing (`AR = 5.57`, `Cd0 = 0.0324`, `e = 0.88`) and
  open-cockpit barrel radial drag give authentic early-war top speeds while preserving
  the I-16's tight turn radius and high roll rate (`clAileronPerRad = 0.078`,
  `ixxKgM2 = 1,850 kg*m^2`).
- Narrow-track inward-retracting main undercarriage (`track = 1.94 m`, slow manual cable
  crank `gearTravelSeconds = 12.0 s`) with fixed tailwheel (`GalleryShowcaseModel.HasFixedTailwheel`
  & `TailGearRetractMode.Fixed`).
- Cockpit trim fit matches production I-16 Type 24 hardware: elevator trim only
  (ground-adjustable rudder/aileron tabs).
- `finOffsetDeg = 2.4995`, `wingWashInDiffDeg = 0.1340`, and `fixedElevatorTabBias = 0.00856`
  are calibrated for hands-off 2,000 m cruise stability (Spec 0023 `CruiseStabilityTests` /
  `FleetEnvelopeTests`; `MultiEngineTests` golden hash `0xD454C0ABED233032UL`).
- Headless Normandy airfield takeoff golden (`tests/data/takeoff_goldens.json`): 15 m AGL
  clearance at **`658 m`** (`24 s`, `51.5 m/s`, `tick = 5765`, `hash = 7A6E1BA0B78982E8`).
