# IL-2 Sturmovik: Great Battles Cockpit Reference Study

**Status:** Complete (20/20 overlapping flyable types audited; 70 visually verified reference screenshots stored locally; 6 non-IL-2 bombers documented; Waves 1–3 campaign Phases 1–2 and Phase 3 Tiers 1–2 shipped, `26/26` card audit 0 problems)

**Date:** 2026-12-11

**Related specs & playbooks:**
- [`docs/specs/0016-photoreal-cockpits.md`](../specs/0016-photoreal-cockpits.md) — 26/26 fleet hero cockpits, geometry gate, night lighting, and P-51D owner-review polish
- [`docs/aircraft-playbook.md`](../aircraft-playbook.md) — hero cockpit recipe and review loop
- [`docs/art/aircraft-references.md`](../art/aircraft-references.md) — open/PD flight manual and museum source registry

---

## 1. Purpose & Copyright Boundary

All 26 flyable aircraft in Iron Skies now ship dedicated 3D hero cockpits (`c32d412b`, spec 0016), verified by automated geometry gates and in-engine smoke/performance checks. The next quality leap is closing the visual-craft gap between "clean procedural simulator cockpit" and a lived-in, optically believable WW2 warbird office comparable to the best modern WW2 combat flight simulators — specifically **IL-2 Sturmovik: Great Battles** (1C Game Studios / 777 Studios).

> **CRITICAL COPYRIGHT & USAGE BOUNDARY**
>
> All screenshots of *IL-2 Sturmovik: Great Battles* collected for this study are **proprietary third-party reference images** stored strictly locally under the git-ignored directory `reference-photos/il2-bos-cockpits/` (with provenance metadata in `reference-photos/il2-bos-cockpits/manifest.json`).
>
> - **Allowed use:** Visual comparison, ergonomic/sightline study, material contrast calibration, lighting behaviour analysis, and craft inspiration during Iron Skies cockpit polish passes.
> - **Prohibited use:** NEVER commit, stage, copy, trace, sample textures/palettes directly from, or redistribute any image under `reference-photos/il2-bos-cockpits/` into the Iron Skies repository, builds, or documentation media. All Iron Skies cockpit geometry, dial atlases, and shaders remain 100% original project art under `LICENSE-ASSETS.md` (ADR-0015), guided by public-domain pilot manuals and open museum photos.

Every downloaded candidate image was checked for resolution (`>= 1920 px` wide across all 70 kept files, ranging `1920×1080` to `3840×2160`) and **individually visually audited** to confirm authentic in-cockpit *IL-2 Sturmovik: Great Battles* interiors (rejecting exterior airframe shots, UI screens, clay WIP renders, wrong variants/sims, and unrelated map screenshots). Sources were public, un-gated *Stormbirds* aircraft reviews (`stormbirds.blog`) and official 1CGS Developer Blogs (`il2sturmovik.com/news/`).

---

## 2. 26-Aircraft Coverage Matrix

### Overlapping Flyable Aircraft in IL-2 Sturmovik: Great Battles (20 / 20 Covered)

| Class | Iron Skies ID | IL-2 BoS Counterpart & Module | Local Refs (`reference-photos/il2-bos-cockpits/<id>/`) | Iron Skies Proof Folder | Notes / Exact Variant Delta |
| --- | --- | --- | --- | --- | --- |
| Allied Fighter | `spitfire-mk9` | Spitfire Mk IXe (*Bodenplatte*) / Mk IXc (*Normandy*) | **3** (`01-dials-reflection.jpg`, `02-gyro-sight.jpg`, `03-ixc-gyro-sight.jpg`) | [`spitfire-fix/`](../media/cockpits/spitfire-fix/), [`showcase/05b-cockpit-noon.jpg`](../media/showcase/05b-cockpit-noon.jpg), [`showcase/05-cockpit-dawn.jpg`](../media/showcase/05-cockpit-dawn.jpg) | Exact LF Mk IXe match; includes macro of dial glass reflections + 4K G.G.S. Mk IID gyro sight & windscreen bolts. |
| Allied Fighter | `spitfire-mk14` | Spitfire Mk XIVe (*Normandy* / Collector) | **4** (`01-forward-panel.jpg`, `02-angled-interior.jpg`, `03-right-side-interior.jpg`, `04-dusk-panel-closeup.jpg`) | [`spitfire-mk14-showcase/`](../media/cockpits/spitfire-mk14-showcase/), [`spitfire-fix/`](../media/cockpits/spitfire-fix/) | Exact Mk XIVe bubble-hood match (4K forward, port, full interior + dusk macro). |
| Allied Fighter | `p51d-25` | P-51D-15 Mustang (*Bodenplatte*) | **4** (`01-forward-panel.jpg`, `02-rear-headrest-dataplates.jpg`, `03-k14a-forward-panel.jpg`, `04-forward-flight.jpg`) | [`p51d-25-polish/`](../media/cockpits/p51d-25-polish/), [`p51d-showcase/`](../media/cockpits/p51d-showcase/) | Near-identical D-15 vs D-25 cockpit (both N-9 and K-14A gyro fits captured; D-25 adds rocket control box). |
| Allied Fighter | `p47d-25` | P-47D-28 (*Bodenplatte*) & P-47D-22 (*Normandy*) | **4** (`01-forward-panel-d28.jpg`, `02-forward-panel-d22.jpg`, `03-instruments-closeup.jpg`, `04-canopy-framing.jpg`) | [`p47d-showcase/`](../media/cockpits/p47d-showcase/), [`us-fix/`](../media/cockpits/us-fix/) | D-28 matches D-25 bubble canopy & K-14; D-22 macro provides crisp instrument/wiring/framing craft reference. |
| Allied Fighter | `p38j` | P-38J-25 Lightning (*Bodenplatte*) | **4** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-rear-canopy.jpg`, `04-angled-interior.jpg`) | [`p38j-showcase/`](../media/cockpits/p38j-showcase/), [`p38j/`](../media/cockpits/p38j/) | Exact P-38J-25 match (open control wheel, N-3B reflector, side-window X-brace, twin quadrant). |
| Allied Fighter | `tempest-v` | Tempest Mk V Series 2 (*Bodenplatte*) | **4** (`01-forward-panel.jpg`, `02-angled-autumn.jpg`, `03-cloudy-panel.jpg`, `04-banked-sight.jpg`) | [`tempest-showcase/`](../media/cockpits/tempest-showcase/), [`hawker-fix/`](../media/cockpits/hawker-fix/) | Exact Series 2 bubble match (tubular crash bar, hand-crank canopy wheel, Hawker panel). |
| Allied Fighter | `typhoon-1b` | Typhoon Mk Ib (*Normandy*) | **4** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-right-console.jpg`, `04-night-lighting.jpg`) | [`typhoon-showcase/`](../media/cockpits/typhoon-showcase/), [`hawker-fix/`](../media/cockpits/hawker-fix/) | Exact late sliding-bubble Typhoon Mk Ib (4K + macro left/right console bezels & dusk cockpit lights). |
| Axis Fighter | `bf109-g6` | Bf 109 G-6 Late (*Normandy*) & G-6/AS (Collector) | **3** (`01-forward-panel-g6late.jpg`, `02-forward-panel-g6as.jpg`, `03-angled-interior.jpg`) | [`bf109-showcase/`](../media/cockpits/bf109-showcase/), [`bf109-fix/`](../media/cockpits/bf109-fix/) | Exact Erla Haube + Revi 16 B match (both G-6 Late and 4K G-6/AS Erla bracing & RLM 66 panel). |
| Axis Fighter | `bf109-k4` | Bf 109 K-4 (*Bodenplatte*) | **2** (`01-forward-panel.jpg`, `02-night-lighting.jpg`) | [`bf109k4-showcase/`](../media/cockpits/bf109k4-showcase/), [`bf109-fix/`](../media/cockpits/bf109-fix/) | Exact K-4 match (official 1CGS daylight + UV *Schwarzlicht* / *Leuchtfarbe* night lighting). |
| Axis Fighter | `fw190-a8` | Fw 190 A-6 (*Normandy*, closest radial Anton cockpit to A-8) | **3** (`01-forward-panel-a6.jpg`, `02-anton-angled-interior-a6.jpg`, `03-banked-sight-a6.jpg`) | [`fw190-showcase/`](../media/cockpits/fw190-showcase/), [`fw190-fix/`](../media/cockpits/fw190-fix/) | Public Stormbirds A-8 coverage contained exterior shots only; A-6 shares the radial Anton cockpit geometry/materials (pair with `fw190-d9` refs for late blown hood & MW-50). |
| Axis Fighter | `fw190-d9` | Fw 190 D-9 (*Bodenplatte*) | **3** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-ez42-gunsight.jpg`) | [`fw190d9-showcase/`](../media/cockpits/fw190d9-showcase/), [`fw190-fix/`](../media/cockpits/fw190-fix/) | Exact D-9 match (official 1CGS Dev Blog #213 + EZ 42 gyro sight with wingspan table & leather arch). |
| Axis Jet | `me262-a1a` | Me 262 A (*Bodenplatte*) | **4** (`01-forward-panel.jpg`, `02-cockpit-photo-comp.jpg`, `03-dev-wip-1.jpg`, `04-dev-wip-2.jpg`) | [`me262-showcase/`](../media/cockpits/me262-showcase/), [`me262/`](../media/cockpits/me262/) | Exact Me 262 A match (including macro of edge chipping, paired Jumo dials, KG 13 grip wear, and low-sun grazing light). |
| Axis Jet | `ar234-b2` | Ar 234 B-2 (*Normandy*) | **4** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-right-console.jpg`, `04-night-lighting.jpg`) | [`ar234-showcase/`](../media/cockpits/ar234-showcase/) | Exact Ar 234 B-2 match (all 4K: glazed nose, offset yoke/Borduhr, port/starboard consoles, directional night lighting). |
| Twin Fighter | `mosquito-fb6` | Mosquito FB Mk VI (*Normandy*) | **4** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-right-console.jpg`, `04-night-lighting.jpg`) | [`mosquito-showcase/`](../media/cockpits/mosquito-showcase/), [`mosquito-fb6/`](../media/cockpits/mosquito-fb6/) | Exact FB Mk VI match (all 4K: pilot station, port sidewall, navigator station, localized night lamps). |
| Twin Fighter | `bf110-g4` | Bf 110 G-2 (*Kuban*, closest cockpit counterpart to G-4) | **2** (`01-rear-radio-cockpit-g2.jpg`, `02-rear-gunner-station-g2.jpg`) | [`bf110-showcase/`](../media/cockpits/bf110-showcase/), [`night-lighting/02-bf110-g4-night.jpg`](../media/cockpits/night-lighting/02-bf110-g4-night.jpg) | **Variant delta:** IL-2 models the day-destroyer **G-2** (no FuG 220 Lichtenstein radar scopes or night-fighter third crew seat); references cover the shared riveted RLM 66 greenhouse framing, radio rack, and rear gunner station. |
| Twin Bomber | `ju88-a4` | Ju 88 A-4 (*Moscow*) | **4** (`01-forward-panel.jpg`, `02-bombardier-lotfe7c.jpg`, `03-rear-gunner-mg81.jpg`, `04-night-lighting.jpg`) | [`ju88-showcase/`](../media/cockpits/ju88-showcase/) | Exact Ju 88 A-4 match (official 1CGS Dev Blog #125: pilot forward, Lotfe 7C bombardier, dorsal MG 81, UV night lighting). |
| Twin Bomber | `he111-h16` | He 111 H-16 (*Kuban*) | **3** (`01-forward-panel.jpg`, `02-cockpit-view.jpg`, `03-ground-panel-h16.jpg`) | [`he111-showcase/`](../media/cockpits/he111-showcase/) | Exact He 111 H-16 match (lower-left flight board + starboard engine cluster + aft braided cable looms). |
| Twin Attack | `a20g` | A-20B Boston III (*Kuban*, closest cockpit counterpart to A-20G) | **3** (`01-forward-panel-a20b.jpg`, `02-textured-cockpit-a20b.jpg`, `03-side-window-rain-a20b.jpg`) | [`a20g-showcase/`](../media/cockpits/a20g-showcase/) | **Variant delta:** IL-2 models the glazed-nose **A-20B** rather than the solid-gun-nose **A-20G-25**; canopy arch, Interior Green finish, twin R-2600 throttle quadrant, and main panel ergonomics are directly comparable (A-20G adds solid nose gun armament panel & N-3/Mk VIII reflector). |
| Transport | `c47` | C-47A Skytrain (Collector) | **4** (`01-forward-panel.jpg`, `02-left-console.jpg`, `03-right-details.jpg`, `04-night-uv.jpg`) | [`c47-showcase/`](../media/cockpits/c47-showcase/) | Exact C-47A match (all 4K: V-windscreen, quilted soundproofing, Sperry autopilot macro, UV tube night lighting). |
| Transport | `ju52-3m` | Ju 52/3m g4e (Collector) | **4** (`01-forward-panel.jpg`, `02-pilot-left-seat.jpg`, `03-center-pedestal-dual-yoke.jpg`, `04-instrument-panel-angled.jpg`) | [`ju52-3m-showcase/`](../media/cockpits/ju52-3m-showcase/) | Exact Ju 52/3m g4e match (official Dev Blogs #133/#141 + Stormbirds: corrugated RLM 02, wood-rim yokes, tri-motor cluster). |

**Total collected & verified:** **20 / 20 overlapping aircraft**, **70 screenshots** (`1920×1080` to `3840×2160`), `0` tiny/corrupt/exterior/mislabeled images.

### Heavy & Medium Bombers Unavailable as Flyables in IL-2 Great Battles (6 Types — Excluded Honestly)

No fake directories or non-IL-2 imagery were placed under `reference-photos/il2-bos-cockpits/` for these 6 types:

| Iron Skies ID | IL-2 Great Battles Status | Iron Skies Proof Folder | Open / Public-Domain Primary Reference Alternatives |
| --- | --- | --- | --- |
| `b17g` | **Not present** in IL-2 Great Battles | [`b17g-showcase/`](../media/cockpits/b17g-showcase/) | USAAF *Pilot's Flight Operating Instructions for Army Model B-17F/G* (T.O. 01-20EF-1, PD); National Museum of the USAF (NMUSAF) 360° cockpit panoramas (PD/US Gov). |
| `b24j` | **Not present** in IL-2 Great Battles | [`b24j-showcase/`](../media/cockpits/b24j-showcase/) | USAAF *Pilot's Flight Operating Instructions for B-24D/J* (AN 01-5EE-1, PD); NMUSAF *Strawberry Bitch* cockpit photos (US Gov PD). |
| `b25j` | **AI-only** (`B-25D` in *Bodenplatte*/*Normandy*; no flyable 3D cockpit) | [`b25j-showcase/`](../media/cockpits/b25j-showcase/) | USAAF *Pilot's Flight Operating Instructions for B-25C/D/J* (AN 01-60GB-1 / AN 01-60GE-1, PD); NMUSAF & Smithsonian NASM CC0 photos. |
| `b26b` | **AI-only** (`B-26` in *Normandy*; no flyable 3D cockpit) | [`b26b-showcase/`](../media/cockpits/b26b-showcase/) | USAAF *Pilot's Flight Operating Instructions for B-26B/C* (AN 01-35EB-1, PD); NMUSAF *Flak-Bait* / NASM CC0 archival photos. |
| `lancaster-b1` | **Not present** in IL-2 Great Battles | [`lancaster-b1-showcase/`](../media/cockpits/lancaster-b1-showcase/), [`night-lighting/04-lancaster-b1-night.jpg`](../media/cockpits/night-lighting/04-lancaster-b1-night.jpg) | Air Ministry *A.P. 2062A-P.N., Pilot's Notes for Lancaster Mark I & III* (Crown/historical reference); Imperial War Museum & RAF Museum Hendon/Cosford cockpit references. |
| `halifax-b3` | **Not present** in IL-2 Great Battles | [`halifax-b3-showcase/`](../media/cockpits/halifax-b3-showcase/) | Air Ministry *A.P. 1719C-P.N., Pilot's Notes for Halifax III & VII*; Yorkshire Air Museum & RAF Museum archival cockpit references. |

---

## 3. Side-by-Side Craft & Visual-Gap Audit (6 Concrete Pillars)

Direct side-by-side inspection of Iron Skies' 26 hero cockpit captures (`docs/media/cockpits/*-showcase/`, `spitfire-fix/`, `p51d-25-polish/`, `docs/media/showcase/05-cockpit-dawn.jpg`, and `night-lighting/`) against our 70 IL-2 Great Battles references reveals that **our Spitfire LF Mk IX (`spitfire-mk9`) is already close to the target bar**, while the remaining 25 aircraft share specific, systematic visual gaps driven largely by shared shaders, atlas aspect ratios, and coarse framing geometry.

### Pillar 1 — Eyepoint Ergonomics, Coaming Height & Windscreen Framing

- **What IL-2 BoS gets right:**
  - **Smooth extruded arches & structural gussets:** Every windscreen arch (`spitfire-mk9`, `p51d-25`, `p47d-25`, `tempest-v`, `typhoon-1b`, `bf109-g6`, `fw190-d9`, `a20g`) is a continuous curved channel or stamped profile with visible hex bolts/rivets, interior flange depth, and corner gussets (`bf109-g6/02-forward-panel-g6as.jpg`, `spitfire-mk9/03-ixc-gyro-sight.jpg`).
  - **Sculpted leather crash pads & coaming bulk:** Look at `fw190-d9/01-forward-panel.jpg`, `fw190-a8/01-forward-panel-a6.jpg`, and `he111-h16/01-forward-panel.jpg` — the crash roll has plump organic cross-section, subtle stitched seams, and warm worn tan/brown leather grain that breaks up the silhouette against dark RLM 66.
  - **Realistic over-nose sightlines & cabin proportions:** In glazed cabins (`ar234-b2`, `ju88-a4`, `he111-h16`, `c47`, `ju52-3m`), the instrument board sits cleanly integrated into the fuselage framing rather than reading as a floating rectangular box on thin struts.
- **Concrete gaps observed in Iron Skies:**
  - **Visibly faceted polygonal canopy bows:** `p47d-showcase/01`, `me262-showcase/01`, `ar234-showcase/01`, `bf110-showcase/01`, `ju88-showcase/01`, `he111-showcase/01`, and `a20g-showcase/01` show 6–10 segment polygonal canopy hoops with flat faceted bends and no bolt heads or inner flange lip (compare `p47d-showcase/01` vs IL-2 `p47d-25/01-forward-panel-d28.jpg`).
  - **Chunky, un-detailed windscreen posts on twins/fighters:** `p38j-showcase/01` has thick smooth olive-green arch rails with zero fasteners, whereas IL-2 `p38j/01-forward-panel.jpg` shows recessed rivets, red canopy latches, and slim bevelled windscreen mullions.
  - **Floating box-style instrument pedestals in glazed bombers:** In `ar234-showcase/01`, `ju88-showcase/01`, and `he111-showcase/01`, the main instrument panel reads as a uniform dark rectangle on two vertical rods inside a very sparse greenhouse, lacking the asymmetric, wrap-around RLM 66 fairing, offset Borduhr yoke (`ar234-b2/01`), and overhead leather roll (`he111-h16/01`).
  - **Bright spot:** `spitfire-mk9` (`05b-cockpit-noon.jpg` / `05-cockpit-dawn.jpg`) and `p51d-25` post-polish (`p51d-25-polish/13-ingame-forward.jpg`) already have strong over-nose sightlines and clean windscreen proportions.

### Pillar 2 — Instrument Faces, Depth & Bezel Optics

- **What IL-2 BoS gets right:**
  - **Physical bezel recess & subtle curved glass glare:** Macro shots (`spitfire-mk9/01-dials-reflection.jpg`, `typhoon-1b/02-left-console.jpg`, `p47d-25/03-instruments-closeup.jpg`, `me262-a1a/02-cockpit-photo-comp.jpg`, `c47/03-right-details.jpg`) show deep chamfered bezels (`6–12 mm` recessed face behind the rim), 3D stepped needle hubs, slotted mounting screws at all four corners, and faint specular reflections across the instrument glass so dials read as real enclosed glass canisters rather than flat printed stickers.
  - **Color-coded Luftwaffe & RAF bezel rings:** German engine instruments (`me262-a1a/02`, `ju52-3m/03`, `bf109-g6/03`, `he111-h16/03`) use distinct red (*Druck*), yellow (*Kraftstoff*), green (*Kühlstoff*), and blue (*Sauerstoff*) bezel paint with chipped metallic rims; RAF panels (`spitfire-mk9/01`, `typhoon-1b/03`) contrast brass/olive/yellow oil & radiator gauges against matte black blind-flying dials.
  - **Dark, high-contrast artificial horizons:** Every Sperry / Fl 22415 horizon in IL-2 uses a **deep matte-black background** (`~0.015–0.025` linear) with crisp thin white pitch bars and subtle specular glass over the recessed sphere (`spitfire-mk9/01`, `typhoon-1b/02`, `bf109-k4/01`).
- **Concrete gaps observed in Iron Skies (with exact root causes):**
  1. **Overly bright flat-grey artificial horizon disk (`game/assets/shaders/cockpit_horizon.gdshader:16`):** Across virtually all 25 non-Spitfire-IX cockpits (`p47d`, `tempest`, `typhoon`, `p38j`, `bf109`, `fw190`, `me262`, `ar234`, `mosquito`, `bf110`, `ju88`, `he111`, `a20g`, `c47`, `ju52-3m`, `spitfire-mk14`), the artificial horizon pops out as a bright pale grey-white bullseye because `cockpit_horizon.gdshader` sets `vec3 light = vec3(0.205, 0.192, 0.150)` (~49% sRGB) and lacks a glass/shadow vignette.
  2. **Squashed, blurry rectangular placards across non-P-51D aircraft:** Clearly visible in `p47d-showcase/01` (`FUEL SELECTOR`), `tempest-showcase/01` (`GYRO GUNSIGHT MK IIE`), `typhoon-showcase/01`, `p38j-showcase/01`, `bf109-showcase/01`, `fw190-showcase/01`, `ju88-showcase/01`, `he111-showcase/01`, `c47-showcase/01`, and `ju52-3m-showcase/01`. The root cause is identical to what P-51D fixed on 2026-12-11 (`P51_PLACARD_SIZES` in `build_p51d_cockpit.py`): square atlas cells mapped onto 3:1–5:1 placard plates blur and stretch horizontally.
  3. **Fleet-wide mirrored / back-facing dial risk (known spec 0016 follow-up):** All 26 `build_*_cockpit.py` scripts call `mesh_object()` (`tools/blender/aircraft_common.py:160`), which runs `recalc_face_normals` — on single-face planar quads, Blender flips normals arbitrarily and reverses loop winding. Only `build_p51d_cockpit.py` currently converts all dial/placard/needle quads to `card()` meshes and enforces a build-time `audit_cards()` gate; the **22 other `fighter_dial_atlas.py`-driven builders** (`bf109`, `bf109_k4`, `fw190`, `fw190d9`, `p47d`, `typhoon`, `me262`, `p38j`, `mosquito_fb6`, `bf110`, `ar234`, `a20g`, `ju88`, `b25j`, `b26b`, `he111`, `c47`, `b17g`, `b24j`, `lancaster_b1`, `halifax_b3`, `ju52_3m`) plus `spitfire_mk14` and `tempest` still need automated winding/mirroring verification!

### Pillar 3 — Material Contrast, Albedo Calibration & Edge Wear

- **What IL-2 BoS gets right:**
  - **Strong roughness & tonal separation between material families:** Ultra-matte crinkle black instrument boards (`roughness ~0.82–0.90`) contrast sharply against satin-enamel painted interiors (`RAF Interior Green`, `USAAF Interior Green / Dull Dark Green`, `RLM 66` slate grey, `RLM 02` grey-green; `roughness ~0.48–0.62`), glossy Bakelite/painted control knobs, and raw scuffed aluminum.
  - **Localized, physically motivated edge wear & contact grime:** Look at `me262-a1a/02-cockpit-photo-comp.jpg`, `typhoon-1b/02-left-console.jpg`, `ar234-b2/02-left-console.jpg`, and `ju52-3m/03-center-pedestal-dual-yoke.jpg`: bare silver-aluminum chipping clusters tightly along **convex sheet-metal folds, canopy rail corners, stick grip heads, throttle quadrants, jettison handles, and rudder heel plates**, while dark oil/grease settles into recessed screw pockets and floor corners.
  - **Restrained control-knob saturation:** Red jettison handles and yellow/blue German control knobs look painted and subtly scuffed rather than neon-plastic.
- **Concrete gaps observed in Iron Skies:**
  - **Isotropic procedural noise instead of edge-targeted wear (`game/assets/shaders/cockpit_finish.gdshader`):** The shared shader (`cockpit_finish.gdshader`, used on 25/26 aircraft while only `spitfire-mk9` uses `spitfire_cockpit_finish.gdshader`) generates uniform world-space cell noise (`local_pos * 390.0`) with zero convex-edge mask. As a result, painted structures (`spitfire-mk14-showcase/02`, `bf109-showcase/02`, `a20g-showcase/01`, `c47-showcase/01`, `ju52-3m-showcase/01`) read as overly clean, matte-plastic blocks with flat uniform color.
  - **Overly saturated primary control colors & shiny un-weathered aluminum:** Red jettison handles (`tempest-showcase/01`, `spitfire-mk14-showcase/01`, `bf109-showcase/02`), bright yellow warning strips (`ju88-showcase/01`, `he111-showcase/01`, `a20g-showcase/01`), and flat light-grey throttle pedestals (`c47-showcase/01`, `ju52-3m-showcase/01`) read slightly toy-like next to IL-2's muted, scuffed enamel.

### Pillar 4 — Cockpit Clutter & Secondary Plausible Plumbing

- **What IL-2 BoS gets right:**
  - **Functional mechanical "visual busyness" in peripheral vision:** Corrugated rubber oxygen hoses (`p51d-25/04`, `p38j/01`), corrugated canvas defroster ducts & diamond-quilted cabin insulation (`c47/02-left-console.jpg`, `a20g/03-side-window-rain-a20b.jpg`), braided wire looms clamped along sidewalls (`he111-h16/02`, `ju52-3m/02`, `mosquito-fb6/02`), exposed wiring bundles behind the coaming (`p47d-25/03`), knurled canopy hand-cranks & window X-braces (`tempest-v/01`, `p38j/02`), canvas/leather stick gaiter folds, and stamped inspection dataplates (`p51d-25/02`, `ar234-b2/03`).
- **Concrete gaps observed in Iron Skies:**
  - Sidewalls in `spitfire-mk14-showcase/02`, `bf109-showcase/02`, `a20g-showcase/01`, `bf110-showcase/01`, `c47-showcase/01`, and `ju52-3m-showcase/01` show large bare painted panels between widely spaced structural ribs, with minimal cabling, hose runs, or sidewall stencils.
  - Conversely, `spitfire-mk9` (round 2 polish: pleated rubber bellows boot, cord-wrapped spade grip, 9 side-console stencils, braided radio leads) already demonstrates how transformative a small geometry/stencil clutter budget is without blowing frame time.

### Pillar 5 — Reflector Gunsight & Glass Realism

- **What IL-2 BoS gets right:**
  - **Optical combiner delicacy:** Compare IL-2's `spitfire-mk9/03-ixc-gyro-sight.jpg`, `p47d-25/01-forward-panel-d28.jpg`, `bf109-g6/01-forward-panel-g6late.jpg`, and `fw190-d9/03-ez42-gunsight.jpg` — the combiner glass is nearly invisible face-on, reveals a crisp faint green/cyan edge bevel only at the perimeter (`1–2%` width), is clamped by slim sculpted side prongs, and projects a translucent warm-amber/orange reticle with gentle optical falloff.
  - **Mechanical sight craft:** Knurled brass/black `RANGE` and `BASE` drums (`typhoon-1b/03`), detailed sun-filter hinges (`fw190-a8/03`, folded down with subtle translucent green glass), and worn lens hoods.
- **Concrete gaps observed in Iron Skies:**
  - **Visible grey-bordered combiner box (`game/assets/shaders/cockpit_glass.gdshader:19,52`):** On the 25 aircraft using `cockpit_glass.gdshader` (unlike `spitfire-mk9`, which uses `spitfire_canopy_glass.gdshader`), `edge = 1.0 - smoothstep(0.006, 0.048, ...)` adds `0.22 * edge` opacity around a wide 4.8% border and `ALPHA += mark` makes the reticle read as a thick opaque white-yellow decal stuck to a grey-framed card (clearly visible on `p47d-showcase/01`, `typhoon-showcase/01`, `p38j-showcase/01`, `bf109-showcase/01`, `fw190-showcase/01`, `me262-showcase/01`, `bf110-showcase/01`, `a20g-showcase/01`).
  - **Chunky Revi 16 B sun-filter slab:** On `bf109-showcase/01`, `bf109k4-showcase/01`, `fw190-showcase/01`, `fw190d9-showcase/01`, and `me262-showcase/01`, the upright rectangular sun-filter frame sits as a heavy opaque-rimmed box directly above the combiner glass, partially cluttering the aiming window.
  - **Canopy reflections & micro-scratches:** `spitfire-mk9` (`05-cockpit-dawn.jpg`) already ships Schlick Fresnel + aircraft-local reflection maps via `spitfire_canopy_glass.gdshader` (+0.15 ms, 0 extra draw calls); the other 25 aircraft still use the simpler `cockpit_glass.gdshader` without interior reflection tint or subtle Perspex micro-scratches.

### Pillar 6 — Night Lighting & Ambient Bounce Integration

- **What IL-2 BoS gets right:**
  - **Localized hooded lamp pools + unlit upper framing:** Compare `ar234-b2/04-night-lighting.jpg`, `bf109-k4/02-night-lighting.jpg`, `ju88-a4/04-night-lighting.jpg`, `mosquito-fb6/04-night-lighting.jpg`, and `c47/04-night-uv.jpg`. Hooded instrument lamps and UV tubes throw **tight, directional pools of light onto the dials and consoles only**, with subtle grazing specular on the lower sill/rail — leaving the upper windscreen arch, canopy glass, and cockpit floor dark so outside night visibility stays crisp and dramatic.
  - **Dial contrast:** Pale-green *Leuchtfarbe* / yellow-green USAAF fluorescent markings glow crisply against pitch-black dial faces (`~0.01` linear), with zero bloom halo and zero washed-out horizon sphere.
- **Concrete gaps observed in Iron Skies (`docs/media/cockpits/night-lighting/01..04.jpg`):**
  - **Over-broad omnidirectional flood wash:** In `01-spitfire-mk9-night.jpg` (bright crimson wash lighting up the entire upper windscreen arch, canopy bows, and floor) and `03-p51d-25-night.jpg` (bright orange-red rails/sidewalls), the `OmniLight3D` flood illuminates the entire canopy frame instead of staying confined to the panel & consoles.
  - **Glowing horizon lower half at night:** Because `cockpit_horizon.gdshader` uses `vec3 light = vec3(0.205, 0.192, 0.150)`, the night floodlight lights up the lower half of the artificial horizon ball as a bright red/amber/violet semicircle (`01-spitfire-mk9-night.jpg`, `02-bf110-g4-night.jpg`, `03-p51d-25-night.jpg`, `04-lancaster-b1-night.jpg`), breaking the clean dark-face luminescent look.
  - **Un-dimmed bright yellow placards at night:** Flat yellow warning plates (`02-bf110-g4-night.jpg`, `04-lancaster-b1-night.jpg`) catch excessive flood energy and read as bright yellow rectangles.

---

## 4. Prioritized Action Plan / Cockpit Polish Backlog

Ranked by **visual impact per engineering hour** across the 26-aircraft fleet (preserving zero frame-time regression and 100% deterministic gates):

### Phase 1 — Automated Fleet-Wide Card, Winding & Placard-Aspect Audit — DONE (`e7e5ac32`, `15d8d5ed`, `3bfce61a`, `d96e8473`)

1. **Shared `tools/blender/cockpit_card_audit.py` + `audit_cards()` (done in `e7e5ac32`, completed fleet-wide through `3bfce61a`/`d96e8473`):** every builder constructs dial faces, needles, placards, and reflectors with explicit front-facing vertex winding; **all 26/26 cockpits pass `audit_cards` at 0 problems** (`docs/media/cockpits/fleet-card-audit/AUDIT.md`, `il2-polish-allied-t1/`, `il2-polish-jets-twins/`, `il2-polish-glazed-cabins/`).
2. **Audit and fix all remaining 25 `build_*_cockpit.py` builders** (prioritizing the 22 `fighter_dial_atlas.py` builders flagged in spec 0016's P-51D follow-up: `bf109`, `bf109_k4`, `fw190`, `fw190d9`, `p47d`, `typhoon`, `me262`, `p38j`, `mosquito_fb6`, `bf110`, `ar234`, `a20g`, `ju88`, `b25j`, `b26b`, `he111`, `c47`, `b17g`, `b24j`, `lancaster_b1`, `halifax_b3`, `ju52_3m`, plus `spitfire_mk14` and `tempest`). Every build must fail unless 100% of dial/placard cards face the pilot eye, read upright, and are unmirrored.
3. **Generalize `P51_PLACARD_SIZES` in `tools/blender/fighter_dial_atlas.py`** so every rectangular placard across the fleet renders at its actual plate aspect ratio (3:1–5:1), eliminating all stretched/blurry stencils in one shared generator pass.
4. **Verify `FighterCockpit.SetAngle` tilted-needle rotation** works uniformly across every non-vertical instrument panel and sub-panel.

### Phase 2 — Shared Shader, Horizon, Combiner & Night-Lighting Pass — DONE (`1d0d1e1e`, `docs/media/cockpits/il2-shader-pass/`)

1. **Fix `game/assets/shaders/cockpit_horizon.gdshader`:** Darken the lower hemisphere albedo (`vec3 light` from `(0.205, 0.192, 0.150)` down to `~(0.048, 0.046, 0.042)` linear), add a subtle radial bezel-shadow vignette (`smoothstep(0.72, 1.0, length(p))`), and add faint diagonal glass specular glint so all 26 artificial horizons match IL-2's deep matte-black Sperry/Fl 22415 look in both day and night.
2. **Upgrade shared `game/assets/shaders/cockpit_glass.gdshader` to match `spitfire_canopy_glass.gdshader`:**
   - Narrow combiner edge tint from `4.8%` (`smoothstep(0.006, 0.048, ...)`) to a crisp `1.4%` beveled optical green/cyan rim and remove the grey-box alpha wash.
   - Switch reticle blending to clean warm-amber additive/emissive falloff (`spitfire_canopy_glass` style) with realistic subtle glare instead of opaque white-yellow decal alpha.
   - Add lightweight Schlick Fresnel sky/sun reflection tint on interior canopy glazing (matching `SkyAtmosphereApplier` dawn/dusk warmth already proven on `spitfire-mk9`).
3. **Upgrade shared `game/assets/shaders/cockpit_finish.gdshader` (generalizing `spitfire_cockpit_finish.gdshader`):**
   - Replace scattered isotropic noise flecks with **curvature/bevel-weighted metallic edge wear** (baking a convex-edge mask into `UV2.y` alongside contact AO in `UV2.x` during Blender export, with zero extra textures!).
   - Separate roughness/albedo presets cleanly: ultra-matte crinkle panel (`0.84–0.90`), satin-enamel interior paint (`0.52–0.60`), scuffed bare aluminum edges (`metallic 0.78`, `roughness 0.30`), and slightly desaturated enamel reds/yellows for handles and placards.
4. **Refine night lighting attenuation (`FighterCockpit.cs` / `SpitfireCockpit.cs`):**
   - Replace broad un-hooded canopy-washing `OmniLight3D` flood energy with tighter panel-directed `SpotLight3D` cones (or shorter attenuation radius + lower-cockpit offset below the glare shield) so upper windscreen arches and canopy bows stay dark at night while panels and consoles sit in realistic hooded pools, matching IL-2's `ar234-b2/04`, `bf109-k4/02`, `ju88-a4/04`, and `mosquito-fb6/04`.

### Phase 3 — Hero-Fighter & Glazed-Cabin High-Impact Geometry Polish

Working in descending flight-hours priority, compare each aircraft side-by-side against `reference-photos/il2-bos-cockpits/<id>/`:

1. **Tier 1 Top-Flown Fighters — DONE (`0b7b144e` Axis, `15d8d5ed` Allied; `docs/media/cockpits/il2-polish-axis-t1/`, `il2-polish-allied-t1/`):**
   - Increase canopy-arch sweep subdivisions (from 8–10 facets to 24–32 smooth segments) and add recessed flange lip + hex bolts/rivets (`p47d-25`, `p38j`, `bf109-g6/k4`, `fw190-a8/d9`).
   - Recess instrument faces `6–10 mm` behind beveled 3D bezels with 4 corner screws and a subtle curved cover-glass quad (`spitfire-mk9/01`, `typhoon-1b/02`, `me262-a1a/02` bar).
   - Slim the Revi 16 B sun-filter hinge & fold/tint it realistically (`bf109-g6/k4`, `fw190-a8/d9`, `me262-a1a`), sculpt thicker stitched leather crash pads (`fw190-a8/d9`, `tempest-v`, `typhoon-1b`), and add high-visibility peripheral clutter (corrugated oxygen hoses, braided looms, knurled trim/canopy handwheels, rudder heel-plate wear).
   - Finish the remaining P-51D exterior `CanopyHoodFrame` skirt trim tracked in spec 0016 item 4.
2. **Tier 2 Jets, Twins & Glazed Cabins — DONE (`3bfce61a` Jets/Twins, `d96e8473` Glazed Cabins; `docs/media/cockpits/il2-polish-jets-twins/`, `il2-polish-glazed-cabins/`):**
   - Smooth polygonal greenhouse arches and add corner gussets/rivets (`ar234-b2`, `bf110-g4`, `ju88-a4`, `he111-h16`, `a20g`, `c47`).
   - Integrate floating bomber/jet instrument boards into sculpted side fairings, add color-coded Luftwaffe dial bezels (`me262-a1a`, `ar234-b2`, `ju88-a4`, `he111-h16`, `ju52-3m`), and add quilted sidewall padding / corrugated ducts on `c47` and `a20g`.
3. **Tier 3 Non-IL-2 Heavy/Medium Bombers (`b17g`, `b24j`, `b25j`, `b26b`, `lancaster-b1`, `halifax-b3`):**
   - Automatically inherit all Phase 1 (card/placard audit) and Phase 2 (horizon, glass, edge-wear, directional night lighting) upgrades; apply geometry/framing polish against NMUSAF/NASM/RAF Museum PD photos and pilot manuals.

---

## 5. Worker Side-by-Side Review Loop

Future cockpit polish workers can inspect the local IL-2 reference shots alongside Iron Skies' current captures in one quick check before and after rebuilding a cockpit:

```bash
id="bf109-g6"   # e.g. spitfire-mk9, p51d-25, bf109-g6, fw190-d9, p38j, tempest-v, me262-a1a, c47

# 1. Inspect available local IL-2 Great Battles references (git-ignored, proprietary — reference only!)
jq -r --arg id "$id" '.images[] | select(.aircraft_id == $id) | "\(.file) (\(.width)x\(.height)) — \(.view_type): \(.audit_note)"' \
  reference-photos/il2-bos-cockpits/manifest.json

# 2. List matching Iron Skies proof captures for side-by-side inspection (open pairs with image viewer / read_file)
ls -1 "reference-photos/il2-bos-cockpits/$id/" \
      docs/media/cockpits/*"${id%%-*}"*/01-forward-panel-after.jpg 2>/dev/null

# 3. After editing tools/blender/build_<type>_cockpit.py or cockpit shaders, reimport and capture fresh pilot-eye proof:
godot --headless --path game --import
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 \
  --python tools/blender/check_cockpit_geometry.py -- --aircraft "$id"
./tools/cockpit_smoke_test.sh "$id"
```

Always confirm `git status -s` shows **zero** paths under `reference-photos/` before committing any cockpit or documentation change.
