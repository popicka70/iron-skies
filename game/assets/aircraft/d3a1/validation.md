# Aichi D3A1 Model 11 ("Val", `d3a1`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Aichi D3A1 Model 11 (Type 99 Carrier Bomber) | `d3a1` | Francillon / USN TAIC |
| Wingspan | 14.36 m | 14.36 m (LOD0 & FDM) | IJN Type 99 Manual / Francillon |
| Length | 10.20 m | 10.20 m (LOD0) | IJN Type 99 Manual / Francillon |
| Wing area | 34.90 m² | 34.90 m² (`AR = 5.91`) | Francillon / TAIC |
| Empty weight | 2,408 kg | 2,408 kg | Francillon / TAIC |
| Normal loaded weight | 3,650 kg (MTOW 3,800 kg) | 3,650 kg (`667 kg` fuel + `575 kg` payload) | Francillon (926 L internal fuel) |
| Powerplant | Mitsubishi MK8D Kinsei 44 (14-cyl radial, 32.3 L) | 1,070 hp SL / 1,075 hp @ 2,000 m | Francillon / TAIC |
| Propeller | 3.10 m 3-blade CW Sumitomo-Hamilton | 3.10 m CW, gear 0.70 | IJN Type 99 Manual |
| Undercarriage | Fixed cantilever spatted main gear + fixed tailwheel | `retractable: false`, `cdGear = 0.0`, `gear.toml` | ADR-0065 / Francillon |
| Dive brakes | Perforated underwing twin hydraulic panels | `cd0Increment = 0.095`, `transitSeconds = 2.0`, `hasAutoPullout = false`, `hasDiveSiren = false` | ADR-0030 / Smith |
| Forward armament | 2× 7.7 mm Type 97 synchronized cowl MGs (500 rpg) | Exact (`ijn-77-type97`) | TAIC / Spec 0194 |
| Rear armament | 1× 7.7 mm Type 92 flexible dorsal MG (7× 97-rd drums = 679 rds) | Exact (`ijn-77-type92-flex`, `feedKind: "drum"`, `reloadDurationSec: 4.0`) | TAIC / Spec 0194 |
| Ordnance | 1× 250 kg centerline trapeze + 2× 60 kg wing shackles | `ijn-type98-250` + `ijn-type97-60` (`1x250kg+2x60kg`, `1x250kg`, `2x60kg`) | TAIC / Spec 0194 |
| Structural limits | `Vne = 550 km/h` IAS, `+7.5 / -3.0 g`, non-self-sealing tanks | `vneIasMs = 152.8`, `limitLoadPositiveG = 7.5`, `selfSealing = false` | Francillon / ADR-0068 |

## Performance Validation (Simulated vs Published)

| Regime | Published | Target Band | Notes |
| --- | --- | --- | --- |
| Max speed (3,000 m) | 389 km/h (210 kt) | ±3% | Verified by `D3a1DataTests` |
| Max speed (sea level) | 364 km/h (197 kt) | ±3% | Fixed spat drag folded into `cd0 = 0.0246` |
| Initial climb rate (SL) | 7.7 m/s | ±5% | Best-climb IAS ~215–225 km/h (`62 m/s`) |
| Clean stall speed (3,650 kg) | 112 km/h (31.1 m/s) | ±5% | Elliptical wing `CLmax = 1.73` |
| Flaps stall speed (3,650 kg) | 96 km/h (26.7 m/s) | ±5% | Split flaps `CLmax_flap = 2.35` |
| Steep dive terminal speed (brakes out) | ~440–450 km/h (~240 kt) | Verified | `D3a1DataTests` verifies dive-brake deceleration |

## Sources & Estimates

- Primary sources: René J. Francillon (*Japanese Aircraft of the Pacific War*), USN TAIC / ONI Type 99 Model 11 ("Val") data, Peter C. Smith (*Aichi D3A1/2 Val*), and `docs/research/aichi-d3a1-val.md`.
- Estimated aerodynamic derivatives: `clP`, `cnR`, `cmQ`, `cmAlphaDot`, moments of inertia `ixx/iyy/izz`, and control-surface stiffening values are engineering estimates calibrated to the elliptical low-wing geometry and carrier dive-bomber handling reports.
