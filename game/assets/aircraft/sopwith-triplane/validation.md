# Sopwith Triplane — Flight Model Validation

- **Era / Role:** World War I equal-span triplane scout fighter (Royal Naval Air Service, 1916–1917)
- **Powerplant:** 130 hp Clerget 9B 9-cylinder clockwise rotary (`isRotary: true`, $I_{\text{rot}} = 11.4\text{ kg}\cdot\text{m}^2$, fixed-pitch `2.74 m` wooden propeller, blip-switch ignition cut, total-loss castor oil)
- **Reference Sources:** RNAS / Martlesham Heath official trials (`N500`/`N5420` series), J. M. Bruce *Sopwith Triplane*, RAF Museum Hendon specifications, and [`docs/research/ww1-aircraft-and-rotary-physics.md`](../../../../docs/research/ww1-aircraft-and-rotary-physics.md)

## Target vs. Modelled Performance (698 kg loaded)

| Metric | Historical Reference | Modelled | Tolerance |
| --- | --- | --- | --- |
| Wingspan / Length / Area | `8.08 m` / `5.75 m` / `21.46 m²` | `8.08 m` / `5.75 m` / `21.46 m²` | Exact |
| Max Level Speed (1,500–2,000 m) | `188 km/h` | `188.5 km/h` | `±3%` |
| Max Level Speed (4,600 m) | `169 km/h` | `168.7 km/h` | `±3%` |
| Sea-Level Climb Rate | `5.4 m/s` | `5.46 m/s` | `±5%` |
| Clean 1g Stall (SL, 698 kg) | `68 km/h` | `67.7 km/h` | `±5%` |
| Structural $V_{\text{NE}}$ / Load | `250 km/h` (`69.4 m/s` IAS), `+5.0 / -2.2 g` | `69.4 m/s` IAS, `+5.0 / -2.2 g` | Exact |
| Controls & Trim | 6-wing ailerons, in-flight variable-incidence tail trim | `trim.elevator: true`, `6` articulated ailerons | Exact |
| Armament | 1× synch `.303` Vickers Mk I (`500 rds`, `500 rpm`) | `entente-303-vickers-ww1` (`1×500`) | Exact |
