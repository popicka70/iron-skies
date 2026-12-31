# WW1 Fighter Aircraft, Rotary Engine Physics & Historical Evidence Archive

- **Date:** 2026-12-31
- **Supports:** [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md), [Spec 0175](../specs/0175-ww1-core-era-rotary-physics-and-weapons.md), [Spec 0176](../specs/0176-ww1-central-powers-fokker-dr1-and-albatros-dva.md), [Spec 0177](../specs/0177-ww1-entente-nieuport17-sopwith-triplane-and-camel.md)
- **Scope:** Primary historical performance data, aerodynamics, rotary-engine gyroscopic mechanics, structural limits, armament ballistics, cockpit instrumentation, and forensic 3D donor provenance for the five Wave 1 World War I fighter aircraft: **Fokker Dr.I**, **Albatros D.Va**, **Nieuport 17 C.1**, **Sopwith Triplane**, and **Sopwith F.1 Camel**.

---

## 1. Forensic 3D Donor Provenance Audit

All five Wave 1 WW1 airframes use verified **CC0 1.0 Public Domain** 3D base meshes by `mgg8` ("airmuseums", `airmuseums.co.uk`), matching the exact donor provenance standard established for `spitfire-mk9`, `po2`, `i16`, `yak3`, `la7`, `ju87d`, `hs129`, `il2m3`, `pe2`, `tu2`, and `p39q`. Two user-supplied Sketchfab downloads were forensically rejected before ingestion and logged under `Excluded` in [`art/reference-models/README.md`](../../art/reference-models/README.md).

### 1.1 Approved CC0 1.0 Donors (All 5 Aircraft)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Tris | Measured 1:1 BBox (Span × Length × Height) |
| --- | --- | --- | --- | --- | --- | --- |
| `fokker-dr1` | `fokker-dr-i.glb` | `mgg8` (`airmuseums.co.uk/hangar/fokker-dr-i`, Sketchfab `cff6dcbb130d48149f658751637bf83d`) | CC0 1.0 | `9c9578e93c740447` | 221,120 | `7.190 × 5.801 × 2.806 m` |
| `albatros-dva` | `albatros-d-va.glb` | `mgg8` (`airmuseums.co.uk/hangar/albatros-d-va`, Sketchfab `c95f7c7f571345248ee3b2b2ef3917aa`) | CC0 1.0 | `b6dcdf6e224193e0` | 194,013 | `9.049 × 7.232 × 2.816 m` |
| `nieuport-17` | `nieuport_17__n2474.glb` | `mgg8` (`airmuseums.co.uk/hangar/nieuport-17`, Sketchfab `e70b60ca158142c18ad16be8059956d4`) | CC0 1.0 | `226b5f41d6a5d21a` | 148,603 | `8.153 × 5.958 × 2.401 m` |
| `sopwith-triplane` | `sopwith_triplane.glb` | `mgg8` (`airmuseums.co.uk/hangar/sopwith-triplane`, Sketchfab `078759005c684d6ab421dce5c723490f`) | CC0 1.0 | `f32ab6d0434a620e` | 177,921 | `8.082 × 5.852 × 3.285 m` |
| `sopwith-camel` | `sopwith-camel.glb` | `mgg8` (`airmuseums.co.uk/hangar/sopwith-camel`, Sketchfab `03f6c7c691544d55a54968f7e4151842`) | CC0 1.0 | `1681d8b55c0afd5e` | 185,248 | `8.538 × 5.585 × 2.756 m` |

Per [ADR-0015](../adr/0015-open-code-protected-assets.md), every Blender builder strips 100% of bundled donor materials, textures, UVs, and floating 3D decal polygons prior to skinning, and bakes 100% project-original 4K PBR textures, control-surface articulations, and open-cockpit 3D hero cockpits (Protected, `LICENSE-ASSETS.md`).

### 1.2 Excluded / Unused Supplied Models

- **Excluded — `fokker_dr-1.glb`** (SHA-256 `39656ef0f4b7a0f8`, `mudroljub`, Sketchfab `16fb2b6eb625490da5203ce1659da65a`, claimed CC BY 4.0): uploader already excluded for SketchUp 3D Warehouse re-uploads (Me 262); glTF contains `SketchUp`, `skp_camera_Last_Saved_SketchUp_View`, `Collada visual scene group`, `edge_color*`, and `Wood_Lumber_ButtJoined` with empty description — non-CC provenance.
- **Excluded — `german_albatros_d.v.glb`** (SHA-256 `2265f26b272a83ab`, `42manako`, Sketchfab `87d4789512c24b6aaee93755494ce2a2`, claimed CC BY 4.0): uploader already excluded (Macchi C.202, M939, EQ240); Sketchfab description literally states `"Not my model."`, and glTF contains SketchUp 3D Warehouse material signatures (`edge_color*`, `Wood_Bamboo_Dark`, `Blinds_Roman_Hobbled_Blue`).
- **Clean unused reserve — `sopwith_camel.glb`** (SHA-256 `6584ab0db681bd61`, `bradacvojtech`, Sketchfab `70ad9a87976e4d4eaeedaa4cd78dc94b`, CC BY 4.0): legitimate Maya/Substance mesh, kept unused in favor of `mgg8`'s higher-detail CC0 1.0 Sopwith Camel F.1 (owner decision: Option A, 2026-12-31).

---

## 2. Rotary Engine Physics & Gyroscopic Coupling

Four of the five Wave 1 aircraft (**Fokker Dr.I**, **Nieuport 17 C.1**, **Sopwith Triplane**, **Sopwith F.1 Camel**) are powered by 9-cylinder air-cooled **rotary engines**, whereas the **Albatros D.Va** uses a stationary water-cooled 6-cylinder inline engine.

### 2.1 Rotary vs. Stationary Inline Mass & Polar Inertia

In a rotary engine the crankshaft is bolted stationary to the firewall while the entire machined-steel crankcase, 9 finned cylinders, pistons, connecting-rod assembly, and fixed-pitch wooden propeller rotate as a single rigid mass around the thrust axis (`EngineRotation.Clockwise`, viewed from the pilot's seat looking forward along body `+X`).

| Engine | Configuration | Dry Mass | Est. Rotating Mass $m_{\text{rot}}$ | Eff. Radius of Gyration $k$ | Engine Polar Inertia $I_{\text{eng}}$ | Prop Diameter / $I_{\text{prop}}$ | Total Rotor Inertia $I_{\text{rot}}$ | Rated Power & RPM | Angular Momentum $L_p = I_{\text{rot}}\omega$ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Le Rhône 9J (9Ja)** | 9-cyl air rotary (15.07 L) | 147 kg | ~112 kg | ~0.25 m | ~7.0 kg·m² | 2.42 m / ~1.6 kg·m² | **8.6 kg·m²** | 110 hp @ 1,200–1,300 rpm | ~1,125 N·m·s |
| **Oberursel Ur.II** | 9-cyl air rotary (15.52 L, license 9J) | 151 kg | ~115 kg | ~0.25 m | ~7.2 kg·m² | 2.62 m / ~1.6 kg·m² | **8.8 kg·m²** | 110 hp @ 1,200 rpm | ~1,106 N·m·s |
| **Clerget 9B** (Triplane) | 9-cyl air rotary (16.29 L) | 173 kg | ~135 kg | ~0.265 m | ~9.5 kg·m² | 2.74 m / ~1.9 kg·m² | **11.4 kg·m²** | 130 hp @ 1,250 rpm | ~1,492 N·m·s |
| **Clerget 9B** (Camel) | 9-cyl air rotary (16.29 L) | 173 kg | ~135 kg | ~0.265 m | ~9.5 kg·m² | 2.59 m / ~2.1 kg·m² | **11.6 kg·m²** | 130 hp @ 1,250 rpm | ~1,518 N·m·s |
| **Mercedes D.IIIaü** (Albatros) | 6-cyl liquid inline (14.78 L, stationary) | 310 kg | prop only | — | 0.0 kg·m² | 2.76 m / ~2.2 kg·m² | **2.2 kg·m²** | 180 hp @ 1,400 rpm | ~323 N·m·s |

*Engineering note:* Rotary engine polar moments of inertia are derived from measured dry weights, cylinder-bank pitch circle diameters (~0.98–1.04 m), and typical 75–78% rotating mass fraction (crankcase + 9 machined steel cylinders + pistons + valve gear, excluding stationary hollow crankshaft, rear mount plate, magnetos, and oil pump), summed with laminated mahogany 2-blade propeller inertia ($I_{\text{prop}} \approx 1.6\text{–}2.2\text{ kg}\cdot\text{m}^2$).

### 2.2 Exact Rigid-Body Gyroscopic Precession in Iron Skies Body Axes

Iron Skies body axes are `+X` forward, `+Y` starboard (right), `+Z` down, with rotational Euler equation in `AircraftSimulator.cs`:

$$I\dot{\vec{\omega}} = \vec{M} - \vec{\omega} \times (I\vec{\omega} + \vec{L}_{\text{prop}})$$

For a clockwise rotary (`rotation = "cw"`, $\vec{L}_{\text{prop}} = (+L_p, 0, 0)$):

1. **Pulling pitch up ($q > 0$, $\vec{\omega} = (0, +q, 0)$):**
   $$-\vec{\omega} \times \vec{L}_{\text{prop}} = -(0, +q, 0) \times (+L_p, 0, 0) = (0, 0, +q L_p) \implies \Delta N_{\text{gyro}} > 0 \text{ (yaws RIGHT)}$$
2. **Yawing right ($r > 0$, $\vec{\omega} = (0, 0, +r)$):**
   $$-\vec{\omega} \times \vec{L}_{\text{prop}} = -(0, 0, +r) \times (+L_p, 0, 0) = (0, -r L_p, 0) \implies \Delta M_{\text{gyro}} < 0 \text{ (pitches NOSE DOWN)}$$
3. **Yawing left ($r < 0$, $\vec{\omega} = (0, 0, -|r|)$):**
   $$-\vec{\omega} \times \vec{L}_{\text{prop}} = (0, +|r| L_p, 0) \implies \Delta M_{\text{gyro}} > 0 \text{ (pitches NOSE UP)}$$
4. **Reaction torque:** Constant roll reaction $\Delta L_{\text{torque}} = -(1 - \eta_{\text{rec}}) P / \omega_p < 0$ rolls the airframe **LEFT** (requiring right trim/rigging wash-in or aileron in cruise, and right rudder on takeoff roll).

**Why the Sopwith Camel turned right like lightning and killed novices in left turns/stalls:**
- On the Camel (`m = 660 kg`, `Iyy ≈ 620 kg·m²`, `Izz ≈ 1,050 kg·m²`, 90% of mass packed into the forward 2.1 m), a brisk `1.0 rad/s` pitch pull in a steep right bank produces `+1,518 N·m` of gyroscopic right yaw — roughly 25% of full rudder authority at 100 kt and **over 100% at approach speed** — snapping the nose violently around into the right turn while right rudder simultaneously holds the nose down against stall.
- Conversely, in a steep **left** turn, pulling back yaws the nose *right* (up/outside the turn), forcing heavy left rudder which in turn precesses the nose **UP** into an accelerated stall and violent flick-spin.

### 2.3 Blip Switch, Fuel-Air Mixture & Total-Loss Castor Oil

- **Blip switch (*coupe-contact*):** Rotary engines used crude throttle/air-valve slides (Le Rhône / Oberursel block-tube carburettor; Clerget Tampier needle/air slide) that gave limited low-RPM idling (~600–750 rpm) and risked rich-cutout or engine fires if throttled too far back. Pilots routinely moderated power on approach and taxi by momentarily pressing the **blip switch** on the control stick, grounding the magneto primary circuit. Combustion cuts instantly while the heavy rotor coasts down smoothly under windmilling airflow; releasing the switch refires the engine **immediately** (without any electric starter sequence) as long as RPM stays above ~180 rpm.
- **Total-loss castor oil:** Standard mineral oils dissolved in petrol inside the crankcase; rotaries therefore pumped pure castor oil (~`5.5–6.2 kg/hr`, ~`0.0016 kg/s`) through the hollow crankshaft into the crankcase and vented unburnt oil spray out the exhaust ports, leaving oil mist across the forward fuselage and windscreen.

### 2.4 Undercarriage: Brakeless Main Wheels & Tail Skid

All five Wave 1 fighters used a rigid V-strut spreader-bar main undercarriage sprung with rubber bungee cord (`maxCompression ~0.18–0.22 m`), **zero wheel brakes**, and a **non-steerable wooden ash tail skid** with a steel shoe (`rollingFriction ~0.22`, `lateralFriction ~0.85`). Ground steering relied on rudder propwash blast (aided by brief bursts of power / blip switch), and stopping distance on grass depended on tail-skid drag once the stick was held full aft after three-point touchdown.

---

## 3. Aircraft Technical Specifications & Historical Performance Evidence

### 3.1 Summary Matrix

| Parameter | Fokker Dr.I | Albatros D.Va | Nieuport 17 C.1 | Sopwith Triplane | Sopwith F.1 Camel |
| --- | --- | --- | --- | --- | --- |
| **ID** | `fokker-dr1` | `albatros-dva` | `nieuport-17` | `sopwith-triplane` | `sopwith-camel` |
| **Era / Nation** | WW1 · Germany | WW1 · Germany | WW1 · France | WW1 · UK (RNAS) | WW1 · UK (RFC/RNAS) |
| **Service Entry** | Aug 1917 | Nov 1917 | May 1916 | Dec 1916 | Jun 1917 |
| **Engine** | Oberursel Ur.II (9-cyl rotary) | Mercedes D.IIIaü (6-cyl inline) | Le Rhône 9J (9-cyl rotary) | Clerget 9B (9-cyl rotary) | Clerget 9B (9-cyl rotary) |
| **Rated Power (SL)** | 110 hp (82 kW) @ 1,200 rpm | 180 hp (134 kW) @ 1,400 rpm | 110 hp (82 kW) @ 1,250 rpm | 130 hp (97 kW) @ 1,250 rpm | 130 hp (97 kW) @ 1,250 rpm |
| **Cooling / Gov** | Air rotary / fixed pitch | Liquid (unpressurized ~35 kPa) / fixed | Air rotary / fixed pitch | Air rotary / fixed pitch | Air rotary / fixed pitch |
| **Wingspan** | `7.19 m` (upper; mid `6.23`, low `5.73`) | `9.05 m` (upper; lower `8.73`) | `8.16 m` (upper; lower `7.80`) | `8.08 m` (all 3 equal) | `8.53 m` (both equal) |
| **Length** | `5.77 m` | `7.33 m` | `5.80 m` | `5.74 m` | `5.71 m` |
| **Wing Area** | `18.70 m²` | `21.20 m²` | `14.75 m²` | `21.46 m²` (231 sq ft) | `21.46 m²` (231 sq ft) |
| **Mean Chord** | `1.00 m` | `1.39 m` (upper `1.60`, lower `1.10`) | `1.02 m` (upper `1.22`, lower `0.72`) | `0.99 m` (3 ft 3 in) | `1.37 m` (4 ft 6 in) |
| **Airfoil** | Göttingen 298 (13% thick cantilever) | Albatros cambered (~7% thin) | Nieuport thin cambered | Thin RAF-style cambered | Modified RAF 15 |
| **Dihedral** | 0° (flat cantilever) | 0° upper / ~1.5° lower | 0° upper / ~1° lower | ~2.5° all three | 0° upper / 5° lower |
| **Ailerons** | Upper wing only (horn balanced) | Upper wing only | Upper wing only (tapered chord) | All 3 wings | Upper & lower wings |
| **Tail / Trim** | Fixed stab; balanced finless rudder | Fixed stab; ventral + dorsal fin | Fixed stab; no fixed fin (balanced rudder) | Variable-incidence stab (in-flight trim wheel) | Fixed stab (bungee nose-heavy trim bias) |
| **Empty Mass** | `406 kg` | `687 kg` | `375 kg` | `500 kg` | `420 kg` |
| **Fuel Mass** | `58 kg` (~79 L, 1.5 hr) | `74 kg` (~103 L, 2.0 hr) | `56 kg` (~78 L, 1.75 hr) | `66 kg` (~92 L, 2.25 hr) | `85 kg` (~118 L, 2.5 hr) |
| **Pilot + Ammo + Oil** | `122 kg` | `176 kg` | `129 kg` | `132 kg` | `155 kg` |
| **Loaded Mass** | `586 kg` | `937 kg` | `560 kg` | `698 kg` | `660 kg` |
| **Wing Loading** | `31.3 kg/m²` | `44.2 kg/m²` | `38.0 kg/m²` | `32.5 kg/m²` | `30.8 kg/m²` |
| **Max Speed (SL / Opt)** | `185 km/h` (SL), `165 km/h` (4 km) | `186 km/h` (1 km), `175 km/h` (3 km) | `177 km/h` (2 km), `165 km/h` (SL) | `188 km/h` (1.5–2 km), `169 km/h` (4.6 km) | `185 km/h` (SL–2 km), `166 km/h` (4.6 km) |
| **Initial Climb** | `5.7 m/s` (`1 km` in ~2.9 min) | `4.2 m/s` (`1 km` in ~4.0 min) | `4.6 m/s` (`2 km` in ~6.5 min) | `5.4 m/s` (`2 km` in ~6.3 min) | `5.5 m/s` (`2 km` in ~6.0 min) |
| **Service Ceiling** | `6,100 m` | `5,700–6,250 m` | `5,300 m` | `6,100 m` | `5,800 m` |
| **Stall Speed (1g)** | `70 km/h` (`19.4 m/s`) | `78 km/h` (`21.7 m/s`) | `74 km/h` (`20.6 m/s`) | `68 km/h` (`18.9 m/s`) | `68 km/h` (`18.9 m/s`) |
| **Structural $V_{\text{NE}}$** | `245 km/h` (`68.0 m/s` IAS) | `240 km/h` (`66.7 m/s` IAS; flutter-limited) | `235 km/h` (`65.3 m/s` IAS; lower-wing twist) | `250 km/h` (`69.4 m/s` IAS) | `265 km/h` (`73.6 m/s` IAS) |
| **Limit Load ($+g / -g$)** | `+4.8 / -2.2 g` | `+4.6 / -2.0 g` (lower-spar flutter) | `+4.5 / -2.0 g` (sesquiplane spar) | `+5.0 / -2.2 g` | `+5.2 / -2.4 g` |
| **Armament** | 2× `7.92 mm` lMG 08/15 (`500 rpg`) | 2× `7.92 mm` lMG 08/15 (`500 rpg`) | 1× `7.7 mm` Vickers (`400 rds`) | 1× `.303` Vickers Mk I (`500 rds`) | 2× `.303` Vickers Mk I (`500 rpg`) |
| **Cockpit Sight** | Ring-and-bead (optional Oigee) | Ring-and-bead / Oigee tube | Ring-and-bead | Aldis 1× tube + ring-and-bead | Aldis 1× tube + ring-and-bead |

### 3.2 Per-Aircraft Aerodynamic & Handling Notes

1. **Fokker Dr.I (`fokker-dr1`):**
   - **Airfoil & wings:** Thick 13% Göttingen 298 cantilever box-spar triplane with zero external bracing wires (only light interplane anti-vibration struts), giving high $C_{L,\max} \approx 1.38$ and high parasite drag ($C_{D0} \approx 0.044$) that capped level speed and dive velocity, while yielding extraordinary low-speed climb and tight flat turns.
   - **Stability & controls:** Finless all-moving balanced comma rudder gave minimal weathercock stability ($C_{n\beta}$ low) and hair-trigger yaw authority; upper-only horn-balanced ailerons were comparatively slower than the Sopwith Triplane's 6-aileron roll rate; short tail arm + aft CG + CW Oberursel Ur.II made three-point landings demanding and highly prone to ground loops in crosswinds (Shuttleworth / Vintage Aviator / Mikael Carlson pilot reports).
   - **Structural archetype:** `WoodMonocoque` (cantilever laminated birch box spars + steel-tube fuselage, fabric covered). Early 1917 glue failures were cured after Idflieg reinforcement orders; `vneIasMs = 68.0 m/s` (`245 km/h` IAS).
   - **Historical scheme (original ADR-0015 4K PBR):** Classic Jasta 11 crimson-vermilion finish (Manfred von Richthofen `425/17` / generic Jasta 11 tribute, white rudder/cross fields, period 1918 straight-armed *Balkenkreuz* or 1917 *Eisernes Kreuz* — strictly zero swastikas).

2. **Albatros D.Va (`albatros-dva`):**
   - **Airframe & engine:** Molded birch-plywood semi-monocoque teardrop fuselage with water-cooled 180 hp Mercedes D.IIIaü 6-cylinder inline (`1,400 rpm`, low gyroscopic inertia `2.2 kg·m²`, upper-wing Teeves & Braun radiator).
   - **Handling & famous structural flaw:** Pleasant, steady gun platform with balanced controls and mild torque compared to rotaries, out-diving rotaries initially — **except** the Nieuport-copied single-spar lower sesquiplane wing twisted under high dynamic pressure, causing torsional dive flutter and catastrophic lower-wing failure if pushed past ~240 km/h IAS (documented in Idflieg directives and captured AFC/RAE evaluation of `D.5390/17`). Modeled via `vneIasMs = 66.7 m/s` (`240 km/h` IAS) and `StructuralArchetype = WoodMonocoque` with tighter torsional flutter margin.
   - **Historical scheme (original ADR-0015 4K PBR):** Natural varnished birch-plywood fuselage with five-colour *Lozenge* / mauve-and-green upper wings, sky-blue undersides, and Imperial German *Eisernes Kreuz* (zero swastikas).

3. **Nieuport 17 C.1 (`nieuport-17`):**
   - **Airframe & engine:** Light (`560 kg` loaded) sesquiplane V-strut fighter powered by the 110 hp Le Rhône 9J (`1,250 rpm`, $I_{\text{rot}} = 8.6\text{ kg}\cdot\text{m}^2$). Small `14.75 m²` wing area with narrow single-spar lower wing gave superb downward visibility and brisk agility, while upper-wing chord-tapered ailerons retained roll crispness near stall.
   - **Dive limit:** Like the Albatros D.Va, its single-spar lower wing was susceptible to torsional twist in extreme dives (`vneIasMs = 65.3 m/s` / `235 km/h` IAS).
   - **Armament:** Standard French *Aéronautique Militaire* synchronized 7.7 mm Vickers Mk I (`400 rds`, ~`500 rpm` Alkan mechanical synchronizer; `mgg8` N2474 depicts the fuselage Vickers + top-wing Lewis rail; we model the primary synchronized fuselage Vickers on the `nieuport-17` baseline and keep the overwing Lewis as an optional loadout/variant note).
   - **Historical scheme (original ADR-0015 4K PBR):** French *Aéronautique Militaire* aluminum-doped silver linen (`N2474` tribute), French blue-white-red tricolor rudder & cocardes.

4. **Sopwith Triplane (`sopwith-triplane`):**
   - **Airframe & engine:** RNAS fighter powered by the 130 hp Clerget 9B (`1,250 rpm`, $I_{\text{rot}} = 11.4\text{ kg}\cdot\text{m}^2$). Three narrow-chord (`0.99 m`, total `21.46 m²`) equal-span wings with single broad interplane struts and **ailerons on all six wingtips** yielded rapid roll, crisp control harmony, superb forward/upward view, and an extraordinary climb (`6,500 ft` in `6m 20s`, `15,000 ft` in `19m`, ceiling `20,000 ft`).
   - **In-flight pitch trim:** Unlike the other four fighters, the Sopwith Triplane fitted a **variable-incidence horizontal stabilizer** operated by a cockpit handwheel (`trim.elevator: true`), allowing effortless hands-off speed trim.
   - **Armament:** Single synchronized `.303` Vickers Mk I (`500 rds`, Sopwith-Kauper mechanical gear ~`500 rpm`).
   - **Historical scheme (original ADR-0015 4K PBR):** RNAS PC10 khaki-olive upper surfaces, clear-doped linen undersides, varnished spruce struts, British red-white-blue roundels and fin flash.

5. **Sopwith F.1 Camel (`sopwith-camel`):**
   - **Airframe & engine:** Iconic RFC/RNAS fighter powered by the 130 hp Clerget 9B (`1,250 rpm`, $I_{\text{rot}} = 11.6\text{ kg}\cdot\text{m}^2$). Flat upper wing (`0°`) paired with pronounced `5°` lower-wing dihedral (modified RAF 15, equal `1.37 m` chord, `21.46 m²`), ailerons on all 4 wings, and **90% of aircraft mass concentrated in the forward 2.1 m** with an aft CG and fixed nose-heavy tailplane (pilots held slight back-pressure or bungee bias in cruise).
   - **Signature flight physics:** Low pitch/yaw moments of inertia ($I_{yy} \approx 620$, $I_{zz} \approx 1,050\text{ kg}\cdot\text{m}^2$) combined with `1,518 N·m·s` CW rotary angular momentum produce the famous Camel handling: blindingly fast right-hand turns (precession yaws right on pull, drops nose on right rudder), heavy left-rudder demand on left turns with nose-up pitch precession, and a sharp, unforgiving wing-drop/spin if stalled uncoordinated — faithfully emergent from Iron Skies' rigid-body Euler physics without scripted cheats.
   - **Armament:** Twin synchronized `.303` Vickers Mk I (`500 rpg`, Constantinesco CC hydraulic gear ~`650 rpm` per gun).
   - **Historical scheme (original ADR-0015 4K PBR):** RFC/RAF PC10 olive-drab doped linen, clear-doped undersides, varnished mahogany forward cockpit panel, brushed aluminum cowling, British roundels and squadron stripe markings.

---

## 4. WW1 Armament & Ammunition Evidence

| Weapon | Cartridge | Bullet Mass | Muzzle Velocity | Sync Gear / Cyclic ROF | Typical Load | Historical Belt Composition |
| --- | --- | --- | --- | --- | --- | --- |
| **7.92 mm lMG 08/15 ("Spandau")** | 7.92×57mm Mauser (`S-Patrone` / `S.m.K.` / `L'spur`) | `10.0–11.5 g` | `860–878 m/s` (S-Patrone), `785 m/s` (S.m.K.) | Mechanical engine-driven cam (~`480–500 rpm` synch) | `500 rpg` (twin = 1,000 rds) | `imperial-792-lmg0815`: 2× S-Patrone ball, 1× S.m.K. AP, 1× S-Patrone, 1× Phosphor/L'spur tracer |
| **.303 in Vickers Mk I** | .303 British (`Mk VII Ball` / `Buckingham` / `SPG Tracer`) | `10.6–11.3 g` | `744 m/s` | Mechanical Alkan/Kauper (~`500 rpm`); Hydraulic Constantinesco CC (~`650 rpm`) | `400–500 rpg` | `entente-303-vickers-ww1`: 2× Mk VII Ball, 1× Buckingham incendiary, 1× Mk VII Ball, 1× SPG white-yellow tracer |
| **.303 in Lewis Mk II/III** | .303 British (pan drum) | `10.6–11.3 g` | `740 m/s` | Unsynchronized overwing Foster mount (`550–600 rpm`) | `97 rds` / drum | `entente-303-lewis-ww1`: Ball / Buckingham incendiary / Ball / SPG tracer |

---

## 5. Primary Sources Consulted

- **Fokker Dr.I:** Idflieg *Baubeschreibung* & Adlershof 1917 type-test climb tables; Göttingen AVA airfoil catalogue (`Goe 298`); Windsock Datafile / Paul Leaman *Fokker Dr.I Triplane*; Shuttleworth Collection & The Vintage Aviator Ltd. (TVAL) / Mikael Carlson pilot handling reports.
- **Albatros D.Va:** Idflieg Adlershof comparative fighter trials (1917–1918); Australian Flying Corps / RAE Farnborough captured evaluation of Albatros D.Va `D.5390/17`; NASM/Smithsonian *Albatros D.Va* structural monograph (Robert Mikesh).
- **Nieuport 17 C.1:** French *Section Technique de l'Aéronautique* (S.T.Aé.) 1916 trials; RFC Martlesham Heath comparative evaluation; Windsock Datafile #20 (*Nieuport 17*, J. M. Bruce); Military Aviation Museum & TVAL operational notes.
- **Sopwith Triplane:** RNAS / Martlesham Heath official trials (`N500`/`N5420` series, 130 hp Clerget 9B); J. M. Bruce *Sopwith Triplane* (Profile #73 / Windsock); RAF Museum Hendon specifications.
- **Sopwith F.1 Camel:** Martlesham Heath trials (`N6330`, `B3782`, Clerget 9B 130 hp); British Air Ministry *Rigging Notes & Pilot's Handbook for Sopwith F.1 Camel*; Capt. R. M. Hill & Shuttleworth Collection / Javier Arango / TVAL flight handling accounts.
- **Rotary Engines & Armament:** British Aeronautical Research Committee R&M studies on rotary gyroscopic couples; *Handbook of the 130 H.P. Clerget Aero Engine* (Air Board, 1917); *Le Rhône 110 H.P. Aero Engine Manual*; *German lMG 08/15 Technical Manual* & British *Vickers Mk I / Constantinesco CC Gear* handbooks.
