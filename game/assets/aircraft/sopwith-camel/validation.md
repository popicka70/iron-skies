# Sopwith F.1 Camel — Flight Model Validation

- **Era / Role:** World War I short-coupled rotary biplane scout fighter (RFC / RNAS / RAF, 1917–1918)
- **Powerplant:** 130 hp Clerget 9B 9-cylinder clockwise rotary (`isRotary: true`, $I_{\text{rot}} = 11.6\text{ kg}\cdot\text{m}^2$, fixed-pitch `2.59 m` wooden propeller, blip-switch ignition cut, total-loss castor oil)
- **Reference Sources:** Martlesham Heath trials (`N6330`/`B3782`), British Air Ministry *Rigging Notes & Pilot's Handbook for Sopwith F.1 Camel*, Capt. R. M. Hill & Shuttleworth / TVAL handling accounts, and [`docs/research/ww1-aircraft-and-rotary-physics.md`](../../../../docs/research/ww1-aircraft-and-rotary-physics.md)

## Target vs. Modelled Performance (660 kg loaded)

| Metric | Historical Reference | Modelled | Tolerance |
| --- | --- | --- | --- |
| Wingspan / Length / Area | `8.53 m` / `5.57 m` / `21.46 m²` | `8.53 m` / `5.57 m` / `21.46 m²` | Exact |
| Max Level Speed (SL–2,000 m) | `185 km/h` | `185.1 km/h` | `±3%` |
| Max Level Speed (4,600 m) | `166 km/h` | `165.1 km/h` | `±3%` |
| Sea-Level Climb Rate | `5.5 m/s` | `5.58 m/s` | `±5%` |
| Clean 1g Stall (SL, 660 kg) | `68 km/h` | `68.0 km/h` | `±5%` |
| Concentrated Inertia & Precession | CW Clerget `11.6 kg·m²`, compact $I_{yy}=620, I_{zz}=1050$ | Right-turn gyro precession & stall/spin bite | Verified |
| Structural $V_{\text{NE}}$ / Load | `265 km/h` (`73.6 m/s` IAS), `+5.2 / -2.4 g` | `73.6 m/s` IAS, `+5.2 / -2.4 g` | Exact |
| Armament | 2× synch `.303` Vickers Mk I (`500 rpg`, Constantinesco `650 rpm`) | `entente-303-vickers-ww1` (`2×500`) | Exact |
