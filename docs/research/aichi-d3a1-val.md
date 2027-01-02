# Aichi D3A1 Model 11 ("Val") — Historical & Engineering Research

**Aircraft ID:** `d3a1`
**Designation:** Imperial Japanese Navy Type 99 Carrier Bomber Model 11 (*Kyūkyū-shiki Kanjō Bakugekiki 11-gata*)
**Allied Reporting Name:** "Val"
**Spec:** [0195 — Aircraft: Aichi D3A1 Model 11 ("Val")](../specs/0195-aircraft-aichi-d3a1-val.md)
**Primary Service:** 1940–1943 (Pearl Harbor, Indian Ocean, Coral Sea, Midway, Eastern Solomons, Santa Cruz, Guadalcanal)

## 1. Airframe & Aerodynamics

- **Configuration:** Two-seat tandem low-wing cantilever monoplane carrier dive bomber with semi-monocoque all-metal fuselage, elliptical low wing with upturned outer dihedral (folding outer tips on carrier decks), and fixed spatted cantilever undercarriage.
- **Dimensions:**
  - Wingspan: `14.36 m` (`47 ft 1.4 in`)
  - Length: `10.20 m` (`33 ft 5.6 in`)
  - Height: `3.85 m` (`12 ft 7.6 in`, three-point stance `~11.4°` nose-up)
  - Wing area: `34.90 m²` (`375.66 sq ft`), aspect ratio `5.91`, mean aerodynamic chord `2.43 m`
- **Mass Breakdown:**
  - Empty weight: `2,408 kg`
  - Internal fuel: `926 L` (`~667 kg` aviation spirit) in unarmoured, non-self-sealing center-section and wing-root tanks (`selfSealing: false`, no fire extinguisher bottles)
  - Normal loaded weight: `3,650 kg` (wing loading `104.6 kg/m²`, giving benign low-speed carrier-landing handling and nimble dogfight turn characteristics once bombs were released)
  - Maximum takeoff weight: `3,800 kg` (overload with `1× 250 kg + 2× 60 kg` bombs)
- **Wing & Dive Brakes:**
  - Elliptical planform inspired by Heinkel He 70 research, featuring gentle washout stall characteristics (`~112 km/h` clean, `~96 km/h` with split flaps).
  - Twin hydraulically actuated perforated underwing dive brakes beneath the main spar outboard of the main undercarriage legs (`cd0Increment = 0.095`, `transitSeconds = 2.0 s`), restricting `60°–70°` diving speed to `~440–450 km/h` (`~240 kt`) without automatic pullout (`hasAutoPullout: false`) or sirens (`hasDiveSiren: false`).
  - Structural envelope rated for `+7.5 g / -3.0 g` steep dive pullouts; `Vne = 550 km/h` (`152.8 m/s`) IAS.

## 2. Powerplant & Propeller

- **Engine:** Mitsubishi MK8D Kinsei 44, 14-cylinder twin-row air-cooled radial (`32.3 L` displacement, single-stage single-speed gear-driven supercharger).
  - Takeoff rating (SL, `2,500 rpm`): `1,070 hp` (`798 kW`)
  - Rated power (`2,000 m`, `2,400–2,500 rpm`): `1,075 hp` (`802 kW`)
  - Air-cooled cylinder heads (`coolingType: "air"`, `coolantMaxC: 230 °C`, `oilMaxC: 95 °C`) enclosed in a tight Q1 blue-black NACA cowling with trailing cooling gills and chin carburetor/oil-cooler intake.
- **Propeller:** Sumitomo-Hamilton `3.10 m` three-blade clockwise constant-speed aluminum propeller (`propellerGearRatio: 0.70`, `propGovernorType: "counterweight_hydraulic"`).

## 3. Armament, Sights & Bombing Fit

- **Forward Fixed Armament:**
  - `2× 7.7 mm Type 97` synchronized upper-cowling machine guns (`500 rpg`, `750 m/s`, `850 rpm`, `ijn-77-type97` belt), aimed through a telescopic / Type 98 optical dive sight mounted along the pilot windscreen centerline with dive-angle reference graticules.
- **Defensive Rear Armament:**
  - `1× 7.7 mm Type 92` flexible dorsal machine gun (licensed Lewis derivative) manned by the observer/radio operator in the aft greenhouse with the rear turtledeck folded down (`isOpenSlipstream: true`).
  - Fed by `97`-round top-mounted pan drums (`7` drums / `679` rounds total, `feedKind: "drum"`, `reloadDurationSec: 4.0`, `ijn-77-type92-flex` belt, `RingAndBead` AA sight).
  - Tall vertical tail fin requires a dead-aft low-elevation occlusion cutout so fire cannot strike the rudder or fin tip.
- **Ordnance:**
  - Centerline swinging bomb trapeze (crutch) clearing the `3.10 m` propeller arc during steep dive releases: `1× 250 kg` Type 98 No. 25 bomb (`ijn-type98-250`).
  - Outboard underwing shackles: `2× 60 kg` Type 97 No. 6 bombs (`ijn-type97-60`).
  - Standard carrier strike fits: `1× 250 kg + 2× 60 kg` (`370 kg`), `1× 250 kg` anti-shipping, or `2× 60 kg` light strike.

## 4. Published Performance Targets

| Metric | Published Value | Tolerance | Notes |
| --- | --- | --- | --- |
| Max level speed @ `3,000 m` | `389 km/h` (`210 kt`) | `±3%` | Clean combat config, Kinsei 44 rated power |
| Max level speed @ sea level | `364 km/h` (`197 kt`) | `±3%` | Fixed spatted gear drag included in baseline `cd0` |
| Cruise speed | `296 km/h` (`160 kt`) | Reference | Economical carrier strike cruise |
| Initial climb rate (SL) | `7.7 m/s` (`3,000 m` in `6 min 27 s`) | `±5%` | Best climb `~210–225 km/h` IAS |
| Service ceiling | `9,300 m` | Reference | Single-stage Kinsei 44 critical altitude `2,000 m` |
| Clean stall speed (`3,650 kg`) | `112 km/h` (`31.1 m/s`) | `±5%` | Elliptical wing `CLmax ≈ 1.73` |
| Landing flaps stall (`3,650 kg`) | `96 km/h` (`26.7 m/s`) | `±5%` | Split trailing-edge flaps (`CLmax_flap ≈ 2.35`) |
| Dive terminal speed (brakes out) | `~440–450 km/h` (`~240 kt`) | Verified | `60°–70°` dive with `cd0Increment = 0.095` |

## 5. Historical Paint Schemes & Carrier Markings

- **Pearl Harbor / Coral Sea / Midway (1941–1942):** Overall IJN *J3 Ameiro* (grey-green light carrier finish) with Q1 blue-black anti-glare cowling, unbordered crimson Hinomaru on wings and fuselage sides, carrier identification fuselage band (e.g. single crimson band for *Akagi* `AI-208`, twin crimson for *Kaga* `AII-205`, white for *Shokaku* `EI-201`), and tail code reading left-to-right on both sides of the fin.
- **Solomons / Late-1942 Field Repaints:** IJN *D1* dark green upper surfaces over *J3* grey undersides (`ijn-1941` / `ijn-1943` white-bordered Hinomaru) used over Guadalcanal, Santa Cruz, and New Georgia.

## 6. Sources

- René J. Francillon, *Japanese Aircraft of the Pacific War* (Putnam, 1979) — Aichi D3A1 Model 11 dimensions, weights, Kinsei 44 ratings, and performance tables.
- U.S. Navy Technical Air Intelligence Center (TAIC) & ONI *Recognition Manual — Japanese Naval Aircraft* ("Val" Model 11 structural, armament, and performance summary).
- Peter C. Smith, *Aichi D3A1/2 Val* (Crowood Aviation Series, 1999) — swinging bomb trapeze geometry, perforated dive brake rigging, and carrier tail codes.
