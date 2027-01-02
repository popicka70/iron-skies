# Historical Technical Research: Mitsubishi A6M5 Model 52 Zero (`a6m5`)

Technical evidence archive supporting [Spec 0197](../specs/0197-aircraft-mitsubishi-a6m5-zero.md) under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md). All flight-model parameters, Nakajima NK1F Sakae 21 two-speed supercharger power curves, individual thrust-augmenting exhaust stack performance gains, clipped-wing high-speed roll & $V_{ne}$ structural improvements versus `a6m2`, long-barrel `20 mm Type 99 Model 2` ballistics, and cockpit instrument calibrations derive from U.S. Navy Technical Air Intelligence Center (TAIC) / NACA captured-aircraft evaluations (Saipan/Aslito Field A6M5 Model 52 flight trials, 1944–45, Public Domain), U.S. Navy OP 1667 *Japanese Explosive Ordnance*, and Imperial Japanese Navy Model 52 operating manuals.

---

## 1. Donor Provenance & Forensic Audit (2027-01-02)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Faces | Disposition |
| --- | --- | --- | --- | --- | --- | --- |
| `a6m5` *(excluded)* | Sketchfab `7dfe7511ab9c4342b5d157d426b7c11f`, `86d3dfce89564abd8b23b4fc4bf865c4`, `d83f1360263a4a089b0aff704f1e65ea`, `c5ec9b405bdf4252b4512014566a7cf0`, `da54fa62640046c1b2adcc798ea8e263` | `KojfDiscord` | Claimed CC BY (War Thunder rip) | — | — | **Excluded** under ADR-0015 / ADR-0077 War Thunder game-rip rule |
| `a6m5` *(excluded)* | Sketchfab `d8465f8f59904567830629dbd87d4bb0` | Low-poly upload | CC BY | — | Low-poly | **Excluded** (insufficient geometric fidelity) |
| `a6m5` *(adopted)* | `mitsubishi-zero-and-nakajima-kate.glb` (A6M5 Zero — 61-120) | `mgg8` (`airmuseums.co.uk/hangar/mitsubishi-zero-and-nakajima-kate`, Sketchfab `d4c7c301d2754e9da0a37e9992886a2a`) | **CC0 1.0 Public Domain** | `138db6fe53fb5157` | 211,558 | **Adopted** (`CLEAN`, Grade A); unpacked offline (`EXT_meshopt_compression` not present on Sketchfab uncompressed export), 100% of bundled materials/textures/UVs, 6 floating 3D Hinomaru discs, 12 fin `61-120` letters, 14 fuselage stencils, donor gear, and raw cockpit junk stripped via mechanical whitelist; leveled `Rz(180°)` + `Rx(-11.20°)` to exact `11.00 × 9.12 m`; original unmarked 4K PBR ADR-0015 IJN D1 dark-green-over-grey skin & hero Type 98 armoured-windscreen cockpit authored |

---

## 2. Dimensions, Weights & Airframe (Delta vs `a6m2` Model 21)

- **Variant:** Mitsubishi A6M5 Model 52 (*Reisen 52-gata*, late 1943–1945 carrier & island-defense standard — Rabaul, Bougainville, Marianas, Leyte Gulf, Iwo Jima, Okinawa).
- **Dimensions:**
  - **Wingspan:** **11.00 m** (36 ft 1.1 in) — **1.00 m shorter than `a6m2` (`12.00 m`)**, deleting the heavy folding-wingtip hinges in favor of streamlined, rounded non-folding outer tips.
  - **Length:** **9.12 m** (29 ft 11.1 in) — `+0.06 m` longer than `a6m2` (`9.06 m`) due to the longer two-speed supercharger installation on the Sakae 21 cowling.
  - **Height (3-point):** **3.51 m** (11 ft 6.2 in; donor leveled airframe height `~3.41 m` with `11.20°` three-point ground stance).
  - **Wing Area & Aspect Ratio:** **21.30 m²** (229.27 sq ft), aspect ratio **5.681**, mean aerodynamic chord **1.94 m** (vs `22.44 m²` / AR `6.42` on `a6m2`).
  - **Horizontal Tailplane Span:** **4.71 m** (half-span `2.355 m`).
  - **Main Undercarriage Track:** **3.54 m** (`±1.77 m`, inward-retracting wide-track hydraulic legs with `600 × 175 mm` tyres; forward-retracting steerable tailwheel).
- **Structural Evolution (`SingleSparMetal` reinforced outer wing panels):**
  - Thicker outer-wing ESD duralumin skinning raised the permissible dive limit from `629 km/h` IAS (`a6m2`) to **`665 km/h` IAS** (`184.7 m/s`, `+7.5 / -3.2 g`) and markedly reduced aeroelastic wing twist, raising `aileronStiffeningQPa` from `8,200 Pa` (`a6m2`) to **`11,500 Pa`** (`+40%` high-speed roll control stiffness margin).
  - Wing-tank **CO₂ fire extinguisher system** introduced on Model 52 (`extinguisherType: "co2"`, `extinguisherCharges: 1`, [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)), though internal fuel tanks remained non-self-sealing aluminum (`selfSealing: false`) to preserve range (`570 L` internal + `330 L` centerline drop tank).
- **Mass Breakdown (Normal Combat Loaded):**
  - Empty mass: **1,876 kg** (`+196 kg` vs `a6m2`: heavier Sakae 21, thicker wing skins, CO₂ extinguisher, `125 rpg` Type 99 Model 2 cannons & belt feeds)
  - Standard internal fuel: **570 L** (**410 kg** at `0.719 kg/L` avgas) across center fuselage (`110 kg`) + port/starboard wing tanks (`2 × 150 kg`)
  - Fixed combat payload (pilot, oil, `1,000 × 7.7 mm` + `250 × 20 mm` belts, Type 3 Mk 1 radio, oxygen): **447 kg**
  - **Normal loaded combat mass:** **2,733 kg** (wing loading **128.3 kg/m²** vs `107.4 kg/m²` on `a6m2`)
  - **Maximum takeoff weight (MTOW, with 330 L drop tank or 250 kg bomb):** **2,955–2,985 kg**

---

## 3. Powerplant: Nakajima NK1F Sakae 21 & Thrust Exhaust Stacks

- **Configuration:** 14-cylinder twin-row air-cooled radial (`27.86 L`), equipped with a **two-speed single-stage gear-driven centrifugal supercharger** (`boostStages: 2`, low gear `6.38:1`, high gear `8.40:1`, shift altitude `~3,900 m`) and **individual rearward-facing thrust-augmenting exhaust stacks** clustered around the aft cowling perimeter (`exhaust: "stubs"`, replacing `a6m2`'s collector ring).
- **Thrust Exhaust Contribution:** Jet-reaction thrust from the individual exhaust stacks added **~18–25 km/h** at rated altitude, pushing top speed from `533 km/h` (`a6m2` @ 4,550 m) to **`565 km/h`** (`305 kt`) at `6,000 m`.
- **Ratings (USN TAIC Report No. 102A / Nakajima Sakae 21):**
  - Takeoff / WEP: **1,130 hp** (`843 kW`) @ `2,750 RPM`, `+300 mmHg` (`~41.7 inHg`) at sea level
  - Rated Low Blower: **1,100 hp** (`820 kW`) @ `2,700 RPM` at **`2,850 m`**
  - Rated High Blower: **980 hp** (`731 kW`) @ `2,700 RPM` at **`6,000 m`**
  - Two-stage `superchargerGears` modeled cleanly in `aircraft.json`:
    - Stage 1 (Low): `ratedPowerHp: 1100`, `fullThrottleHeightM: 2850.0` (with `1,130 hp` SL takeoff boost)
    - Stage 2 (High): `ratedPowerHp: 980`, `fullThrottleHeightM: 6000.0`
- **Propeller:** Sumitomo-Hamilton **3.05 m** 3-blade constant-speed metal propeller (`propGovernorType: "counterweight_hydraulic"`), **clockwise** rotation viewed from cockpit, reduction ratio **0.6875**.

---

## 4. Flight Performance & Handling (A6M5 vs A6M2 Comparison)

| Metric | A6M5 Model 52 Published (TAIC / IJN) | Delta vs `a6m2` | Validation Tolerance |
| --- | --- | --- | --- |
| Max speed at sea level | **480 km/h** (259 kt) | `+26 km/h` | `±3%` |
| Max speed at 6,000 m (high blower) | **565 km/h** (305 kt) | `+32 km/h` (higher critical alt) | `±3%` |
| Cruise speed | **370 km/h** (200 kt) | `+37 km/h` | — |
| Initial rate of climb (SL) | **15.7 m/s** (`6,000 m` in `7 min 01 s`) | Comparable SL; superior > 4,500 m | `±5%` |
| Service ceiling | **11,740 m** (38,517 ft) | `+1,740 m` | — |
| Clean stall speed (2,733 kg) | **120–128 km/h** (`33.3–35.6 m/s`) | Slightly higher due to `128.3 kg/m²` loading | `±5%` |
| Landing stall speed (flaps 60°) | **104–112 km/h** | Carrier approach ~135 km/h | `±5%` |
| Dive speed limit ($V_{ne}$) | **665 km/h IAS** (`184.7 m/s`) | `+36 km/h` (`+10 m/s`) | Reinforced outer wing |
| High-speed aileron stiffening | Improved over `a6m2` | `aileronStiffeningQPa = 11,500 Pa` vs `8,200 Pa` | Clipped rounded wingtips |
| Takeoff ground run | **~240–300 m** | — | Pinned golden in `takeoff_goldens.json` |

---

## 5. Armament, Ballistics & External Stores

- **2× 7.7 mm Type 97 machine guns** (synchronized upper cowling, `beltId: "ijn-77-type97"`):
  - `7.7×56mmR`, **750 m/s**, **850 rpm** synchronized, **500 rpg** (1,000 total), `11.3 g` projectile (`damage = 1.6`).
- **2× 20 mm Type 99 Model 2 long-barrel belt-fed wing cannons** (`beltId: "ijn-20-type99-mk2"`, added in [Spec 0194](../specs/0194-axis-pacific-and-italian-airwar-foundation.md)):
  - Upgraded `20×101mmRB` long-barrel cannon (visibly protruding `~60 cm` forward of the wing leading edge at `|Y_body| = 2.00 m`, clearly outside `R_prop + 0.05 = 1.575 m`).
  - **750 m/s** muzzle velocity (`+150 m/s` faster and dramatically flatter trajectory than `a6m2`'s `600 m/s` Model 1!), **490 rpm** cyclic, **125 rpg** belt-fed (250 total — more than double `a6m2`'s `60 rpg` drums!), `128 g` HEF/HEI/AP-I/HE-T shells (`damage = 10.2`, `22 mm` RHA AP-I penetration at 100 m; US Navy OP 1667).
- **External Stores (`loadouts.json`):**
  - Clean air-superiority fighter default (`""`)
  - `1x330l-tank`: Contoured **330 L** centerline drop tank (`tank-330l-ijn`, 240 kg fuel)
  - `1x250kg`: **1× Type 98 No. 25 (250 kg)** GP bomb (`ijn-type98-250`) centerline
  - `2x60kg`: **2× Type 97 No. 6 (60 kg)** HE bombs (`ijn-type97-60`) underwing

---

## 6. Hero Cockpit & Modular Late-War IJN Liveries

- **Hero 3D Cockpit (`a6m5_cockpit.glb`):**
  - Mitsubishi/Nakajima Interior Green stressed-skin aluminum tub, late-war **45 mm sloped flat laminated armoured windscreen glass** (`ArmourPane` behind outer curved `QuarterPanes`, `51.6°` rake, giving Snell's-law periscopic lift over the longer Sakae 21 cowling), and centered **Type 98 reflector gunsight** dead on hero pilot eye boreline.
  - Complete Model 52 instrument suite calibrated to `Fit.IjnFighter` (knots ASI to `400 kt` / `Vne 359 kt`, metric altimeter, `±30 m/s` variometer, Sakae 21 `3,000 RPM` tachometer, `mmHg` boost, CHT, oil temp, `570 L` fuel, clock, hydraulic & oxygen pressure), plus **Sakae 21 two-speed supercharger blower selector**, **wing-tank CO₂ fire extinguisher pull handle**, and **`125 rpg` Type 99 Model 2 cannon master switches**.
- **Unmarked 4K PBR Skin & Modular Liveries ([ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
  - Shipped unmarked 4K PBR base finish depicts factory Mitsubishi **D1 Dark Navy Green** (*Anryokushoku*) over **J3 Light Grey**, Mitsubishi Q1 Blue-Black cowling, yellow IFF wing leading-edge strips, bare aluminum spinner, and realistic heat-blued soot plumes trailing all 8 individual thrust exhaust stacks — zero baked Hinomaru or tail codes so ADR-0073 `livery.json` renders crisp single **`ijn-1943`** (white-bordered *Hinomaru*), `ijn-1941`, or `none` markings across 12 IJN camouflages without duplication.
