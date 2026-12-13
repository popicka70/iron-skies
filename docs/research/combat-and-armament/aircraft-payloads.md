# WW2 Aircraft Armament & Payload Reference (All 26 Fleet Types)

- **Date:** 2026-12-13
- **Scope:** Historical fixed guns, defensive turrets, bombs, rockets, drop tanks, and *Rüstsätze* across all 26 flyable aircraft in Iron Skies.
- **Data consumers:** [`game/assets/stores/stores.json`](../../../game/assets/stores/stores.json) and `game/assets/aircraft/<id>/loadouts.json`.

## 1. Shared Ordnance Library (`stores.json`)

### Existing Stores (16)
- **US Bombs:** `an-m64-500` (227 kg, 68 kg TNT), `an-m65-1000` (454 kg, 136 kg TNT)
- **British Bombs:** `uk-mc-500` (227 kg, 102 kg Amatol), `uk-mc-1000` (454 kg, 204 kg Amatol), `uk-hc-4000` (1,814 kg "Cookie", 1,360 kg Amatol)
- **Luftwaffe Bombs:** `sc-50` (50 kg, 25 kg filler), `sc-250` (250 kg, 132 kg filler), `sc-500` (500 kg, 279 kg filler)
- **Rockets:** `rp3-60` (44.6 kg, 12 kg HE, 7,800 N × 1.6 s), `hvar-5in` (61.0 kg, 3.4 kg TNT/Comp B, 23,500 N × 1.0 s), `r4m-orkan` (3.85 kg, 0.52 kg RDX/wax, 1,600 N × 0.8 s)
- **Drop Tanks:** `tank-75us` (230 kg fuel), `tank-108us` (331 kg fuel), `tank-150us` (460 kg fuel), `tank-45imp` (166 kg fuel), `tank-90imp` (331 kg fuel)

### Phase-0 Additions (8 New Historically Sourced Stores)

| Store ID | Kind | Mass (kg) | Explosive / Fuel (kg) | Length × Dia (m) | Ref Area (m²) | Primary Historical Sources |
| --- | --- | --- | --- | --- | --- | --- |
| `an-m57-250` | Bomb | 118.0 | 58.5 (TNT) | 1.21 × 0.277 | 0.0603 | US TM 9-1980 / OP 1664 (250 lb GP, ~260 lb TNT-filled) |
| `an-m66-2000` | Bomb | 930.0 | 498.0 (TNT) | 2.36 × 0.592 | 0.2753 | US TM 9-1980 / OP 1664 (2,000 lb GP, ~2,050 lb TNT-filled) |
| `uk-mc-250` | Bomb | 111.0 | 30.0 (Amatol/TNT) | 1.37 × 0.261 | 0.0535 | UK War Office / AP 1535 (250 lb MC) |
| `sc-1000` | Bomb | 1,002.0 | 530.0 (Amatol/TNT) | 2.58 × 0.654 | 0.3359 | Luftwaffe SC 1000 L2 "Hermann" (*Handbuch* / TM 9-1985-2) |
| `wgr-21` | Rocket | 110.0 | 10.2 HE + 18.4 prop | 1.25 × 0.210 | 0.0346 | Luftwaffe *Werfer-Granate 21* (BR 21), 21,000 N × 1.6 s est. (~320 m/s Δv) |
| `tank-300l-lw` | Drop tank | 30.0 | 220.0 (B4/C3 fuel) | 2.60 × 0.520 | 0.2124 | Luftwaffe 300 L *Abwurfbehälter* (ETC 501 / 503) |
| `tank-30imp-slipper` | Drop tank | 20.0 | 100.0 (100-oct) | 1.50 × 0.360 | 0.1018 | RAF Spitfire 30 imp gal conformal belly slipper tank |
| `tank-90imp-slipper` | Drop tank | 40.0 | 295.0 (100-oct) | 2.00 × 0.560 | 0.2463 | RAF Spitfire 90 imp gal conformal belly slipper tank |

*Drag note:* Spitfire conformal slipper tanks carry higher `cdAttached` (`0.35–0.38`) than strut-mounted teardrop tanks (`0.26–0.30`) because belly conformity disrupts fuselage boundary-layer flow, reducing Spitfire cruise speed by ~15–25 mph historically.

---

## 2. Fleet Armament & Payload Presets (All 26 Aircraft)

Body coordinates follow Iron Skies' convention (`+X` forward, `+Y` right, `+Z` down, origin at CoG). "Gunners" indicates mounts in `gunners.json`; "Future gun-pod note" documents underwing gun-pod *Rüstsätze* deferred until ADR-0019 weapon-group swapping is accepted.

### 2.1 Allied Single-Engine Fighters

| ID | Fixed Guns (`aircraft.json`) | Historical Stores & Drop Tanks | Presets in `loadouts.json` |
| --- | --- | --- | --- |
| `spitfire-mk9` | 2× 20 mm Hispano Mk II (120 rpg), 2× .50 M2 (250 rpg) | Centreline carrier (`1× 500 lb` or `30/45/90 imp gal` slipper tank); late E-wing / field mods added `2× 250 lb` wing racks (`x ≈ 0.4, y ≈ ±1.8`). | `1x500lb`, `1x500lb+2x250lb`, `1x45gal-slipper`, `1x90gal-slipper` |
| `spitfire-mk14` | 2× 20 mm Hispano Mk II (120 rpg), 2× .50 M2 (250 rpg) | Centreline `1× 500 lb` MC or `30/45/90 imp gal` slipper tank; XIVe added `2× 250 lb` wing racks. | `1x500lb` (existing), `1x500lb+2x250lb`, `1x45gal-slipper`, `1x90gal-slipper` |
| `typhoon-1b` | 4× 20 mm Hispano Mk II (140 rpg) | Underwing `2× 500 lb` / `2× 1,000 lb` ("Bomphoon"), `8× RP-3 60 lb` rockets (4/wing), or `2× 45 imp gal` tanks. | `2x1000lb`, `8xRP3` (existing), `2x500lb`, `2x45gal` |
| `tempest-v` | 4× 20 mm Hispano Mk V (150 rpg) | Series 2 wing pylons: `2× 45 imp gal` Hawker teardrop tanks (standard armed-recce fit), `2× 500 lb` / `2× 1,000 lb` bombs, or `8× RP-3`. | `2x45gal`, `2x500lb`, `2x1000lb`, `8xRP3` |
| `p51d-25` | 6× .50 M2 (400 rpg; inner 400 / mid & outer 270–400 in repo) | Underwing pylons: `2× 75 US gal` or `2× 108/110 US gal` tanks, `2× 500 lb` (standard) or `2× 1,000 lb` GP bombs, and `6× 5 in HVAR` zero-length rails. | `2x75gal`, `2x108gal`, `2x500lb`, `2x1000lb`, `6xHVAR` |
| `p47d-25` | 8× .50 M2 (425 rpg) | Wing pylons (`2× 500 lb` / `2× 1,000 lb`), centreline shackle (`1× 500 lb` or `108 US gal` tank), and `10× 5 in HVAR` (5/wing). | `2x500lb+108gal`, `10xHVAR` (existing), `2x1000lb+1x500lb`, `1x108gal` |

### 2.2 Axis Single-Engine Fighters

| ID | Fixed Guns (`aircraft.json`) | Historical Stores, Tanks & *Rüstsätze* | Presets in `loadouts.json` |
| --- | --- | --- | --- |
| `bf109-g6` | 1× MG 151/20 (200), 2× MG 131 (300 rpg) | Centreline `ETC 500/IXb`: `300 L` drop tank, `1× SC 250`, or `4× SC 50` (ER 4 adapter); underwing `2× WGr 21` (BR 21). *Future gun-pod note:* `R6` = 2× underwing MG 151/20 gondolas (135 rpg). | `1x300l-tank`, `1xsc250`, `4xsc50`, `2xwgr21` |
| `bf109-k4` | 1× MK 108 (65), 2× MG 131 (300 rpg) | Centreline `ETC 500/IXb`: `300 L` drop tank, `1× SC 250`, or `1× SC 500` (Jabo). | `1x300l-tank`, `1xsc250`, `1xsc500` |
| `fw190-a8` | 2× MG 131 (475 rpg), 4× MG 151/20 (250 inner / 140 outer) | Centreline `ETC 501`: `300 L` drop tank, `1× SC 250`, `1× SC 500`; underwing `2× WGr 21`. *Future gun-pod note:* `R1` twin-MG 151 pods, `R2/R8` outer MK 108 swap. | `1x300l-tank`, `1xsc250`, `1xsc500`, `2xwgr21` |
| `fw190-d9` | 2× MG 131 (475 rpg), 2× MG 151/20 (250 rpg) | Centreline `ETC 503`: `300 L` drop tank, `1× SC 250`, `1× SC 500`. | `1x300l-tank`, `1xsc250`, `1xsc500` |

### 2.3 Twin-Engine Fighters, Jets & Attack Aircraft

| ID | Fixed Guns & Gunners | Historical Stores & Rockets | Presets in `loadouts.json` |
| --- | --- | --- | --- |
| `p38j` | 1× 20 mm Hispano M2 (150), 4× .50 M2 (500 rpg) | Inner wing shackles: `2× 150 US gal` (or `300 gal`) drop tanks, `2× 500 lb` or `2× 1,000 lb` GP bombs; outer/wing trees `10× HVAR` (Christmas-tree or zero-rail late mods). | `2x1000lb`, `2x150gal` (existing), `2x500lb`, `10xHVAR` |
| `mosquito-fb6` | 4× 20 mm Hispano II (150 rpg), 4× .303 Browning (750 rpg) | Aft internal bomb bay (`2× 500 lb` MC) + wing racks (`2× 500 lb` MC, `2× 45/50/100 imp gal` tanks, or `8× RP-3` rockets). | `4x500lb-bay-and-wings` (existing), `8xRP3`, `2x500lb-bay+2x45gal` |
| `bf110-g4` | 2× MG 151/20 (200 rpg), 2× MK 108 (135 rpg); `rear: 2× MG 81Z (1,700)` | Underwing `2× 300 L` drop tanks, `ETC 500` fuselage `2× SC 250` or `2× SC 500` (Jabo), `4× WGr 21` (2/wing) anti-bomber fit. | `2x300l-tank`, `2xsc250`, `2xsc500`, `4xwgr21` |
| `me262-a1a` | 4× MK 108 (100 upper / 80 lower) | Underwing wooden racks for `24× R4M Orkan` 55 mm air-to-air rockets (12/wing); nose `Wikingerschiff` racks for `2× SC 250` (*Sturmvogel* A-2a/field fit). | `24xr4m` (existing), `2xsc250` |
| `ar234-b2` | None (W.Nr. 140312) | External fuselage (`ETC 504`, `1× SC 500` or `1× SC 1000`) + nacelles (`2× SC 500` or `2× SC 250`); max external 1,500 kg. | `3xsc500`, `2xsc500` (existing), `1xsc1000` |
| `a20g` | 6× .50 M2 nose (350 rpg) | Internal bay (`4× 500 lb` GP or `4× 500 lb` + `4× 250 lb` / wing racks up to 4,000 lb total). | `4x500lb-bay` (existing), `4x500lb+4x250lb` |
| `b25j` | 5× .50 M2 fixed/package (300 rpg); 5 gunner mounts (7× .50) | Internal bay: `6× 500 lb` GP, `3× 1,000 lb` GP, or `8× 250 lb` GP (3,000–3,200 lb standard tactical load). | `6x500lb-bay` (existing), `3x1000lb-bay`, `8x250lb-bay` |
| `b26b` | 4× .50 M2 package (200 rpg); 5 gunner mounts (7× .50) | Internal bay: `8× 500 lb` GP (4,000 lb normal), `4× 1,000 lb` GP, or `2× 2,000 lb` GP. | `8x500lb-bay` (existing), `4x1000lb-bay`, `2x2000lb-bay` |

### 2.4 Medium, Heavy Bombers & Transports

| ID | Defensive Gunners (`gunners.json`) | Historical Bomb Load & Notes | Presets in `loadouts.json` |
| --- | --- | --- | --- |
| `b17g` | 9 mounts (13× .50 M2) | Internal bay: normal `6,000 lb` (`12× 500 lb` or `6× 1,000 lb`), short-range `4× 2,000 lb` (`8,000 lb` total internal; external wing racks existed for `2× 2,000 lb` but rarely flown). | `12x500lb`, `6x1000lb` (existing), `4x2000lb` |
| `b24j` | 6 mounts (10× .50 M2) | Dual side-by-side internal bays: normal `5,000–8,000 lb` (`12× 500 lb`, `8× 1,000 lb`, or `4× 2,000 lb`). External racks rarely used due to Davis-wing drag penalty. | `12x500lb`, `8x1000lb`, `4x2000lb` |
| `lancaster-b1` | 3 turrets (8× .303 Browning) | 33 ft uninterrupted bay: `1× 4,000 lb` Cookie + `12× 500 lb`, `14× 1,000 lb` MC, or `14× 500 lb` MC (special `Tallboy`/`Grand Slam` omitted pending dedicated stores). | `cookie+12x500lb`, `14x1000lb` (existing), `14x500lb` |
| `halifax-b3` | 3 turrets (9× .303 Vickers/Browning) | 22 ft fuselage bay + 6 inner-wing cells (max 13,000 lb): `12× 500 lb` (6 fuselage + 6 wing), `8× 1,000 lb + 4× 500 lb` (10,000 lb), or `1× 4,000 lb + 6× 500 lb`. | `12x500lb`, `8x1000lb+4x500lb`, `1x4000lb+6x500lb` |
| `he111-h16` | 5 mounts (5× MG 15) | Internal vertical ESAC cassettes (`8× SC 250` or `32× SC 50`); external centerline `ETC 2000` racks (`2× SC 1000` or `1× SC 1000 + 1× SC 500`). | `8xsc250`, `2xsc1000`, `1xsc1000+1xsc500` |
| `ju88-a4` | 3 mounts (1× MG 81, 2× MG 131) | Internal bay (up to 900 kg, e.g. `4–28× SC 50`) + 4 wing racks (`2× SC 250`, `2× SC 500`, or `2× SC 1000` on inner pair). | `internal-sc50+2xsc250`, `2xsc500` (existing), `2xsc1000` |
| `ju52-3m` | 1 dorsal mount (1× MG 15) | Primarily troop/cargo transport; auxiliary bomber variants (`g4e`/`g7e` Spanish Civil War / 1940) carried internal bomb racks for `10× SC 50` (500 kg). | `10xsc50` |
| `c47` | None | Unarmed tactical/paratroop transport. Deliberately has **no `loadouts.json`** (exercises `LoadoutLoader` absent-file baseline). | *(none — unarmed transport)* |

## 3. Primary Sources Consulted

- **Ordnance Tables:** US War Dept. *TM 9-1980 Bombs for Aircraft*, US Navy *OP 1664*, RAF *AP 1535* & *AP 2802/2804* (RP-3), Luftwaffe *Handbuch der Flugzeugbordwaffenmunition* & *TM 9-1985-2*.
- **Aircraft Manuals & Load Sheets:** *T.O. 01-20EF-1/2* (B-17G), *T.O. 01-5E-1* (B-24J), *T.O. 01-60J-1* (P-51D), *T.O. 01-65BC-1* (P-47D), *AP 1565J/P* (Spitfire IX/XIV), *AP 2458B* (Tempest V), *AP 2095* (Mosquito FB VI), Luftwaffe *Bf 109 G/K*, *Fw 190 A-8/D-9*, *Ju 88 A-4*, *He 111 H-16*, *Me 262 A-1a* (*Deutsches Museum* R4M Rüstsatz 7) data sheets.
- **Ballistics & Gun Summaries:** Anthony G. Williams, *Flying Guns – World War 2* (QuarryHS reference tables).
