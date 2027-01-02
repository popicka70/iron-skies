# Mitsubishi G4M1 Model 11 ("Betty") — Historical & Engineering Research

**Aircraft ID:** `g4m1`
**Designation:** Imperial Japanese Navy Type 1 Land Attack Bomber Model 11 (*Isshiki Rikujō Kōgekiki 11-gata*)
**Allied Reporting Name:** "Betty"
**Spec:** [0196 — Aircraft: Mitsubishi G4M1 Model 11 ("Betty")](../specs/0196-aircraft-mitsubishi-g4m1-betty.md)
**Primary Service:** 1941–1944 (Malaya / Force Z, Philippines, Rabaul, Port Moresby, Guadalcanal, Solomon Islands, New Guinea)

## 1. Airframe, Wing & Unarmored Wet-Wing Architecture

- **Configuration:** Seven-crew twin-engine mid-wing cantilever monoplane long-range maritime torpedo and level bomber with a voluminous circular-section semi-monocoque "cigar" (*Hamaki*) fuselage (`~2.0 m` diameter) designed for low drag and unobstructed internal crew passage, retractable twin-nacelle main undercarriage, and single large vertical fin/rudder.
- **Dimensions:**
  - Wingspan: `24.89 m` (`81 ft 7.9 in`)
  - Length: `19.97 m` (`65 ft 6.2 in`)
  - Height: `4.90 m` (`16 ft 0.9 in`, three-point ground stance `~5.8°` nose-up)
  - Wing area: `78.13 m²` (`840.98 sq ft`), aspect ratio `7.93`, mean aerodynamic chord `3.14 m`
- **Mass Breakdown:**
  - Empty weight: `6,741 kg`
  - Fixed crew & combat equipment (`fixedPayloadKg`): `759 kg` (7 crew, life rafts, Type 96 radio/DF gear, Type 90 bombsight, defensive gun mounts and drum ammunition) -> operating empty `7,500 kg`
  - Normal loaded combat weight: `9,500 kg` (`2,000 kg` standard mission fuel; wing loading `121.6 kg/m²`), with long-range wing tankage up to `4,900 L` (`~3,528 kg` avgas) and maximum overload takeoff weight `12,860 kg` (`164.6 kg/m²`)
- **Integral Wet-Wing Tanks & Fire Vulnerability ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):**
  - To meet the Imperial Japanese Navy's extreme 12-Shi range specification (`> 4,200 km` unloaded, `> 3,700 km` with torpedo), designer Kiro Honjo eliminated heavy armor plate and self-sealing rubber liners on the G4M1 Model 11, making almost the entire thick mid-wing box an unarmored integral wet-wing fuel cell (`selfSealing: false`, `hasUllageInerting: false`, `extinguisherCharges: 0`).
  - Under incendiary gunfire into `WingInnerL/R` or `WingOuterL/R`, fuel leaks and thermal wing-spar fires ignite rapidly — earning Allied nicknames ("Flying Cigar", "One-Shot Lighter") while giving the G4M1 exceptional range and brisk climb for a twin-engine bomber.
- **Structural Envelope:** `LightAlloy` unarmored monocoque construction rated `+3.5 g / -1.5 g`, `Vne = 510 km/h` (`141.7 m/s`) IAS, `Vfe = 220 km/h` (`61.1 m/s`), `Vle = 250 km/h` (`69.4 m/s`).

## 2. Powerplants & Propellers ([ADR-0012](../adr/0012-multi-engine-propulsion.md))

- **Engines:** `2×` Mitsubishi MK4A Kasei 11, 14-cylinder twin-row air-cooled radials (`42.1 L` displacement, single-stage two-speed gear-driven supercharger, `coolingType: "air"`).
  - Takeoff rating (SL, `2,450 rpm`): `1,530 hp` (`1,141 kW`) per engine
  - Rated power, low blower (`2,000 m`, `2,350 rpm`): `1,410 hp` (`1,051 kW`) per engine
  - Rated power, high blower (`4,000–4,200 m`, `2,350 rpm`): `1,340 hp` (`999 kW`) per engine
  - Thermal limits: `coolantMaxC: 235 °C` (cylinder head), `oilMaxC: 100 °C`, enclosed in NACA cowlings with rear cooling gills and ventral oil-cooler/carburetor scoops.
- **Propellers:** `2×` `3.40 m` three-blade Sumitomo-Hamilton constant-speed clockwise aluminum propellers (`propellerGearRatio: 0.6875`, `propGovernorType: "hydromatic_double_acting"`, independent propeller feathering for asymmetric single-engine climb/return).

## 3. Undercarriage ([ADR-0065](../adr/0065-data-driven-landing-gear.md))

- Hydraulically retractable conventional taildragger undercarriage:
  - Main legs: twin-strut forked oleo legs mounted inside the engine nacelles (`track 5.88 m`), retracting rearward into the lower nacelle bays behind twin clamshell doors; heavy bomber `1,320 × 400 mm` main tyres (`dia 1.32 m`, `width 0.40 m`).
  - Tailwheel: steerable castoring tailwheel (`dia 0.50 m`, `width 0.17 m`, wheelbase `9.65 m`) mounted under the aft fuselage ahead of the glazed tail cone (non-retracting fixed strut on early Model 11 production, modeled cleanly in `gear.toml`).

## 4. Crew, Flight Deck & 5 Defensive Gunner / Bombardier Stations ([ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md))

The G4M1 carried a 7-man crew: Pilot (port), Co-Pilot (starboard), Nose Bombardier/Navigator/Gunner, Flight Engineer/Dorsal Gunner, Port & Starboard Waist Gunners (also radio/mechanics), and Tail Cannon Gunner.

- **Flight Deck (`g4m1_cockpit.glb`):** Side-by-side dual-yoke greenhouse cockpit (`PILOT_X = -0.360 m`) with unobstructed multi-pane forward/downward glazing, twin Kasei 11 tachometers, manifold boost (`mmHg`), cylinder-head temperature, and oil temperature gauges, central twin-engine throttle/prop/mixture pedestal, and bomb-bay / torpedo arming switches.
- **6 Non-Pilot Views Across 5 Compartments (`g4m1_stations.glb`, `crew.json`, `gunners.json`):**
  1. **`bombardier` + `nose` (`crew_bombardier`):** Faceted glazed nose compartment equipped with the `Type 90 Model 2` optical level bombsight (`sightVariantId: "ijn-type90-mod2"`) and a flexible `7.7 mm Type 92` machine gun (`97`-rd top pan drum, `ijn-77-type92-flex`, `RingAndBead` sight).
  2. **`dorsal` (`crew_dorsal`):** Upper mid-fuselage glazed dorsal blister mounting a flexible `7.7 mm Type 92` (`97`-rd pan drums, `RingAndBead` sight) with dead-aft vertical tail-fin and forward greenhouse occlusion cutouts.
  3. **`waist_left` & `waist_right` (`crew_waist_left`, `crew_waist_right`):** Port and starboard mid-aft teardrop observation/gun blisters (`isOpenSlipstream: true`) each mounting a flexible `7.7 mm Type 92` (`97`-rd pan drums, `RingAndBead` sight) with wing/nacelle/tailplane occlusion cutouts.
  4. **`tail` (`crew_tail`):** Iconic glazed tail-cone compartment mounting a flexible **`20 mm Type 99 Model 1`** autocannon (`60`-rd top drum, `ijn-20-type99-mk1`, `555 m/s`, `520 rpm`, `ReflectorFixed` ring/optical sight) providing a lethal rear-hemisphere deterrent against astern fighter intercepts.

## 5. Bomb Bay, Aerial Torpedo & Ordnance ([ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md))

- **Internal Bomb Bay:** Deep ventral clamshell bay (`~5.4 m` long, `BombBayStyle.Clamshell`, `>= 0.90` open release interlock). On torpedo strikes, the `5.27 m` `Type 91 Mod 2` aerial torpedo (`838 kg`, `ijn-type91-mod2`) rode semi-recessed along the centerline crutch inside the bay (historically with doors opened or removed for drop clearance).
- **Torpedo Drop Envelope (`ijn-type91-mod2`):** `<= 135 m/s` (`262 kt`), `<= 180 m` AGL, `<= 18°` pitch, `<= 22°` bank; `21.6 m/s` (`42 kt`) underwater run at `3.0 m` depth out to `2,000 m` with `205 kg` Type 97 warhead.
- **Historical Loadouts (`loadouts.json`):**
  - `1xtype91-torp` (`releaseMode: "single"`): `1× Type 91 Mod 2` aerial torpedo (`838 kg`) — anti-shipping strike (Force Z / Solomons).
  - `1x800kg-ap` (`releaseMode: "single"`): `1× Type 99 No. 80 Mark 5` `800 kg` AP bomb (`ijn-type99-800-ap`) — capital ship attack.
  - `1x800kg-he` (`releaseMode: "single"`): `1× Type 80 No. 80` `800 kg` HE bomb (`ijn-type80-800-he`) — airfield/harbour demolition.
  - `4x250kg` (`releaseMode: "pairs"`): `4× Type 98 No. 25` `250 kg` GP bombs (`ijn-type98-250`, `1,000 kg` total).
  - `12x60kg` (`releaseMode: "salvo"`): `12× Type 97 No. 6` `60 kg` bombs (`ijn-type97-60`, `720 kg` total) — Henderson Field harassment raids.

## 6. Published Performance Targets

| Metric | Published Value | Tolerance | Notes |
| --- | --- | --- | --- |
| Max level speed @ `4,200 m` | `428 km/h` (`231 kt`) | `±3%` | Clean combat config (`9,500 kg`), Kasei 11 high blower (`2× 1,340 hp`) |
| Max level speed @ sea level | `370 km/h` (`200 kt`) | `±3%` | Clean combat config (`9,500 kg`), rated low blower |
| Cruise speed @ `3,000 m` | `315 km/h` (`170 kt`) | Reference | Long-range maritime patrol/strike cruise |
| Initial climb rate (SL) | `7.2 m/s` (`3,000 m` in `~6 min 45 s`) | `±5%` | Normal loaded `9,500 kg`, best climb `~230–245 km/h` IAS |
| Service ceiling | `8,500 m` | Reference | Twin Kasei 11 critical altitude `4,000–4,200 m` |
| Clean stall speed (`9,500 kg`) | `128 km/h` (`35.6 m/s`) | `±5%` | Mid-wing `CLmax ≈ 1.56` |
| Landing flaps stall (`9,500 kg`) | `105 km/h` (`29.2 m/s`) | `±5%` | Split/Fowler flaps (`CLmax_flap ≈ 2.31`) |
| Single-engine climb (feathered) | `> 1.0 m/s` SL | Verified | Positive single-engine climb margin with failed engine feathered |

## 7. Historical Paint Schemes & Kokutai Markings

- **1941–1942 (*Kanoya*, *Takao*, *4th Kokutai* — Malaya, Rabaul, Guadalcanal):** IJN *D1* deep dark green upper surfaces over *J3* light grey undersides, Mitsubishi Q1 blue-black radial engine cowlings, unbordered crimson Hinomaru (`ijn-1941`), and white/yellow tail codes (`K-310`, `T1-323`, `F-301`) rendered cleanly via Iron Skies' modular ADR-0073 livery system (zero baked duplicate markings on base albedo).
- **1942–1943 Solomons Field Camouflage:** Mottled green-brown field camouflage and sun-bleached chipped dark green over grey with white-bordered Hinomaru (`ijn-1943`).

## 8. Sources

- René J. Francillon, *Japanese Aircraft of the Pacific War* (Putnam, 1979) — Mitsubishi G4M1 Model 11 dimensions, weights, Kasei 11 power curves, fuel capacity, and armament.
- Osamu Tagaya, *Mitsubishi Type 1 Rikko 'Betty' Units of World War 2* (Osprey Combat Aircraft 22, 2001) — *Kanoya* / *Takao* / *4th Kokutai* Solomons operations, torpedo tactics, and markings.
- U.S. Navy TAIC / ONI 208-J *Japanese Aircraft Identification* & FM 30-30 (1942–1944, Public Domain) — G4M1 Model 11 three-view general arrangement, dimensions, and defensive gun arcs.
- U.S. Navy OP 1667 *Japanese Explosive Ordnance* (1946, Public Domain) — Type 91 Mod 2 aerial torpedo, Type 99/80 800 kg bombs, Type 92 7.7 mm & Type 99 Model 1 20 mm ballistics.
