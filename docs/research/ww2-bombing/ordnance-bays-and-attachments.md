# WW2 Aircraft Ordnance, Bomb Bays & External Attachments Reference

- **Date:** 2026-12-20
- **Status:** Complete (Phase-1 research on `feature/0061-ww2-bombing` base `6ebed93a`)
- **Scope:** Visual silhouettes, primary-manual dimensions, paint/banding, internal bomb bays, door mechanisms, and external rack/pylon/launcher hardware across all **27 existing** `stores.json` entries, **12 recommended new** WW2 store IDs (**39 total**), all **11 internal-bay bombers**, and all **25 bomb-capable aircraft** (all dirs with `loadouts.json`).
- **Related:** [`game/assets/stores/stores.json`](../../../game/assets/stores/stores.json), [`StoreDefinition.cs`](../../../src/IronSkies.FlightModel/Combat/StoreDefinition.cs), [`LoadoutDefinition.cs`](../../../src/IronSkies.FlightModel/Combat/LoadoutDefinition.cs), [`StoreVisual.cs`](../../../game/scripts/StoreVisual.cs), [`StoreVisual.BombBay.cs`](../../../game/scripts/StoreVisual.BombBay.cs), [`BombBayVisual.cs`](../../../game/scripts/BombBayVisual.cs), [`AircraftVisual.BombBay.cs`](../../../game/scripts/AircraftVisual.BombBay.cs), [WW2 Aircraft Armament & Payload Reference](../combat-and-armament/aircraft-payloads.md), [WW2 Aerial Bomb Explosions Research](../bomb-explosions-realism.md)

> **Count note:** As of `6ebed93a`, [`stores.json`](../../../game/assets/stores/stores.json) contains **27** store entries (5 USAAF, 6 RAF, 4 Luftwaffe, 4 rockets, 8 drop tanks) — not 26. Every existing entry is cataloged and audited below. Of the 27 aircraft directories under `game/assets/aircraft/`, **25** carry `loadouts.json`; `c47` (unarmed transport) and `p47b` (no `loadouts.json` yet) do not.

---

## 1. Current Procedural Rendering Findings (Baseline Code Audit)

Inspection of the current rendering layer exposes four visual defects that wave-3 builders should fix directly:

1. **Single flat tint across all stores ([`StoreVisual.cs`](../../../game/scripts/StoreVisual.cs#L49-L65)):** Every bomb, rocket, and drop tank shares one matte olive/grey tint (`_bodyMaterial`) plus one yellow band (`_bandMaterial`). There is no US box-fin shroud, no German *Leitwerkkranz* tail ring or *Kopfring* nose ring, no RAF flat-ended Cookie drum, no angled Tallboy spin fins, no bulbous RP-3 60 lb head, and no conformal Spitfire slipper tank fairing.
2. **Launch rails & pylons fly with released projectiles ([`StoreVisual.cs`](../../../game/scripts/StoreVisual.cs#L274-L335)):** `BuildRocket` embeds the launch rail box inside the rocket node, and `BuildTank` embeds the pylon box inside the tank node. Because `BuildPool()` calls `BuildStoreNode(_releasedDefs[i])`, fired rockets fly with rails attached and jettisoned drop tanks tumble with pylons attached. **Persistent racks, pylons, sway braces, and launch rails must be built as a separate non-released aircraft-mounted child node.**
3. **Only 4 of 11 internal-bay bombers exist in [`BombBayVisual.cs`](../../../game/scripts/BombBayVisual.cs#L34-L88):** Only `b17g`, `lancaster-b1`, `b24j`, and `halifax-b3` are defined. Moreover, `b17g` and `b24j` use Olive Drab `ExteriorColor` values instead of matching their `scheme.json` undersides (Neutral Gray and bare Aluminum, respectively).
4. **Halifax wing-cell bombs are filtered out ([`StoreVisual.BombBay.cs`](../../../game/scripts/StoreVisual.BombBay.cs#L42)):** `Math.Abs(station.PositionBody.Y) > 0.90` silently hides all 6 inner-wing bomb cells (`Y = ±1.80..±2.90 m`) on `halifax-b3`.

**Coordinate convention:** `loadouts.json` uses the body frame (`+X` forward, `+Y` starboard, `+Z` down, origin at CoG). Godot local (`AircraftVisual`, `BombBayVisual`, `StoreVisual.BodyToLocal`) maps `local = (body.Y, -body.Z, -body.X)` (`+X` starboard, `+Y` up, `-Z` forward, `+Z` aft).

---

## 2. Complete Ordnance Visual & Dimensional Catalog (39 Stores)

Dimensions are **primary-manual physical values** (metric rounded to nearest `0.01 m` / `0.001 m`, inches alongside). Where existing `stores.json` values differ materially, Section 5 audits every discrepancy and recommends preserving calibrated physics fields while adding visual-only dimensions.

### 2.1 Color Swatch Reference (PBR Albedo Targets)

| Swatch | sRGB (0–255) | Hex | Godot `Color(r,g,b)` | Linear RGB | Roughness / Metallic | Typical Use |
|---|---:|---|---:|---:|---|---|
| US Olive Drab No. 9 / ANA 613 | `(85, 83, 59)` | `#55533b` | `(0.33, 0.33, 0.23)` | `(0.091, 0.087, 0.044)` | `0.80 / 0.12` | USAAF GP/SAP/AP/M76 bodies |
| US Chemical/WP Light Grey | `(164, 169, 168)` | `#a4a9a8` | `(0.64, 0.66, 0.66)` | `(0.371, 0.397, 0.392)` | `0.72 / 0.15` | AN-M47 (early/standard), HVAR body |
| US HE Yellow Band | `(218, 178, 42)` | `#dab22a` | `(0.85, 0.70, 0.16)` | `(0.701, 0.445, 0.023)` | `0.58 / 0.05` | US GP/SAP/AP HE bands, WP band |
| US Purple Incendiary Band | `(122, 58, 134)` | `#7a3a86` | `(0.48, 0.23, 0.53)` | `(0.195, 0.042, 0.238)` | `0.62 / 0.05` | AN-M47 / AN-M76 incendiary fill |
| RAF Dark Bronze Green (BS 223/23) | `(58, 68, 48)` | `#3a4430` | `(0.23, 0.27, 0.19)` | `(0.042, 0.058, 0.030)` | `0.75 / 0.15` | Standard mid/late-war RAF bombs |
| RAF Early Buff | `(182, 154, 92)` | `#b69a5c` | `(0.71, 0.60, 0.36)` | `(0.468, 0.323, 0.107)` | `0.75 / 0.10` | Early-war (1939–41) MC/SAP/SBC |
| RAF Red HE Band | `(168, 42, 38)` | `#a82a26` | `(0.66, 0.16, 0.15)` | `(0.392, 0.023, 0.019)` | `0.58 / 0.05` | RAF live HE nose/body band |
| RAF Green Filling Band (Amatol) | `(76, 132, 68)` | `#4c8444` | `(0.30, 0.52, 0.27)` | `(0.072, 0.231, 0.058)` | `0.60 / 0.05` | Amatol/TNT explosive fill band |
| RAF Pink Special Band | `(206, 118, 132)` | `#ce7684` | `(0.81, 0.46, 0.52)` | `(0.617, 0.181, 0.231)` | `0.60 / 0.05` | Special/HC/incendiary markings |
| LW RLM 02 Grau | `(118, 118, 102)` | `#767666` | `(0.46, 0.46, 0.40)` | `(0.181, 0.181, 0.133)` | `0.74 / 0.15` | Early/mid LW bombs, bomb bays, racks |
| LW RLM 65 Hellblau | `(142, 166, 180)` | `#8ea6b4` | `(0.56, 0.65, 0.71)` | `(0.270, 0.381, 0.456)` | `0.68 / 0.15` | LW SC/PC sky-blue bodies, undersides |
| LW RLM 70 Schwarzgrün | `(55, 64, 52)` | `#374034` | `(0.22, 0.25, 0.20)` | `(0.038, 0.051, 0.034)` | `0.76 / 0.14` | Late-war SC/SD bodies |
| LW SC Yellow Tail Stripe | `(216, 176, 36)` | `#d8b024` | `(0.85, 0.69, 0.14)` | `(0.687, 0.434, 0.018)` | `0.58 / 0.05` | SC thin-wall HE (tail cone/fins) |
| LW SD Red Tail Stripe | `(176, 46, 38)` | `#b02e26` | `(0.69, 0.18, 0.15)` | `(0.434, 0.027, 0.019)` | `0.58 / 0.05` | SD thick-wall frag & AB 250-2 |
| LW PC Blue Tail Stripe | `(48, 86, 146)` | `#305692` | `(0.19, 0.34, 0.57)` | `(0.030, 0.093, 0.287)` | `0.60 / 0.08` | PC armor-piercing series |

---

### 2.2 USAAF Aerial Bombs (5 Existing + 3 New Recommended)

**Shared silhouette & hardware grammar (TM 9-1980 / OP 1664):**
- **Nose & ogive:** Tangent/secant ogive (`~1.25–1.60 D` on GP bombs, blunter hemispherical weld on AN-M47, thicker forged semi-pointed ogive on AN-M59/AN-Mk 1).
- **Box-fin shroud geometry:** Four cruciform steel vanes inside a **square open-ended sheet-steel box shroud** whose width roughly matches body diameter `D` (`~1.0–1.05 D` square outer plate), mounted via a conical taper collar and fin locking nut.
  - **Nomenclature warning (avoid mislabeling in code/docs):** In US TM 9-1980, **`M103`**, **`M115`**, **`M116`**, and **`M117`** denote **fuzes** (e.g., `AN-M103A1` nose impact/delay fuze; `M115`/`M116`/`M117` tail fuzes/adapter-boosters), **not** fin assemblies. Standard WW2 fin assemblies carry separate designations (e.g., `AN-M106A1` / `M109` / `M112` / `M113` series box fins; conical low-drag fins like the M117 bomb's `MAU-103` are post-WW2). Use `"us-box-fin"` as the visual enum name.
- **Arming vanes:** Small brass/steel spinning propeller vane projecting ahead of the nose fuze (`~0.08–0.12 m` dia) and a second circular/four-blade vane recessed inside the aft box-fin opening (driving the tail fuze arming wire).
- **Suspension lugs:** Dual top-mounted U-lugs along the spine — **14 in (`0.356 m`)** spacing for bombs `<= 1,000 lb` (`AN-M47/57/64/65/76/59`), **30 in (`0.762 m`)** spacing for `>= 1,600–2,000 lb` (`AN-M66`, `AN-Mk 1`); plus **one single opposite-side lug** at CoG (`180°` opposite) for RAF/legacy single-hook carriers.
- **Paint & markings (standardized March 1942):** Lusterless **Olive Drab No. 9 / ANA 613** overall. Standard GP/SAP/AP HE marking = **three yellow bands** (`1 in` / `25 mm` nose shoulder, `1 in` aft body/base, `1/4 in` / `6 mm` CoG stripe — late-war lots often omit the CG band). Black block stencils (`500 LB GP`, `AN-M64A1`, `TNT`, lot). Early-war yellow-painted nose cones/tail fins are rare after mid-1942.

| Store ID (Status) | Real Weight / Filler | Total Len (m / in) | Body Len (m / in) | Tail Fin Len (m) | Body Dia `D` (m / in) | Ogive Ratio (nose/`D`) | Box-Fin Span (m) | Lugs (in) | Paint & Distinctive Bands |
|---|---|---|---|---|---|---|---|---|---|
| `an-m57-250` *(existing)* | `260 lb` (`118 kg`), `129 lb` (`58.5 kg`) TNT | `1.21` (`47.8"`) | `0.86` (`~34"`) | `~0.35` | `0.277` (`10.9"`) | `~1.35` | `~0.28` sq. | `14"` | OD No. 9; 3 yellow HE bands (nose/CG/aft); black stencil; nose & tail vanes |
| `an-m64-500` *(existing)* | `512–517 lb` (`232–235 kg`), `262–267 lb` (`119–121 kg`) TNT/Amatol | `1.50` (`59.1"`) | `1.21` (`47.5"`) | `~0.29` | `0.361` (`14.2"`) | `~1.30` | `~0.36` sq. | `14"` | OD No. 9; yellow nose/aft/(CG) bands; black stencil; dual lugs |
| `an-m65-1000` *(existing)* | `997–1,025 lb` (`452–465 kg`), `530–558 lb` (`240–253 kg`) Amatol/TNT | `1.77` (`69.5"`) | `~1.35` (`~53"`) | `~0.42` | `0.478` (`18.8"`) | `~1.25` | `~0.48` sq. | `14"` | OD No. 9; yellow nose/aft/(CG) bands; prominent chunky silhouette vs 500 lb |
| `an-m66-2000` *(existing)* | `2,052 lb` (`930 kg`), `~1,060–1,097 lb` (`481–498 kg`) TNT/Comp B | `2.36` (`92.8"`) | `1.82` (`71.8"`) | `~0.53` | `0.592` (`23.3"`) | `~1.25` | `~0.59` sq. | `30"` | OD No. 9; wide yellow nose/aft bands; dual heavy `30"` lugs |
| `an-m76-500-inc` *(existing)* | `473 lb` (`215 kg`), `~251 lb` (`114 kg`) PT-1 gel | `1.55–1.60` (`61–63"`) | `1.45` (`57.0"`) | `~0.30`* | `0.360` (`14.2"`) | `~1.30` | `~0.36` sq. | `14"` | OD No. 9 or light grey; **purple incendiary band** (body/aft) + black burster stencil |
| `an-m47-100-inc` *(new)* | `~68–74 lb` (`31–34 kg`) PT-1/NP (`~131 lb` WP) | `1.14–1.22` (`45–48"`) | `1.00` (`39.5"`) | `~0.20` | `0.206` (`8.1"`) | `0.50` (hemi) | `~0.21` sq. | `14"` | Thin sheet-metal cylinder, **hemispherical welded nose**, integral box fin aligned with lug; grey-blue/OD body, **purple band** (incendiary) or **yellow band** (WP) + red/white chemical hazard stencils where applicable |
| `an-m59-1000-sap` *(new)* | `1,033–1,061 lb` (`469–481 kg`), `292–321 lb` (`133–146 kg`) Picratol/TNT | `1.79` (`70.4"`) | `1.46` (`57.3"`) | `~0.33` | `0.383` (`15.1"`) | `~1.55` | `~0.39` sq. | `14"` | Sleeker, narrower & heavier-walled than AN-M65; **no nose fuze** (solid forged pointed nose, tail fuze only); OD No. 9 + yellow HE nose/aft bands |
| `an-mk1-1600-ap` *(new)* | `1,590 lb` (`721 kg`), `209–216 lb` (`95–98 kg`) Explosive D | `2.12` (`83.5"`) | `1.77` (`69.8"`) | `~0.35` | `0.356` (`14.0"`) | `~1.95` (long AP) | `~0.36` sq. | `30"` (or `14"` mod) | Pencil-slim forged steel armor-piercing dart (**L/D ≈ 6.0!**), solid sharp ogive (no nose fuze), tail-only fuze; OD No. 9 (early Navy: semi-gloss grey) + `1"` yellow nose/base bands |

*\*AN-M76 body length `57.0"` includes the integral tail collar cone; assembled overall with fin/fuze is ~61–63".*

---

### 2.3 RAF Aerial Bombs & Pyrotechnics (6 Existing + 3 New Recommended)

**Shared silhouette & hardware grammar (AP 1535 / OP 1665):**
- **MC / SAP tail cone:** Unlike US square box shrouds, British MC and SAP bombs taper smoothly into a **hollow conical neck carrying a cylindrical open-ended drum tail** (ring shroud welded directly around four cruciform sheet-metal vanes; "short tail" Mk options cropped to clear Mosquito/fighter ground clearance).
- **HC "Cookie" blockbuster drum:** Unmistakable **thin-walled flat-ended sheet-steel boiler drum** with bolted circumferential seam bands, **no aerodynamic fins** on the 4,000 lb HC (just a short open cylindrical sheet-steel drum tail collar and short stubby domed/conical nose with 1–3 recessed fuze pockets across the nose face). The smaller **2,000 lb HC** is noticeably slimmer (`18.5"`) with a very long slotted cylindrical drum tail.
- **Tallboy 12,000 lb DP ("earthquake bomb"):** Sleek teardrop-ogive streamlined steel cigar (`L/D ≈ 6.6`), tapering to four **5°-offset angled fins** (No. 78 Mk I spin tail) producing `>300 rpm` gyroscopic spin in flight.
- **SBC (Small Bomb Container):** Not a cylinder! A **sheet-metal rectangular box container** divided into 3–4 hinged bottom-drop bays carrying sticks of 4 lb hexagonal magnesium/thermite incendiary bomblets.
- **TI 250 (Pathfinder Target Indicator):** Modified 250 lb casing with **blunter ejection nose cap**, barometric nose fuze, and long British cylindrical drum tail (`~27.2"` long), packed with 60–90 red/green/yellow pyrotechnic candles.
- **Paint & markings (AP 1535):** Early-war **Light Buff** (`1939–41`); standard mid/late-war **Dark / Middle Bronze Green** (BS 381C No. 23 / BS 223). **Red nose/shoulder band** = live HE filling / explosive hazard; **Light Brunswick Green band** = Amatol/TNT-family filling; **pink / salmon-pink** or **yellow** bands = special/incendiary/HC-marking roles (note: operational Cookies frequently carried bold white stenciling + red/green bands or factory dark-bronze-green/dull-red primer coats; TI 250 bodies carried a color band matching internal candle color — red, green, or yellow). White block stencils (`500 LB MC`, `4000 LB HC`, `12000 LB MC`, `TI 250`).

| Store ID (Status) | Real Weight / Filler | Total Len (m / in) | Body Len (m / in) | Tail Len (m) | Body Dia `D` (m / in) | Profile / Tail Style | Paint & Distinctive Bands |
|---|---|---|---|---|---|---|---|
| `uk-mc-250` *(existing)* | `245 lb` (`111 kg`), `~110 lb` (`50 kg`) Amatol/RDX (current JSON: `30 kg` GP!) | `1.41` (`55.5"`) | `~0.92` (`~36"`) | `~0.49` | `0.254` (`10.0"`) | Ogive + parallel body + Tail No. 2 drum cylinder | Dark Bronze Green; red HE nose band + green filling band; white stencil |
| `uk-mc-500` *(existing)* | `~500 lb` (`227 kg`), `~220–225 lb` (`100–102 kg`) Amatol/Minol | `1.47–1.51` (`58–59.5"`) | `~1.05` (`~41"`) | `~0.45` (short: `~0.30`) | `0.363–0.375` (`14.3–14.75"`) | Ogive + slight aft taper + cylindrical drum tail | Dark Bronze Green (early: Buff); red HE nose band + green filling band; dual US-compatible lugs on late Marks |
| `uk-mc-1000` *(existing)* | `~1,000 lb` (`454 kg`), `~450 lb` (`204 kg`) Amatol/Minol | `1.70–2.03` (`67–80"`) | `~1.22` (`~48"`) | `~0.50–0.80` | `0.432–0.448` (`17.0–17.6"`) | Similar outer profile to US 1,000 lb GP + RAF drum tail | Dark Bronze Green; red HE nose band + green filling band; single CG lug + dual U-bolts |
| `uk-sap-500` *(existing)* | `500 lb` (`227 kg`), `~70 lb` (`32 kg`) Amatol/RDX | `1.35–1.47` (`53–58"`) | `~0.98` (`~38.5"`) | `~0.40` | `0.300–0.305` (`11.8–12.0"`) | Slimmer thick-walled forged body, sharp AP nose (base fuze) | Dark Bronze Green / early Buff; red nose band + green band; white `500 LB SAP` |
| `uk-hc-4000` *(existing)* | `~3,930–4,000 lb` (`1,783–1,814 kg`), `~3,000 lb` (`1,360 kg`) Amatol/Torpex | `2.92` (`115"`) | `2.24` (`88"`) | `0.69` (drum, **no fins**) | `0.762` (`30.0"`) | **Flat/domed tin-can boiler drum**, bolted seam bands, 3 nose fuze wells, short open cylinder tail | Dark Bronze Green or dull brick-red/brown primer; red/green/pink filling bands + bold white `4000 LB HC` |
| `uk-sbc-4lb` *(existing)* | `~400 lb` (`181 kg`) loaded (`90× 4 lb` Mk IV) | `1.68` (`66.3"`) | `1.68` | *(box, no tail)* | `0.279 × 0.189` (`11.0"×7.4"` shell; `12.5"` incl. susp.) | **Rectangular sheet-metal container**, 3–4 bottom-drop doors, external suspension strip | Dark Bronze Green / weathered steel; **red/pink incendiary warning bands** + white stencil |
| `uk-hc-2000` *(new)* | `~1,723 lb` (`781 kg` Mk I), `~1,340 lb` (`608 kg`) 60/40 Amatol | `3.33` (`131"`) | `~1.95` | `~1.38` (**slotted drum**) | `0.470` (`18.5"`) | Long slender thin-walled drum (`L/D ≈ 7.1`), **slotted cylindrical sheet tail** same diameter as body | Dark Bronze Green; red HE band + green Amatol band + white `2000 LB HC` |
| `uk-tallboy-12000` *(new)* | `12,000 lb` (`5,443 kg`), `5,200 lb` (`2,359 kg`) Torpex D1 | `6.40` (`252"` / `21 ft`) | `~3.80` | `~2.60` (**4× 5° offset**) | `0.965` (`38.0"`) | Sleek teardrop forged steel dart, **four 5°-angled spin-stabilizing fins** on long tapered tail cone | Dark Green overall (some ops: raw dark machined steel body + RAF Grey-Green tail) + **red HE nose band** |
| `uk-ti-250` *(new)* | `~220 lb` (`100 kg`) filled (`60–90` candles) | `1.57–1.72` (`62–67.8"`) | `~0.98` | `0.69` (`27.2"`) | `0.305` (`12.0"`) | Blunt cylindrical marker body, barometric nose fuze, `0.30 m` (`11.7"`) wide drum tail | Dark Green / Sea Grey body; **bright candle-color band** (Red, Green, or Yellow) + white `TI 250` stencil |

---

### 2.4 Luftwaffe Aerial Bombs & Cluster Containers (4 Existing + 6 New Recommended)

**Shared silhouette & hardware grammar (TM 9-1985-2 / *Abwurfmunition*):**
- **Tapered cigar body + *Leitwerkkranz*:** Every standard German `SC`, `SD`, and `PC` bomb tapers sharply into a narrow tail cone carrying **four cruciform sheet-steel fins encircled by a distinctive tubular/channel reinforcing ring strut (*Leitwerkkranz*)** positioned forward of the trailing fin tips (`~70–85%` fin chord, ~`1.05–1.15 D` outer ring diameter). On `SC 50`/`SC 250`/`SC 500`, the tail cone is often riveted/bolted separately to the cylindrical main body with a visible circumferential flange seam.
- **Dorsal H-lug (*Aufhängeöse*):** A single forged **rectangular H-shaped lifting eye/lug** mounted at the top CoG (horizontal carriage) — zero US dual `14"` lugs! Vertical-carriage bombs (`He 111` `ESAC 250/IX`, `Ju 88` `SC 50`) additionally carry an **aft/nose suspension pin** near the rear/shoulder.
- **Lateral side fuze pocket (`El.AZ`):** Iconic German silhouette cue — a **flush rectangular/oval charging socket & fuze pocket (*Zünderbüchse*)** set into the **side flank** of the cylindrical body (often two pockets: nose-forward and mid-body for `El.AZ 25B` / `El.AZ 28` electrical impact/delay fuzes + charging cable plug), rather than a US nose spinner vane!
- **Anti-ricochet nose *Kopfring*:** Welded **triangular-section steel ring** collar encircling the nose ogive cone on `SC 250`, `SC 500`, `SC 1000`, and `SC 1800` (anti-skip / shallow-penetration brake; diameter `~0.45–0.55 D` at roughly `~0.10–0.18 m` aft of the nose tip, supported by 4 small radial gussets or solid triangular flange). `SC 50` omits the *Kopfring* on standard drops (optional *Stabo* ground-burst spike or flat plate).
- **Paint & markings (RLM / TM 9-1985-2):** Overall **RLM 65 Hellblau** (sky blue — standard on many SC/PC bombs), **RLM 02 Grau** / field-grey / khaki, or late-war **RLM 70 Schwarzgrün**. Tail-cone longitudinal or radial **classification stripes**: **Yellow = SC** (thin-walled HE blast); **Red = SD** (thick-walled frag) and **two red stripes = AB 250-2** (SD submunitions); **Dark Blue = PC** (armor-piercing); green/white auxiliary stencils (e.g., *Trialen* aluminum-boosted white/green markings, weight code `SC 250` stenciled in black/white).

| Store ID (Status) | Real Weight / Filler | Total Len (m / in) | Body Len (m / in) | Tail Len (m) | Body Dia `D` (m / in) | *Kopfring* Dia / Nose | Tail Ring (*Leitwerkkranz*) | Paint & Tail Stripes |
|---|---|---|---|---|---|---|---|---|
| `sc-50` *(existing)* | `50–55 kg` (`110–121 lb`), `~24.4–25 kg` TNT/Amatol/Trialen | `1.09–1.17` (`43–46.1"`) | `0.76` (`30.0"`) | `~0.38` | `0.203` (`8.0"`) | None (opt. *Stabo* spike) | Ring `~0.22 m` dia | RLM 02 / RLM 65 / RLM 70; **yellow tail stripes**; 1 lateral `El.AZ` pocket |
| `sc-250` *(existing)* | `250 kg` (`551 lb`), `~130–132 kg` Amatol/TNT/Trialen | `1.64` (`64.6"`) | `1.17` (`46.2"`) | `~0.47` | `0.368` (`14.5"`) | `~0.18 m` triangular ring (`~0.14 m` aft tip) | Ring `~0.38 m` dia | RLM 65 / RLM 02 / RLM 70; **yellow tail stripes**; lateral `El.AZ` pocket + H-lug |
| `sc-500` *(existing)* | `500 kg` (`1,102 lb`), `~220–260 kg` Amatol/Trialen (current JSON: `279 kg`) | `2.03` (`80.0"`) | `1.41–1.49` (`55.7–58.5"`) | `~0.55` | `0.457–0.470` (`18.0–18.5"`) | `~0.23 m` heavy welded ring | Ring `~0.47 m` dia | RLM 65 / field grey / RLM 70; **yellow tail stripes**; 1–2 lateral `El.AZ` pockets |
| `sc-1000` *(existing)* | `1,002–1,090 kg` (`2,209–2,403 lb`), `~530–620 kg` Amatol/Trialen 105 | `2.55–2.78` (`100–109"`) | `1.75–1.90` (`69–75"`) | `~0.80` | `0.648–0.660` (`25.5–26.0"`) | `~0.32 m` structural steel ring | Ring `~0.66 m` dia | RLM 65 / RLM 70; **yellow tail stripes**; fat iconic "Hermann" drum cigar; side fuze boxes |
| `sc-1800` *(new)* | `~1,800 kg` (`3,968 lb`), `~1,000–1,100 kg` Amatol/Trialen 105 | `3.50–3.76` (`137.7–147.9"`) | `2.69–2.72` (`106–107"`) | `~0.80–1.04` | `0.660` (`26.0"`) | `~0.34 m` heavy steel ring | Ring `~0.66 m` dia | Same `0.66 m` dia as SC 1000, stretched **1.0 m longer** ("Satan"); RLM 65/RLM 70 + **yellow tail stripes** |
| `sd-50` *(new)* | `~50 kg` (`110 lb`), `~16 kg` TNT/Amatol (thick wall) | `1.09` (`43.0"`) | `~0.72` | `~0.37` | `0.203` (`8.0"`) | Pointed thick steel nose (no *Kopfring*) | Ring `~0.22 m` dia | Field grey / olive / RLM 02; **red tail stripes**; side fuze pocket |
| `sd-250` *(new)* | `~250 kg` (`551 lb`), `~79 kg` TNT/Amatol (thick wall) | `1.65` (`65.0"`) | `~1.15` | `~0.50` | `0.368` (`14.5"`) | Heavy forged nose (no *Kopfring*) | Ring `~0.38 m` dia | Field grey / dark grey / khaki; **red tail stripes**; thick-wall frag body |
| `pc-500` *(new)* | `~500 kg` (`1,102 lb`), `~85–115 kg` Amatol/TNT (AP wall) | `1.73` (`E`) / `2.01` (`L`) (`68.2"` / `78.8"`) | `~1.25–1.50` | `~0.48` | `0.381–0.406` (`15.0–15.6"`) | Solid blunt/hardened AP nose (base fuze only) | Ring `~0.40 m` dia | Field grey or aluminum tail; **dark blue tail stripe** |
| `pc-1000` *(new)* | `~1,000 kg` (`2,205 lb`), `~160 kg` TNT/Trialen ("Esau" AP) | `2.17` (`85.5"`) | `~1.58` | `~0.59` | `0.503` (`19.8"`) | Massive forged solid AP nose | Ring `~0.52 m` dia | **RLM 65 sky blue** body, bare/aluminum tail, **dark blue tail stripe** |
| `ab-250` *(new)* | `~250 kg` cluster (`AB 250-2`: `144× SD 2` or `224× SD 1`) | `1.62–1.73` (`63.7–68.0"`) | `~1.28` | `~0.40` | `0.373–0.380` (`14.7–15.0"`) | Blunt rounded nose; **axial clamshell seam** & hinge bands | Ring `~0.38 m` dia | Khaki / dark grey; **two red tail stripes** (`AB 250-2` SD payload); hinged canister body |

---

### 2.5 Rockets (4 Existing)

| Store ID | Total Len (m / in) | Body / Motor Dia (m / in) | Warhead Dia & Profile | Tail Fin Span & Geometry | Paint & Identification Bands |
|---|---|---|---|---|---|
| `rp3-60` | `1.40` (`55"`) | `0.083` (`3.25"` cordite motor tube) | **`0.152 m` (`6.0"`) bulbous ogive-cylinder 60 lb head** (`~0.53 m` long) — nearly **2× motor dia!** | `~0.336 m` (`13.2"`) full fin-plate assembly span (`4` rectangular sheet fins `0.10×0.13 m` screwed to aft nozzle collar) | **Dark Green / OD** motor tube; **Black / dark grey** 60 lb warhead with **red/white/yellow** filling rings & white stencils |
| `hvar-5in` | `1.73` (`68"`) | `0.127` (`5.0"` constant tube) | **`0.127 m` (`5.0"`) flush constant-diameter** blunt/rounded-ogive flat-tipped nose (nose fuze plug) | **`0.397 m` (`15.625"`)** span; 4 large swept-back trapezoidal sheet fins flush near aft venturi collar | Semi-gloss **grey** or **Olive Drab** overall; **yellow HE nose band** / red markings (blue nose = inert practice — avoid blue on live loadouts!), black stencils |
| `r4m-orkan` | `0.812` (`32.0"`) | `0.055` (`2.17"` constant steel tube) | `0.055 m` blunt-rounded ogive thin-wall *Minenkopf* (no step) | **8 spring-loaded folding fins** (`~0.16–0.20 m` deployed span; tucked flush in tube/rack prior to firing!) | Dark olive green or dark phosphated steel / bare gunmetal (late-war austere finish), sparse white batch stencil |
| `wgr-21` | `1.25` (`49.2"`) | `0.210` (`8.27"` mortar shell) | `0.210 m` cylindrical heavy shell, rounded ogive nose (`~0.35 m`), slightly boat-tailed base with 22 angled exhaust vents | **Finless spin-stabilized** in free flight (base venturi ring only); carried inside **`0.215 m+` ID open tubular steel launcher** (`~1.30–1.35 m` long, `0.24 m` OD with cradle rings) | Shell: **RLM 02 / RLM 66 dark grey** or olive-brown; **Launcher tube:** aircraft underside color (**RLM 65/76**) or **RLM 66** |

---

### 2.6 Drop Tanks (8 Existing)

| Store ID | Capacity (L / gal) | Real Length (m / in) | Real Max Dia / Width (m / in) | Authentic Shape & Construction | Seam Ribs, Caps & Paint |
|---|---|---|---|---|---|
| `tank-75us` | `284 L` (`75 US gal`) | `1.89` (`74.4"`) | `0.61` (`24.0"`) | Classic **bullet/teardrop** spun/welded aluminum tank (Lockheed/P-39 origin, P-51/P-47) | Prominent horizontal **circumferential weld flange seam**, dorsal filler cap + sway-brace pad; **bare natural aluminum** (or OD/Neutral Gray early ETO) |
| `tank-108us` | `409 L` (`108 US gal`) | `2.54` (`100.0"`) | `0.53–0.56` (`21–22"`) | **3-piece cigar** laminated kraft-paper tank (British Atlas Lace Paper, ETO P-47/P-51) | **Two raised hoop clamping bands** joining nose/center/tail cones, vertical seam tape, steel cradle straps; **matte silver-lacquer or light grey/tan impregnated paper** (weathered dull) |
| `tank-150us` | `568 L` (`150 US gal`) | `~3.20–3.40` (`~126–134"`) | `~0.58–0.61` (`~23–24"`) | Long streamlined **metal cigar/teardrop** (P-38 inner wing / ferry tank) | Multiple vertical circumferential weld ribs + flush filler neck + belly drain boss; **natural aluminum** / matte silver lacquer |
| `tank-45imp` | `205 L` (`45 imp gal`) | `2.13` (`84.0"`) | `~0.38–0.42` (`15–16.5"`) | **Hawker streamlined metal cylinder** with rounded ogive nose & tapered tail cone (Typhoon/Tempest/Mosquito) | Raised center strap bands, ventral seam flange, front fairing collar; **Medium Sea Grey** (underside match) or dark bronze/aluminum |
| `tank-90imp` | `409 L` (`90 imp gal`) | `2.54` (`100.0"`) | `0.53–0.56` (`21–22"`) | Same physical capacity & shell as `tank-108us` (British 90 imp gal = 108 US gal paper/metal Hawker tank) | Two raised clamping rings + steel sling straps; **silver lacquer / Medium Sea Grey** |
| `tank-300l-lw` | `300 L` (`79 US gal`) | `~2.15–2.60` (`85–102"`) | `~0.52–0.56` (`20.5–22"`) | Luftwaffe **standard *Abwurfbehälter*** — cigar/teardrop pressed-steel or late-war plywood, welded **horizontal midline flange** | Distinct **flat pinched horizontal seam lip** running nose-to-tail + 2 transverse press-ring bands + forward sway pads; **RLM 65 / RLM 76** or weathered bare alloy/grey-green |
| `tank-30imp-slipper` | `136 L` (`30 imp gal`) | `~1.85` (`~73"`) | `~0.42 W × 0.24 H` (flat-top D-section) | **Conformal Spitfire belly "slipper" tank** — flat/concave upper face hugging the fuselage belly skin directly, tapered boat-tail & blunt leading scoop | Zero exposed pylon gap! Quick-release ventral hook slot + riveted belly flange rim; **Medium Sea Grey** underside match |
| `tank-90imp-slipper` | `409 L` (`90 imp gal`) | `~2.15–2.30` (`~85–90"`) | `~0.64 W × 0.34 H` (broad D-section) | Larger **conformal Spitfire belly "slipper" tank** (long-range Escort/Mk IX/XIV), wraps tightly across center wing fillet | Zero exposed pylon gap! Flared trailing fairing + wide recessed jacking/hook strap; **Medium Sea Grey** underside match |

---

## 3. Bomb Bay Layout & Door Mechanism Matrix (All 11 Internal-Bay Bombers)

Colors list **both** exact `art/aircraft/<id>/scheme.json` exterior underside RGB (so doors blend seamlessly with the fuselage!) and historically accurate interior finish. Note the two existing `BombBayVisual.cs` mismatches on `b17g` and `b24j`.

| Aircraft | In `BombBayVisual.cs`? | Door Style (Target Enum) | Interior Color (sRGB / Godot / Lin) | Exterior Door Color (`scheme.json` Match) | Approx. Bay Bounds (Godot Local `Z_fwd..Z_aft`, `±HW`, `Y_bot..Y_top`) | Shackle / Rail Arrangement & Bomb Orientation | Special Structural Features / Code Notes |
|---|---|---|---|---|---|---|---|
| **`b17g`** | Yes *(color fix needed)* | `Clamshell` (2 hinged leaves) | Bare aluminum `#b2b8ba` `(0.70,0.72,0.73)` lin `(0.445,0.479,0.491)` + zinc-chromate ribs `#c2b242` | **`neutral_gray` `#707068`** Godot `(0.44,0.44,0.41)` *(fix! currently OD `(0.24,0.27,0.20)`)* | `Z: -1.55..+2.55`, `HW: 0.72`, `Y: -2.18..-0.60` (~`4.1 m` bay) | **Horizontal, nose-forward.** Narrow central truss catwalk (`~0.18 m`); **2 vertical columns** of shackles flanking catwalk (up to 6 tiers high on 500 lb) | Wing-spar bulkhead divides radio room aft; oxygen/control cables along sidewalls; existing `loadouts.json` fits `Z: -1.20..+1.55` |
| **`b24j`** | Yes *(color fix needed)* | **`RollUp`** (corrugated tambour curtains retracting upward along curved side tracks) | Bare aluminum `#b2b8ba` `(0.70,0.72,0.73)` + zinc-chromate yellow structural frames | **`aluminum` `#bfc5c8`** Godot `(0.75,0.77,0.78)` *(fix! currently OD `(0.26,0.28,0.21)`)* | `Z: -0.65..+3.80`, `HW: 0.84`, `Y: -1.78..-0.38` (~`4.45 m` dual bays) | **Horizontal, nose-forward.** **Fore + aft bay compartments** split by central bulkhead; `9 in` (`0.23 m`) keel catwalk splitting port/starboard racks | Distinct **corrugated rib slats** on roll-up doors (horizontal flutes spaced `~0.05–0.08 m`); existing `loadouts.json` `X: -3.1..+0.15` (`Z: -0.15..+3.10`) |
| **`lancaster-b1`** | Yes | `Clamshell` (2 long leaves, slight bottom curve) | **Night matte black** `#1e1f21` `(0.12,0.12,0.13)` lin `(0.013,0.014,0.015)` + Grey-Green upper frame `#6a806c` *(upgrade from current grey-green flat wall)* | **`night` `#1b1c1e`** Godot `(0.11,0.11,0.12)` *(matches)* | `Z: -3.15..+3.55`, `HW: 0.68`, `Y: -1.42..-0.18` *(real `33 ft` = `10.06 m`! Check hull fit)* | **Horizontal, nose-forward.** **Single unobstructed bay** — **NO center catwalk**! Strong overhead centerline beam for `4,000 lb` Cookie flanked by 2–3 columns of `500/1000 lb` or SBC | **Tallboy note:** Real `B.I (Special)` required **bulged fairing doors** + removal of dorsal/ventral gear & deepened aperture to clear the `38 in` × `21 ft` Tallboy |
| **`halifax-b3`** | Yes *(add wing cells!)* | **`Clamshell` + `WingCells`** (fuselage bay + **6 individual hinged wing-cell doors**, 3 per inner wing!) | Night matte black `#1e1f21` lower walls/doors + RAF Grey-Green `#6a806c` upper spar framing | **`night` `#1b1c1d`** Godot `(0.11,0.11,0.11)` *(matches)* | Fuselage `Z: -3.30..+3.50`, `HW: 0.68` (`22 ft` = `6.7 m`); **Wing cells:** `X: ±1.80, ±2.35, ±2.90`, `Z: -0.20`, `Y: -0.80` | **Horizontal, nose-forward.** Center bay takes `Cookie` on centerline or 2 columns of `500/1000 lb`; **6 inner-wing cells** each carry 1× `500 lb` MC inside narrow chordwise door traps | **Bug fix needed:** [`StoreVisual.BombBay.cs`](../../../game/scripts/StoreVisual.BombBay.cs#L42) drops `\|Y\| > 0.90`, hiding all 6 wing bombs! Add 6 small wing-cell hinged door pairs |
| **`b25j`** | **Missing** | `Clamshell` (2 hinged mid-fuselage doors) | Aluminum lacquer `#a8adac` `(0.66,0.68,0.67)` (late block: ANA 611 `#607248`) | **`medium_sea_grey` `#969b96`** Godot `(0.59,0.61,0.59)` *(RAF Mitchell III scheme)* | Derive from `loadouts.json` `X: -1.2..+1.2`, `Y: ±0.60`, `Z: 1.40` -> Godot `Z: -1.75..+1.75`, `HW: ~0.78`, `Y: -1.75..-0.75` | **Horizontal, nose-forward.** Overhead transverse racks/trapeze rails under mid-wing spar (`2` columns × `3` tiers for `500 lb`, or centerline for `3× 1000 lb`) | Crawlway tunnel passes **over** bay ceiling beneath center wing box; no open lower catwalk |
| **`b26b`** | **Missing** | `Clamshell` (tandem fore + aft hinged door pairs) | Aluminum lacquer `#a8adac` `(0.66,0.68,0.67)` lin `(0.392,0.418,0.413)` + zinc-chromate corners | **`neutral_gray` `#707068`** Godot `(0.44,0.44,0.41)` | `loadouts.json` `X: -1.2..+1.2`, `Y: ±0.80`, `Z: 1.50` -> Godot `Z: -1.85..+1.85`, `HW: ~0.95`, `Y: -1.85..-0.70` | **Horizontal, nose-forward.** Deep fuselage **fore + aft bay wells** separated by structural bulkhead; vertical columns along outer walls (or centerline for `2× 2000 lb`) | Aft bay historically often converted to auxiliary fuel cell; doors meet cleanly along deep rounded belly |
| **`he111-h16`** | **Missing** | **`VerticalCells`** (multiple hinged lower trap doors opening per cell block) | **RLM 02 Grau** `#767666` `(0.46,0.46,0.40)` lin `(0.181,0.181,0.133)` | **`rlm22` `#1a1c1e`** Godot `(0.10,0.11,0.12)` *(KG 53 night scheme!)* | `loadouts.json` `X: -1.35..+1.35`, `Y: ±0.50`, `Z: 1.25` -> Godot `Z: -1.65..+1.65`, `HW: ~0.72`, `Y: -1.65..-0.40` | **VERTICAL, NOSE-UP (`+90°` pitch!)** **8-cell `ESAC 250/IX`** magazine in **two 4-cell blocks** (4 port, 4 starboard; each cell holds 1× `SC 250` nose-up or 4× `SC 50` = 32× total) | **Critical orientation cue:** Bombs hang **vertically nose-up** inside ribbed tubular sleeves and **tumble nose-first after exit**! Plus **external ventral `PVC 1006`** mounts for `SC 1000 / SC 500` |
| **`ju88-a4`** | **Missing** | **`VerticalCells`** (small hinged forward + aft belly doors) | **RLM 02 Grau** `#767666` `(0.46,0.46,0.40)` lin `(0.181,0.181,0.133)` | **`rlm65` `#8ea6b4`** Godot `(0.56,0.65,0.71)` | `loadouts.json` `X: -0.3..+0.5`, `Y: ±0.50`, `Z: 1.20` -> Godot `Z: -0.95..+0.75`, `HW: ~0.68`, `Y: -1.45..-0.40` | **Horizontal/semi-vertical (`SC 50` bays):** Forward bay (`10× SC 50`) + aft bay (`18× SC 50`, up to `28×` total; Iron Skies loads 4× `SC 50` sample) | **Plus 4 underwing `PVC 1006` pylons** (`SC 250/500/1000`) **plus underwing slatted/perforated dive brakes** outboard of engine nacelles (pivoting flat frames!) |
| **`a20g`** | **Missing** | `Clamshell` (2 hinged mid-fuselage doors) | Bare aluminum `#b2b8ba` `(0.70,0.72,0.73)` + zinc-chromate yellow/green ribs | **`neutral_gray` `#707068`** Godot `(0.44,0.44,0.41)` | `loadouts.json` `X: -0.4..+0.8`, `Y: ±0.55`, `Z: 1.25` -> Godot `Z: -1.45..+1.05`, `HW: ~0.72`, `Y: -1.55..-0.65` | **Horizontal, nose-forward.** Compact mid-fuselage bay directly under wing carry-through box (`2× 2` layout for `4× 500 lb` GP) | **Plus 4 external wing racks** (`Y = ±3.1, ±3.8 m`) for `an-m57-250` on `4x500lb+4x250lb` |
| **`mosquito-fb6`** | **Missing** | `Clamshell` (2 short wooden belly doors aft of 20 mm cannon troughs) | **RAF Cockpit Grey-Green** `#6a806c` `(0.42,0.50,0.42)` lin `(0.144,0.216,0.150)` | **`underside` `#9b9f9f`** Godot `(0.61,0.62,0.62)` | `loadouts.json` `X: -1.12`, `Y: ±0.26`, `Z: 0.73` -> Godot `Z: +0.35..+1.85`, `HW: ~0.46`, `Y: -0.92..-0.35` | **Horizontal, nose-forward.** Side-by-side pair of `500 lb MC/SAP` (cropped short tails to clear aft bulkhead!) mounted on wooden/steel beam carriers | Four protruding **20 mm Hispano blast troughs** sit immediately **forward** of the bay doors; wing racks carry `2× 500 lb` or `45 gal` tanks or `8× RP-3` |
| **`ju52-3m`** | **Missing** | **`VerticalCells`** (internal cabin drop chutes/doors, corrugated skin) | **RLM 02 Grau** `#767666` `(0.46,0.46,0.40)` (corrugated cabin frame) | **`rlm65` `#8ea6b4`** Godot `(0.56,0.65,0.71)` | `loadouts.json` `X: -1.4..+1.4`, `Y: ±0.55`, `Z: 1.25` -> Godot `Z: -1.80..+1.80`, `HW: ~0.72`, `Y: -1.55..-0.40` | **Vertical `DSAC`/auxiliary drop cells (`g4e`/`g7e`):** 10× `SC 50` hung **nose-up/vertically** in two longitudinal rows through belly hatch slots | Auxiliary bomber fit only (transport baseline); corrugated Junkers sheet-metal door skins |

> **Geometry note on `BombBayVisual` bounds:** Before adding the 7 missing bombers to `BombBayVisual.Specs`, sample each `.glb` belly hull height in Blender/Godot so `BottomY` cuts cleanly through `ExteriorSkin` without exposing floating floor strips (exactly matching how the existing 4 specs were calibrated).

---

## 4. External Rack, Pylon & Launcher Hardware Matrix (All 25 Bomb-Capable Aircraft)

All 25 aircraft possessing `game/assets/aircraft/<id>/loadouts.json` are mapped below. (`c47` is unarmed; `p47b` currently lacks a `loadouts.json`.)

### 4.1 Hardware Persistence Rule (Stays Mounted vs Jettisons)

| Hardware Type | Post-Release State | Visual Detail & Dimensions (for Procedural Mesh) |
|---|---|---|
| **`ETC 500/IXb`, `ETC 501`, `ETC 503`, `ETC 504`** (Luftwaffe pylons) | **PERSISTS** on aircraft | Streamlined steel/dural fairing (`~0.55–0.75 m L × 0.14–0.20 m W × 0.12–0.18 m H`), tapered fore/aft cone, 4 angled screw-down **sway braces (*Pendelstützen*)**, central locking crutch jaws; painted underside color or RLM 02/66 |
| **`ER 4`** 4-bomb adapter (`bf109-g6`) | **PERSISTS** on `ETC 500/501` | Trapeze/wedge sheet-metal cradle frame (`~0.65 m L × 0.56 m W`) branching downward into 4 side-by-side/tandem small `ETC 50` cradles |
| **`Wikingerschiff`** nose racks (`me262-a1a`) | **PERSISTS** on nose flanks | Paired slim streamlined dorsal/under-nose bomber fairings (`~0.60 m L × 0.12 m W`) flanking nose gear well on `A-2a` *Sturmvogel* fit |
| **`PVC 1006`** heavy streamlined pylons (`ju88-a4`, `he111-h16`) | **PERSISTS** on wing/belly | Heavy wide faired beam rack (`~0.95–1.20 m L × 0.22–0.28 m W × 0.18–0.24 m H`) with stout twin sway arms and electrical release junction plug |
| **US `Type B-7` / `B-10` / `B-5` shackles & teardrop pylons** (`p47d-25`, `p51d-25`, `p38j`, `a20g`) | **PERSISTS** on aircraft | **Teardrop aluminum/OD fairing pylon** (`~0.65–0.90 m L × 0.14–0.18 m W × 0.15–0.28 m H` — deeper on P-47/P-38), exposed **B-7/B-10 dual hook cavity** (`14"` spacing), pair of **angled sway-brace pads** with threaded leveling bolts. *(Terminology note: **Type B-5 / B-7 / B-10** are actual USAAF bomb **shackles**; **"Type D-3"** in USAAF manuals primarily designates the circular navigation computer or instrument gauges, though colloquial references sometimes conflate pylon fairing assemblies — label meshes by aircraft pylon + `B-7`/`B-10` shackle!)* |
| **RAF Universal / Light Series Bomb Carriers** (`spitfire-mk9/14`, `typhoon-1b`, `tempest-v`, `mosquito-fb6`) | **PERSISTS** on aircraft | Slim sculpted streamlined fairing (`~0.60–0.85 m L × 0.12–0.16 m W × 0.14–0.20 m H`), single-hook recessed bomb beam + U-shaped twin sway crutches; painted underside Medium Sea Grey |
| **Spitfire conformal belly slipper fairing** (`spitfire-mk9/14`) | **Minimal fixed flush hook** (`slipper` tank drops clean!) | Only recessed quick-release ventral lug plate & fuel-line spigot remain on the belly skin; **no tall protruding pylon** |
| **`RP-3` Mk III steel launch rails** (`typhoon-1b`, `tempest-v`, `mosquito-fb6`) | **PERSISTS** after launch | Pair of **twin-chord steel I-beam/U-channel rails** (`~1.25–1.35 m L × 0.055 m W`), front & rear **tear-shaped strut fairings** attaching to wing lower skin, braided firing pigtail wire hanging loose after launch; painted dark steel / Medium Sea Grey |
| **`HVAR` zero-length mounting stubs** (`p51d-25`, `p47d-25`, `p38j`) | **PERSISTS** after launch | Compact pair of **fore/aft cast-steel keyhole stub posts** (`~0.09–0.12 m` tall, `~0.04 m` wide, spaced `~0.38 m` apart — **NOT a long rail!**) protruding from wing skin; P-38 late-war option also used tiered **"Christmas-tree"** streamlined multi-stub frames |
| **`WGr 21` (`BR 21`) tubular mortar launcher** (`bf109-g6`, `fw190-a8`, `bf110-g4`) | **Jettisonable after firing!** *(struts/mounts persist)* | Open-ended **rolled steel tube** (`~1.30–1.35 m L`, `~0.24 m` OD), two internal guide rails, **twin V-strut cradle brackets** mounting to wing lower skin. Historically designed to **jettison in flight** post-firing to cut severe drag (mount stubs remain on wing) |
| **`R4M` wooden underwing comb racks** (`me262-a1a`) | **PERSISTS** (expendable plywood rail/comb remains attached until ground rearm/emergency drop) | Sleek open **plywood slotted rack board** (`~0.85 m W × 0.70 m L` per wing), **12 slotted U-troughs/comb teeth** holding 12 parallel rockets tightly nose-forward (`3×4` grid modeled in `me262-a1a/loadouts.json`, historically single 12-abreast row!) |

### 4.2 Complete Per-Aircraft External Attachment Matrix (25 Aircraft)

| Aircraft | External Stations (`loadouts.json`) | Rack / Pylon / Launcher Hardware | Persistent After Release? | Notes |
|---|---|---|---|---|
| `spitfire-mk9` | Centerline (`500 lb`, `45/90` tank), wings `Y = ±1.8` (`250 lb`) | Centerline RAF Universal Carrier (or flush slipper hook); wing Light Series Carriers | Pylons persist; slipper tank drops flush | Replace tall tank pylon when `tank-90imp-slipper` selected |
| `spitfire-mk14` | Same as `mk9` (`X = 0.30..0.40`) | Same as `mk9` | Pylons persist; slipper hook flush | XIVe wing racks |
| `typhoon-1b` | Wing `Y = ±2.2` (bombs/tanks) or `±1.8..±3.6` (`8× RP-3`) | RAF Universal Carriers; **8× RP-3 Mk III steel rails** | Yes (both carriers & Mk III rails) | Classic "Bomphoon" / "Tiffy" rocket rail array |
| `tempest-v` | Wing `Y = ±1.95` (bombs/tanks) or `±2.8..±4.3` (`8× RP-3`) | Hawker Series 2 streamlined wing pylons; **8× RP-3 Mk III rails** | Yes | Noticeable inboard Hawker pylon fairing |
| `p51d-25` | Wing `Y = ±1.95` (bombs/tanks) or `±2.1..±3.3` (`6× HVAR`) | US teardrop wing pylons w/ **`Type B-7`/`B-10`** shackles; **6× HVAR zero-length stubs** | Yes | `75 gal` metal teardrop or `108 gal` paper cigar |
| `p47d-25` | Wing `Y = ±2.0`, CL `Y = 0` (`500/1000 lb`, `108 gal`), `10× HVAR` | US deep wing pylons + belly sway shackle (**`Type B-7`/`B-5`**); **10× HVAR zero-length stubs** | Yes | Deep swept-forward pylon contour clears belly duct |
| `p38j` | Inner wing `Y = ±3.15` (bombs/`150 gal`), `10× HVAR` `Y = ±3.4..±5.4` | Lockheed streamlined inner-wing pylons w/ **`Type B-10`** shackles; **10× HVAR stubs** / Christmas-tree frames | Yes | Heavy `150 gal` metal tanks flank central nacelle |
| `mosquito-fb6` | Wing `Y = ±3.76` (`500 lb`/`45 gal`) or `±3.3..±4.8` (`8× RP-3`) | RAF wing bomb carriers; **8× RP-3 Mk III rails** | Yes | Plus internal aft bay (Section 3) |
| `a20g` | Outer wing `Y = ±3.1, ±3.8` (`4× an-m57-250`) | US light underwing racks w/ `Type B-7` shackles & sway pads | Yes | Plus internal mid-fuselage bay (Section 3) |
| `bf109-g6` | CL (`300 L`, `SC 250`, `4× SC 50`), wing `Y = ±2.15` (`2× WGr 21`) | CL **`ETC 500/IXb`** (+ **`ER 4`** for `4× SC 50`); **2× `BR 21` mortar tubes** | `ETC`/`ER 4` persist; **`BR 21` tubes jettisonable** | Iconic offset-strut centerline rack |
| `bf109-k4` | CL (`300 L`, `SC 250`, `SC 500`) | CL **`ETC 500/IXb`** / `ETC 501` fairing & sway arms | Yes | Jabo belly fit |
| `fw190-a8` | CL (`300 L`, `SC 250`, `SC 500`), wing `Y = ±2.45` (`2× WGr 21`) | CL **`ETC 501`** (deep ventral fairing); **2× `BR 21` tubes** | `ETC 501` persists; **`BR 21` jettisonable** | Flush contoured `ETC 501` belly cradle |
| `fw190-d9` | CL (`300 L`, `SC 250`, `SC 500`) | CL **`ETC 503`** (wet-plumbed late rack) | Yes | Taller undercarriage/bay clearance (`Z = 1.35..1.40`) |
| `bf110-g4` | Fuselage `Y = ±0.45..0.50` (`SC 250/500`), wing `±3.5` (`300 L`) / `±3.4, ±4.0` (`4× WGr 21`) | Belly **`ETC 500`**, wing **`ETC 503`** (tanks), **4× `BR 21` tubes** | `ETC` persist; **`BR 21` jettisonable** | Paired twin-boom anti-bomber rocket tubes |
| `me262-a1a` | Nose `Y = ±0.35` (`2× SC 250`), wing `Y = ±2.6..±3.5` (`24× R4M`) | Nose **`Wikingerschiff`** racks; **2× wooden `R4M` comb racks** | Yes (both persist until dropped/rearmed) | Note: `loadouts.json` places 24 R4M in `3×4` rows/wing; real rack was 12-abreast comb |
| `ar234-b2` | Belly `Y = 0` (`SC 500`/`SC 1000`), nacelles `Y = ±2.0` (`2× SC 500`) | CL **`ETC 504`** heavy rack; nacelle **`ETC 503`** pylons | Yes | Max external `1,500 kg` (3× `SC 500`) |
| `he111-h16` | Ventral `Y = ±0.45..0.55` (`2× SC 1000`, `1× SC 1000 + 1× SC 500`) | Dual external ventral **`PVC 1006`** streamlined racks (note: `payloads.md` cites `ETC 2000`, He 111 H also fitted `PVC 1006`) | Yes | Plus internal 8-cell vertical `ESAC 250/IX` |
| `ju88-a4` | Inner wing `Y = ±2.5` (`2× SC 250/500/1000`) | **4× underwing `PVC 1006`** heavy pylons (inner pair populated in JSON) | Yes | Plus internal `SC 50` bays + **slatted underwing dive brakes** |
| `b17g` | Internal bay only in `loadouts.json` | *(Historical external wing racks existed for 2× 2,000 lb; unused in repo)* | — | See Section 3 |
| `b24j` | Internal bay only | *(Davis-wing external racks omitted historically due to drag)* | — | See Section 3 |
| `b25j` | Internal bay only | *(No external wing racks in repo loadouts)* | — | See Section 3 |
| `b26b` | Internal bay only | *(No external wing racks in repo loadouts)* | — | See Section 3 |
| `lancaster-b1` | Internal bay only | *(Centerline Cookie beam / Tallboy slings inside bay)* | — | See Section 3 |
| `halifax-b3` | Internal fuselage + 6 wing cells | *(All stations `internal: true`)* | — | See Section 3 (`\|Y\| > 0.90` bug!) |
| `ju52-3m` | Internal bay only (`10× SC 50`) | *(Auxiliary vertical cabin drop cells)* | — | See Section 3 |

---

## 5. `stores.json` Audit & Non-Breaking Migration Strategy

Comparison of all **27 existing entries** in [`game/assets/stores/stores.json`](../../../game/assets/stores/stores.json) against primary manuals (TM 9-1980, OP 1664/1665, AP 1535, TM 9-1985-2) and geometric volume checks ($\text{max ellipsoid vol} = \frac{\pi}{6} L D^2$ for drop tanks):

| Store ID | Current `stores.json` (`L × D`, `exp/fuel`, `refA`) | Primary Manual Value | Discrepancy Flag & Severity |
|---|---|---|---|
| `an-m64-500` | `0.93 × 0.356 m`, `68.0 kg` TNT (30%) | **`1.50 × 0.361 m` overall** (`1.21 m` body), **`119–121 kg` TNT** (52%) | **HIGH:** `L/D = 2.61` stubby keg (missing tail+full nose length); filler ~43% low vs TM 9-1980 |
| `an-m65-1000` | `1.07 × 0.394 m`, `136.0 kg` TNT (30%) | **`1.77 × 0.478 m` overall** (`18.8"` dia!), **`240–253 kg` TNT** (53%) | **HIGH:** Diameter `3.3"` too narrow, `0.70 m` too short; filler ~45% low vs TM 9-1980 |
| `uk-mc-500` | `0.91 × 0.356 m`, `102.0 kg` Amatol | **`1.47–1.51 × 0.363–0.375 m` overall** | **HIGH:** `L` is ~body-only (`L/D = 2.56`), visually stubby without drum tail |
| `uk-mc-1000` | `1.07 × 0.394 m`, `204.0 kg` Amatol | **`1.70–2.03 × 0.432–0.448 m` overall** | **HIGH:** `0.63 m+` too short, `~0.04–0.05 m` too narrow |
| `uk-hc-4000` | `2.00 × 0.940 m`, `1,360 kg` Amatol | **`2.92 × 0.762 m` overall** (`2.24 m` body, `30"` dia!) | **HIGH:** `0.94 m` (`37"`) confuses 4,000 lb HC with 8,000 lb HC / Tallboy (`38"`), making Cookie look too squat |
| `uk-mc-250` | `1.37 × 0.261 m`, `30.0 kg` Amatol (27%) | `1.41 × 0.254 m` overall, **`~50 kg`** MC fill (current `30 kg` = older 250 lb GP) | **MEDIUM:** Visual size OK; filler closer to GP than MC |
| `uk-sap-500` | `1.24 × 0.305 m`, `32.0 kg` Amatol | `1.35–1.47 × 0.300–0.305 m` overall | **LOW:** Body length matches closely; add `~0.15 m` for tail |
| `uk-sbc-4lb` | `1.45 × 0.360 m` (treated as cylinder) | **`1.68 × 0.279 × 0.189 m` rectangular box** | **MEDIUM:** Procedural mesh must render a box container, not a round bomb |
| `sc-50` | `0.65 × 0.200 m`, `25.0 kg` filler | **`1.09–1.17 × 0.203 m` overall** (`0.76 m` body) | **HIGH:** Missing `~0.44 m` tail assembly visually |
| `sc-500` | `2.00 × 0.470 m`, `279.0 kg` filler | `2.03 × 0.457–0.470 m`, **`~220–260 kg`** typical Amatol/Trialen | **LOW:** Dimensions accurate; filler slightly high (verify Trialen mark) |
| `an-m76-500-inc` | `1.50 × 0.356 m`, `82.0 kg` PT-1 | `1.55–1.60 × 0.360 m`, **`~114 kg`** (`251 lb`) PT-1 gel | **MEDIUM:** Dimensions close; fill mass ~28% low vs TM 9-1980 |
| `tank-75us` | `1.20 × 0.300 m` (max ellipsoid **`57 L`!**) | **`1.89 × 0.61 m`** (`284 L` cap, holds fuel cleanly) | **HIGH:** Current mesh holds only **20%** of stated fuel volume! |
| `tank-108us` | `1.40 × 0.330 m` (max ellipsoid **`80 L`!**) | **`2.54 × 0.53–0.56 m`** (`409 L` cap) | **HIGH:** Current mesh holds only **20%** of stated fuel volume! |
| `tank-150us` | `1.70 × 0.400 m` (max ellipsoid **`142 L`!**) | **`~3.30 × 0.58 m`** (`568 L` cap) | **HIGH:** Current mesh holds only **25%** of stated fuel volume! |
| `tank-45imp` | `1.10 × 0.280 m` (max ellipsoid **`45 L`!**) | **`2.13 × 0.40–0.42 m`** (`205 L` cap) | **HIGH:** Current mesh holds only **22%** of stated fuel volume! |
| `tank-90imp` | `1.40 × 0.330 m` (max ellipsoid **`80 L`!**) | **`2.54 × 0.53–0.56 m`** (`409 L` cap) | **HIGH:** Identical shell to `tank-108us`; holds only **20%** |
| `tank-30imp-slipper` | `1.50 × 0.360 m` (ellipsoid `102 L`) | `~1.85 × 0.42 W × 0.24 H` conformal D-section (`136 L`) | **MEDIUM:** Slightly short & should not render circular |
| `tank-90imp-slipper` | `2.00 × 0.560 m` (ellipsoid `328 L`) | `~2.25 × 0.64 W × 0.34 H` conformal D-section (`409 L`) | **MEDIUM:** Slightly short & must hug fuselage flat-topped |
| `rp3-60` | `1.40 × 0.083 m`, `refA = 0.0500 m²` | Motor `0.083 m`, **warhead `0.152 m` (`6.0"`)**, fin span `0.336 m` | **MEDIUM:** `refA` intentionally tuned for Δv (keep!); **visual warhead needs `0.152 m` step!** |
| **Clean / Accurate (8)** | `an-m57-250`, `an-m66-2000`, `sc-250`, `sc-1000`, `hvar-5in`, `r4m-orkan`, `wgr-21`, `tank-300l-lw` | All match primary manuals within ~5–10% (`tank-300l-lw` ellipsoid = `368 L`, plausible for `300 L`) | **OK** (just add authentic nose/fin/seam geometry) |

### Recommended Non-Breaking Strategy

1. **Preserve calibrated physics fields** (`massKg`, `referenceAreaM2`, `cdAttached`, `cdFreeFall`, `explosiveMassKg`, `damageRadiusM`, `motorThrustN`, `motorBurnSeconds`, `propellantMassKg`, `fuelCapacityKg`) in wave 3 so existing ballistic, drag, take-off, and Spec 0057 detonation goldens do **not** break unexpectedly. Schedule any TNT-filler recalibration (`an-m64-500`, `an-m65-1000`, `uk-mc-250`, `an-m76-500-inc`) as its own deliberate physics PR with updated golden numbers.
2. **Add optional visual-only fields** to `StoreDefinition` / `stores.json` (defaulting to existing `lengthM`/`diameterM` when omitted):
   - `visualLengthM`, `visualBodyLengthM`, `visualDiameterM`, `visualWarheadDiameterM` (for `rp3-60`), `visualFinSpanM`
   - `visualProfile` (e.g., `us-gp-boxfin`, `us-sap-boxfin`, `us-ap-boxfin`, `us-m47-inc`, `uk-mc-drum`, `uk-hc-cookie`, `uk-hc-2000-slotted`, `uk-tallboy-spin`, `uk-sbc-box`, `uk-ti-marker`, `lw-sc-ring`, `lw-sd-ring`, `lw-pc-ring`, `lw-ab-cluster`, `rocket-rp3`, `rocket-hvar`, `rocket-r4m`, `rocket-wgr21`, `tank-teardrop`, `tank-paper-cigar`, `tank-lw-flanged`, `tank-slipper`)
   - `visualKopfringM` (`>0` for `sc-250/500/1000/1800`), `visualPaintScheme` (nation + band code), `visualLugSpacingM` (`0.356` / `0.762` / `0` dorsal H-lug)
3. **New ID conflict & enum check:** None of the 12 proposed new IDs (`uk-tallboy-12000`, `uk-hc-2000`, `uk-ti-250`, `an-m47-100-inc`, `an-m59-1000-sap`, `an-mk1-1600-ap`, `sd-50`, `sd-250`, `pc-500`, `pc-1000`, `ab-250`, `sc-1800`) collide with the 27 existing IDs. For `StoreDefinition.cs` enums (`WarheadClass` / `ExplosiveFillerKind`), **10 of 12** map cleanly onto existing enum values (`general-purpose`, `medium-capacity`, `high-capacity`, `armor-piercing`, `semi-armor-piercing`, `incendiary-oil`); `uk-ti-250` (pyrotechnic marker) and `ab-250` (cluster container) should either reuse existing classes initially or add `pyrotechnic-marker` / `cluster-frag` in wave 3.

---

## 6. Primary Sources Cited

- **US Ordnance Manuals:** US War Dept. *TM 9-1980 Bombs for Aircraft* (`AN-M47`, `AN-M57`, `AN-M59`, `AN-M64`, `AN-M65`, `AN-M66`, `AN-M76`, `AN-Mk 1` 1,600 lb AP, US box fins, fuzes `M103`/`M115–M117`, OD No. 9 / ANA 613 paint & banding, 14"/30" lug spacing); US Navy *OP 1664* & *OP 1280* bomb tables; USAAF *Bomb Recognition Cards*; *TM 9-1325-200* cross-references.
- **British Ordnance Manuals:** Air Ministry *AP 1535* (RAF bombs, color markings BS 381C No. 23 / BS 223 Dark/Middle Bronze Green, Buff, red/green/pink bands, SBC, TI 250); *AP 2802/2804* (RP-3 3 in rocket & Mk III rail); US/UK *OP 1665 British Explosive Ordnance* (250/500/1,000 lb MC, 500 lb SAP, 2,000/4,000 lb HC Cookie, 12,000 lb Tallboy No. 78 Mk I spin tail); *TM 9-1985-1*.
- **Luftwaffe Ordnance Manuals:** *TM 9-1985-2 / TO 39B-1A-9 German Explosive Ordnance*; Luftwaffe *Handbuch der Flugzeugbordwaffenmunition* & *Abwurfmunition* (`SC 50/250/500/1000/1800`, `SD 50/250`, `PC 500/1000`, `AB 250-2`, *Kopfring*, *Leitwerkkranz*, `El.AZ` lateral fuzes, `ETC 500/501/503/504`, `ER 4`, `PVC 1006`, `ESAC 250/IX`, `WGr 21` / `BR 21`, `R4M Orkan`, RLM 02/65/70/22).
- **Aircraft Manuals & Iron Skies Repo Sources:** USAAF *T.O. 01-20EF-1/2* (B-17G), *T.O. 01-5E-1* (B-24J), *T.O. 01-60J-1* (P-51D), *T.O. 01-65BC-1* (P-47D), B-25J/B-26B/A-20G flight/ordnance manuals; RAF *AP 1565J/P* (Spitfire IX/XIV), *AP 2095* (Mosquito FB VI), *AP 2458B* (Tempest V), Lancaster B.I / Halifax B.III bay drawings; Luftwaffe *Flugzeug-Handbücher* (`He 111 H-16`, `Ju 88 A-4`, `Bf 109 G/K`, `Fw 190 A-8/D-9`, `Bf 110 G-4`, `Me 262 A-1a`, `Ar 234 B-2`, `Ju 52/3m`); repo `art/aircraft/*/scheme.json`, `game/assets/aircraft/*/loadouts.json`, and `game/assets/stores/stores.json`.
