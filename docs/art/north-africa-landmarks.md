# North Africa Landmark References & Provenance (Spec 0025 Phase 3b + 2026-12-29 Overhaul)

**Updated:** 2026-12-29  
**Scope:** Mid-1944 colour-only PBR (`0` textures, packed `LandmarkPackedSingle` `<= 4.0 MB` per GLB, `meshes/generate_lods=false`, all light stone/alabaster/limewash tones calibrated `<= 0.43` linear RGB for AgX) landmarks authored for `egypt-delta-1944`, `libya-1944`, `tunisia-1944`, and `algeria-morocco-1944`.  
**Originals policy (ADR-0015):** All `.glb` geometry and builders under `tools/blender/landmarks/` are original in-house procedural assets anchored strictly to pinned OpenStreetMap footprints (`ODbL 1.0`), Copernicus DEM `GLO-90` terrain relief, and factual historical/architectural dimensions. No third-party image, scan, texture, or `CC BY-SA` / `NC` / `ND` / `FAL` source material is embedded or traced.

---

## Asset metrics & `check_fit.py` verification

| Landmark ID | Region | OSM Anchor | Size (m) / Heading | LOD0 / LOD1 / LOD2 tris | Packed GLB bytes | Plan IoU | Centroid Δ (m) | Starts (`globe_only`) |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| `giza-great-pyramid` | `egypt-delta-1944` | `way/4420397` (`egypt-261207.osm.pbf`) | `264.30 × 257.53`, `341.10°` | `27140 / 6696 / 156` | `2,637,264` | `0.9902` | `(0.300, 0.461)` | `landmark-egypt-giza-great-pyramid` |
| `giza-khafre-pyramid` | `egypt-delta-1944` | `way/4420396` (`egypt-261207.osm.pbf`) | `240.38 × 240.16`, `341.04°` | `23662 / 5812 / 156` | `2,295,780` | `0.9977` | `(0.128, 0.045)` | `landmark-giza-khafre-pyramid` |
| `giza-menkaure-pyramid` | `egypt-delta-1944` | `way/4420398` (`egypt-261207.osm.pbf`) | `112.99 × 108.81`, `341.51°` | `14668 / 4006 / 168` | `1,452,544` | `0.9932` | `(0.235, 0.078)` | `landmark-giza-menkaure-pyramid` |
| `giza-sphinx` | `egypt-delta-1944` | `way/540058405` (`egypt-261207.osm.pbf`) | `86.07 × 21.67`, `71.53°` | `2876 / 1592 / 580` | `280,528` | `0.8926` | `(0.571, 0.181)` | `landmark-giza-sphinx` |
| `giza-queen-g1a-hetepheres` | `egypt-delta-1944` | `way/198032492` (`egypt-261207.osm.pbf`) | `50.59 × 49.70`, `341.58°` | `4724 / 1544 / 84` | `480,264` | `0.9894` | `(0.120, 0.040)` | `landmark-giza-queen-g1a-hetepheres` |
| `giza-queen-g1b-meritites` | `egypt-delta-1944` | `way/219797724` (`egypt-261207.osm.pbf`) | `53.37 × 52.24`, `341.64°` | `4788 / 1544 / 84` | `485,472` | `0.9921` | `(0.063, 0.023)` | `landmark-giza-queen-g1b-meritites` |
| `giza-queen-g1c-henutsen` | `egypt-delta-1944` | `way/219797726` (`egypt-261207.osm.pbf`) | `54.29 × 52.60`, `341.25°` | `4976 / 1628 / 84` | `505,664` | `0.9738` | `(0.569, 0.193)` | `landmark-giza-queen-g1c-henutsen` |
| `giza-queen-g3a` | `egypt-delta-1944` | `way/25416060` (`egypt-261207.osm.pbf`) | `39.98 × 39.51`, `341.11°` | `4738 / 1584 / 132` | `487,256` | `0.9921` | `(0.000, 0.000)` | `landmark-giza-queen-g3a` |
| `giza-queen-g3b` | `egypt-delta-1944` | `way/25416067` (`egypt-261207.osm.pbf`) | `35.38 × 35.99`, `341.63°` | `3288 / 1176 / 168` | `344,728` | `0.9912` | `(-0.001, 0.000)` | `landmark-giza-queen-g3b` |
| `giza-queen-g3c` | `egypt-delta-1944` | `way/25416093` (`egypt-261207.osm.pbf`) | `31.44 × 33.60`, `340.27°` | `3192 / 1176 / 168` | `337,884` | `0.9904` | `(0.000, 0.001)` | `landmark-giza-queen-g3c` |
| `giza-khentkawes-pyramid` | `egypt-delta-1944` | `way/73174154` (`egypt-261207.osm.pbf`) | `51.83 × 50.17`, `335.08°` | `5016 / 1632 / 132` | `514,224` | `0.9947` | `(0.002, -0.001)` | `landmark-giza-khentkawes-pyramid` |
| `saqqara-step-pyramid` | `egypt-delta-1944` | `way/33909574` (`egypt-261207.osm.pbf`) | `123.00 × 133.40`, `345.15°` | `16482 / 5046 / 120` | `1,650,260` | `0.9755` | `(0.538, -0.247)` | `landmark-saqqara-step-pyramid` |
| `dahshur-red-pyramid` | `egypt-delta-1944` | `way/39918835` (`egypt-261207.osm.pbf`) | `236.42 × 244.65`, `341.46°` | `21272 / 4686 / 132` | `2,019,896` | `0.9987` | `(-0.002, 0.001)` | `landmark-dahshur-red-pyramid` |
| `dahshur-bent-pyramid` | `egypt-delta-1944` | `way/39918834` (`egypt-261207.osm.pbf`) | `205.65 × 204.21`, `341.31°` | `25196 / 5952 / 156` | `2,426,104` | `0.9985` | `(0.000, 0.001)` | `landmark-dahshur-bent-pyramid` |
| `meidum-pyramid` | `egypt-delta-1944` | `way/89034641` (`egypt-261207.osm.pbf`) | `71.89 × 75.56`, `340.72°` | `11438 / 2670 / 204` | `1,068,884` | `0.9540` | `(-0.002, -0.002)` | `landmark-meidum-pyramid` |
| `cairo-citadel` | `egypt-delta-1944` | `way/24908286` (`egypt-261207.osm.pbf`) | `915.07 × 686.45`, `75.37°` | `37914 / 11840 / 4138` | `3,689,972` | `0.9521` | `(0.881, -0.376)` | `landmark-egypt-cairo-citadel` |
| `alexandria-qaitbay-citadel` | `egypt-delta-1944` | `relation/8410048` (`egypt-261207.osm.pbf`) | `142.78 × 163.50`, `64.23°` | `24356 / 5326 / 2044` | `2,291,492` | `0.9197` | `(-0.673, 0.793)` | `landmark-egypt-alexandria-qaitbay-citadel` |
| `tripoli-red-castle` | `libya-1944` | `way/100827834` (`libya-261207.osm.pbf`) | `164.06 × 163.25`, `123.58°` | `27728 / 4298 / 1818` | `2,503,148` | `0.8990` | `(-0.187, -0.125)` | `landmark-libya-tripoli-red-castle` |
| `tunis-zitouna-mosque` | `tunisia-1944` | `relation/1552764` (`tunisia-261207.osm.pbf`) | `75.94 × 79.68`, `46.68°` | `15548 / 8307 / 1744` | `1,970,728` | `0.9103` | `(0.647, 0.395)` | `landmark-tunisia-tunis-zitouna-mosque` |
| `algiers-casbah-citadel` | `algeria-morocco-1944` | `way/26250727` (`algeria-261207.osm.pbf`) | `183.88 × 120.41`, `113.88°` | `24810 / 4302 / 1410` | `2,265,664` | `0.8858` | `(-0.271, 0.958)` | `landmark-algeria-algiers-casbah-citadel` |

Every `.glb` exports with `0` textures, packs into `LandmarkPackedSingle` via `tools/optimize_landmark_glbs.py`, preserves its exact placement frame (`size_m`, `heading_deg`, `GRADE` — zero `.pck` terrain rebuilds required), and imports with `meshes/generate_lods=false` across all twenty `.glb.import` files.

---

## Site notes, mid-1944 state & visual review

1. **`giza-great-pyramid`** (`tools/blender/landmarks/build_giza_great_pyramid.py`)
   - **Mid-1944 state:** `66`-course running-bond nummulitic limestone core (`230.34 m` base, `138.8 m` eroded flat summit with irregular capstones and the 1874 Gill iron survey tripod), subtle `0.90 m` eight-sided apothem concavity, organic 3D geological tone mottling (zero zebra striping), surviving bevelled `51.8°` Tura base casing blocks, double-chevron gabled north entrance + lower Al-Ma'mun breach, basalt-paved East Mortuary Temple ruin with granite pillar stubs, rock-cut east solar boat pits, and sealed 1944 southern boat-pit lintel slabs.
   - **Terrain seating:** Embedded `7 × 7` Copernicus GLO-90 sampler (`egypt_dem.py`) drives a DEM-conforming desert sand & scree talus apron whose perimeter feathers cleanly beneath the desert sand while smoothly enveloping the `+10.05..+20.05 m` eastern GLO-90 radar dome.
   - **Visual check (`giza-plateau-overview.jpg`, `landmark-giza-great-pyramid.jpg`):** Running-bond golden limestone blocks rise seamlessly out of clean Sahara sand with zero GLO-90 terrain bites, zero European pastures/bocage, and crisp Mortuary Temple / boat-pit relief.

2. **`cairo-citadel`** (`tools/blender/landmarks/build_cairo_citadel.py`)
   - **Mid-1944 state:** Saladin's 1183 Mokattam bluff curtain (`915 × 686 m`, `48.1 m` DEM cliff relief) with darkened battered stone escarpment, projecting cordon moulding, semicircular bastions, twin-towered *ablaq* Bab al-Azab western gateway, crowning alabaster Mosque of Muhammad Ali (buttressed arched clerestory drum + smooth ribbed lead central dome, 4 half-domes, 4 cupolas, 3-sided arched Sahn riwaq topped with lead domes, octagonal Shadirvan fountain pavilion, Louis-Philippe Clock Tower, fluted twin `84 m` pencil minarets with triple *muqarnas* sherefes), *ablaq* Mosque of Al-Nasir Muhammad with emerald dome & twin Mamluk square minarets, Al-Gawhara Palace, Sulayman Pasha Mosque, and Harem Palace quadrangle.
   - **Visual check (`landmark-cairo-citadel.jpg`):** Calibrated AgX alabaster & limestone (`<= 0.43` linear RGB), smooth slate-lead domes, zero grass/hedgerow clutter inside the precinct, and zero partition wall overlaps.

3. **`alexandria-qaitbay-citadel`** (`tools/blender/landmarks/build_alexandria_qaitbay_citadel.py`)
   - **Mid-1944 state:** Sultan Qaitbay's 1477 Mamluk harbour fortress on the Pharos headland: sea-darkened battered seawall plinth (`-12 m` into harbour), stone torus cordon, recessed cannon embrasures & stepped Mamluk shield merlons, 9 cylindrical sea bastions, *ablaq* outer gateway & Keep portal, raised sandstone flagstone courtyard (`+0.85 m`, cleanly sealing above the `+0.37 m` GLO-90 headland crown), arched inner garrison galleries, courtyard cistern fountain, and 3-storey square Keep with 4 domed corner bartizan turrets and ribbed octagonal mosque dome.
   - **Visual check (`landmark-alexandria-qaitbay-citadel.jpg`):** Completely sealed courtyard with zero headland dirt poke-through, crisp Mamluk *ablaq* banding, and watertight harbour walls.

4. **`tripoli-red-castle`** (`tools/blender/landmarks/build_tripoli_red_castle.py`)
   - **Mid-1944 state:** *Assaraya al-Hamra* overlooking Tripoli harbour: weathered terracotta-ochre stucco over a dark battered stone seawall with buff-limestone cordon moulding, gun embrasures & stepped crenellations, St George & St James corner bastions, monumental arched harbour gateway, three-courtyard horseshoe-arcaded palace/museum wings with hipped terracotta roofs & marble fountains, and the limewashed domed Citadel Mosque with minaret.
   - **Visual check (`landmark-tripoli-red-castle.jpg`):** Rich sunlit terracotta contrast, crisp stepped battlements, arched courtyard loggias, and watertight harbour walls.

5. **`tunis-zitouna-mosque`** (`tools/blender/landmarks/build_tunis_zitouna_mosque.py`)
   - **Mid-1944 state:** Round 43Q polished Great Mosque of Al-Zaytuna (`relation/1552764`) in Tunis Medina: warm Tunisian limestone perimeter (`<= 0.43` linear RGB), marble *sahn* framed by horseshoe-arcade *riwaqs* and hipped terracotta portico roofs, ribbed green-glazed *Qubbat al-Bahu* dome, and `43 m` square minaret with *ablaq* quoins, *sebka* blind arches, and brass *jamur*.
   - **Visual check (`landmark-tunis-zitouna-mosque.jpg`):** Crisp silhouette standing cleanly in Tunis Medina with North Africa precinct exclusion active.

6. **`algiers-casbah-citadel`** (`tools/blender/landmarks/build_algiers_casbah_citadel.py`)
   - **Mid-1944 state:** Ottoman Dey's Citadel (*Dar Es-Soltane*, `way/26250727`) on the steep Casbah hillside (`15.8 m` slope): aged warm Mediterranean limewash (`<= 0.42` linear RGB, no white blowout) over a `-16 m` battered sandstone hillside escarpment with cordon & stepped crenellations, 3-tier horseshoe-arcaded Dey's Palace with alternating emerald-green & terracotta hipped tile roofs and courtyard fountain, Dey's Mosque with ribbed dome & ceramic-banded square minaret, stepped Janissary barracks, and interior parade-ground slabs bridging the mid-hill crown.
   - **Visual check (`landmark-algiers-casbah-citadel.jpg`):** Zero hover on the steep Casbah slope, warm Mediterranean tones, and sealed downhill parade ground.

7. **`giza-khafre-pyramid`** (`tools/blender/landmarks/build_giza_khafre_pyramid.py`)
   - **Mid-1944 state:** Pyramid of Khafre (`way/4420396`, `136.4 m`, steeper `53.1°` running-bond limestone core), razor-smooth tapered warm cream Tura limestone apex cap with an authentic ragged overhanging lower break edge, pink Aswan granite lower courses, DEM-conforming sand apron, and ruined East Mortuary Temple.
   - **Visual check (`giza-plateau-overview.jpg`, `giza-khafre-menkaure-closeup.jpg`):** Seamless smooth apex cap with zero corner sawtooth, crisp ragged cap transition, and sunlit golden limestone harmony.

8. **`giza-menkaure-pyramid`** (`tools/blender/landmarks/build_giza_menkaure_pyramid.py`)
   - **Mid-1944 state:** Pyramid of Menkaure (`way/4420398`, `65.5 m`), lower 14 rusticated pink-rose Aswan granite courses beneath weathered nummulitic limestone upper courses, **true 3D carved V-shaped 1196 CE Al-Aziz Uthman north-face demolition breach** (`6–7.5 m` deep) with cascading sand-and-boulder debris fan, and mudbrick/limestone East Mortuary Temple ruin.
   - **Visual check (`giza-plateau-overview.jpg`):** Distinct rose-granite lower third, deeply recessed north breach cleft, and clean integration beside `G3-a/b/c`.

9. **`giza-sphinx`** (`tools/blender/landmarks/build_giza_sphinx.py`)
   - **Mid-1944 state:** Great Sphinx of Giza (`way/540058405`, `~73 m` long, `20.2 m` tall above quarry floor) with verified outward normals (`auto_outward=True`): anatomically lofted reclining lion torso with Mokattam Member II horizontal wind-erosion strata, curled right-haunch tail, smooth Roman flank masonry veneer, long low masonry-clad lion forepaws with softly rounded knuckle toes, rose-granite lunette-topped Dream Stele of Thutmose IV, and royal Pharaonic head with broad flat-topped trapezoidal Nemes headdress, flat chest lappets, rear queue, and sculpted serene face inside the exact 39-vertex DEM-conforming quarry pit.
   - **Visual check (`giza-sphinx-closeup.jpg`, `giza-plateau-overview.jpg`):** Solid reclining lion anatomy, unmistakable royal Nemes silhouette, Dream Stele between the paws, and clean desert grounding with Khafre behind.

10. **`giza-queen-g1a-hetepheres`, `giza-queen-g1b-meritites`, `giza-queen-g1c-henutsen`, `giza-queen-g3a`, `giza-queen-g3b`, `giza-queen-g3c`** (`tools/blender/landmarks/build_giza_queens_pyramids.py`)
    - **Mid-1944 state:** Six sculpted running-bond Giza Queens' pyramids with DEM-conforming sand aprons: `G1-a/b/c` (`~30 m`, with ruined Temple of Isis east of `G1-c`), `G3-a` (`28.4 m`, granite base + surviving Tura upper patches), and `G3-b/c` (`17.5 m`, eroded 4-stepped unfinished core pyramids).
    - **Visual check (`giza-plateau-overview.jpg`):** Authentic heights, stepped profiles, and clean desert seating beside Khufu and Menkaure.

11. **`giza-khentkawes-pyramid`** (`tools/blender/landmarks/build_giza_khentkawes_pyramid.py`)
    - **Mid-1944 state:** Tomb of Queen Khentkawes I (`way/73174154`, `18.5 m`): stratified carved Giza bedrock lower mastaba podium with recessed granite-lintelled east mortuary chapel & false-door niches beneath a battered running-bond dressed limestone upper mastaba.
    - **Visual check (`giza-plateau-overview.jpg`):** Distinct two-stage stepped bedrock-and-mastaba silhouette south-west of the Sphinx.

12. **`saqqara-step-pyramid`** (`tools/blender/landmarks/build_saqqara_step_pyramid.py`)
    - **Mid-1944 state:** Step Pyramid of Djoser at Saqqara (`way/33909574`, `62.5 m`): 6 monumental battered stages built in fine running-bond Saqqara cream-gold limestone courses with historic collapsed accretion pockets, wind-drifted terrace scree cushions, fallen terrace blocks, inclined north Serdab chamber, and ruined North Mortuary Temple with engaged column stubs inside the exact 13-vertex `DJOSER_RING`.
    - **Visual check (`saqqara-djoser.jpg`):** Aged, weathered archaeological stepped masonry with drifted step ledges and clean Sahara surround.

13. **`dahshur-red-pyramid` & `dahshur-bent-pyramid`** (`tools/blender/landmarks/build_dahshur_red_pyramid.py`, `build_dahshur_bent_pyramid.py`)
    - **Mid-1944 state:** Bent Pyramid (`way/39918834`, `101.1 m`, `54.5°`->`43.4°` inflection) preserving ~75% razor-smooth tapered cream Tura outer casing with organically ragged recessed stripped core patches, twin north & west entrances, east stelae offering chapel, and DEM-conforming sand skirt; Red Pyramid (`way/39918835`, `104.4 m`, shallower `43.3°` slope) in luminous warm iron-oxide rose-terracotta running-bond limestone with rare surviving pale Tura base casing stones, high `28 m` north entrance gable, and east mudbrick temple stubs.
    - **Visual check (`dahshur-bent-and-red.jpg`):** Unmistakable smooth-cased Bent Pyramid in foreground with luminous terracotta Red Pyramid behind and zero GLO-90 bites or European grass.

14. **`meidum-pyramid`** (`tools/blender/landmarks/build_meidum_pyramid.py`)
    - **Mid-1944 state:** Meidum Pyramid (`way/89034641`, `65.0 m`): broad `48`-segment gullied conical sand-and-limestone debris talus mound (`-16 m` to `+24 m`, conforming cleanly to the surrounding GLO-90 debris hill) crowned by smooth-battered E5 & E6 dressed tower stages, sand-banked step shelves, heavily eroded jagged E7 core stump, north entrance opening, and east offering-shrine stub.
    - **Visual check (`meidum.jpg`):** Dramatic 3-stage core tower emerging seamlessly out of its sculpted conical rubble mound in clean Sahara desert.
