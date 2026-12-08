# North Africa Landmark References & Provenance (Spec 0025 Phase 3b)

**Updated:** 2026-12-08  
**Scope:** Mid-1944 colour-only PBR (`0` textures, `<= 2.5 MB` per GLB, `meshes/generate_lods=false`) landmarks authored for `egypt-delta-1944`, `libya-1944`, `tunisia-1944`, and `algeria-morocco-1944`.  
**Originals policy (ADR-0015):** All `.glb` geometry and builders under `tools/blender/landmarks/` are original in-house procedural assets anchored strictly to pinned OpenStreetMap footprints (`ODbL 1.0`), Copernicus DEM `GLO-90` terrain relief, and factual historical/architectural dimensions. No third-party image, scan, texture, or `CC BY-SA` / `NC` / `ND` / `FAL` source material is embedded or traced.

---

## Asset metrics & `check_fit.py` verification

| Landmark ID | Region | OSM Anchor | Size (m) / Heading | LOD0 / LOD1 / LOD2 tris | GLB bytes | Plan IoU | Centroid Δ (m) | Starts (`globe_only`) |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| `giza-great-pyramid` | `egypt-delta-1944` | `way/4420397` (`egypt-261207.osm.pbf`) | `264.30 × 257.53`, `341.10°` | `1044 / 540 / 156` | `104,068` | `0.9873` | `(0.212, 0.431)` | `landmark-egypt-giza-great-pyramid` |
| `cairo-citadel` | `egypt-delta-1944` | `way/24908286` (`egypt-261207.osm.pbf`) | `915.07 × 686.45`, `75.37°` | `29142 / 11818 / 5562` | `2,445,604` | `0.9526` | `(0.870, -0.387)` | `landmark-egypt-cairo-citadel` |
| `alexandria-qaitbay-citadel` | `egypt-delta-1944` | `relation/8410048` (`egypt-261207.osm.pbf`) | `142.78 × 163.50`, `64.23°` | `10060 / 4740 / 2176` | `890,136` | `0.9212` | `(-0.667, 0.802)` | `landmark-egypt-alexandria-qaitbay-citadel` |
| `tripoli-red-castle` | `libya-1944` | `way/100827834` (`libya-261207.osm.pbf`) | `164.06 × 163.25`, `123.58°` | `10524 / 4452 / 1944` | `911,392` | `0.9021` | `(-0.160, -0.130)` | `landmark-libya-tripoli-red-castle` |
| `tunis-zitouna-mosque` | `tunisia-1944` | `relation/1552764` (`tunisia-261207.osm.pbf`) | `75.94 × 79.68`, `46.68°` | `8164 / 3192 / 968` | `672,840` | `0.8920` | `(0.572, 0.374)` | `landmark-tunisia-tunis-zitouna-mosque` |
| `algiers-casbah-citadel` | `algeria-morocco-1944` | `way/26250727` (`algeria-261207.osm.pbf`) | `183.88 × 120.41`, `113.88°` | `9908 / 3208 / 1404` | `787,144` | `0.8894` | `(-0.298, 0.971)` | `landmark-algeria-algiers-casbah-citadel` |

Every `.glb` exports with `0` textures and imports with `meshes/generate_lods=false` across all six `.glb.import` files.

---

## Site notes, mid-1944 state & visual review

1. **`giza-great-pyramid`** (`tools/blender/landmarks/build_giza_great_pyramid.py`)
   - **Mid-1944 state:** Eroded `138.8 m` flat summit of Khufu's Great Pyramid (`230.34 m` stepped nummulitic limestone core courses, missing pyramidion, 1874 Gill survey mast silhouette on the summit), surviving smooth pale Tura casing blocks at the base mid-axes, north-face original gabled entrance & lower Al-Ma'mun breach, eastern basalt-paved Mortuary Temple ruins, and southern Solar Boat Pit trenches.
   - **Terrain seating:** GLO-90 exhibits an `~84 m` radar hump at the pyramid centre while the surrounding plateau rim sits at `61.1–65.8 m` MSL; setting `GRADE = (-131.8, 128.4)` on the `65.76 m` SW/W rim edge with a `-14.0 m` battered pale limestone talus skirt avoids both central floating and `StructureStreamer`'s dark earth `max_skirt` rim.
   - **Visual check (`landmark-giza-great-pyramid-model.jpg`, `landmark-giza-great-pyramid.jpg`):** Stepped limestone courses rise cleanly from the Giza plateau sand with zero gaps or dark curtain rim.

2. **`cairo-citadel`** (`tools/blender/landmarks/build_cairo_citadel.py`)
   - **Mid-1944 state:** Saladin's 1183 Ayyubid/Mamluk Mokattam bluff curtain (`915 × 686 m`, `48.1 m` DEM cliff relief) crowned by the Mosque of Muhammad Ali (`relation/446128`, lead-clad central Ottoman dome + four half-domes, four corner cupolas, colonnaded *sahn* with octagonal Shadirvan ablution pavilion & Louis-Philippe brass-domed Clock Tower, and twin `84 m` pencil minarets), Mosque of Al-Nasir Muhammad (`relation/446129`, green-glazed dome & twin Mamluk square minarets), Al-Gawhara Palace (`relation/16886994`), twin-towered Bab al-Azab lower gatehouse (`way/1238606990`), Mosque of Sulayman Pasha (`relation/16841663`), and the Bab al-Qulla dividing wall & Northern Enclosure Harem Palace / National Military Museum quadrangle.
   - **Terrain seating:** Embeds a `19 × 15` bilinear GLO-90 DEM grid sampled relative to the Mosque of Muhammad Ali terrace `GRADE`, `-14 m` battered limestone curtain/bastion skirts, and a sub-grade (`-3.5 m`) `CURTAIN_RING` solid hull so natural Mokattam sand fills the 915 m enclosure cleanly.
   - **Visual check (`landmark-cairo-citadel-model.jpg`, `landmark-cairo-citadel.jpg`):** Clean curtain circuit, crisp twin 84 m minarets and lead dome silhouettes, zero floating arcade recesses at Bab al-Azab, and zero terrain-poke triangles.

3. **`alexandria-qaitbay-citadel`** (`tools/blender/landmarks/build_alexandria-qaitbay-citadel.py` / `build_alexandria_qaitbay_citadel.py`)
   - **Mid-1944 state:** Sultan Al-Ashraf Qaitbay's 1477 Mamluk coastal fort on the eastern Pharos headland (`relation/8410048`) guarding Alexandria Eastern Harbour: battered limestone sea-wall curtain & cylindrical corner/flank bastions (`-12 m` seawall skirt), exact-polygon courtyard terrace, inner garrison casemate wings, and the 3-story square Mamluk keep (`way/602123355` at `+23.39, +28.71 m`) with four corner bartizan turrets and central domed mosque lantern.
   - **Visual check (`landmark-alexandria-qaitbay-citadel-model.jpg`, `landmark-alexandria-qaitbay-citadel.jpg`):** Sits grounded on the Pharos headland surrounded by the Eastern Harbour; outward-facing wall normals are watertight on all sides.

4. **`tripoli-red-castle`** (`tools/blender/landmarks/build_tripoli_red_castle.py`)
   - **Mid-1944 state:** *Assaraya al-Hamra* ("Red Castle", `way/100827834`) overlooking Tripoli harbour: warm terracotta-ochre plastered crenellated curtain wall (`-10 m` seawall skirt) and projecting polygonal/round bastions (including St George and St James corner bastions), exact-polygon courtyard paving, stepped multi-courtyard arcaded palace/museum wings with terracotta hipped roofs, and the limewashed domed Citadel Mosque with slender minaret.
   - **Visual check (`landmark-tripoli-red-castle-model.jpg`, `landmark-tripoli-red-castle.jpg`):** Watertight mitred bastion curtain corners with outward-facing normals, zero slits or protruding pads, framed cleanly beside Tripoli Medina.

5. **`tunis-zitouna-mosque`** (`tools/blender/landmarks/build_tunis_zitouna_mosque.py`)
   - **Mid-1944 state:** Great Mosque of Al-Zaytuna (`relation/1552764`) in the heart of Tunis Medina: pale limestone perimeter enclosure (`-7 m` skirt) with stepped crenellated parapet, central stone-paved *sahn* framed by terracotta-tiled portico roofs and horseshoe colonnade arcades, fluted green-glazed *Qubbat al-Bahu* dome and pale mihrab cupola over the hypostyle prayer hall, and the `43 m` Almohad/Ziri square stone minaret (`way/521318798`) with paired recessed arches, lantern stage, and green pyramidal cap.
   - **Visual check (`landmark-tunis-zitouna-mosque-model.jpg`, `landmark-tunis-zitouna-mosque.jpg`):** Crisp silhouette standing over Tunis Medina with Lake of Tunis beyond; solid walls on all faces.

6. **`algiers-casbah-citadel`** (`tools/blender/landmarks/build_algiers_casbah_citadel.py`)
   - **Mid-1944 state:** Ottoman Dey's Citadel (*Dar Es-Soltane*, `way/26250727`) on the upper Algiers Casbah hillside (`15.8 m` slope from `126.5 m` SW to `108.9 m` NE): `13 × 9` GLO-90 terrain-following whitewashed bastion circuit with a deep `-16 m` battered stone downhill skirt, 3-tier arcaded Dey's Palace courtyard (`relation/5838710`) with green-glazed and terracotta hipped roofs, domed Dey's Mosque with octagonal minaret, and stepped Janissary barracks descending the eastern slope.
   - **Visual check (`landmark-algiers-casbah-citadel-model.jpg`, `landmark-algiers-casbah-citadel.jpg`):** Zero hover on the steep Casbah escarpment, zero z-fighting, and cohesive visual integration with surrounding Algiers Casbah structures.
