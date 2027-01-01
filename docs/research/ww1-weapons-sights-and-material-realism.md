# WW1 Aircraft Weapons, 3D Gun Models, Iron & Optical Sights, and Photoreal Camouflage / Material Research

- **Date:** 2027-01-01
- **Audit Baseline:** `main` (`cb41c1b63`), covering all five Wave 1 WW1 fighters (`fokker-dr1`, `albatros-dva`, `nieuport-17`, `sopwith-triplane`, `sopwith-camel`)
- **Builds On:** [`ww1-aircraft-and-rotary-physics.md`](ww1-aircraft-and-rotary-physics.md), [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md), [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md), [Specs 0175–0177](../specs/0175-ww1-core-era-rotary-physics-and-weapons.md), [Spec 0181](../specs/0181-ww1-and-ww2-fighter-field-mod-camouflages.md)
- **Scope:** Forensic audit of the current in-game WW1 weapon 3D meshes, cockpit aiming sights, windscreens, procedural camouflages, and PBR shaders — paired with primary historical technical specifications and a concrete engineering blueprint to replace blocky donor gun meshes, deliver functional parallax-accurate iron and optical tube sights, and eliminate the "plastic toy" appearance of WW1 liveries and materials.

---

## 1. Executive Forensic Audit of Current `main`

Direct inspection of `game/assets/aircraft/<id>/model/*_{lod0,cockpit}.glb`, shader code ([`airframe_pbr_core.gdshaderinc`](../../game/assets/shaders/airframe_pbr_core.gdshaderinc), [`airframe_livery_camo.gdshaderinc`](../../game/assets/shaders/airframe_livery_camo.gdshaderinc), [`cockpit_glass.gdshader`](../../game/assets/shaders/cockpit_glass.gdshader)), finish presets ([`AircraftMaterialFinishModel.cs`](../../src/IronSkies.FlightModel/Aircraft/AircraftMaterialFinishModel.cs)), and Gallery exterior/cockpit renders exposes **three systemic root problems** across all five WW1 aircraft:

### 1.1 Per-Aircraft Defect Matrix (Weapons, Sights, Windscreens & Camos)

| Aircraft | Current 3D Gun Mesh (`LOD0` `gun_metal`) | Hero Cockpit Gunsight State | Windscreen & Clipping Defects | Default Camo & "Plastic Toy" Failure Modes |
| --- | --- | --- | --- | --- |
| **`fokker-dr1`** | `1,790` tris combined (`895/gun`, decimated `0.65`); blocky untextured grey bricks, 6-sided stub charging pegs, jagged slotted tubes, zero feed chutes / crash pads / linkages | Crude 12-sided empty grey ring on a thick bar; no concentric lead ring or spider crosshairs; horizon cuts through bottom ~30% of ring; stubby low front post | Generic 3-panel brass WW2-style box windscreen **stabs straight into the top of both Spandau receivers** | Default `ww1-richthofen-crimson` (`usaaf_solid`) **erases** baked 4K skin, white rudder, rib shading, brushwork & castor oil -> uniform red ABS plastic; `ww1_streaked` renders blurry 20 cm toothpaste bands |
| **`albatros-dva`** | `1,734` tris combined (`867/gun`, decimated `0.65`); same smooth blocky receivers, no *Durchladehebel* levers, no belt chutes, no leather *Stoßpolster* crash pads | 12-sided empty grey ring positioned too high — **top of ring clips into underside of upper wing**; **no visible front bead/post**; Z-fighting triangles poke through plywood deck | Same 3-panel brass box **stabs into both Spandau receivers** and touches upper-wing underside | `plywood-hull` cuts short of spine & nose -> mauve/green wing camo bleeds across fuselage top & sky-blue bleeds onto metal cowl; `ww1_lozenge` cells are `~50 cm` (3× too huge) with zero rib tapes; plywood looks like smooth tan plastic |
| **`nieuport-17`** | **`432` tris total** for the entire Vickers Mk I (decimated `0.75`); smooth featureless box breech, zero feed block / fusee / barrel louvres; **empty curved overwing Lewis rail** on top wing with no gun | **NO rear sight at all** — only a tiny black front blade on the muzzle end; pilot has nothing to align against | Tall 3-panel brass box clips upward into upper-wing underside | Default `ww1-nieuport-aluminum-dope` uses WW2 `bare_metal` -> stamps **72×95 cm Alclad sheet-metal squares** across doped-linen fabric wings and renders shiny mirror-metal (`M=0.85`) instead of satin aluminum-doped linen |
| **`sopwith-triplane`** | `872` tris total for single Vickers Mk I (decimated `0.70`); huge smooth-shaded flat grey block 40 cm from pilot's face, hexagonal stub crank | **NO Aldis sight AND NO rear ring sight!** `build_sopwith_triplane.py:246` hides the solid donor Aldis tube into `CanopyFrameLegacy`, while `build_sopwith_triplane_cockpit.py` sets `aldis_sight=False` & `donor_has_guns=True` | Generic 3-panel brass box replaces compact arched/notched RNAS aero-screen | Default `ww1-rfc-pc10-linen` (`usaaf_solid`, `demarc=-0.10`) paints entire fuselage flanks cream-white, **wipes out bare aluminum cowling** (`raw_metal <= 0.06`), erases wing rib shading & oil |
| **`sopwith-camel`** | **`486` tris combined (`243/gun`!)**; ribbed drinking-straw tubes, smooth grey breech bricks; untextured flat orange-brown 290-tri mahogany hump below guns | **NO Aldis sight AND NO rear ring sight!** `build_sopwith_camel.py:231` hides the solid donor Aldis into `CanopyFrameLegacy`, while `build_sopwith_camel_cockpit.py:48` sets `aldis_sight=False` assuming the exterior renders it! Only a tiny distant front stick behind X-wires | Generic 3-panel brass box **stabs directly through both Vickers receivers** instead of sitting behind the hump with an Aldis cutout | Same `ww1-rfc-pc10-linen` catastrophe: paints PC10 fuselage sides cream-white, destroys brushed spun-aluminum cowling, wipes mahogany side cheeks, rib shading & Clerget castor oil |

### 1.2 Measured Pilot Eye vs. Gun Boresight Geometry (`main`, Godot Frame)

In Iron Skies Godot model space (`+X` starboard, `+Y` up, `-Z` forward), hero eye datums (`SpitfireCockpitMotionModel.cs:650–654`) sit `5.7–14.0 cm` above the gun muzzles:

| Aircraft | Hero Eye `(X, Y, Z)` m | Gun Muzzle(s) `(X, Y, Z)` m | Eye Above Muzzle `ΔY` | Eye-to-Muzzle `ΔZ` | Current Visible Sight Vertices in Hero View |
| --- | --- | --- | --- | --- | --- |
| `fokker-dr1` | `(0.000, +0.720, +0.730)` | `(±0.135, +0.603, -0.702)` | `+11.7 cm` | `1.432 m` | Donor `dark_metal` ring `Y=[0.672, 0.752]` at `Z=+0.228`; front post too low |
| `albatros-dva` | `(0.000, +0.775, +0.890)` | `(±0.115, +0.718, -0.653)` | `+5.7 cm` | `1.543 m` | Donor `dark_metal` ring `Y=[0.800, 0.881]` at `Z=+0.313` (ring center `+6.6 cm` above eye!) |
| `nieuport-17` | `(0.000, +0.715, +0.450)` | `(0.000, +0.595, -1.064)` | `+12.0 cm` | `1.514 m` | Front post only (`Y=+0.671, Z=-1.034`); **zero rear sight** |
| `sopwith-triplane` | `(0.000, +0.675, +0.520)` | `(0.000, +0.586, -0.936)` | `+8.9 cm` | `1.456 m` | Front post only (`Y=+0.701, Z=-0.896`); **Aldis hidden in `CanopyFrameLegacy`** |
| `sopwith-camel` | `(0.000, +0.770, +0.460)` | `(±0.150, +0.630, -1.032)` | `+14.0 cm` | `1.492 m` | Tiny distant front post (`Y=+0.720, Z=-0.652`); **Aldis hidden in `CanopyFrameLegacy`** |

---

## 2. Part I — WW1 Aircraft Weapons & 3D Mechanical Reference

In an open-cockpit WW1 fighter, **the machine-gun breeches sit `35–55 cm` directly in front of the pilot's eyes** throughout the entire flight. Unlike WW2 wing-mounted guns or buried cowling cannons, WW1 guns are **hero cockpit centerpiece props** as much as exterior hardware. Decimated low-poly exterior donor blocks (`243–895` tris/gun, flat untextured grey plastic-like shader) cannot hold up at `40 cm` viewing distance.

### 2.1 Imperial German 7.92 mm lMG 08/15 ("Spandau")

Standard synchronized twin armament (`Zwillings-MG`) on **Fokker Dr.I** and **Albatros D.Va** (manufactured at Königliche Gewehrfabrik Spandau and contractors; recoil-operated Maxim toggle action, `7.92×57 mm` Mauser, synchronized `~480–500 rpm`).

#### Dimensional & Mechanical Anatomy (1:1 Metric)

| Component | Real Dimension / Geometry | Visual & Mechanical Details Required in 3D | Material & PBR Finish |
| --- | --- | --- | --- |
| **Overall length** | `1,175–1,210 mm` (with booster cone) | Horizontal receiver + stepped forward barrel jacket + tapered muzzle cup | Multi-material: blued steel, gunmetal, brass, oiled leather |
| **Slotted air-cooled barrel jacket** | Length `~715 mm`, OD **`92.5 mm`** (slimmer than 105 mm water-cooled infantry MG 08) | **Solid reinforced bands** at both ends (`~130 mm` solid at breech, `~50 mm` solid at muzzle) + central `~535 mm` perforated with staggered longitudinal rows of elongated cooling slots (`~25 × 6 mm`, rounded ends). Must expose the **dark blued inner steel barrel (`~26 mm` OD)** and recoil bushing inside the slots! | Hot-blued stamped sheet steel (`albedo #1E2126`, `M=0.86`, `R=0.38`, edge-worn to bright steel along slot rims & front sight dovetail) |
| **Muzzle recoil booster (*Rückstoßverstärker*)** | Length `~95 mm`, OD `~44 mm` cup + `~22 mm` cone | Cylindrical gas-trap sleeve with hex gland nut, spanner flats, and tapered flash cone projecting slightly forward of cowling/deck | Heat-blued & soot-darkened steel (`R=0.46`, dark carbon tip) |
| **Stepped Maxim receiver (*Schloßkasten*)** | Length `~270 mm`, width `~92 mm`, height `~142 mm` (stepped lower at upper-rear & lower-front to save mass) | Flat machined side plates with flush rivets/screw heads, **hinged top feed cover** with twin transverse reinforcing ribs and rear knurled spring latch, rear backplate housing the *Kniegelenk* toggle pivot | Machined gunmetal steel (`albedo #22262B`, `M=0.84`, `R=0.36`, oil-darkened recesses) |
| **Fusee spring box (*Schneckenfedergehäuse*)** | Left side of receiver, `~175 × 52 × 28 mm` | Distinct rounded-front stamped steel housing bolted to port side of receiver containing the tensioned return spring & adjustment screw | Blued steel (`R=0.40`) with brass tensioning lug |
| **Ammunition feed block & twin chutes** | Feeds **right-to-left** on BOTH guns (lMG 08/15 was never mirror-handed) | Brass/steel feed pawls inside feedway (`~30 mm` belt slot); curved stamped **sheet-metal/brass feed chutes** rising from internal forward ammo boxes (port gun fed from centerline chute between the two guns; starboard gun fed from right side) + left-side **empty fabric belt exit chutes** and **downward spent-brass ejection chutes** | Raw/aged brass feedway (`albedo #9E7C3A`, `M=0.86`, `R=0.30`) + painted grey-green/raw sheet steel chutes |
| **Charging handle (*Durchladehebel*)** | Right side of each receiver | Standard curved crank lever **or** late-1917 **Fokker / Albatros extended cockpit cocking levers** with knurled steel or turned hardwood grip knobs positioned right at hand level for clearing jams mid-combat (early Dr.I & Albatros D.Va used crank-extension handles) | Darkened steel arm + dark walnut/knurled grip (`R=0.48`) |
| **Rear leather crash pad (*Stoßpolster*)** | Mounted across rear face of each receiver (`~95 × 115 × 38 mm`) | Stitched horsehair-stuffed dark brown/black leather cushion strapped around the backplate to save the pilot's face during nose-overs — one of the most iconic cockpit visual details on Dr.I & Albatros D.Va! | Worn greased brown/black leather (`albedo #331F14`, `M=0.02`, `R=0.62`, stitched crease normal) |
| **Synchronizer linkage & round counter** | Beneath/beside breech | Flexible armoured Bowden trigger cable running to the twin thumb levers on the control stick, mechanical interrupter pushrod/cam linkage (*Fokker Zentralsteuerung* / *Albatros Hedel*), and optional brass mechanical **round counter (*Schußzähler*)** dial (`500 -> 0`) | Braided metal Bowden sleeve, brass dial bezel |

**Per-aircraft installation differences:**
- **Fokker Dr.I:** Twin lMG 08/15 sit high and exposed atop the sheet-aluminum forward fuselage decking (`X = ±0.135 m`), angled slightly parallel to fuselage datum; twin sheet-metal ammo feed chutes drop cleanly into the forward ammo box ahead of the fuel tank, with rear *Stoßpolster* cushions right at the forward cockpit rim.
- **Albatros D.Va:** Twin lMG 08/15 sit slightly closer together (`X = ±0.115 m`), **semi-recessed** into sculpted troughs in the forward varnished plywood/metal decking, flanking the exposed upper valve-gear/camshaft of the Mercedes D.IIIaü inline 6-cylinder engine directly ahead of them.

---

### 2.2 British / French .303 in (7.7 mm) Vickers Mk I Aero ("Class C" Air-Cooled)

Standard synchronized armament on **Nieuport 17 C.1** (`1×`, Alkan mechanical gear, `400 rds`), **Sopwith Triplane** (`1×`, Sopwith-Kauper mechanical gear, `500 rds`), and **Sopwith F.1 Camel** (`2×`, Constantinesco C.C. hydraulic gear, `500 rpg`).

#### Dimensional & Mechanical Anatomy (1:1 Metric)

| Component | Real Dimension / Geometry | Visual & Mechanical Details Required in 3D | Material & PBR Finish |
| --- | --- | --- | --- |
| **Overall length** | `1,118 mm` (standard) to `1,156 mm` (with Hazelton muzzle booster) | Distinct inverted-toggle receiver (lower/sleeker profile than Maxim 08/15) + circular cooling jacket | Blued steel, dull parkerized iron, gunmetal brass, copper hydraulic tubing |
| **Air-cooled jacket (2 distinct historical subtypes!)** | Length `~710 mm`, OD `~102 mm` (retaining empty casing for barrel-recoil bearing alignment) | **Subtype A (1916–early 1917, `nieuport-17` & `sopwith-triplane`):** **Corrugated/fluted** converted infantry jacket with circular/slotted cooling ports machined into the front nose cap and rear casing.<br>**Subtype B (mid-1917–1918, `sopwith-camel`):** Smooth steel **Class C air-cooled jacket** stamped with **3 rows of 9 forward-facing intake louvres** near the rear/breech end and exhaust slots at the front end (or fluted early Camel guns). | Satin dark blued/blackened steel (`albedo #1C1F24`, `M=0.86`, `R=0.38`) with pale steel wear on flute crests & louvre edges |
| **Muzzle booster (Vickers standard vs. Hazelton)** | Standard `~70 mm` cup; **Hazelton booster** `~110 mm` long, larger ribbed expansion cup | Standard Vickers recoil cup on N.17 & Triplane (`~500 rpm`); optional/late-war **Hazelton muzzle booster** on Camel (`650–850+ rpm`) with unmistakable wider vented cylinder and knurled locking collar | Carbon-fouled steel (`albedo #16181A`, `R=0.52`) |
| **Receiver & hinged top cover** | Length `~285 mm`, width `~88 mm`, height `~128 mm` | Crisp flat-sided steel casing with **chamfered hinged top cover** (front hinge pin + twin-wing rear spring latch), raised central sight rail rib, and distinct **rear T-block backplate** (ground spade grips removed on aero guns!) | Gunmetal blue-black steel (`M=0.84`, `R=0.35`, machined bevel highlights) |
| **Left-side fusee spring cover** | Port side of receiver, `~185 × 46 × 26 mm` | Tapered box housing with front tension hook & rear stud — immediately distinguishes a real Vickers from a generic rectangular box! | Blued stamped steel (`R=0.40`) |
| **Right-side external crank handle** | Starboard side of receiver (`~140 mm` arm) | Iconic **Vickers crank handle** with curved forged arm, central pivot boss, and cylindrical steel roller grip extending aft/outward; pilots slammed it forward-and-down to clear double feeds or dud primers | Forged dark steel arm + bright worn steel roller (`M=0.90`, `R=0.26`) |
| **Feed block & ammunition chutes** | Right-to-left belt feed (`~32 mm` wide) | Machined **solid gunmetal-brass feed block** visible atop/through the receiver front (an unmistakable gold-bronze visual accent right in front of the pilot!), fed by canvas belts (1916 N.17 / early Triplane) or **Prideaux disintegrating steel links** (1917–18 Camel) through curved sheet-metal chutes | Machined dull brass (`albedo #9A7A38`, `M=0.88`, `R=0.32`) |
| **Constantinesco C.C. hydraulic gear (`sopwith-camel`)** | Bottom-rear trigger motor + `~6 mm` copper high-pressure pulse pipes + cockpit charging hand-lever & pressure reservoir | Signature **shiny copper hydraulic pulse tubes** snaking from the firewall pulse generator to the bottom of both Vickers trigger motors — plus the small brass C.C. charging handle inside the cockpit! | Drawn copper tubing (`albedo #A6562E`, `M=0.90`, `R=0.28`) + brass fittings |
| **Sopwith Camel "Hump" Breech Fairing** | Sculpted aluminum & varnished mahogany shroud enclosing the twin Vickers breeches (`Y = -0.02` to `+0.76 m`) | Real Camel twin guns are **housed INSIDE the iconic rounded cowling hump** (only the rear ~14 cm of the breeches, top latches, crank handles, and the forward louvred jackets poking through rectangular cutouts in the aluminum hump are exposed!), trimmed along the rear cockpit cutout with a **thick stitched brown leather crash pad** | Painted PC10 / spun aluminum forward hump + varnished mahogany cockpit decking with genuine wood grain + stitched leather pad |

---

### 2.3 .303 in Lewis Mk II / Mk III Aero & Overwing Foster / Nieuport Rail (`nieuport-17`)

Our forensic inspection of `nieuport-17_guns.png` revealed a glaring visual inconsistency: the adapted `mgg8` N2474 donor mesh retains the **curved twin-rail overwing mount (`WiresAndHorns`) sitting completely EMPTY atop the upper wing**, while `aircraft.json` mounts only the single fuselage Vickers.

Historically, Nieuport 17s flew in three distinct armament fits:
1. **French *Aéronautique Militaire* standard (1916–1917):** Single synchronized `7.7 mm` Vickers Mk I on the upper fuselage deck — **no overwing rail at all** (clean upper wing center section).
2. **British RFC / RNAS standard (e.g., Albert Ball, Billy Bishop, No. 1 / No. 29 / No. 60 Sqn):** Single unsynchronized `.303` **Lewis Mk II Aero** on a curved **Foster quadrant rail** above the upper wing center section (`97-round` pan drum; pulled down along the rail to swap drums or locked at `+45°` to attack two-seaters from underneath — **no fuselage Vickers**).
3. **Dual-gun ace field-mod (e.g., N2474 / late N.17bis / Nungesser / Guynemer trials):** Both synchronized fuselage Vickers AND overwing Lewis (penalizing climb slightly).

**Exact 3D Anatomy of the Aero Lewis Mk II/III (for future Nieuport 17 RFC/dual loadout and Wave 2 S.E.5a):**
- **Stripped aero barrel:** Heavy infantry aluminum radiator fins & shroud removed -> slender **blued steel barrel (`~665 mm`, `~20 mm` OD)** with short forward barrel clamp & optional conical flash hider, exposing the **underslung tubular gas cylinder (`~28 mm` OD)** underneath.
- **97-round double-layer pan drum (iconic silhouette!):** Diameter **`235 mm`**, height **`72 mm`**, corrugated radial flute ribs around the outer rim, central stamped locking latch & magazine post sitting atop the receiver (`47-round` single-layer drum was `44 mm` tall).
- **Receiver, spade grip & Foster mount:** Cylindrical tubular receiver (`~48 mm` OD) with large round **clock-spring mainspring housing** underneath, rear **spade-grip firing handle** (or Bowden cable trigger actuator running down the rail/cabane strut to the control stick), sliding carriage riding on a curved **I-beam Foster quadrant rail** (`~900 mm` arc) with locking quadrant handle behind the upper wing trailing edge.
- **Lewis iron sights:** Dedicated **Norman Vane** self-compensating wind-vane foresight (a thin brass weathervane pivoting freely in the slipstream with a glowing bead on a wire arm!) + circular rear ring sight mounted directly on the Lewis top strap.

---

### 2.4 Modular 3D Weapon Kit Architecture & Triangle Budget (ADR-0015 Protected)

Instead of inheriting decimated low-poly donor gun chunks (`243–895` tris/gun) with zero texture maps, Iron Skies should author a single **shared, 100% original procedural Blender WW1 weapons kit** (`tools/blender/ww1_weapons_kit.py`, Protected ADR-0015) paired with a shared **`1024×1024` BC7 WW1 Weapons & Optics Trim Atlas** (`albedo + normal + ORM` with hot-blued steel, edge-worn gunmetal, machined brass feedways, drawn copper C.C. pipes, stitched leather crash pads, and dark walnut handles):

| Shared 3D Kit Asset | Target Hero Tris (per gun) | Key Hero Features Modeled in 3D | LOD1/LOD2 Reduction |
| --- | --- | --- | --- |
| **`lmg0815_spandau`** | `2,200–2,600` tris | True slotted `92.5 mm` jacket + visible inner barrel, recoil booster cone, stepped Maxim receiver, hinged ribbed top cover + latch, left fusee box, brass feedway + curved belt chutes, Fokker/Albatros *Durchladehebel* charging lever, stitched rear *Stoßpolster* leather pad, Bowden cable & *Schußzähler* dial | Strip inner barrel & fasteners at LOD1 (`~550` tris); simple silhouette at LOD2 (`~150` tris) |
| **`vickers_mk1_aero`** (fluted & louvred variants) | `2,000–2,500` tris | Fluted (1916) or `3×9` louvred (1917–18) Class C jacket, standard or Hazelton muzzle booster, inverted-toggle chamfered receiver + hinged top cover, port fusee spring box, starboard forged crank handle + bright roller, machined brass feed block + chutes, C.C. hydraulic trigger motor + copper pulse pipe | Strip louvres/pipes at LOD1 (`~500` tris); simple cylinder+box at LOD2 (`~140` tris) |
| **`lewis_mk2_aero_foster`** | `1,800–2,200` tris | Finless aero barrel + underslung gas tube, corrugated `97-round` pan drum, mainspring drum, spade grip + Bowden actuator, curved Foster I-beam rail, Norman Vane + ring sight | Simplify pan corrugations at LOD1 (`~450` tris) |
| **Dual-view integration** | Strip donor gun/sight islands completely from all 5 `build_*.py` scripts; instantiate the shared kit cleanly into `ExteriorHardware` (with hero LOD0 visible from both exterior and cockpit view — **zero duplicate cockpit breeches**, zero Z-fighting, exact alignment to `aircraft.json` muzzle coordinates!) | Optional tiny animation hook: vibrating muzzle / cycling crank handle or toggle lock during firing bursts (zero-alloc) | — |

---

## 3. Part II — WW1 Iron Sights, Optical Collimating Tube Sights & Authentic Windscreens

### 3.1 Why WW1 Aiming Sights Are Fundamentally Different from WW2 Reflectors

WW2 fighters used electrically illuminated virtual-image **reflector sights** (`Revi 16B`, `Mk II`, `K-14A`) where a glowing tungsten reticle floated on a tilted combiner pane. WW1 fighters had **no electrical sight illumination** (except rare late-1918 night-fighter torch bulbs) and relied on **two physical aiming systems** — frequently installed **side-by-side on the same aircraft**:

1. **Mechanical Iron Ring-and-Bead Sights (*Kreiskorn* / Ring-and-Bead / Spider Sight):**
   - **True 3D two-point parallax aiming:** A rear sight (small bead/post, notch, or peep ring) mounted near the cockpit and a **circular wire deflection ring ("spider ring")** mounted `50–80 cm` forward (or vice versa: rear ring + forward bead, depending on national doctrine!).
   - **How pilots led targets:** The ring radius was calibrated mathematically to target crossing speed at `~100 mph` (`160 km/h`) vs muzzle velocity (`~744–860 m/s`):
     $$\theta_{\text{lead}} = \arctan\!\left(\frac{v_{\text{target}}}{v_{\text{bullet}}}\right) \approx \frac{44.7\text{ m/s}}{780\text{ m/s}} \approx 57\text{ mrad } (3.3^\circ)$$
     - **Outer ring radius:** `~50–60 mrad` (`~100–120 mrad` full diameter) = full `90°` crossing deflection for a `100 mph` (`160 km/h`) scout!
     - **Inner concentric ring (where fitted):** `~25–30 mrad` radius = `50 mph` (`80 km/h`) or `30°` quartering deflection.
     - **Spider crosshairs (4 or 8 thin wire spokes, `0.6–0.8 mm` blackened steel wire):** Hold the concentric ring rigidly while keeping >95% of the view unobstructed, converging on a tiny central aiming pip/bead (`~1.5–2.0 mm`).
     - **Physical scale at `0.60 m` eye distance:** A `55 mrad` radius ring is `33 mm` radius (`66 mm` diameter) — slender blackened brass/steel wire (`1.0–1.4 mm` outer hoop, `0.6 mm` inner ring & spokes), **NOT** the current 12-sided `80 mm` thick grey pipe!
   - **Real 3D Parallax & Harmonization:** When the pilot's eye is centered on the sight axis, the front bead sits dead-center inside the rear ring/crosshairs on the harmonized bullet convergence line (`100–150 m` in WW1 — far closer than WW2's `250–300 m`!). When the pilot moves their head (`TrackIR` / `CockpitLookModel` / G-load head sag), the front bead shifts naturally against the ring — giving immediate intuitive physical feedback to keep one's eye centered!

2. **1× Optical Collimating Tube Sights (Aldis, Oigee, Chrétien):**
   - **Unity magnification (`1×`) refracting collimators**, designed to be used with **both eyes open**:
     - Because the internal multi-lens optical train focuses the etched reticle at optical infinity, the reticle **does not drift with small head movements** inside the rear exit pupil (vastly superior to iron sights during violent rotary-engine vibration and bumpy dogfights!).
     - Unlike WW2 reflector sights, WW1 tube reticles were **black/dark etched ink or engraved glass lines** (silhouetted sharply against bright sky/clouds — never glowing amber tungsten!).
     - **Authentic operational trade-off:** Narrow circular field of view inside the brass tube (`~14°–18°`), **exit-pupil vignetting** if the pilot leans off-axis, and susceptibility to **high-altitude icing or rotary castor-oil fouling** — which is precisely why **pilots ALWAYS retained a physical backup Ring-and-Bead iron sight beside the tube**!

### 3.2 Exact Sight & Windscreen Matrix for All Five Wave 1 WW1 Fighters

| Aircraft | Primary Sight (Historical) | Secondary / Backup Sight | Authentic Windscreen Geometry (Replacing Clipping 3-Panel Box!) |
| --- | --- | --- | --- |
| **`fokker-dr1`** | **German *Kreiskorn* concentric spider-ring + front bead** (centered between twin lMG 08/15s, aligned to eye datum `Y=+0.720 m`; `~64 mm` outer hoop + `~32 mm` inner ring + 4 thin wire spokes + fine front bead post) | Optional late-war **Oigee 1× optical tube** (`265 mm` long × `32 mm` OD blackened brass + rubber brow pad) mounted slightly right of center or centerline | **Minimalist low curved single-piece mica/Triplex flyscreen** (`~160 mm` wide × `~95 mm` tall) bolted cleanly to the coaming **aft of the twin Spandau breeches** — zero brass posts stabbing guns! (Many Dr.Is flew with no windscreen or a tiny semicircular lip) |
| **`albatros-dva`** | **German *Kreiskorn* spider-ring + front bead** mounted cleanly at `Y=+0.775 m` (strictly **below** the upper wing center-section clearance!) — OR **Oigee 1× optical tube** (`270 mm × 32 mm`) offset slightly right between the twin Spandaus | Backup open V-notch / bead on starboard gun jacket (or *Kreiskorn* beside Oigee) | **Low semi-oval / rounded single-piece celluloid/Triplex aero-screen** (`~220 mm` wide × `~110 mm` tall, thin folded aluminum/brass bottom channel) seated cleanly on the forward birch-plywood deck **behind the gun breeches** — clearing both guns and the upper wing |
| **`nieuport-17`** | **French Ring-and-Bead (*Viseur à Mire et Guidon*)** — fine concentric brass spider-ring (`~52 mm` OD) mounted atop the rear Vickers receiver/coaming + sharp hooded bead foresight on the front Vickers jacket (aligned to `Y=+0.715 m`) | Optional **Collimateur Chrétien 1× optical tube** (`228 mm` long × `25.4 mm` OD, central small ring + outer ring + 12 radial deflection lines) — plus **Norman Vane** if overwing Lewis loadout is mounted | **Compact curved single-piece celluloid flyscreen** (`~210 mm` wide × `~105 mm` tall) mounted cleanly on the padded leather cockpit rim **aft of the Vickers breech**, well clear of the upper wing |
| **`sopwith-triplane`** | **British Aldis Mk II 1× Optical Collimating Tube** (`~560 mm` long × `50.8 mm` OD blackened brass tube with front/rear sun shields & rubber brow pad) mounted slightly offset right of the single Vickers (or centered directly above breech aligned to `Y=+0.675 m`) | **Backup Ring-and-Bead iron sight** (`~56 mm` concentric ring + front post bead) mounted symmetrically on the opposite side of the Vickers breech | **Compact arched/rectangular frameless-edge Triplex screen** (`~230 mm` wide × `~125 mm` tall, thin brass bottom bracket) mounted cleanly behind the Vickers breech with a **semicircular cutout** where the Aldis tube passes through |
| **`sopwith-camel`** | **British Aldis Mk II/III 1× Optical Collimating Tube** (`~660 mm` long × `50.8 mm` OD blackened brass tube, rubber eye-bumper, dual cowling claw mounts) mounted **dead-center between the twin Vickers Mk I guns** at eye level `Y=+0.770 m` | **Backup Ring-and-Bead iron sight** (`~56 mm` concentric spider ring + front bead) mounted just to starboard (or port) of the Aldis tube on top of the hump | **Small angled flat/gently curved Triplex windscreen** (`~240 mm` wide × `~120 mm` tall, thin brass edge channel) mounted cleanly **behind the mahogany/aluminum breech hump** with an authentic **circular/U-shaped Aldis tube pass-through notch** — zero posts touching the guns! |

### 3.3 Engineering Design: Look-Through 3D Optical Tube Sight Shader (Zero-Cost Extension of `cockpit_glass.gdshader`)

Today `build_sopwith_triplane.py:246` and `build_sopwith_camel.py:231` hide the Aldis sight in hero cockpit view because the donor mesh is a solid capped cylinder. Iron Skies **already has the exact infinity-collimation math** in [`cockpit_glass.gdshader`](../../game/assets/shaders/cockpit_glass.gdshader) (`lines 150–152`):

```glsl
vec3 ray = normalize(vertex_local - eye_local);
vec2 angular = ray.xy / max(-ray.z, 0.01);
```

By modeling the Aldis / Oigee / Chrétien as a **true hollow open-ended thin-walled 3D brass cylinder** (outer blackened brass tube, ribbed mounting claws, matte-black interior tube wall with anti-glare baffle rings, rear rubber brow pad) with a circular front & rear glass aperture disc carrying a dedicated `ww1_optical_tube` mode in `cockpit_glass.gdshader`:

1. **Dark Etched Collimated Reticle (NOT glowing amber WW2 tungsten):**
   - Draw crisp **opaque dark ink (`vec3(0.02, 0.02, 0.025)`, `ALPHA = 0.88`)** lines at infinity:
     - **Aldis Mk II/III:** `55 mrad` diameter (`radius = 0.0275 rad`) outer ring + `27.5 mrad` (`0.01375 rad`) inner ring (or central aiming dot `0.0018 rad`) + delicate horizontal/vertical hairline crosshairs stopping at the inner ring.
     - **Oigee 1×:** Fine full-aperture crosshair hairlines + central `0.0016 rad` dot + subtle `45 mrad` stadia ring.
     - **Chrétien 1×:** Small central circle (`0.005 rad`) + outer `55 mrad` ring + 12 radial clock-face deflection tick lines.
2. **Physical Exit-Pupil Eyebox Vignetting:**
   - Measure radial off-axis offset of the eye ray from the tube optical axis (`tube_off = length(angular)` and parallax offset `eye_off = length(eye_local.xy - tube_center.xy)`). When the pilot stays within the `~22 mm` exit pupil, the image is crystal clear with subtle green-tinted optical crown-glass Fresnel reflection (`tint = vec3(0.015, 0.045, 0.032)`); when the head leans far off-axis (`> 28 mm`), smooth dark annular vignetting naturally shadows the tube edge just like a real telescope — seamlessly encouraging the pilot to look past the tube onto the **3D backup ring-and-bead** during extreme off-axis maneuvering!
3. **Castor-Oil & Icing Coupling:**
   - Feed the existing `canopy_oil.gdshaderinc` oil-spray factor onto the Aldis/Oigee objective lens so a holed rotary oil tank genuinely hazes the optical tube glass — making the **physical backup ring-and-bead iron sight** authentically useful in combat!
4. **3D Iron Sight Harmonization Formula (Zero Guesswork):**
   - For a harmonized convergence distance $D_c = 125\text{ m}$ (standard WW1 fighter harmonization, vs. WW2 `250 m`) with gun muzzles at $(x_m, y_m, z_m)$ and pilot eye datum at $(0, y_e, z_e)$, the line of sight passes horizontally (`pitch = 0°` in aircraft flight-level datum, or slight `+0.25°` boresight elevation matching bullet drop $\tfrac{1}{2} g t^2 \approx 0.11\text{ m}$ at `125 m` where $t \approx 0.15\text{ s}$):
     - Place **rear spider ring center** at $(x_s, y_e, z_{\text{rear}})$ where $z_e - z_{\text{rear}} \approx 0.50\text{–}0.60\text{ m}$.
     - Place **front bead tip** at $(x_s, y_e - \Delta z_{\text{sight}} \tan\theta_{\text{harm}}, z_{\text{front}})$ where $z_{\text{rear}} - z_{\text{front}} \approx 0.55\text{–}0.75\text{ m}$, so at default hero eye position the front bead sits **pixel-centered** inside the spider-ring center pip, matching actual tracer impact at `125 m`!
   - Add an automated gate assertion in `tools/check_cockpit_geometry.py` verifying that for every WW1 aircraft: (a) iron sight ring & bead exist and do not clip wings or windscreen frames, (b) windscreen posts have `>= 15 mm` clearance from gun receivers, and (c) eye-to-sight-center boresight error is `< 0.5°`.

---

## 4. Part III — Why Current WW1 Camos Look Like "Plastic Toys" & How to Make Them Photoreal

### 4.1 Six Root Causes Identified Directly in the Codebase

Comparing `fokker-dr1_ext_default.png` vs `fokker-dr1_baked.png` and `sopwith-camel_ext_default.png` vs `sopwith-camel_baked.png` proves that **the procedural livery layer is currently actively degrading the WW1 skins**, compounded by missing doped-linen optics and untextured hardware parts:

1. **Root Cause #1 — Default procedural liveries (`livery_camo_pattern > 0`) erase 100% of baked 4K skin detail, metal cowlings, wood panels, and weathering:**
   - Every WW1 aircraft's `livery.json` sets a procedural shader pattern as `defaultCamouflage` (`ww1-richthofen-crimson`, `ww1-albatros-plywood-mauve`, `ww1-nieuport-aluminum-dope`, `ww1-rfc-pc10-linen`), so `original-baked` is never shown by default.
   - Inside [`airframe_pbr_core.gdshaderinc`](../../game/assets/shaders/airframe_pbr_core.gdshaderinc) (`lines 318–355`):
     ```glsl
     albedo = base_camo;                         // Wipes 100% of baked 4K rib shading, brushwork, castor oil, mud, white rudder & mahogany deck!
     raw_metal = min(raw_metal, 0.06);           // DESTROYS bare aluminum cowlings (metal=0.84) on Camel, Triplane & Albatros!
     raw_rough = mix(0.70, raw_rough, 0.18);     // Flattens 82% of baked 4K ORM roughness into uniform matte-satin plastic!
     ```
   - Result: Camel & Triplane lose their bright spun-aluminum cowlings, Camel loses its mahogany cockpit cheeks, Fokker Dr.I loses its white rudder & crimson brushwork, and every aircraft loses its baked rib-crown / rib-valley contrast and Clerget/Oberursel/Le Rhône castor-oil belly spray!

2. **Root Cause #2 — WW2 shader patterns (`usaaf_solid`, `bare_metal`, `raf_disruptive`) are structurally wrong for WW1 airframes:**
   - **`ww1-rfc-pc10-linen`** (`fleet_livery_camos.py:451`) uses `usaaf_solid` with `demarc = -0.10`: this slices horizontally across the middle of the fuselage and paints the **entire fuselage flanks cream-white** on Sopwith Camel and Sopwith Triplane! Historically, RFC/RNAS scouts were **PC10 olive-brown over the top AND full fuselage sides** (clear-doped linen only on the **belly underside** and **wing/tail undersides**), with **bare spun-aluminum cowling & nose cheek plates** ahead of the cockpit!
   - **`ww1-nieuport-aluminum-dope`** (`fleet_livery_camos.py:454`) uses WW2 `bare_metal` (`pattern == 5`), which runs `vec3 sheet_id = floor(local_pos / vec3(0.72, 0.62, 0.95))` — stamping **72×95 cm rectangular WW2 stressed-skin Alclad metal tiles** directly onto **doped-linen fabric wings and tailplane**, at `raw_metal = 0.85` (mirror-bright sheet aluminum instead of pearlescent satin aluminum-powdered linen)!
   - **`plywood-hull`** (`airframe_livery_camo.gdshaderinc:376–395`) on `albatros-dva` is masked by `(1.0 - wing_zone)` and `pz` `[0.12..0.80]`, causing **purple/green wing camo to bleed across the top spine of the plywood fuselage around the cockpit** and **sky-blue underside color to bleed onto the forward metal cowling**, while its smooth low-contrast wood gradient (`mix(0.36..0.56)`) reads as smooth beige caramel plastic instead of multi-panel varnished birch veneer.

3. **Root Cause #3 — `ww1_lozenge` (`pattern == 10`) is 3× oversized, lacks bolt seams & rib tapes, and has sterile Voronoi shading:**
   - `lp = vec2(px * 2.35, pz * 2.45)` generates Voronoi polygons **`~45–55 cm` across** (only 2–3 huge beach-ball blobs across a 1.5 m wing chord!).
   - Real German 5-colour *Flugzeugstoff* was roller-printed on **`1.36 m` wide bolts** containing **27 interlocking irregular 4-, 5-, and 6-sided polygons**, each polygon **`~12–22 cm` across** (`~6–8` polygons across a wing chord!).
   - Real lozenge wings had **chordwise fabric-bolt overlap seams** every `~1.36 m` and crisp **`40–50 mm` wide rib tapes (*Rippenbänder*)** every `22–24 cm` (in contrasting salmon pink, pale blue, clear linen, or cross-cut lozenge strips) — those repeating chordwise tapes are what visually anchor lozenge fabric to real wing structure!

4. **Root Cause #4 — `ww1_streaked` (`pattern == 11`) renders soft digital toothpaste stripes instead of stiff dry-brush staining:**
   - Current `sp = vec2(px * 4.8, pz * 0.55)` uses only 3 octaves of soft isotropic value noise, creating blurry ~20 cm wide pale stripes with zero dry-brush bristle texture, wrong vertical/angled alignment on fuselage vs wings, and paints straight over the aluminum engine cowling.

5. **Root Cause #5 — Missing Doped-Linen Optical Physics in `airframe_pbr_core.gdshaderinc`:**
   - **WW2 metal panel grid runs on WW1 fabric!** Lines 632–644 compute rectangular sheet-metal `panel_cell` tone/roughness blocks across `v_local_pos` even when `fabric_mask == 1.0`.
   - **Zero subsurface backlighting / translucency!** Real taut doped linen is semi-translucent in sunlight: when viewed against the sun (or lit from above while viewing undersides), warm golden/amber/crimson light transmits through the fabric between wooden wing ribs, throwing **internal wing ribs, main/rear spruce spars, leading-edge plywood D-box, and diagonal internal bracing wires** into subtle dark silhouette! Opaque Lambert/GGX wings without translucency mathematically read as solid molded plastic.
   - **Imperceptible rib scalloping & uniform dead roughness clamp:** `airframe_pbr_core.gdshaderinc:743` applies a tiny `0.015` cosine rib wobble across the whole airframe (even metal cowls & plywood noses!), while `FullFabricBiplane` (`RoughnessMin: 0.58`) + `fabric_mask` (`max(rough, 0.72) + 0.08 >= 0.80`) kills the **physical satin-vs-matte micro-contrast** between taut varnish-pooled **rib tapes** (`R ≈ 0.50–0.60`), slightly dustier **scalloped fabric bays** (`R ≈ 0.68–0.78`), glossy **castor-oil streaks** (`R ≈ 0.18–0.28`), satin **varnished birch plywood** (`R ≈ 0.30–0.42`), and bright **spun bare aluminum cowlings** (`M ≈ 0.88`, `R ≈ 0.24–0.36`).

6. **Root Cause #6 — Untextured flat-color plastic hardware parts (`ExteriorHardware`, `PropBlades`, `CanopyFrameLegacy`, `GearTyreHub`):**
   - **Propellers (`PropBlades`):** Solid flat brown color (`(0.20, 0.10, 0.042)`) — zero laminated mahogany/walnut glue-line contour bands (which form iconic topographic rings on real carved WW1 props!), zero brass leading-edge tip sheathing & rivets, zero steel hub faceplate bolts.
   - **Spruce struts (`wood_strut`) & Camel mahogany deck (`varnished_mahogany`):** Flat untextured brown/orange shader (`material_mode = 1`), zero wood grain, zero black-enamel steel end-sockets/ferrules or brass rigging turnbuckles.
   - **Leather cockpit coaming (`ExtCoaming`):** Smooth flat tan torus looking like Play-Doh — needs leather grain, stitched seam creases, lacing eyelets, and darker oil-rubbed top wear.
   - **Wheel covers & tyres:** Untextured solid discs lacking radial doped-linen tension pleats, circular valve-access patch, airfield mud/grass splatter around the rim, and optional pale grey/cream **Palmer Cord Aero** tyres (historically widespread in 1916–1917 before carbon-black vulcanized rubber dominated 1918!).
   - **Struts painted with airframe camo on Dr.I & Albatros:** Because `build_fokker_dr1.py` and `build_albatros_dva.py` assign `mats["airframe"]` (`part_tag=5`) to interplane/cabane/gear struts, procedural camos inadvertently project sky-blue belly paint or lozenge polygons onto steel struts!

---

### 4.2 Authentic WW1 Physically-Based Material Bible (Color, Chemistry, PBR & Micro-Surface Specs)

The single biggest secret to making WW1 aircraft look like **real fabric, varnished wood, hammered metal, and hot-oiled machinery** (rather than plastic toys) is **high material-class contrast** combined with **structural rib/weave/brush/oil micro-variation**:

| WW1 Material Class | Historical Composition & Visual Signature | Target Albedo (sRGB) | Metallic | Roughness | Micro-Normal & Special Optical Behaviour |
| --- | --- | --- | --- | --- | --- |
| **1. Clear-Doped Linen (CDL)** (British/French undersides, early N.17) | Unbleached Irish linen shrunk with clear nitrocellulose/cellulose-acetate dope + yellowing amber spar varnish | Warm parchment-ecru `#D2C298` -> `#BCA97C` in valleys (never sterile `#FFFFFF`!) | `0.00` | `0.56–0.74` (satin `0.54` over varnish-pooled rib tapes, matte `0.74` in bays) | Fine `~1.5 mm` linen cross-weave micro-normal; **strong backlit translucency (`BACKLIGHT` warm honey `#E8C478`, `~0.28–0.38`)** revealing dark internal wing ribs, front/rear spars & X-bracing wires! |
| **2. British PC10 ("Protective Covering No. 10")** (Sopwith Triplane & Camel) | Yellow ochre + red iron oxide + lampblack suspended in cellulose dope; fresh coats looked deep **warm olive-chocolate**, weathering rapidly to earthy brownish-drab | Fresh `#4E472E` (warm olive-brown) -> weathered `#5C4C34` (chocolate-khaki); **NEVER bright grass green!** | `0.00` | `0.54–0.76` (satin-eggshell over rib tapes `0.54`, chalky sun-faded top bays `0.76`) | Subtle rib-tape gloss & tonal lightness (`+4%` over rib crowns, `-5%` concave bay shadow); mild warm translucency (`0.10–0.14`) on backlit wings |
| **3. British PC12 / Night NIVO** (Italian Front Camel, Home Defence) | PC12 = iron-oxide burnt sienna/red-brown (`#664030`); NIVO = dark olive-grey night varnish (`#2A2F26`) | PC12 `#643E2E`; NIVO `#292E25` | `0.00` | PC12 `0.58–0.76`; NIVO `0.62–0.80` (satin varnish, not dead chalkboard) | Fine weave + rib-tape relief + castor oil gloss trails |
| **4. French Aluminum-Doped Linen** (Nieuport 17 C.1) | Fine aluminum flake powder mixed into clear cellulose dope — **satin pearlescent silver-grey fabric**, NOT bare mirror metal and NEVER Alclad metal panel tiles! | Warm silver-pewter `#B2B5B2` -> `#9A9E99` in rib valleys | **`0.22–0.34`** (soft metallic flake sheen, **0.02** on painted cocardes!) | **`0.46–0.60`** (visibly rougher & softer than the bare spun-aluminum cowling!) | Linen weave + rib scalloping + subtle warm CDL translucency (`0.08`) vs **zero** translucency & `M=0.88, R=0.26` on the bare aluminum nose cowling right ahead of it! |
| **5. Fokker Hand-Brushed *Wischtarnung* & Jasta 11 Crimson** (Fokker Dr.I) | Wide (`75–100 mm`) stiff flat house-painter's brush dragged nearly dry with thinned dark olive-brown (`#434C2E`–`#524A2E`) over pale turquoise (`#85B2BE`) / warm CDL (`#CFC19E`) base. **Wings brushed ~20° off chord; fuselage sides brushed near-vertically**; reload bands fade out unevenly. **Jasta 11 Crimson (`425/17`)** was brush-painted *over* factory streaking, leaving subtle hand-brushed tonal depth & semi-gloss oil-varnish sheen (`#8C1B18`–`#721413`, never neon toy red!) | Streaked olive `#454F30` over `#C9BC9A` / `#84B1BD`; Richthofen crimson `#891C18` (sun-shifted `#9B2720`, shadowed `#661211`) | `0.00` on fabric; **`0.18–0.30`** painted thin aluminum cowl with chipped `#AEB4B9` edges | `0.50–0.70` (oil-varnish semi-satin over brush ridges, `0.72` in thin bays) | Multi-frequency anisotropic bristle streaks (`3–4 mm` bristle lines inside `80 mm` brush pass envelopes) + rib-tape opacity buildup + subtle crimson translucency (`0.14`) on backlit Dr.I wings! |
| **6. Printed 5-Colour *Flugzeugstoff* Lozenge** (Albatros D.Va) | Roller-printed dye on `1.36 m` wide woven linen bolts laid chordwise; **27 irregular 4/5/6-sided polygons** per repeat (**`12–22 cm` each**); muted organic dyes yellowed under clear dope/varnish; **40–50 mm chordwise rib tapes** in salmon pink (`#B87E78`), pale blue (`#7FA0B2`), or cross-cut lozenge! | **Upper:** Dark Green `#3B4D38`, Mauve `#5B4454`, Spice-Brown `#6D4535`, Slate Blue `#33425A`, Ochre `#8E774D`.<br>**Lower:** Sage `#7A8E70`, Pale Mauve `#84707E`, Warm Tan `#B29F6E`, Sky Blue `#6E8CA4`, Salmon `#A47876` | `0.00` | `0.56–0.74` (clear-varnished linen sheen; glossy `0.48` on over-varnished rib tapes) | Subtle roller-print ink bleed along polygon edges (`~4 mm`), crisp `1.36 m` stitched bolt lap seams, distinct raised `45 mm` rib tapes every `24 cm` breaking up the mosaic, backlit translucency (`0.18` upper / `0.28` lower) |
| **7. Molded Varnished Birch Plywood** (Albatros D.Va semi-monocoque hull) | Scarf-jointed `3-ply` birch veneer sheets (`~0.65 × 0.55 m` panels) pinned & glued over elliptical wooden formers, sealed with multiple coats of warm amber **spar varnish** | Golden honey-amber `#B48244` with **distinct panel-to-panel tone shifts** (`#926330` to `#C89854`), fine wavy birch veneer grain, dark scarf seams & subtle brass/steel pin lines | `0.00` | **`0.30–0.44`** (distinct satin-glossy amber spar varnish — visibly glossier than matte doped-linen wings!) | Subtle clearcoat-like specular (`SPECULAR 0.58`), crisp panel-joint micro-groove, soot darkening behind starboard Mercedes exhaust pipe, **strictly protected** from wing camo bleed across the spine! |
| **8. Spun / Engine-Turned Aluminum Cowlings & Enameled Sheet-Metal Noses** | Hammered & lathe-spun pure aluminum cowls (Camel, Triplane, N.17) or primed grey-green enameled sheet metal (Albatros D.Va nose, Dr.I cowl) | Bare aluminum `#BCC2C7` (darkened `#7A7E82` in recesses/oil); Albatros nose enamel `#7C867A` (chipped to `#B8BEC4`) | Bare cowl **`0.86–0.92`**; enameled nose `0.28` (chips `0.85`) | Bare cowl **`0.24–0.38`** (concentric lathe-turn swirls); enameled nose `0.42` | Concentric radial brushed/engine-turned swirl micro-normal + oil-filmed lower exhaust lip (`R=0.18`, dark amber `#2A1C0E`) — **MUST NEVER** be overwritten by procedural fabric camo! |
| **9. Laminated Propellers, Varnished Spruce Struts & Castor Oil** | Carved from `7–9` glued `20 mm` layers of mahogany/walnut (creating iconic contour-line stripes along blade faces!) + riveted brass tip sheathing; spruce interplane struts with black-enamel steel sockets; rotary engines eject **`~5.5–6.2 kg/hr` of warm amber-brown castor oil** | Mahogany `#482410` / `#6E3B1C` laminations + brass tip `#A88438`; spruce `#8E6434` + steel socket `#1E2022`; castor oil `#24170A` | Brass tips `0.88`, sockets `0.76`, wood `0.00` | Prop varnish **`0.24–0.32`**, struts `0.36–0.46`, **wet castor oil `0.18–0.26`**, dry mud `0.88–0.94` | Procedural 3D lamination-plane stripes on `PropBlades` (`sin(blade_depth / 0.018)`), longitudinal wood grain on struts & Camel mahogany deck, airflow-stretched glossy castor-oil streaks flowing aft from bottom cowl opening across belly, gear struts, axle fairing & lower wing roots! |

---

### 4.3 Zero-VRAM Shader & Architecture Fixes to Achieve Photoreal WW1 Camos

All six "plastic toy" defects can be eliminated **without inflating download size or adding new 4K textures** via four clean shader & pipeline upgrades:

#### Upgrade 1 — Preserve Baked Material Zones (`Metal Cowling`, `Wood Deck`, `Castor Oil`, `Rib Relief`) Under Procedural Liveries
Today, `airframe_pbr_core.gdshaderinc` blindly replaces `albedo`, clamps `raw_metal <= 0.06`, and destroys `raw_rough` whenever `livery_camo_pattern > 0`.
- **Clean solution (zero extra textures!):** The shipped 4K `ORM` texture (`roughness_tex` when `same_orm_tex == true`) ALREADY encodes `raw_metal` (`.b`) and `raw_rough` (`.g`) from `build_*_skin.py`!
  - On WW1 aircraft (`is_multi_wing` or a `ww1_material_mode` flag in `livery_surface_params.w`), **classify bare-aluminum cowling & nose cheek plates directly from `orig_raw_metal > 0.55`** BEFORE procedural camo runs:
    - Unless a camo explicitly paints the cowling (e.g., `extra_trim == checker-nose` or `ww1-bicolor-tail` nose ring, or Fokker Dr.I painted cowl), **preserve the baked brushed bare-aluminum cowling albedo/metallic/roughness** (`sopwith-camel`, `sopwith-triplane`, `nieuport-17`)!
  - Re-inject **physical doped-linen rib relief & tonal shading** (`rib_crown` / `rib_bay` + subtle rib-tape roughness contrast `R=0.56` on tapes vs `R=0.74` in bays) AFTER `af_eval_procedural_camo()` on all WW1 fabric zones (masked out on plywood leading-edge D-boxes, birch-plywood fuselages, and metal cowlings!).
  - Re-inject **rotary castor-oil belly/cowl streaks** (`rough = 0.20`, warm amber-brown darkening proportional to `exhaust_oil_cfg * wear_scale`) and **airfield grass-mud splatter** on lower wings/undercarriage AFTER procedural camo so custom liveries look authentically flown instead of fresh out of a plastic model box!

#### Upgrade 2 — Dedicated WW1 Doped-Linen Subsurface Backlighting (`BACKLIGHT`) & Internal Structure Silhouette
Godot 4's spatial shader provides native `BACKLIGHT` at essentially **zero extra GPU cost** when `fabric_mask > 0.1`:
- Compute a cheap analytical **internal wing-structure opacity mask** in model-local coordinates `(px, py, pz)` on WW1 wings and tailplanes (`is_ww1_fabric`):
  - **Wooden wing ribs:** every `0.20–0.24 m` along `abs(px)` (`rib_opaq` width `~24 mm`).
  - **Front & rear spruce main spars:** at `~18%` and `~62%` of local wing chord (plus rigid opaque leading-edge plywood D-box on forward `16–22%`!).
  - **Internal diagonal X-bracing bays:** faint cross-wires between front and rear spars!
- Set `BACKLIGHT = albedo * mix(vec3(1.15, 0.92, 0.62), vec3(1.0), 0.35) * translucency_strength * (1.0 - internal_structure_mask) * fabric_mask;` where `translucency_strength` scales inversely with pigment opacity (`~0.32` for Clear-Doped Linen, `~0.18` for lozenge/streaked/crimson, `~0.12` for dark PC10, `0.00` for plywood/metal!).
- Visual payoff: banking a Sopwith Camel, Fokker Dr.I, or Albatros D.Va across the sun immediately produces the unmistakable **warm backlit fabric glow showing dark internal ribs and spars** seen in every real Shuttleworth / Vintage Aviator flight photograph!

#### Upgrade 3 — Authentic WW1 Procedural Patterns (`airframe_livery_camo.gdshaderinc`)
1. **Fix `ww1_lozenge` (`pattern == 10`):**
   - Increase frequency **2.8×** (`lp = px * 6.4, pz * 6.6`) so polygons measure authentic **`14–19 cm`** (`6–8` across a chord) instead of `50 cm` blobs.
   - Add **chordwise `1.36 m` bolt-width phase offsets** (`bolt_id = floor(abs_px / 1.36)`) with subtle stitched seam lines.
   - Add **crisp `42 mm` chordwise rib tapes (*Rippenbänder*)** every `24 cm` across wings/tailplane (`col_tape` selectable: salmon pink, pale blue, or lozenge-cut linen with subtle raised bevel & sheen!).
   - Replace synthetic RGB mixes with the historically calibrated 5-colour upper/lower Methuen-derived palettes (Section 4.2), plus subtle roller-print edge bleed and fine linen weave.
2. **Fix `ww1_streaked` (`pattern == 11`):**
   - Rotate wing brush coordinates **`20°` off chordwise** and align fuselage side brush coordinates **near-vertical** (`~82°`).
   - Replace coarse 3-octave value noise with a **2-tier dry-brush generator**: (a) `85 mm` wide brush-stroke pass envelopes with longitudinal paint-depletion fade (heavy at start of stroke, thinning to reveal warm CDL / pale turquoise primer), modulated by (b) high-frequency `3–5 mm` anisotropic stiff-bristle hair streaks!
3. **Add dedicated `ww1_doped_linen` (`pattern == 14`) & `ww1_aluminum_dope` (`pattern == 15`) — retire WW2 `usaaf_solid` & `bare_metal` from WW1!**
   - **`ww1_doped_linen`:** Proper WW1 fuselage side coverage (PC10/crimson/blue/black wraps down the **entire fuselage flanks** down to the lower longeron `ny ~ -0.78`, keeping clear-doped linen strictly on the **belly underside** and **wing/tail undersides** — fixing the cream-sided Camel/Triplane bug immediately!), plus built-in hand-brushed pigment density variation, subtle rib-tape contrast, and preservation of bare aluminum cowlings & Camel mahogany decking!
   - **`ww1_aluminum_dope`:** Dedicated French Nieuport silver-doped linen (`M = 0.26–0.32`, `R = 0.48–0.58`, fine fabric weave, subtle rib shading, **zero** WW2 Alclad sheet-metal squares!), sharply contrasted against the spun bare-aluminum cowling (`M = 0.88`, `R = 0.26`).
4. **Fix `plywood-hull` (`extra_trim == 10/12`) on Albatros D.Va:**
   - Extend `hull_m` cleanly from behind the aluminum nose panels (`pz > af_nose_z + body_len * 0.22`) all the way back to the fin root (`pz < af_tail_z - body_len * 0.14`) and **protect the entire fuselage top spine** under the upper wing center section from wing-camo bleed!
   - Keep the forward nose (`pz <= af_nose_z + body_len * 0.22`) painted **Albatros pale grey-green enameled metal** (`#7C867A`, `M=0.30`, `R=0.42`, chipped edges) instead of sky-blue underside paint!
   - Author discrete **scarf-jointed birch plywood panels** (`~0.72 m` stations × `3` circumferential veneer panels) with distinct panel-to-panel honey-amber tone shifts, wavy birch grain, dark panel joints, brass tack rows, and satin-glossy amber spar varnish (`R = 0.32–0.42`).
5. **Disable WW2 metal `panel_cell` tiling on WW1 fabric** in `airframe_pbr_core.gdshaderinc` (`effective_panel_var` modulated by `(1.0 - fabric_mask)` and replaced by subtle per-rib-bay fabric tension variation!).
6. **Separate painted struts from `airframe` camo on Dr.I & Albatros**, or give them a dedicated strut/varnish role so lozenge & mauve wing patterns never project onto tubular struts.

#### Upgrade 4 — Procedural Wood, Laminated-Prop & Leather Finishes for `ExteriorHardware`
Extend `material_mode` (or add a lightweight `512×512` shared WW1 hardware trim map / procedural shader branches in `airframe_pbr_core.gdshaderinc`) so WW1 exterior hardware stops looking like flat molded plastic:
- **Laminated wooden propellers (`prop_wood`):** Procedural `20 mm` alternating dark-mahogany / light-walnut lamination bands + glossy varnish (`R=0.26`) + bright riveted brass leading-edge tip sheathing (`outer 35%` of blade radius).
- **Varnished spruce struts & Camel mahogany deck (`wood_strut`, `varnished_mahogany`):** Longitudinal wood grain + satin varnish (`R=0.34–0.44`) + dark steel end-ferrules.
- **Leather cockpit coaming (`leather`):** Creased oiled-leather grain normal + stitching + darker contact wear (`R=0.55–0.72`).
- **Doped-linen wheel covers (`wheel_*`):** Radial tension creases + valve-access patch + grass-mud rim weathering + optional pale-grey 1916–17 **Palmer Cord Aero** tyres on `nieuport-17` and `sopwith-triplane`.

---

## 5. Phased Implementation Roadmap (Recommended Follow-On Specs)

This research naturally decomposes into **two clean, independent engineering specs** (plus a future Wave 2 & reference-curation phase) so visual impact lands fast with low risk:

### Phase A — Candidate Spec: WW1 Material Realism, Doped-Linen Optics & Camo Shader Overhaul
- **Scope:** Pure shader, material preset, and livery manifest overhaul (zero exterior mesh rebuild required for Phase A, optional strut/hardware material refinement).
- **Files:** `game/assets/shaders/airframe_pbr_core.gdshaderinc`, `game/assets/shaders/airframe_livery_camo.gdshaderinc`, `src/IronSkies.FlightModel/Aircraft/AircraftMaterialFinishModel.cs`, `game/scripts/AircraftLiveryRuntime.cs`, `tools/textures/fleet_livery_camos.py`, `tools/textures/build_fleet_liveries.py`, regenerated WW1 `livery.json` manifests.
- **Deliverables:**
  1. Preserve baked metallic cowlings, mahogany decks, rib relief & castor-oil/soot/mud under procedural liveries on all 5 WW1 scouts.
  2. Add doped-linen `BACKLIGHT` subsurface translucency with internal wing rib/spar/bracing silhouette.
  3. Retire `usaaf_solid` & `bare_metal` from WW1; ship `ww1_doped_linen` (correct PC10 flank wrap, crimson over-streaked, clear linen) and `ww1_aluminum_dope` (satin pearlescent silver fabric, zero Alclad squares).
  4. Upgrade `ww1_lozenge` (true `14–19 cm` polygons, `1.36 m` bolts, `42 mm` rib tapes, authentic Methuen palettes), `ww1_streaked` (20° wing / vertical fuselage dry-brush bristle strokes), and `plywood-hull` (fix Albatros spine bleed & metal nose, rich scarf-jointed birch veneer).
  5. Add procedural laminated-prop, wood-strut, and creased-leather finishes for `ExteriorHardware`.
- **Gate & QA:** Zero VRAM increase, `< 0.08 ms` GPU budget delta, before/after Gallery comparison across all 5 WW1 planes in midday + backlit golden-hour lighting.

### Phase B — Candidate Spec: Hero 3D WW1 Weapons Kit, Optical Tube Sights, Ring-and-Bead Iron Sights & Authentic Windscreens
- **Scope:** Shared Blender weapon/sight kit + rebuild of all 5 WW1 LOD0–2 & hero cockpit GLBs + optical tube shader mode + cockpit geometry gate checks.
- **Files:** New `tools/blender/ww1_weapons_kit.py` + `1K` WW1 weapon/brass/leather trim atlas, `tools/blender/ww1_cockpit_common.py`, all five `tools/blender/build_*_{dr1,dva,nieuport17,triplane,camel}*.py`, `game/assets/shaders/cockpit_glass.gdshader`, `game/scripts/FighterCockpit.cs`, `tools/check_cockpit_geometry.py`.
- **Deliverables:**
  1. Replace low-poly donor gun bricks (`243–895` tris) with hero procedural **lMG 08/15** (`~2,400` tris: slotted jacket + visible barrel, stepped Maxim breech, brass feed chutes, *Durchladehebel* levers, leather *Stoßpolster* crash pads) and **Vickers Mk I Aero** (`~2,200` tris: fluted vs `3×9` louvred jacket, Hazelton booster, port fusee box, starboard crank handle, brass feed block, Constantinesco C.C. copper tubes & Camel humped breech fairing).
  2. Clean up `nieuport-17`'s empty overwing rail (remove on pure single-Vickers French baseline, and optionally wire `lewis_mk2_aero_foster` with `97-round` drum + Norman Vane as an RFC/dual-gun loadout using the existing `entente-303-lewis-ww1` belt!).
  3. Build hollow look-through **Aldis Mk II/III 1×** (Camel & Triplane), optional **Oigee 1×** (Dr.I & Albatros), and **Chrétien 1×** (Nieuport 17) optical tube sights powered by a dark-ink collimated reticle + exit-pupil vignette + castor-oil fouling mode in `cockpit_glass.gdshader`.
  4. Build true 3D harmonized **Ring-and-Bead / *Kreiskorn* spider sights** (fine wire concentric rings + aligned front bead on `125 m` boresight, true head-tracking parallax) on all 5 aircraft — eliminating the missing sights on Nieuport 17, Triplane, and Camel and fixing the wing-clipping ring on Albatros D.Va.
  5. Replace the clipping generic 3-panel brass box windscreen with authentic per-aircraft WW1 aero-screens (incl. Aldis pass-through cutout on Sopwith Camel & Triplane) and add clearance/alignment gates to `check_cockpit_geometry.py`.

### Phase C — Future Wave 2 Continuity
- The shared `ww1_weapons_kit.py`, `ww1_optical_tube` shader, and upgraded WW1 material shaders directly unlock Wave 2 Western Front icons (**Fokker D.VII** with twin lMG 08/15 + 4/5-colour lozenge, **SPAD XIII** with twin synchronized Vickers + French 5-colour camo, **Royal Aircraft Factory S.E.5a** with fuselage Vickers + Foster-mounted Lewis + Aldis + ring-and-bead, and **Bristol F.2B** with synchronized Vickers + rear Scarff-ring twin Lewis) with zero duplicated weapon/sight authoring.

---

## 6. Primary Historical & Technical Sources Consulted

- **lMG 08/15 ("Spandau") & German Sights:** *Beschreibung und Behandlung des Flugzeug-Maschinengewehrs 08/15* (Spandau/Idflieg, 1917–1918); Harry Woodman, *Early Aircraft Armament: The Aeroplane and the Gun up to 1918* (Smithsonian Institution Press, 1989); *Oigee Optische Anstalt Berlin* aerial sight manuals & Windsock Datafiles (*Fokker Dr.I*, *Albatros D.Va*).
- **Vickers Mk I Aero, Hazelton Booster, Constantinesco C.C. Gear, Lewis & Aldis:** British Air Ministry *Handbook on the .303-in. Vickers Machine Gun (Aeroplane Class C)* & *Constantinesco Synchronising Gear (C.C. Gear)* (1917–1918); Air Board *Notes on the Aldis Optical Sight Mk II/III* (1917); Australian War Memorial & RAF Museum Hendon artefact documentation; J. M. Bruce, *Sopwith Camel* / *Sopwith Triplane* / *Nieuport 17* (Windsock Datafiles).
- **French Armament & Chrétien Sight:** *Section Technique de l'Aéronautique (S.T.Aé.)* armament dossiers; US Army Ordnance *Handbook of Aircraft Armament* (1918) dimensions for the *Collimateur Chrétien* (`9 × 1 in`, 12-spoke deflection reticle).
- **WW1 Camouflage, Fabric Chemistry & Restorations:** Dan-San Abbott & Alan Toelle German 4-/5-colour *Flugzeugstoff* bolt/Methuen fabric analyses; Australian War Memorial (AWM) original Albatros D.Va `D.5390/17` & Pfalz D.XII fabric conservation reports; National Air and Space Museum (NASM) *Albatros D.Va* (Robert Mikesh) birch-plywood structural study; Paul Leaman *Fokker Dr.I Triplane* (*Wischtarnung* factory streaking); Ian Huntley & Bruce Robertson RFC/RNAS **PC10 / PC12 / NIVO** dope chemistry research; The Vintage Aviator Ltd. (TVAL) & Shuttleworth Collection airworthy WW1 restoration photography.
