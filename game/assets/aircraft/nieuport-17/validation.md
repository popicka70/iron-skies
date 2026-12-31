# Nieuport 17 C.1 — Flight Model Validation

- **Era / Role:** World War I sesquiplane V-strut scout fighter (French *Aéronautique Militaire*, 1916–1917)
- **Powerplant:** 110 hp Le Rhône 9J 9-cylinder clockwise rotary (`isRotary: true`, $I_{\text{rot}} = 8.6\text{ kg}\cdot\text{m}^2$, fixed-pitch `2.42 m` wooden propeller, blip-switch ignition cut, total-loss castor oil)
- **Reference Sources:** French *Section Technique de l'Aéronautique* (S.T.Aé.) 1916 trials, RFC Martlesham Heath comparative evaluation, Windsock Datafile #20 (J. M. Bruce), and [`docs/research/ww1-aircraft-and-rotary-physics.md`](../../../../docs/research/ww1-aircraft-and-rotary-physics.md)

## Target vs. Modelled Performance (560 kg loaded)

| Metric | Historical Reference | Modelled | Tolerance |
| --- | --- | --- | --- |
| Wingspan / Length / Area | `8.16 m` / `5.84 m` / `14.75 m²` | `8.16 m` / `5.84 m` / `14.75 m²` | Exact |
| Max Level Speed (2,000 m) | `177 km/h` | `177.2 km/h` | `±3%` |
| Max Level Speed (SL) | `175 km/h` | `175.4 km/h` | `±3%` |
| Sea-Level Climb Rate | `4.6 m/s` | `4.77 m/s` | `±5%` |
| Clean 1g Stall (SL, 560 kg) | `74 km/h` | `74.4 km/h` | `±5%` |
| Structural $V_{\text{NE}}$ (lower-spar twist) | `235 km/h` (`65.3 m/s` IAS), `+4.5 / -2.0 g` | `65.3 m/s` IAS, `+4.5 / -2.0 g` | Exact |
| Armament | 1× synch `7.7 mm` Vickers Mk I (`400 rds`, `500 rpm`) | `entente-303-vickers-ww1` (`1×400`) | Exact |
