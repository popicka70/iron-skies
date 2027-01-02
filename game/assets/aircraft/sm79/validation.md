# Savoia-Marchetti SM.79 Sparviero (`sm79`) — Flight Model Validation

- **Variant modelled:** SM.79-II Serie II medium & torpedo bomber (*Aerosilurante*), `3x` Alfa Romeo 126 RC.34 9-cylinder supercharged air-cooled radials (780 hp SL takeoff / 750 hp @ 3,400 m each), 3.20 m 3-blade hydromatic feathering SIAI/Alfa Romeo constant-speed propellers.
- **Primary references:** SIAI *Istruzioni e norme per il montaggio, la regolazione e la manutenzione dell'aeroplano S.79* (CA 322), US War Dept. FM 30-30 / TM 9-1985-6, Jane's *All the World's Aircraft* (1941–43), and `docs/research/savoia-marchetti-sm79-sparviero.md`.

## Published vs. Simulated Targets

| Metric | Published Target | Model Basis (`10,530 kg` clean) | Tolerance |
| --- | --- | --- | --- |
| Wing span / length / area | `21.20 m` / `16.20 m` / `61.70 m²` | `21.20 m` / `16.20 m` / `61.70 m²` | Exact |
| Empty / loaded / max T/O mass | `7,600` / `10,530` / `11,430 kg` | `7,600` empty + `2,480` fuel + `450` crew/ammo | Exact |
| Max level speed @ 4,000 m | `434 km/h` (`120.6 m/s`) | Verified in `Sm79DataTests` | `±3%` |
| Max level speed @ sea level | `365–385 km/h` (`101–107 m/s`) | Verified in `Sm79DataTests` | `±3%` |
| Climb to 4,000 m / initial RoC | `5.0–6.2 m/s` (`~13.2 min` to 4,000 m) | Verified in `Sm79DataTests` | `±5%` |
| Clean stall speed (LE slats) | `135 km/h` (`37.5 m/s`) | `CL_max = 1.90`, verified in `Sm79DataTests` | `±5%` |
| Landing stall (full flaps) | `115–120 km/h` (`32–33 m/s`) | `CL_max_flaps = 2.45`, verified in `Sm79DataTests` | `±5%` |
| Single-engine out / feathering | Controllable asymmetric yaw & positive 2-engine climb | ADR-0012 `centre`/`left`/`right` hydromatic feathering | Verified |
| Torpedo drop envelope | `it-f200-torp` (`<= 92 m/s`, `<= 110 m`, `20.6 m/s` @ `3.0 m` depth) | ADR-0075 `releaseMode: "single"`, verified in `Sm79DataTests` | Verified |

## Notes

- **Tri-motor propulsion order:** `engines` are ordered `centre`, `left`, `right` matching `Propeller`, `PropellerL`, `PropellerR` and `ju52-3m` (ADR-0012).
- **Cruise trim calibration:** `finOffsetDeg`, `wingWashInDiffDeg`, and `fixedElevatorTabBias` are calibrated against `PropTorqueRollCalibrationTests` and `TrimTests` for hands-off level cruise.
- **Armament & defensive crew:** Forward fixed dorsal `12.7 mm Breda-SAFAT` (300 rds, unsynchronized above the 3.20 m centre prop arc) plus 4 defensive crew stations (`dorsal` 12.7 mm, `ventral` 12.7 mm, `waist_l` / `waist_r` open-slipstream 7.7 mm) and ventral gondola `Jozza` U.3 bombardier station (`bombardier`).
