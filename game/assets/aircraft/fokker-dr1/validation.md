# Fokker Dr.I — Flight Model Validation

- **Era / Role:** World War I cantilever triplane scout fighter (Imperial German *Luftstreitkräfte*, 1917–1918)
- **Powerplant:** 110 hp Oberursel Ur.II 9-cylinder clockwise rotary (`isRotary: true`, $I_{\text{rot}} = 8.8\text{ kg}\cdot\text{m}^2$, fixed-pitch Axial `2.62 m` wooden propeller, blip-switch ignition cut, total-loss castor oil)
- **Reference Sources:** Idflieg Adlershof type-test tables (1917), Göttingen AVA *Goe 298* airfoil data, Paul Leaman *Fokker Dr.I Triplane*, and [`docs/research/ww1-aircraft-and-rotary-physics.md`](../../../../docs/research/ww1-aircraft-and-rotary-physics.md)

## Target vs. Modelled Performance (586 kg loaded)

| Metric | Historical Reference | Modelled | Tolerance |
| --- | --- | --- | --- |
| Wingspan / Length / Area | `7.19 m` / `5.77 m` / `18.70 m²` | `7.19 m` / `5.77 m` / `18.70 m²` | Exact |
| Max Level Speed (SL) | `185 km/h` | `186.9 km/h` | `±3%` |
| Max Level Speed (4,000 m) | `165 km/h` | `165.5 km/h` | `±3%` |
| Sea-Level Climb Rate | `5.7 m/s` | `5.82 m/s` | `±5%` |
| Clean 1g Stall (SL, 586 kg) | `70 km/h` | `69.5 km/h` | `±5%` |
| Structural $V_{\text{NE}}$ / Load | `245 km/h` (`68.0 m/s` IAS), `+4.8 / -2.2 g` | `68.0 m/s` IAS, `+4.8 / -2.2 g` | Exact |
| Armament | 2× synch `7.92 mm lMG 08/15` (`500 rpg`) | `imperial-792-lmg0815` (`2×500`) | Exact |
