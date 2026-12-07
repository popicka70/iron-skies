# Assets and data licences

Every third-party asset, texture, model, sound and dataset must be listed here **before**
it is committed. CI checks that files under `game/assets/` have a matching entry.

Columns: what it is, where it came from, licence, attribution requirement, and whether
it ships.

## Engine and libraries

| Component | Licence | Ships | Notes |
| --- | --- | --- | --- |
| Godot Engine 4.7 | MIT | yes | engine binary, licence included in builds |
| .NET runtime | MIT | yes | self-contained builds include the licence |
| Jolt Physics | MIT | yes | built into Godot |
| ENet | MIT | yes | via Godot |
| GDAL, rasterio, numpy, scipy, shapely, pyproj | MIT/BSD | no | offline tooling only |
| osmium-tool | GPL-3.0 | no | CLI tool used to extract OSM; output data is ODbL, not GPL |
| JSBSim | LGPL-2.1 | no | optional validation oracle, not linked into shipped builds |

## Geodata

| Dataset | Licence | Attribution | Ships in bundle |
| --- | --- | --- | --- |
| Copernicus DEM GLO-30 | free, Copernicus terms | "© DLR e.V. 2010-2014 and © Airbus DS GmbH 2017-2021" (per product) | yes |
| Copernicus DEM GLO-90 | free, Copernicus terms | "© DLR e.V. 2010-2014 and © Airbus DS GmbH 2017-2021" (per product) | optional geodetic terrain and legacy generated height layers |
| Copernicus DEM Water Body Mask (GLO-30/GLO-90) | free, Copernicus terms | "© DLR e.V. 2010-2014 and © Airbus DS GmbH 2017-2021" | yes (`game/assets/water/polder-mask.json`) |
| Sentinel-2 L2A (Earth Search COGs) | free, Copernicus terms | "Contains modified Copernicus Sentinel data 2025" | yes |
| Sentinel-2 Global Mosaic `S2MSI_L3__MCQ` (Source Cooperative mirror) | free, Copernicus terms | "Contains modified Copernicus Sentinel data 2017-2025" | yes |
| SRTM 1″ | public domain (NASA/USGS) | none required | optional |
| USGS 3DEP | public domain | none required | optional (US theatres) |
| NAIP | public domain | none required | optional (US theatres) |
| GHSL GHS-BUILT-S R2023A (JRC), 1975 epoch, 100 m | CC BY 4.0 | "GHS-BUILT-S R2023A, European Commission JRC (Pesaresi & Politis 2023), doi:10.2905/9F06F36F-4B11-47EC-ABB0-4F8B7B1D72EA; modified: thresholded into an era mask" | no (build-time mask only; structure bundles carry the attribution) |
| OpenStreetMap | ODbL 1.0 | "© OpenStreetMap contributors" | yes (derived DB is ODbL; includes optional structures, hydrography and forest packs) |
| OSM forest polygons (`<theatre>/forests/`, spec 0017) | ODbL 1.0 (Derivative Database) | "© OpenStreetMap contributors" | yes (generated locally; never committed) |

**ODbL note:** a map bundle built from OSM is a Derivative Database. It must be
distributed under ODbL with attribution, and anyone receiving it may reuse the data.
This does not affect the game code (MIT) but does affect distributed `.theatre` bundles.
Generated `LICENSE-DATA.txt` in each bundle carries the exact notices.

The committed M0 sample (`game/assets/terrain/normandy-1944/`) is derived from
Copernicus DEM GLO-30 and OpenStreetMap; `osm.json` is a Derivative Database under
ODbL 1.0 and carries the OSM attribution.

## Art and audio

| Asset class | Source | Licence | Notes |
| --- | --- | --- | --- |
| Textures (ground, metal, fabric, wood) | Poly Haven, ambientCG | CC0 | preferred default |
| HDRI skies | Poly Haven | CC0 | reference/lighting only |
| Sound effects (guns, engines, wind) | freesound CC0 filter, in-house recordings | CC0 | keep the original licence file |
| Engine reference spectrograms (`docs/audio/*.png`) | [Five piston and one jet source, with credits](audio/engine-sound.md#measurement-against-recordings) | Source panels CC0 or CC BY 3.0; synthetic panels generated in-house | Time-windowed and normalised FFT magnitudes; figures do not ship, no recordings are checked in |
| Spitfire LF Mk IX procedural soundscape (`game/scripts/SpitfireAudioMath.cs`, `SpitfireSoundscapeSynth.cs`, `game/default_bus_layout.tres`) & showcase clips (`docs/media/showcase/audio/*.ogg`, `*-spectrogram.png`) | 100% in-house procedural DSP synthesis; no third-party audio samples or recordings used or shipped. Factual mechanical/ROF data from A.P. 1565J-P.N., A.P. 1641B/C, and USAAF TM 9-225. | Runtime synthesis code MIT; synthesised showcase OGG clips and spectrogram figures Protected (ADR-0015) | Showcase OGGs/PNGs live under `docs/media/showcase/audio/` (documentation evidence only; not shipped in game packages) |
| Aircraft models | in-house Blender | Protected (ADR-0015); CC BY-SA 4.0 exceptions: Bf 109 G-6/K-4, Me 262, Ar 234, Fw 190 D-9 | lofted from traced 3-view drawings (ADR-0010) |
| Camouflage textures | in-house procedural generators | Protected (ADR-0015) | deterministic scripts in `tools/textures/` |
| Forest trees: species data, near meshes and leaf/impostor atlases (`game/assets/forest/`) | in-house procedural (C# mesh generator + `tools/textures/gen_forest_textures.py`) | Protected (ADR-0015) atlases and species data; runtime near meshes from MIT code | six species, alpha-tested leaf cards, no third-party image; `game/assets/forest/LICENSE` |
| Water ripple normal maps (two 256² tiling maps) | in-house procedural at runtime (`game/scripts/World/WaterNormals.cs`); no image file ships | MIT (generated at runtime by code; no image ships) | used by `river.gdshader` and `water_plane.gdshader`; the only new water textures in the spec 0014 shading pass |
| Cockpit instruments | in-house | Protected (ADR-0015) | no third-party trademarked logos |
| Music | in-house / CC0 | Protected (ADR-0015) / CC0 | no "epic trailer" library music |

### Authored landmarks

| Path | Source | Licence | Ships |
| --- | --- | --- | --- |
| `game/assets/landmarks/tour-eiffel.glb` | Original Blender geometry and colour-only PBR; Eiffel's 1900 plates are public domain. The operator's chronology and dimensions are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/notre-dame-de-paris.glb` | Original Blender geometry and colour-only PBR; Viollet-le-Duc's 1856 plan is public domain. Cathedral and Ministry of Culture dimensions and dates are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/arc-de-triomphe.glb` | Original Blender geometry and colour-only PBR; Thierry and Huyot's 1836 plans are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/sacre-coeur.glb` | Original Blender geometry and colour-only PBR; Wuhrer's 1874 engraved plan is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/les-invalides.glb` | Original Blender geometry and colour-only PBR; Mansart's 1691 drawing is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/pantheon.glb` | Original Blender geometry and colour-only PBR; Soufflot's plan is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/palais-garnier.glb` | Original Blender geometry and colour-only PBR; Garnier's 1878 monograph and period plans are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/st-pauls-cathedral.glb` | Original Blender geometry and colour-only PBR; 17th/18th-century Wren-office drawings are public domain and are not embedded or shipped. Cathedral wartime chronology and dimensions are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/palace-of-westminster.glb` | Original Blender geometry and colour-only PBR; Barry-office Crace plan is public domain and not embedded. UK Parliament dimensions and 1941 damage account are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/elizabeth-tower.glb` | Original Blender geometry and colour-only PBR; UK Parliament dimensions, paint chronology and wartime blackout dates are facts only. No third-party image or texture ships. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/tower-bridge.glb` | Original Blender geometry and colour-only PBR; Tuit's 1894 engineering history and 1894 construction plate are public domain and not embedded. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/westminster-abbey.glb` | Original Blender geometry and colour-only PBR; W. J. Loftie's 1897 survey is public domain and not embedded. Abbey wartime and dimension references are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/tower-of-london.glb` | Original Blender geometry and colour-only PBR; historical/1911 plans are public domain and not embedded. Historic Royal Palaces/Britannica state and dimensions are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/battersea-power-station.glb` | Original Blender geometry and colour-only PBR from the OSM placement ring and factual dimensions. The *Survey of London* is a chronology and design reference only; no external art or texture is embedded. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/cologne-cathedral.glb` | Original Blender geometry and colour-only PBR. Boisserée's 1821–23 plates and the 24 April 1945 U.S. Army aerial photograph (NARA 531287, tone reference only) are public domain. No image is shipped. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/reims-cathedral.glb` | Original Blender geometry and colour-only PBR. The 1894 Leblanc plan and c.1826 Schinkel elevation and plan are public domain; published measurements and chronology are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/mont-saint-michel-abbey.glb` | Original Blender architecture, rock, and colour-only PBR; Corroyer and Gaucherel's 1877 plans and plates are public domain. Published heights and dates are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/rouen-cathedral.glb` | Original Blender geometry and colour-only PBR. Viollet-le-Duc's 1856 plan is public domain; the cathedral and Ministry of Culture measurements and chronology are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/canterbury-cathedral.glb` | Original Blender geometry and colour-only PBR; Withers's 1897 plan and plates are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/dover-castle.glb` | Original Blender geometry and colour-only PBR. Layout reference: Ordnance Survey Kent LXVIII.14 (1898), public-domain original, CC BY digitization by the National Library of Scotland; no raster incorporated. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/strasbourg-cathedral.glb` | Original Blender geometry and colour-only PBR; the 1894 BnF plan and Viollet-le-Duc spire drawing are public domain. Fondation de l'Œuvre Notre-Dame dimensions and chronology are facts only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/amiens-cathedral.glb` | Original geometry and colour-only PBR; Durand's 1901 survey and AWM SUK13374 are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/beauvais-cathedral.glb` | Original geometry and colour-only PBR; Viollet-le-Duc's 1856 plan and Agence Rol's 1927 press photograph are public-domain references. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/aachen-cathedral.glb` | Original geometry and colour-only PBR; Dehio's 1887 survey and the Museum of Flight's November 1944 aerial record are public-domain references. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/antwerp-cathedral.glb` | Original geometry and colour-only PBR; Wasson's 1905 stereograph is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/bruges-belfort.glb` | Original geometry and colour-only PBR; Photoglob's late 19th-century photochrom is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/brussels-hotel-de-ville.glb` | Original geometry and colour-only PBR; Photoglob's late 19th-century photochrom is public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/abbaye-aux-hommes.glb` | Original church and convent geometry and colour-only PBR; University of Michigan historical plan is CC0. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/chambord.glb` | Original château and revetment geometry and colour-only PBR; Du Cerceau's plan and the pre-1907 Photoglob photochrom are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/laon-cathedral.glb` | Original church and close geometry, colour-only PBR; Villard's tower drawing and the 1911 exterior are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/metz-cathedral.glb` | Original geometry and colour-only PBR; the Dehio/von Bezold plan and c.1900 coloured print are public domain. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/bayeux-cathedral.glb` | Original geometry and colour-only PBR; public-domain 1881 plan, photochrom and June 1944 Crown photograph. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/utrecht-dom.glb`, `game/assets/landmarks/utrecht-domkerk.glb` | Original geometry and colour-only PBR; Muller plan (public domain) and van de Pol photograph (CC BY 4.0) referenced, not incorporated. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/ghent-belfort.glb`, `game/assets/landmarks/ghent-st-bavo.glb`, `game/assets/landmarks/ghent-st-nicholas.glb` | Original geometry and colour-only PBR; public-domain De Bruycker, de Noter and Photoglob references. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/mechelen-st-rumbold.glb` | Original geometry and colour-only PBR; public-domain 1914 photographs as references only. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/chenonceau.glb` | Original geometry and colour-only PBR; public-domain Du Cerceau plan and Mieusement photograph, no raster, no water proxy. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/rochester-castle.glb`, `game/assets/landmarks/rochester-cathedral.glb` | Original geometry and colour-only PBR; public-domain Palmer plan and LOC photochroms used as references. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/prague-castle.glb`, `game/assets/landmarks/prague-st-vitus.glb`, `game/assets/landmarks/prague-st-george.glb` | Original geometry and colour-only PBR; public-domain Podlaha–Hilbert survey and early views, factual dates and dimensions, and pinned OSM placement. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/charles-bridge-old-town-tower.glb`, `game/assets/landmarks/charles-bridge-lesser-town-tower.glb`, `game/assets/landmarks/prague-old-town-hall.glb`, `game/assets/landmarks/prague-tyn.glb`, `game/assets/landmarks/vysehrad-basilica.glb` | Original geometry and colour-only PBR; public-domain Prague drawings and photochroms, factual dates and dimensions, and pinned OSM placement. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/brno-petrov.glb`, `game/assets/landmarks/spilberk-castle.glb`, `game/assets/landmarks/plzen-st-bartholomew.glb`, `game/assets/landmarks/karlstejn-castle.glb`, `game/assets/landmarks/kutna-hora-st-barbara.glb`, `game/assets/landmarks/olomouc-st-wenceslas.glb`, `game/assets/landmarks/hluboka-castle.glb` | Original geometry and colour-only PBR; heritage records used for facts, not copied art. Public-domain, CC0 and CC BY 4.0 historical views (Hluboká) are references only; a CC BY-SA aerial was consulted and excluded. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/kokorin-castle.glb`, `game/assets/landmarks/pernstejn-castle.glb`, `game/assets/landmarks/bouzov-castle.glb`, `game/assets/landmarks/krumlov-castle.glb` | Original geometry and colour-only PBR from the pinned OSM rings and cuzk:kn footprints. Historical views are references only, none embedded: Kokořín (CC BY 4.0/2.0/2.5 and PD views and plates), Pernštejn (CC0, PD and CC BY 3.0), Bouzov (CC0, PD and CC BY 2.5), Český Krumlov (CC BY 4.0/3.0 and PD, including Král's 1884 floor plan). A CC BY-SA Kokořín castle series was consulted in search results and excluded by licence. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/zamosc-town-hall.glb`, `game/assets/landmarks/lublin-castle.glb`, `game/assets/landmarks/warsaw-royal-castle.glb`, `game/assets/landmarks/wilanow-palace.glb` | Original geometry and colour-only PBR from the pinned OSM rings and factual dimensions; the Warsaw shell uses the untagged castle block way/29702133 because the castle itself is unmapped in the pinned extract. Historical views are references only, none embedded: Zamość (CC0, PD and CC BY 4.0/3.0), Lublin (CC0, PD and CC BY 4.0/2.0), Warsaw (five PD 1939–41 photographs), Wilanów (CC0 and PD Bellotto views). A CC BY-SA 3.0 Warsaw destruction view was consulted and excluded by licence. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/matthias-bastion.glb`, `game/assets/landmarks/esztergom-basilica.glb`, `game/assets/landmarks/bratislava-ruin.glb`, `game/assets/landmarks/bojnice-castle.glb` | Original geometry and colour-only PBR from the pinned OSM rings; the Commons photographs consulted for shape and colour are CC0, CC BY and public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. No CC BY-SA or CC BY-NC source was consulted for this batch. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/helsinki-cathedral.glb`, `game/assets/landmarks/uspenski-cathedral.glb`, `game/assets/landmarks/turku-castle.glb`, `game/assets/landmarks/olavinlinna.glb` | Original geometry and colour-only PBR from the pinned OSM way/relation rings; the Commons photographs consulted for shape and colour are CC0, CC BY and public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. Consulted-and-excluded by licence: the CC BY-SA 4.0 "Turku Castle July/September 2024" sets and a CC BY-SA 4.0 Uspenski photograph. | Protected (ADR-0015) | yes |
| `game/assets/landmarks/bordeaux-uboat-base.glb`, `game/assets/landmarks/bordeaux-cathedral.glb`, `game/assets/landmarks/tour-pey-berland.glb`, `game/assets/landmarks/saint-sernin.glb`, `game/assets/landmarks/capitole.glb`, `game/assets/landmarks/carcassonne-cite.glb`, `game/assets/landmarks/albi-cathedral.glb`, `game/assets/landmarks/oradour-church.glb` | Original geometry and colour-only PBR from the pinned OSM rings and measured manual boxes; the Commons photographs consulted for shape and colour are CC0, CC BY and public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. The Bordeaux U-boat base is an authored concrete shell on `kind = "pen"`; the 17 Oradour village shells are modelled from OSM ways tagged `historic=ruins` (footprints only; ODbL data, no copied art). | Protected (ADR-0015) | yes |
| `game/assets/landmarks/mir-castle.glb`, `game/assets/landmarks/nesvizh-castle.glb`, `game/assets/landmarks/brest-fortress.glb`, `game/assets/landmarks/grodno-fara-vitauta.glb` | Original geometry and colour-only PBR from the pinned OSM tower ways, rampart circuit and citadel ways plus factual dimensions; the palace ensembles are unmapped in the pinned extract and the Grodno parish church was demolished in 1961, so those placement rectangles are manual (see [landmark references](art/landmark-references.md) R30). Shape and colour references are public-domain IS PAN photographs (Mir), CC BY 4.0 Commons sets (Nesvizh), CC0 / CC BY 3.0 / public-domain stamp photographs (Brest) and public-domain pre-war Commons photographs (Grodno), per-file lists there, none embedded. Excluded by licence: recent CC BY-SA Mir photograph sets, the CC BY-SA 4.0 "2024.06.02 Niasvizh Castle Complex of Radzivill" set, the CC BY-SA Brest Fortress gate/ruin sets and the CC BY-SA 4.0 Commons "Fara vitauta.jpg". | Protected (ADR-0015) | yes |
| `game/assets/landmarks/odessa-opera.glb`, `game/assets/landmarks/potemkin-stairs.glb`, `game/assets/landmarks/vorontsov-palace.glb`, `game/assets/landmarks/swallows-nest.glb`, `game/assets/landmarks/smolensk-kremlin.glb`, `game/assets/landmarks/znamensky-cathedral.glb` | Original geometry and colour-only PBR from the pinned Ukraine (`ukraine-261204.osm.pbf`) and Central Federal District (`central-fed-district-261205.osm.pbf`) OSM rings and factual dimensions (Potemkin Stairs manual box derived from the 10 pinned OSM flight ways + Richelieu statue). Consulted Wikimedia Commons reference photographs are strictly CC0, CC BY or public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. Consulted-and-excluded by licence: CC BY-SA 2.0/3.0/4.0 search results across all six sites (recorded in [landmark references](art/landmark-references.md)). | Protected (ADR-0015) | yes |
| `game/assets/landmarks/duomo-di-milano.glb`, `game/assets/landmarks/galleria-vittorio-emanuele-ii.glb`, `game/assets/landmarks/castello-sforzesco.glb`, `game/assets/landmarks/mole-antonelliana.glb`, `game/assets/landmarks/basilica-di-superga.glb`, `game/assets/landmarks/st-marks-basilica.glb`, `game/assets/landmarks/st-marks-campanile.glb`, `game/assets/landmarks/doges-palace.glb`, `game/assets/landmarks/arena-di-verona.glb`, `game/assets/landmarks/bergamo-citta-alta-walls.glb` | Original geometry and colour-only PBR from the pinned northern Italy OSM extracts (`nord-ovest-261203.osm.pbf`, `nord-est-261203.osm.pbf`) and factual dimensions/chronology. Consulted Wikimedia Commons reference photographs are strictly CC0, CC BY or public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. Consulted-and-excluded by licence: CC BY-SA 2.0/3.0/4.0 search results across all eight sites (recorded in [landmark references](art/landmark-references.md)). | Protected (ADR-0015) | yes |
| `game/assets/landmarks/kyiv-lavra-bell-tower.glb`, `game/assets/landmarks/kyiv-lavra-dormition-ruin.glb`, `game/assets/landmarks/kyiv-lavra-trinity-gate.glb`, `game/assets/landmarks/kyiv-st-sophia-cathedral.glb`, `game/assets/landmarks/kyiv-st-sophia-bell-tower.glb`, `game/assets/landmarks/kyiv-st-andrew-church.glb`, `game/assets/landmarks/lviv-rynok-town-hall.glb`, `game/assets/landmarks/lviv-latin-cathedral.glb`, `game/assets/landmarks/lviv-st-george-cathedral.glb`, `game/assets/landmarks/kamianets-podilskyi-castle.glb`, `game/assets/landmarks/khotyn-fortress.glb` | Original geometry and colour-only PBR from the pinned Ukraine OSM extract (`ukraine-261204.osm.pbf`) and factual dimensions/mid-1944 chronology (Dormition Cathedral modelled as the 3 Nov 1941 blast ruin; St Michael's Golden-Domed Monastery unmodelled as demolished 1934–37). Consulted Wikimedia Commons reference photographs are strictly CC0, CC BY or public domain (per-file list in [landmark references](art/landmark-references.md)), none embedded. Consulted-and-excluded by licence: CC BY-SA 2.0/3.0/4.0 search results across all eight sites (recorded in [landmark references](art/landmark-references.md)). | Protected (ADR-0015) | yes |
| `game/assets/landmarks/precincts.tres` | Original visual exclusion polygons traced around the authored models above, including the Dover curtain geometry and the R33 château and Oradour martyr-village precincts. | Protected (ADR-0015) | yes |

See [landmark references](art/landmark-references.md) for plate, plan, chronology
and placement citations. No external image or texture ships with the models.

### Aircraft asset bundles

The aircraft art bundles are original in-house work. Each ships a glTF model and
its texture masters; the `.blend` source scenes stay under `art/` (outside
`game/assets/`) so they are not imported into the game or shipped in release
packages.

| Path | What | Licence | Notes |
| --- | --- | --- | --- |
| `game/assets/aircraft/spitfire-mk9/model/` | Spitfire LF Mk IXc showcase exterior (MK392 JE-J, late May 1944): LOD0 (59,648 tris), LOD1/LOD2, articulated control surfaces, split flaps, outward-up gear with sliding oleo pistons & spinning wheels, individual pitchable prop blades, sliding canopy hood & twin radiator flaps, exterior pilot (`spitfire-mk9_pilot.glb` 6,340 tris / `spitfire-mk9_pilot_lod1.glb` 2,218 tris), 951 px impostor, 4K albedo and normal, 2K ORM and AO, 512×256 local canopy reflection maps, and original showcase combat/damage/condensation shaders (`spitfire_muzzle_flash/tracer/fx_plume/condensation.gdshader`) | Protected (ADR-0015) | Adapted from the CC0 1.0 Spitfire LF Mk IXc MH434 mesh by `mgg8` ("airmuseums", Sketchfab `c6ff47dfb3b245c69edf68850a95133d`, modified: levelled from 10.95° tail-down stance, old MH434/ZD-B 3D decals stripped, split into articulated contract nodes with exact 3D hinge/gear/oleo/wheel/prop-blade pivots, split flaps + interior bays, sliding canopy hood, and twin radiator shutters, decimated to LOD0/1/2, repacked into a single 4K UV atlas). Paint, panel/rivet normals, ORM, pure-vector RAF MK392 JE-J markings (`tools/blender/build_spitfire_skin.py`), seated 1944 RAF fighter pilot (`tools/blender/build_spitfire_pilot.py`, cross-checked against PD IWM wartime photos and CC BY 4.0 museum specimen `AM 2013.50.1-1`), aircraft-local canopy reflection maps (`tools/blender/build_spitfire_canopy_refl.py`), and all combat/damage/condensation shaders are 100% original procedural output; no third-party textures or photos ship. |
| `game/assets/aircraft/spitfire-mk9/model/spitfire-mk9_cockpit.glb` | Spitfire LF Mk IX showcase hero cockpit (172,118 tris, 35 meshes / 74 draws, 12.17 MiB GLB), original AP 1565J geometry, animated controls, live mirror, and 2K 6×6 instrument/placard atlas | Protected (ADR-0015) | 100% original geometry refitted to the MH434 exterior canopy BVH (0 defects): arched blind-flying sub-panel, deep 4-screw flight bezels, slim dark walnut phenolic Bakelite 2¼-in engine bezels, vertical oil pressure strip, live UP/DOWN chassis indicator lamps, stepped painted-metal riveted armoured windscreen & sliding hood inner flanges with C-channel rails, Mk II* reflector sight (`8B/2361`) with collimated optical reticle (`spitfire_canopy_glass.gdshader`), articulated floor-pivot control column & column-top hinged spade grip, parallel-link rudder pedals, port quadrant levers & scalloped Bakelite trim wheels, live starboard chassis selector & flap lever, live aft rear-view mirror (`spitfire_cockpit_mirror.gdshader`), and dedicated `spitfire_cockpit_finish.gdshader`; atlas labels rasterize Pillow's bundled [Aileron Regular](https://dotcolon.net/fonts/aileron/) (CC0). `art/reference-models/spitfire-cockpit-alexios/` was excluded after mesh inspection revealed War Thunder Dagor naming indicators (`vehicle#`, `blister1`, `uk_gauge_*`); no third-party cockpit geometry, font binary, pilot notes or reference photos ship. |
| `game/assets/aircraft/bf109-g6/model/` | Bf 109 G-6 LOD0, RLM 74/75/76 paint, 4K normal, 2K AO, ORM | **CC BY-SA 4.0** | outlines traced from B. Huber's G-5 3-view (CC BY-SA 2.0 de); `bf109-g6/LICENSE` |
| `game/assets/aircraft/bf109-g6/model/bf109-g6_cockpit.glb` | Bf 109 G-6 Erla hero cockpit, original geometry and 2K dial atlas | **CC BY-SA 4.0** | matches the exterior loft; labels rasterize Pillow's bundled Aileron Regular (CC0); no source photos, scans or font binary ship |
| `game/assets/aircraft/bf109-k4/model/` | Bf 109 K-4 LOD0, RLM 81/82/76 paint, 4K normal, 2K AO, ORM | **CC BY-SA 4.0** | outlines traced from B. Huber's K-4 3-view (CC BY-SA 2.0 de); `bf109-k4/LICENSE` |
| `game/assets/aircraft/bf109-k4/model/bf109-k4_cockpit.glb` | Bf 109 K-4 Erla hero cockpit (G-6 fit), original geometry and 2K dial atlas | **CC BY-SA 4.0** | frames sampled from the exterior canopy ring (max 4.8 mm); labels rasterize Pillow's CC0 Aileron Regular; no photos, scans or font binary ship |
| `game/assets/aircraft/ju88-a4/model/` | Ju 88 A-4 LOD0, weathered RLM 70/71 camo, 4K normal/AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, greenhouse and gondola |
| `game/assets/aircraft/p51d-25/model/` | P-51D-25 LOD0, weathered olive drab camo, 4K normal/AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, star-and-bar markings |
| `game/assets/aircraft/p51d-25/model/p51d-25_cockpit.glb` | P-51D-25 hero cockpit, original geometry and 2K dial atlas | Protected (ADR-0015) | labels rasterize Pillow's CC0 Aileron Regular; no photos, scans or font binary ship |
| `game/assets/aircraft/fw190-a8/model/` | Fw 190 A-8 LOD0, weathered RLM 74/75/76 camo with mottle, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, Balkenkreuz and JG 2 codes; profiles traced from the public-domain FM 30-30 card (see below) |
| `game/assets/aircraft/fw190-a8/model/fw190-a8_cockpit.glb` | Fw 190 A-8 blown-hood cockpit, original geometry and 2K dial atlas | Protected (ADR-0015) | original geometry follows the shipped hood loft; labels rasterize Pillow's CC0 Aileron Regular; no photos, scans or font binary ship |
| `game/assets/aircraft/p47d-25/model/` | P-47D-25 LOD0, weathered olive drab / neutral grey with invasion stripes, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, 9th Air Force codes and star-and-bar; profiles traced from the public-domain AN 01-65BC-2 general arrangement (see below) |
| `game/assets/aircraft/p47d-25/model/p47d-25_cockpit.glb` | P-47D-25 early-bubble cockpit, original geometry and 2K dial atlas | Protected (ADR-0015) | labels rasterize Pillow's CC0 Aileron Regular; no photos, scans or font binary ship |
| `game/assets/aircraft/typhoon-1b/model/` | Typhoon Mk Ib LOD0, weathered RAF Ocean Grey / Dark Green / Medium Sea Grey with invasion stripes, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, 2nd TAF codes and roundels; profiles traced from the public-domain FM 30-30 recognition card (see below) |
| `game/assets/aircraft/fw190-d9/model/` | Fw 190 D-9 LOD0, weathered RLM 82/81 over RLM 76 with JV 44 red-white-red band and red/white "Papagei" undersides, 4K normal, 2K AO, ORM, plus LOD1/LOD2 and a 951 px impostor | **CC BY-SA 4.0** | in-house geometry, packed UV atlas, "Rote 1" W.Nr. 600424 codes; side profiles traced from the **CC BY-SA 3.0** B. Huber D-9 three-view (recorded licence exception, see below and `validation.md` section 1), plan from the public-domain FM 30-30 card |
| `game/assets/aircraft/fw190-d9/model/fw190-d9_cockpit.glb` | Fw 190 D-9 blown-hood cockpit, original geometry and 2K dial atlas | **CC BY-SA 4.0** | forked from the A-8 cockpit builder; atlas labels rasterize Aileron Regular (CC0); no photos, scans or font binary ship |
| `game/assets/aircraft/tempest-v/model/` | Tempest V LOD0, weathered RAF Ocean Grey / Dark Green / Medium Sea Grey with June 1944 invasion stripes, 4K normal, 2K AO, ORM, plus LOD1/LOD2 and a 951 px impostor | Protected (ADR-0015) | in-house geometry, packed UV atlas, 486 Sqn SA-N codes and rear-fuselage serial; profiles traced from the public-domain FM 30-30 Supplement Two (August 1944) sheet 201 (see below) |
| `game/assets/aircraft/tempest-v/model/tempest-v_cockpit.glb` | Tempest V hero cockpit, original geometry and 2K instrument atlas, 253,702 tris | Protected (ADR-0015) | authored by the project using A.P. 2458C-P.N. fig. 1 as layout reference; atlas labels rasterize Aileron Regular (CC0) through Pillow; no font binary, pilot notes or reference photos shipped |
| `game/assets/aircraft/typhoon-1b/model/typhoon-1b_cockpit.glb` | Typhoon Mk Ib sliding-hood cockpit, original geometry and 2K dial atlas | Protected (ADR-0015) | labels rasterize Pillow's CC0 Aileron Regular; no photos, scans or font binary ship |
| `game/assets/aircraft/spitfire-mk14/model/` | Spitfire F Mk XIVe LOD0, weathered RAF Ocean Grey / Dark Green / Medium Sea Grey with under-wing 1945 stripes, 4K normal, 2K AO, ORM, plus LOD1/LOD2 and a 951 px impostor | Protected (ADR-0015) | in-house geometry, packed UV atlas, 41 Sqn EB-H and rear-fuselage serial NH915; profiles traced from the public-domain FM 30-30 Supplement Two (August 1944) sheet 199 (see below) |
| `game/assets/aircraft/spitfire-mk14/model/spitfire-mk14_cockpit.glb` | Spitfire F Mk XIVe hero cockpit, original geometry and 2K Gyro Gunsight instrument atlas, 242,179 tris | Protected (ADR-0015) | authored by the project from the Spitfire IX cockpit recipe; atlas labels are original Pillow artwork; no font binary, pilot notes or reference photos shipped |
| `game/assets/aircraft/c47/model/` | C-47A Skytrain LOD0, weathered USAAF Olive Drab 41 / Neutral Gray 43 with June 1944 invasion stripes, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house blockout, packed UV atlas, 87th TCS 3X-W codes, star-and-bar and fin serial; side and plan from the public-domain NASA Dryden C-47/R4D general arrangement (the FM 30-30 card is a committed cross-check, not a mask source; see below) |
| `docs/art/reference/fw190-a8/FW190_A-3_FM30-30_p116.png` | US War Department FM 30-30 recognition card, April 1943, page 116 | Public domain (US federal work) | the only committed drawing for the Fw 190; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/typhoon-1b/FM30-30_p85_typhoon.png` | US War Department FM 30-30 recognition card, April 1943, page 85 | Public domain (US federal work) | the only committed drawing for the Typhoon Mk Ib; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/fw190-d9/FW190_D9_3Seiten_Huber.jpg` | B. Huber Fw 190 D-9 three-view, Wikimedia Commons `File:FW190_D9_3Seiten_Wiki.JPG` | **CC BY-SA 3.0** (recorded exception, spec 0011 W2-06) | side view traced into `art/aircraft/fw190-d9/profiles.json`; source, attribution and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; the drawing is not shipped in the game, but the traced model is CC BY-SA 4.0 |
| `docs/art/reference/tempest-v/tempest-v-FM30-30-1944-p201.jpg` | US War Department FM 30-30 / BUAER 3, Supplement Two (August 1944), sheet 201, "TEMPEST V" recognition card | Public domain (US federal work) | the committed drawing for the Tempest V; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/spitfire-mk14/spitfire-mk14-FM30-30-1944-p199.jpg` | US War Department FM 30-30 / BUAER 3, Supplement Two (August 1944), sheet 199, "SPITFIRE XIV" recognition card | Public domain (US federal work) | the committed drawing for the Spitfire F Mk XIVe; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/p47d-25/P47D_AN01-65BC-2_p3.png` | USAAF AN 01-65BC-2 general-arrangement 3-view, page 3, 25 Nov 1944 (P-47B/C/D razorback) | Public domain (US federal work) | the only committed drawing for the P-47D-25; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/c47/c47-nasa-EG-0016-01.png` | NASA Dryden C-47/R4D Skytrain general-arrangement 3-view, NASA Photo ID EG-0016-01 (1998) | Public domain (PD-USGov-NASA) | the side-view drawing for the C-47A; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/c47/c47-fm30-30-1954-p197.png` | US Army/Navy FM 30-30 (1954) recognition card, page 197, C-47 Skytrain | Public domain (US federal work) | committed licence-cleared cross-check for the C-47A; its plan is cut at the page edge and is not a mask source. Source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `game/assets/aircraft/b26b/model/` | B-26B Marauder LOD0, USAAF Olive Drab 41 / Neutral Gray 43 with June 1944 invasion stripes, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, 9th AF PN-O codes, star-and-bar and fin serial; side from the public-domain AN 01-35E-2 (1945) general arrangement, plan and front from the public-domain FM 30-30 (April 1943) B-26B/C card |
| `docs/art/reference/b26b/b26b-AN01-35E-2-3view.png` | USAAF AN 01-35E-2 (1945) B-26B-1/C Marauder general-arrangement 3-view, page 7, revised 25 Aug 1945 | Public domain (US federal work) | the side-elevation source for the B-26B; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/b26b/b26b-FM30-30-1943-B26-card.jpg` | US War Department FM 30-30 (April 1943) B-26B/C recognition card | Public domain (US federal work) | the plan and front source for the B-26B; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `game/assets/aircraft/b17g/model/` | B-17G Flying Fortress LOD0, weathered USAAF Olive Drab 41 / Neutral Gray 43 with 91st BG Triangle-A, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, 323rd BS OR-R codes, star-and-bar and fin serial 231909; side and plan silhouettes traced from the public-domain T.O. 01-20EF-2 general arrangement, with the FM 30-30 card and the 1949 SAC as variant/paint cross-checks |
| `game/assets/aircraft/b24j/model/` | B-24J Liberator, original loft, LODs and natural-metal 445th BG RN-O scheme | Protected (ADR-0015) | original mesh, vector-applied national and unit markings, 4K albedo and 2K AO; traces the public-domain AN 01-5E-3 sheet; no photograph is a texture input |
| `docs/art/reference/b24j/b24j-AN01-5E-3.png` | U.S. military AN 01-5E-3 B-24J general arrangement, p. ix | Public domain (US federal work) | committed tracing reference with sibling `.LICENSE`, not shipped in the game |
| `docs/art/reference/halifax-b3/halifax-b3-ap1480a.png` | Air Ministry AP 1480A Section D, A.L. 111, Halifax III recognition sheet, March 1944 | Public domain (UK Crown copyright expired 31 December 1994) | cropped to the historic sheet; provenance and facsimile URL in sibling `.LICENSE`; not shipped in the game |
| `docs/art/reference/mosquito-fb6/mosquito-fb6-map-336.png` | UK Ministry of Aircraft Production No. 336, Mosquito VI recognition sheet, November 1944 | Public domain (UK Crown copyright expired 31 December 1994) | cropped to the historic sheet; provenance in sibling `.LICENSE`; not shipped in the game |
| `game/assets/aircraft/mosquito-fb6/model/mosquito-fb6_cockpit.glb` | Mosquito FB VI hero cockpit and original 2K dial atlas | Protected (ADR-0015) | A.P. 2019E-P.N. and photographs are layout references, not texture inputs; labels use Pillow's CC0 Aileron Regular |
| `game/assets/aircraft/halifax-b3/model/` | Halifax B.III loft and representative No. 158 Sqn NP-F night scheme | Protected (ADR-0015) | original geometry traced from AP 1480A; procedural vector paint, 4K albedo and baked AO; no photograph is a texture input |
| `docs/art/reference/b17g/b17g-FM30-30-1950-p153.png` | US Departments of the Army/Navy/Air Force, FM 30-30 / OPNAV 32P-1200 / AFM 50-40 (June 1954), page 153, B-17G (June 1950) recognition card | Public domain (US federal work) | variant/paint cross-check only; the halftone card is not a mask source; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/b17g/b17g-TO01-20EF-2-3view.png` | USAAF T.O. 01-20EF-2, page 2, B-17F general arrangement | Public domain (US federal work) | side and plan mask source for the B-17G (internal cutaways inked, wing-root belly re-inked); source and licence in the sibling `.LICENSE`; not shipped in the game |
| `docs/art/reference/b17g/b17g-SAC-1949-page2.jpg` | USAF AMC B-17G Standard Aircraft Characteristics, 27 April 1949, page 2 | Public domain (US federal work) | chin-turret outline and published performance anchors; committed with a sibling `.LICENSE`; not shipped in the game |
| `game/assets/aircraft/lancaster-b1/model/` | Lancaster B.I LOD0, weathered Bomber Command Dark Earth / Dark Green over Night, 2K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, 467 Sqn PO-S codes, Type B/C1 roundels and fin serial R5868; front, plan and side silhouettes traced from the public-domain FM 30-30 (April 1943) Lancaster card |
| `docs/art/reference/lancaster-b1/lancaster-b1-FM30-30-1943-card.jpg` | US War Department FM 30-30 / BUAER 3 (April 1943) sheet 233, Lancaster recognition card | Public domain (US federal work) | the only committed drawing for the Lancaster B.I; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/a20g/a20g-AN01-40AL-2-p4.png`, `-p5.png` | USAAF AN 01-40AL-2 (1943) A-20G erection and maintenance manual, general arrangement pages 4-5 | Public domain (US federal work) | A-20G dimensions and the side/plan mask source; source and licence in sibling `.LICENSE`; not shipped in the game |
| `docs/art/reference/a20g/a20g-FM30-30-1943-A20-side.png`, `-plan.png` | US War Department FM 30-30 (April 1943) A-20 Havoc/Boston recognition card, side and plan crops | Public domain (US federal work) | retired A-20G mask source (kept as the public-domain A-20A variant reference; the masks now use the AN 01-40AL-2 sheet); source and licence in sibling `.LICENSE`; not shipped in the game |
| `docs/art/reference/b25j/b25j-3view.svg`, `b25j-3view.png` | Wikimedia Commons CC0 B-25J three-view line drawing (MLWatts, 2012), with a 300 dpi raster of the same | CC0 1.0 Universal (public domain dedication) | side, plan and front mask source for the B-25J; source, licence and rasterisation command in the sibling `.LICENSE`; not shipped in the game |
| `game/assets/aircraft/a20g/model/` | A-20G-20-DO Havoc LOD0, USAAF Olive Drab 41 / Neutral Gray 43 with June 1944 invasion stripes, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, 416th BG 5H-H codes, star-and-bar, fin serial 39701 and white tail stripe (placement per the 416th.com/Roger Freeman photograph of 43-9701, not shipped); side/plan from the public-domain AN 01-40AL-2 (1943) general arrangement |
| `game/assets/aircraft/b25j/model/` | B-25J Mitchell LOD0, weathered RAF 2nd TAF Ocean Grey / Dark Green over Medium Sea Grey with 320 Sqn NO-J, 4K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, No. 320 (Dutch) Sqn codes, Type C1/C roundels, fin flash and rear-fuselage serial HD358 (placement per IWM CH 20598, a public-domain Crown-copyright-expired reference photograph, not shipped); side and plan silhouettes traced from the CC0 Commons B-25J three-view, with the public-domain AN 01-60GE-1 (25 Dec 1944) as the variant/fit cross-check |
| `game/assets/aircraft/he111-h16/model/` | He 111 H-16 LOD0, weathered KG 53 night scheme (RLM 70/71 with RLM 65 Wellenmuster over RLM 22), 2K normal, 2K AO, ORM | Protected (ADR-0015) | in-house geometry, packed UV atlas, A1+AF codes and Balkenkreuz (no fin swastika, per repo rule); glazed Bugkanzel nose, dorsal MG 131, Bola gondola; side, plan and front silhouettes traced from the public-domain FM 30-30 (April 1943) p. 124 card |
| `game/assets/aircraft/bf110-g4/model/` | Bf 110 G-4/R6 LOD0, weathered RLM 76 with RLM 74/75 sprayed mottle, D5+RL and fin Werknummer 730301, 4K normal, 2K AO, ORM, plus LOD1/LOD2 and a 951 px impostor | Protected (ADR-0015) | in-house geometry, packed UV atlas, G-4/R6 fit (FuG 220b SN-2, no Schräge Musik), generic Balkenkreuz, no fin swastika; side and plan silhouettes traced from the public-domain U.S. Navy C-1 three-view, with the RAF Museum 730301 history as the variant/fit authority |
| `docs/art/reference/bf110-g4/bf110c-1943.png` | U.S. Navy, *Naval Aviation News*, 15 June 1943, "Messerschmitt Me 110C drawings", three-view recognition plate | Public domain (US federal work, 17 U.S.C. § 105) | side, plan and front mask source for the Bf 110 G-4; source, licence, dimensions and C-1→G-4 deltas in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/me262-a1a/me262-voytek-schwalbe-3view.png` | Voytek S, "Messerschmitt Me 262 Schwalbe 3D drawing" (Wikimedia Commons, 2006), rasterised to 5600 x 3960 and thresholded | **CC BY-SA 3.0** (recorded licence exception; ADR-0010) | the committed drawing for the Me 262 A-1a; source, licence and why no public-domain dimensioned three-view was usable are in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/he111-h16/he111-h16-FM30-30-1943-p124.png` | US War Department FM 30-30 / BUAER 3 (April 1943) p. 124, He 111 recognition card | Public domain (US federal work) | the only committed drawing for the He 111 H-16; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `game/assets/aircraft/ju52-3m/model/` | Ju 52/3mg4e/g7e LOD0, weathered Luftwaffe transport RLM 70/71 over RLM 65 without a theatre band (Western Front), 4K normal, 2K AO, ORM, plus LOD1/LOD2 and a 951 px impostor | Protected (ADR-0015) | in-house geometry, packed UV atlas, generic Balkenkreuz, transport codes and rear-fuselage Werknummer (no fin swastika, per repo rule); three BMW 132 radials, corrugated skin, fixed unspatted gear; side, plan and front silhouettes traced from the public-domain ONI 1943 three-view |
| `docs/art/reference/ju52-3m/ju52-oni-1943-3view.png` | Office of Naval Intelligence (US Navy), 1943, Ju 52/3m three-view recognition drawing | Public domain (PD-USGov-Military) | the committed drawing for the Ju 52/3m; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/ar234-b2/ar234-b2-3view.svg` | Joy Cohn, Arado Ar 234 B 3-view (Wikimedia Commons, 2008) | **CC BY-SA 4.0** (recorded licence exception) | the committed drawing for the Ar 234 B-2; source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/ar234-b2/ar234-b2-3view.png` | 300 dpi raster of the above SVG (3125 x 2500), used by `blueprint_clean.py` for the two documented erase rects | **CC BY-SA 4.0** (same recorded exception) | working mask source for the Ar 234 B-2; derived from the SVG above; not shipped in the game |
| `game/assets/aircraft/ar234-b2/model/` | Arado Ar 234 B-2 LOD0, weathered RLM 81/82 over RLM 76 with 8./KG 76 codes, 4K albedo, 2K AO, plus LOD1/LOD2 and a 951 px impostor | **CC BY-SA 4.0** | in-house geometry, packed UV atlas, generic Balkenkreuz (no fin swastika, per repo rule); shoulder straight-tapered wing, two Jumo 004B nacelles with intake bullet and exhaust cone, tricycle gear, periscope; side, plan and front silhouettes traced from the CC BY-SA 4.0 Joy Cohn three-view (recorded exception; `ar234-b2/LICENSE`); no normal-map bake (tier-B bomber, albedo + AO) |
| `docs/art/reference/p38j/P-38F_CC0_3view.png` | MLWatts, Lockheed P-38F Lightning 3-view (Wikimedia Commons, 2012), 300 dpi raster of the SVG | **CC0 1.0** | variant cross-check for the P-38J-25 (retained; no longer traced since the P-38L GA became the mask source); source and licence in the sibling `.LICENSE` and `docs/art/aircraft-references.md`; not shipped in the game |
| `docs/art/reference/p38j/P-38L_AN01-75FF-2_p2.png` | U.S. Army Air Forces, AN 01-75FF-2 page 2 P-38L general arrangement (1945) | **Public domain** (US federal work) | the committed side and plan mask source for the P-38J-25 (the L is externally the J-25; J-25 dive flaps and chin built from it); flood fills of its own lines with one documented bay erase; not shipped in the game |
| `game/assets/aircraft/p38j/model/` | Lockheed P-38J-25-LO LOD0, natural-metal 42-68131 KI-V with June 1944 invasion stripes, 4K albedo, 2K AO, plus LOD1/LOD2 and a 951 px impostor | Protected (ADR-0015) | in-house geometry and packed UV atlas; side/plan silhouettes traced from the public-domain AN 01-75FF-2 L GA (CC0 P-38F retained as cross-check); star-and-bar proportions follow the accepted P-47D-25 scheme; generic national markings only |
| `game/assets/aircraft/p38j/model/p38j_cockpit.glb` | Lightning hero cockpit and original 2K dial atlas | Protected (ADR-0015) | AN 01-75FF-1 is a layout reference, not an asset input; labels use Pillow's CC0 Aileron Regular |
| `game/assets/aircraft/me262-a1a/model/` | Messerschmitt Me 262 A-1a LOD0, RLM 81/82 over RLM 76 with the blue/red 9./JG 7 band, White 3 and fin Werknummer 500071, 4K albedo, 2K AO, plus LOD1/LOD2 and a 951 px impostor | **CC BY-SA 4.0** (recorded exception) | in-house geometry, packed UV atlas, generic Balkenkreuz only (no fin swastika, per repo rule); triangular-section fuselage, 18.5° swept outer wing, two Jumo 004B nacelles with Riedel intake and exhaust/nozzle bullet, horn-balanced rudder, high tailplane, tricycle gear, four MK 108 muzzles; side, plan and front silhouettes traced from the CC BY-SA 3.0 Voytek S three-view (recorded exception; `me262-a1a/LICENSE`) |
| `game/assets/aircraft/damage/` | bullet-hole and scorch decals | Protected (ADR-0015) | generated by `tools/textures/gen_damage_decals.py` |
| `game/assets/ui/splash.png` | startup splash and loading-screen art (dusk sky, ridgelines, fighter silhouettes, title) | Protected (ADR-0015) | generated by `tools/textures/gen_splash.py`; everything drawn in the script, title set in Black Ops One (SIL OFL 1.1) |
| `game/assets/ui/icon/` (`iron-skies.svg`, `iron-skies-{16,24,32,48,64,128,256,512}.png`, `iron-skies.ico`) | application icon set (dusk sky, ridgelines, machined-brass aviation bezel, elliptical-wing fighter silhouette) | Protected (ADR-0015) | generated by `tools/textures/gen_icon.py`; pure procedural vector art, no third-party imagery, no fonts in the icon; `game/assets/ui/icon/LICENSE` |
| `tools/textures/gen_icon.py` | game icon generator (SVG master, PNG rasters, Windows `.ico`, comparison sheet) | Protected (ADR-0015) | generator of a specific protected asset (`tools/textures/LICENSE`); comparison sheet `docs/media/icon/icon-variants.png` uses `BlackOpsOne-Regular.ttf` (SIL OFL 1.1) |
| `game/assets/aircraft/me262-a1a/model/me262-a1a_cockpit.glb` | Me 262 A-1a hero cockpit and original 2K instrument atlas | **CC BY-SA 4.0** | canopy datum shared with the exterior; labels use Pillow's CC0 Aileron Regular; manuals and photographs are references only and do not ship |
| `game/assets/fonts/BlackOpsOne-Regular.ttf` | Black Ops One (Google Fonts, 2022) | SIL OFL 1.1 | `game/assets/fonts/LICENSE` (OFL text); no UI attribution required |
| `art/aircraft/<id>/<id>.blend` | Blender source scenes | Protected (ADR-0015) | Git LFS, not shipped |
| `tools/blender/build_*.py` | parametric model builders (one per asset) | Protected like their asset; CC BY-SA for the exception builders (`tools/blender/LICENSE`) | generators of a specific asset (ADR-0015 §3) |
| `tools/textures/gen_*_textures.py` | per-aircraft camo/ORM/normal/wear generators | Protected like their output (`tools/textures/LICENSE`) | generators of a specific asset |
| `tools/textures/texture_common.py`, `curvature_from_normal.py`, `weather_albedo.py` | shared texture helpers | MIT | generic code |

`game/assets/aircraft/LICENSE` carries the protected-asset notice for the bundles (ADR-0015);
`bf109-g6/`, `bf109-k4/`, `me262-a1a/`, `ar234-b2/` and `fw190-d9/` carry the CC BY-SA 4.0 exceptions in their own `LICENSE`.
Reference photographs and drawings are **not** shipped with the game; every source
is recorded in [art/aircraft-references.md](art/aircraft-references.md). The single
exceptions are the public-domain FM 30-30 Fw 190 card, the public-domain FM 30-30
Typhoon card, the AN 01-65BC-2 P-47 general arrangement, the NASA C-47
general arrangement, the FM 30-30 C-47 card and the AN 01-35E-2 B-26B
general arrangement, kept as provenance records in `docs/art/reference/`
with their `.LICENSE` files; they are not included in exports.

### Flight-model references

The [spec 0012 data pass](specs/0012-flight-model-realism.md#data-pass-evidence)
credits the original NACA, US military, Air Ministry, and German airframe
documentation. Only factual specifications and original engineering estimates
are used in the aircraft data; no manual, chart, scan, or photograph is included.

### Third-party reference models

`art/reference-models/` holds open-licence 3D models collected for the photoreal aircraft
research (not shipped; register and attribution in its `README.md`): Bf 109 G-2 by František
Němec (CC BY 3.0, Blend Swap blend 16630, mesh only — the original's War Thunder fan skins and
unattributed blueprints removed) and a Spitfire by KirkJames (CC BY 3.0, Blend Swap blend 14373,
packed unattributed blueprints removed). Also: Spitfires by panko10 (CC BY 4.0) and jimbo45uk (CC BY 3.0), a Mosquito by panko10 (CC BY 4.0), a P-51B base mesh by CypherBeta (CC0) and a rigged P-51 by lp41 (CC BY 3.0) — third-party images stripped. From Sketchfab: Spitfire LF Mk IXc MH434 and Fw 190 A-8/R6 by mgg8 (CC0), a Spitfire Mk IIa by barking_dogo, a Bf 109 F-2 by GRIP420, a Mosquito by jpo1703 and a Tempest by manilov.ap (all CC BY 4.0). Excluded also: KojfDiscord "(War Thunder)" uploads (ripped) and the Spitfire cockpit by Alexios_Apokaukos (claimed CC BY 4.0, War Thunder node paths; deleted from the tree 2026-12-06). Excluded: Blend Swap blend 17571 "Spitfire 1.0" (CC BY-SA 3.0); Helijah's Ar 234/Me 262/P-38 and the Halifax (CC0/CC BY on the site but GPL FlightGear origin).

### Explicitly avoided

- Quixel Megascans / Fab assets (Unreal-only licence).
- Any "free for non-commercial use" asset — incompatible with MIT/CC distribution.
- Trademarked airline/airforce insignia beyond historical national markings that are
  public domain or generically rendered.
- CC BY-SA models (e.g. Blend Swap blend 17571 "Spitfire 1.0") and game-derived skins (War Thunder
  fan skins shipped inside some Blend Swap downloads).
- GPL models/textures from FlightGear or similar (would force the asset, and arguably the
  derivative work, under GPL).

## Project output licences

Decided in [ADR-0015](adr/0015-open-code-protected-assets.md) (2026-12-06): **open code, protected assets**.
Rights holder for the protected assets: Pavel Opička (GitHub `popicka70`). The repository is private;
the earlier CC BY 4.0 notice for original art never reached anyone outside the project.

| Artifact | Licence |
| --- | --- |
| Source code: `src/`, `game/scripts/`, `tests/`, shaders, scenes, project files, build/CI scripts, and the generic tools (`tools/**` except the generators below) | MIT (`LICENSE`) |
| Project-original assets: aircraft exteriors and cockpits, landmarks, textures and paint, decals, forest atlases and species data, sounds and engine-sound tables, music, UI art (splash, icon) | **Protected** — all rights reserved (`LICENSE-ASSETS.md`) |
| Generators of one specific asset: `tools/blender/build_*.py` (except the generic `build_lods.py`), `tools/blender/landmarks/build_*.py`, `tools/textures/gen_*.py` | Like the asset they produce (protected, or CC BY-SA for the exceptions); see `tools/blender/LICENSE`, `tools/textures/LICENSE` |
| Recorded share-alike exceptions (traced from CC BY-SA drawings): `bf109-g6/`, `bf109-k4/`, `me262-a1a/`, `ar234-b2/`, `fw190-d9/` and their builders | CC BY-SA 4.0 (cannot be closed; candidates for replacement in the photoreal redo) |
| Documentation text (specs, playbooks, ADRs, guides) | CC BY 4.0 |
| Images/videos of protected assets (`docs/media/aircraft/`, cockpit and landmark renders, store/README art) | Protected; may be shared unmodified with credit (`LICENSE-ASSETS.md` §3) |
| Review shots showing only OSM/Copernicus-derived scenery (`docs/media/structures/`, `docs/media/forests/`, water/terrain shots) | CC BY 4.0; depict © OpenStreetMap contributors data and Copernicus Sentinel imagery |
| Generated theatre bundles | ODbL 1.0 (due to OSM) + source attributions |
| World-structures bundles (`<theatre>/structures/`) | ODbL 1.0 (OSM) + GHSL CC BY 4.0 attribution; generated locally, never committed |
| Forest bundles (`<theatre>/forests/`) | ODbL 1.0 (OSM); generated locally, never committed |
| Structure kit, shaders and palettes (`StructureKit.cs`, `StructureNetwork.cs`, `structure.gdshader`, `network.gdshader`, `game/assets/structures/palettes/`) | MIT (code-generated geometry, no external assets) |
| Third-party inputs (fonts, reference models, imagery, data) | their own licences (sections above; `art/reference-models/README.md`) |
| Builds | inherit all of the above; ship `LICENSE`, `LICENSE-ASSETS.md` and the third-party notices |

**Opened assets** (released from protection by the rights holder; date and licence): none yet.

## Process

1. Add the asset and an entry here in the same pull request.
2. Keep the original licence text next to the asset (`<asset>.LICENSE`).
3. Run `python tools/check_licenses.py` (CI) — fails on unregistered files.
4. For data, pin the source URL and retrieval date in `theatre.toml`.
## WGS84 / EGM2008 globe datum

`game/assets/geodesy/egm2008-europe.gz` is derived from the NGA EGM2008 2.5′
grid via [PROJ-data](https://cdn.proj.org/us_nga_egm08_25.tif) (public domain,
U.S. National Geospatial-Intelligence Agency). Source TIFF SHA-256:
`4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a`.
The crop is 1,199,683 bytes gzip-compressed, SHA-256
`75f183d5a63557b0264b6230b177a398961a0b549c323d1c92fd9690178e99f0`
(uncompressed encoded payload:
`8f9e8d8ffefaf67e6d7f9a18bb9ffb0e4f509c0c150a7cc09881021cc4e7f674`).
Rebuild with `python3 tools/build_globe_geoid.py /path/to/us_nga_egm08_25.tif`.

Point-registered (TIFF pixel centres), 2,403 columns west to east and 1,131 rows
north to south at 1/24°; first sample at 72°02′30″ N, 50°02′30″ W. This covers
the Europe theatre bounds plus one node on every side. Each row starts with
a signed int16 centimetre value followed by signed int16 centimetre
differences, all little-endian. Positive undulation raises the ellipsoidal
height (`h = H + N`); the grid is interpolated bilinearly. Copernicus GLO-30/90
use EGM2008; the ETOPO1 base is approximate nominal MSL, not metre-accurate
EGM2008 ground and not a runway validation source.
