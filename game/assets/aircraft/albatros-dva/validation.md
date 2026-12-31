# Albatros D.Va — Flight Model Validation

- **Era / Role:** World War I birch-plywood semi-monocoque sesquiplane scout fighter (Imperial German *Luftstreitkräfte*, 1917–1918)
- **Powerplant:** 180 hp Mercedes D.IIIaü 6-cylinder unpressurized water-cooled inline (`coolingType: "liquid"`, `coolantCapPressureKpa: 35.0`, stationary engine with `2.2 kg·m²` Axial wooden prop)
- **Reference Sources:** Idflieg Adlershof trials (1917–1918), AFC / RAE Farnborough evaluation of captured `D.5390/17`, NASM Robert Mikesh structural monograph, and [`docs/research/ww1-aircraft-and-rotary-physics.md`](../../../../docs/research/ww1-aircraft-and-rotary-physics.md)

## Target vs. Modelled Performance (937 kg loaded)

| Metric | Historical Reference | Modelled | Tolerance |
| --- | --- | --- | --- |
| Wingspan / Length / Area | `9.05 m` / `7.33 m` / `21.20 m²` | `9.05 m` / `7.33 m` / `21.20 m²` | Exact |
| Max Level Speed (1,000 m) | `186 km/h` | `186.2 km/h` | `±3%` |
| Max Level Speed (3,000 m) | `175 km/h` | `174.3 km/h` | `±3%` |
| Sea-Level Climb Rate | `4.2 m/s` | `4.22 m/s` | `±5%` |
| Clean 1g Stall (SL, 937 kg) | `78 km/h` | `78.2 km/h` | `±5%` |
| Structural $V_{\text{NE}}$ (lower-wing flutter) | `240 km/h` (`66.7 m/s` IAS), `+4.6 / -2.0 g` | `66.7 m/s` IAS, `+4.6 / -2.0 g` | Exact |
| Armament | 2× synch `7.92 mm lMG 08/15` (`500 rpg`) | `imperial-792-lmg0815` (`2×500`) | Exact |
