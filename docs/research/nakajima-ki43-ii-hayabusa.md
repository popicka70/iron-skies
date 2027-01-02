# Historical Research Dossier — Nakajima Ki-43-II Hayabusa ("Oscar", Army Type 1 Fighter)

**Spec:** [0198 — Aircraft: Nakajima Ki-43-II Hayabusa ("Oscar")](../specs/0198-aircraft-nakajima-ki43-ii-hayabusa.md)  
**Aircraft ID:** `ki43`  
**Service:** Imperial Japanese Army Air Service (IJAAF / IJA, *Dai-Nippon Teikoku Rikugun Kōkūtai*), 1942–1945  
**First IJA aircraft in Iron Skies**

---

## 1. Operational History & Variant Selection

The Nakajima Ki-43 *Hayabusa* ("Peregrine Falcon", Allied reporting name **"Oscar"**, Army Type 1 Fighter) was the numerical backbone of the Imperial Japanese Army Air Service from December 1941 through August 1945, with ~5,919 built across all marks. The **Ki-43-II** (*Model 2*, entering combat in late 1942 across Burma/CBI, China, New Guinea, Rabaul, and the Philippines) introduced the decisive combat upgrades over the early two-blade Ki-43-I:

- **Nakajima Ha-115** (Army Type 1, 14-cylinder twin-row air-cooled radial, `27.86 L`, Army counterpart to the IJN Sakae 21) with two-speed supercharger (`1,150 hp` takeoff SL, `1,130 hp` @ `2,850 m`, `980 hp` @ `6,000 m`) driving a `2.90 m` three-blade constant-speed metal propeller.
- **Clipped wing (`10.84 m` span, `21.40 m²` area)** vs Ki-43-I (`11.44 m`), raising structural rigidity and roll rate while retaining ultra-light `~121 kg/m²` normal wing loading.
- **Twin synchronized `12.7 mm Ho-103`** (Army Type 1) upper-nose heavy machine guns (`250 rpg`), replacing the earlier mixed `7.7 mm / 12.7 mm` Ki-43-Ia/Ib armament.
- **Survivability upgrades:** `13 mm` steel pilot back/head armor plate and `16 mm` laminated rubber-coated **self-sealing wing fuel tanks** (`544 L` total internal fuel; `selfSealing: true`), addressing the acute vulnerability of the Ki-43-I and early A6M2 Zero.
- **Underwing hardpoints (`2×`)** carrying twin `200 L` jettisonable drop tanks (`tank-200l-ija`) for long-range escort or `2× 100 kg` (`ija-100kg`) / `2× 250 kg` (`ija-250kg`) Army HE bombs.

---

## 2. Dimensions, Weights & Powerplant

| Parameter | Published Ki-43-II Value | Model Value (`ki43`) | Source |
| --- | --- | --- | --- |
| Wingspan | `10.84 m` | `10.84 m` | TAIC Report No. 107B / Francillon |
| Length | `8.92 m` | `8.92 m` | TAIC Report No. 107B / Francillon |
| Height (3-point) | `3.27 m` | `3.27–3.37 m` (prop tip) | TAIC Report No. 107B |
| Wing Area / AR | `21.40 m²` / `5.49` | `21.40 m²` / `5.49` | TAIC Report No. 107B |
| Empty Weight | `1,910 kg` | `1,910 kg` | TAIC / Francillon |
| Internal Fuel | `544 L` (`~392 kg` avgas) | `392 kg` (self-sealing) | TAIC No. 107B |
| Normal Loaded Weight | `2,590 kg` | `2,590 kg` (`288 kg` fixed payload) | TAIC No. 107B |
| Maximum Takeoff Weight | `2,925 kg` | `2,925+ kg` (with external stores) | Francillon |
| Engine | Nakajima Ha-115 (14-cyl radial, `27.86 L`) | `1,150 hp` SL / `1,130 hp` @ `2,850 m` / `980 hp` @ `6,000 m` | TAIC / USAAF Intelligence |
| Propeller | `2.90 m` 3-blade CW constant-speed | `2.90 m`, gear ratio `0.6875`, counterweight-hydraulic | TAIC No. 107B |
| Main Track / Tyres | `~3.40 m` track / `580×170 mm` | `3.406 m` track / `0.580 × 0.170 m` | Donor + TAIC |
| Tailwheel | Fixed castering (`~200×75 mm`) | Fixed, `0.200 × 0.072 m`, wheelbase `5.70 m` | TAIC No. 107B |

---

## 3. Aerodynamics & Nakajima Fowler "Butterfly" Combat Flaps

The Ki-43-II used Nakajima's NN-12 / NN-2 modified tapered airfoil (`~18%` root tapering to `~9%` tip) paired with Nakajima's famous hydraulically operated **Fowler "butterfly" combat flaps** (`Chō-gata furaappu`, inboard span `0.74–2.20 m`). Extending the combat flaps increased effective wing camber and lift coefficient dramatically (`ΔCL ≈ +0.62`, cutting stall speed from `~115 km/h` clean down to `~98 km/h` and shrinking sustained turn radius) at a remarkably modest drag penalty (`cdFlapsPerUnit = 0.054` vs `~0.088–0.092` on plain split flaps) and high combat deployment limit (`Vfe = 300 km/h` IAS / `83.3 m/s`).

Conversely, the ultra-light `LightAlloy` structure imposed a conservative structural dive limit (`Vne = 620 km/h` IAS / `172.2 m/s`, `+7.0 / -3.0 g`), preventing the Hayabusa from following USAAF P-38J, P-40, or P-39 fighters in steep high-speed dives.

### Performance Reference Targets

- **Max level speed:** `~475 km/h` SL; `530 km/h` (`286 kt`) @ `4,000 m`; `548 km/h` (IIb) @ `5,400 m`
- **Cruise speed:** `400 km/h`
- **Initial climb rate:** `~16.5 m/s` SL (`5,000 m` in `5 min 49 s`)
- **Service ceiling:** `11,200 m`
- **Stall speed (2,590 kg):** `~115 km/h` clean, `~98 km/h` butterfly combat flaps

---

## 4. Armament, Optics & Cockpit

- **Fixed Armament:** `2× 12.7 mm Ho-103` (Type 1) synchronized upper-cowling heavy MGs (`250 rpg`, `ija-127-ho103` belt from Spec 0194: `760 m/s` MV, `~780 rpm` synchronized, firing Ma-102/Ma-103 HE-I fuzed explosive shells and AP-I/AP-T rounds).
- **Ordnance:** Twin underwing pylons (`±1.68 m` spanwise) mounting `2× 200 L` jettisonable aluminum drop tanks (`tank-200l-ija`, `144 kg` fuel each), `2× 100 kg` Type 94 HE (`ija-100kg`), or `2× 250 kg` Type 92 HE (`ija-250kg`).
- **Gunsight:** Early Ki-43-IIa retained the Type 98 telescopic sight passing through the windscreen; standard production Ki-43-II / IIb adopted the **Type 100 optical reflector gunsight** (`ReflectorDive`) modeled in `ki43_cockpit.glb`.
- **Cockpit & Instruments:** Compact framed sliding canopy, Nakajima interior grey-green finish, `13 mm` pilot back/head armor plate, IJA metric instrument panel (`0–700 km/h` ASI, metric `100 m / km` altimeter, `±30 m/s` variometer, `0–3,000 RPM` Ha-115 tach, `-400..+400 mmHg` boost, `0–300 °C` CHT, `0–120 °C` oil temp, `544 L` fuel), and port throttle quadrant with dedicated butterfly combat-flap handle.

---

## 5. Camouflage, Markings & Notable Units

- **Base Camouflage:** Operational Ki-43-IIs wore either unpainted natural aluminum (early production / 50th & 64th *Sentai*), factory/depot **IJA #1 Dark Green** over natural bare aluminum undersides (Burma, New Guinea, Solomons 1943–44), or field-applied mottled jungle green over IJA #1 grey-green, paired with yellow IJA wing leading-edge IFF identification strips.
- **Modular Markings (ADR-0073):** Uses Spec 0194 `ija-1942` crimson *Hinomaru* and curated *Sentai* immatriculations (`ija-64-sentai-1` — *64th Sentai* "Kato's Falcons", Burma/China; `ija-50-sentai-24` — *50th Sentai*, Burma). Zero baked markings in the base 4K albedo.

---

## 6. Sources

1. **TAIC Report No. 107B** — *Technical Air Intelligence Center Summary: Nakajima Ki-43-II "Oscar" Mark 2* (USN/USAAF Allied Air Intelligence, 1944, Public Domain).
2. **US War Dept. TM 9-1985-4 / USN OP 1667** — *Japanese Explosive Ordnance* (1946, Public Domain): `12.7 mm Ho-103` ammunition, IJA Type 94 `100 kg` and Type 92 `250 kg` bombs.
3. **US War Dept. FM 30-30 / ONI Recognition Plates** — *Oscar (Ki-43)* 3-view recognition data (Public Domain).
4. **R. J. Francillon**, *Japanese Aircraft of the Pacific War* (Putnam, 1979) — Ki-43-II production dimensions, weights, Ha-115 ratings, and operational theatre history.
5. **Donor Mesh Provenance:** `mgg8` (*airmuseums.co.uk*), *"Nakajima Ki-43-II Hayabusa — 6430"*, **CC0 1.0 Public Domain**, Sketchfab UID `39680b038f75498d9266ab4016e7e14e`, SHA-256 prefix `3194bb548e45660e` (geometry-only clean-room intake; 100% of textures, materials, UVs, decals, and cockpit junk stripped; all shipped textures, hero cockpit, and liveries authored 100% originally under ADR-0015).
