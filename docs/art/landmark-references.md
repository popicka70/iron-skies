# Authored landmark references

The landmark meshes and material palettes are original Iron Skies art, **CC BY 4.0**.
No reference image, scan, or third-party texture is embedded or shipped. The pinned
OSM footprints are placement data, not mesh source art; they remain under ODbL 1.0
with attribution to OpenStreetMap contributors.

| Landmark | Public-domain art reference | Dimension and era checks (facts only) |
| --- | --- | --- |
| Tour Eiffel | Gustave Eiffel, [*La tour de trois cents mètres*, plates, 1900](https://gallica.bnf.fr/ark:/12148/bpt6k6542854f), BnF; [Public Domain Mark 1.0](https://archive.org/details/n-0106381-pdf-1-400). | The operator's [key figures](https://www.toureiffel.paris/en/the-monument/key-figures) give a 125 m base, about 25 m per foot and floors at 57, 115 and 276 m; [height chronology](https://www.toureiffel.paris/en/news/history-and-culture/300-330-meters-story-towers-height) supports just over 312 m before the first postwar television height change, and 330 m only from 2022; [paint chronology](https://www.toureiffel.paris/en/the-monument/painting-eiffel-tower) records yellow-brown in 1939 and 1947. The mesh rounds the prewar total to 312 m. The campanile, pavilion enclosures, joint detailing and outline of the small upper mast are approximations, not a reconstruction of individual 1944 fittings. |
| Notre-Dame de Paris | Eugène Viollet-le-Duc, [cathedral plan, *Dictionnaire raisonné de l'architecture française*, 1856](https://commons.wikimedia.org/wiki/File:Plan.cathedrale.Paris.png), public domain. | The cathedral's [plans and elevations](https://www.notredamedeparis.fr/en/understand/architecture/plans/) give 127 m length, 48 m transept, 43.5 m facade, 43 m roof ridge, 69 m towers and a 9.70 m west rose. The French Ministry of Culture's [spire history](https://notre-dame-de-paris.culture.gouv.fr/fr/petite-histoire-de-la-fleche) documents the 1859 lead spire and 96 m apex. Statuary and tracery are simplified original geometry, not scans; dark glazing is opaque. |
| Arc de Triomphe | Jules-Denis Thierry and Jean-Nicolas Huyot, [published plans and elevations, 1836](https://bibliotheques-specialisees.paris.fr/ark:/73873/pf0000733658/0104), Bibliothèques de Paris; public domain. | [La Flamme sous l'Arc de Triomphe](https://www.laflammesouslarcdetriomphe.org/arc-de-triomphe/le-monument): 49.54 × 44.82 × 22.21 m (height × width × depth), main and transverse openings 29.42 and 18.68 m. The 1836 form predates the 1944 Liberation; the four sculptural groups and upper frieze are schematic original relief, not facsimiles. |
| Sacré-Cœur | Louis Wuhrer, [engraved plan, 1874](https://bibliotheques-specialisees.paris.fr/ark:/73873/pf0000857757), Bibliothèques de Paris; public domain. | The [architectural summary](https://en.wikipedia.org/wiki/Sacr%C3%A9-C%C5%93ur,_Paris) gives an 85 × 35 m main church, 83.33 m dome, 84 m campanile and Château-Landon travertine. The basilica was completed and consecrated before 1944; the fitted perimeter includes ancillary volumes beyond those main-church dimensions. |
| Les Invalides | Jules Hardouin-Mansart, [1691 drawing, FOL-HC-14 (1)](https://gallica.bnf.fr/essentiels/album-11), BnF; public domain. | The [Musée de l'Armée](https://www.musee-armee.fr/en/your-visit/museum-spaces/the-dome-tomb-of-napoleon.html) documents the Dôme's history; the [Paris tourist bureau](https://parisjetaime.com/eng/culture/musee-de-l-armee-invalides-tombeau-de-napoleon-et-eglise-du-dome-p1085) gives the 107 m height and 1989 re-gilding. The [museum's Hôtel guide](https://artsandculture.google.com/story/the-h%25C3%25B4tel-national-des-invalides-follow-the-guide-musee-de-l-armee/UQWRZak0bdZL2g?hl=en) gives the north front as 195 × 22 m and the Cour d'honneur as 102 × 64 m. Exact 1944 gilding patina is unknown. |
| Panthéon | Jacques-Germain Soufflot, [plan of Sainte-Geneviève, the future Panthéon](https://passerelles.essentiels.bnf.fr/fr/image/7f4b225b-2283-413a-8050-3cf47f117d04-plan-eglise-sainte-genevieve-devenue-pantheon), BnF; public domain. | The BnF gives the Greek-cross plan, 110 × 82 m and 83 m apex. The exterior combines the portico, blind wall bays and column-ringed dome with simplified nineteenth-century pediment sculpture. |
| Palais Garnier | Charles Garnier, [*Le nouvel Opéra de Paris*, 1878](https://archive.org/details/frapn02-le-nouvel-opera-de-paris-volume-1-1878) (Public Domain Mark 1.0); [original drawings](https://gallica.bnf.fr/selections/fr/html/plans-de-charles-garnier), BnF; public domain. | The [BnF dimensional notes](https://passerelles.essentiels.bnf.fr/fr/article/2438c230-3d77-4ea7-9a3e-3efe0bbda8b8-opera-en-chiffres) and [Opéra national de Paris history](https://www.operadeparis.fr/apropos/theatres-et-ateliers/palais-garnier) anchor the 1875 exterior. Approximately 63.5 m above grade to Apollo (56 m to the flytower ridge plus 7.5 m); the cited total including cistern depth is not the visual height. The simplified Apollo geometry reaches 63.24 m; inscriptions are omitted. |

## Measured asset and placement budgets

| Landmark | LOD0 / LOD1 / LOD2 triangles | GLB bytes / textures | OSM ring | Grid heading / fit envelope | Plan IoU / mesh centroid delta (east, north) |
| --- | ---: | ---: | --- | --- | --- |
| Tour Eiffel | 52,844 / 18,508 / 8,188 | 4,265,144 / none | `way/5013364` | 40.2425° / 123.824 × 123.711 m | 0.8447 / (+0.222, −0.103) m |
| Notre-Dame de Paris | 57,249 / 26,731 / 12,825 | 5,399,664 / none | `way/201611261` | 112.4841° / 135.909 × 79.390 m | 0.7725 / (−3.565, +0.335) m |
| Arc de Triomphe | 104,128 / 28,880 / 4,056 | 7,242,396 / none | `way/226413508` | 21.2897° / 50.468 × 28.187 m | 0.8363 / (+0.171, +0.184) m |
| Sacré-Cœur | 87,683 / 42,893 / 15,735 | 8,177,996 / none | `way/23762981` | 351.5223° / 96.094 × 50.532 m | 0.8453 / (−0.726, +1.266) m |
| Les Invalides | 106,557 / 48,543 / 18,093 | 9,564,156 / none | `relation/1463538` | 0.1320° / 256.168 × 212.000 m | 0.4278 / (+0.486, −16.513) m |
| Panthéon | 38,190 / 17,058 / 6,926 | 3,241,416 / none | `way/16407465` | 104.2549° / 112.579 × 85.029 m | 0.8863 / (−0.169, +0.026) m |
| Palais Garnier | 58,353 / 31,359 / 14,562 | 5,477,472 / none | `way/54667456` | 340.1479° / 148.891 × 101.110 m | 0.7670 / (−0.682, +1.790) m |

`check_fit.py` compares the union of projected LOD0 triangles (including overhangs
and plinths) with the actual OSM polygon, not with the fitted bounding rectangle.
The Eiffel ring encloses the void between the four piers. The cathedral's OSM ring
includes the south sacristy and detailed buttress outlines; its envelope is wider
than the 48 m transept. Its nave is therefore offset within the model plan.
The Arc's ring includes the apron, so the mesh retains the surveyed masonry
dimensions inside that envelope. The Invalides model keeps the main and
secondary courts open; against the pinned multipolygon including all 15 court
holes it scores 0.6696, with a centroid delta of (−0.865, −13.267) m. The
relation's 256.168 × 274.323 m envelope supplies the model's heading and centre.
The narrower manual placement box suppresses the generic campus and church
records without dropping neighbouring buildings. The mesh normalization
preserves its surveyed dimensions. For the reported fit, `check_fit.py` uses
the runtime transform and the pinned relation ring, not the suppression box.

## In-engine review

The [review images](../media/structures/) are 1280 × 720 JPEGs from the Europe
theatre (Forward+, Radeon RX 9060 XT). Camera distances are horizontal.

| Images (`r03-authored-*.jpg`) | What to look for |
| --- | --- |
| `eiffel-sw`, `eiffel-ese` (~300 m) | Open arches and cross-bracing, the lower platforms and the prewar lantern and mast. All four pier plinths separate in the oblique east-southeast view; a generic roof partly hides a pier in the southwest view. Sun and shade change the apparent paint colour substantially. |
| `eiffel-1km` (~1.05 km), `eiffel-10km` (~10 km) | The mid mesh keeps the open legs and deck bands. At 10 km the tower breaks the skyline, but only its larger masses read through haze; this is not a visibility guarantee at 40 km. |
| `eiffel-28km`, `eiffel-39km` (60° vertical FOV), and `*-binocular` (11°) | From cold starts 28 and 39 km northwest of the tower, the far mesh loads at both distances. It is not reliably identifiable at 60° in this haze. At 28 km with magnification the separated feet and taper read; at 39 km only a very faint outline remains. |
| `notre-dame-west`, `notre-dame-se` (~300–315 m) | The west view shows the rose tracery, three portals at the parvis and the flat bell-tower tops. The other side shows the chevet, flying buttresses and lead spire. The stone and sculpture are simplified. |
| `paris` | The Seine puts the two monuments in context; Eiffel is at left and the cathedral is much smaller in the city fabric. The surrounding buildings and streets still use the existing regional layers. |
| `arc-ese`, `arc-nw` (~300 m), `arc-vault` (~63 m) | The Étoile's two axial views show the four relief groups, attic and clear opening. The closer view shows the stone coffers and the frieze. The figures are simplified relief geometry; the east face is in shadow. |
| `sacre-coeur-south`, `sacre-coeur-ne` (~300 m) | The south porch and illuminated travertine read against the hill. From the northeast the rear campanile separates from the dome cluster; generic neighbours partly hide the base. |
| `invalides-south`, `invalides-north` (~300 m from the Dôme and north front respectively) | Sun catches the gilded ribs and lantern in the south view. From the north, the main gate and roof ranges frame an open Cour d'honneur; secondary ranges are simplified. |
| `pantheon-west`, `pantheon-se` (~300 m) | The west portico, sculpted tympanum and drum colonnade read from Place du Panthéon. The southeast view shows the cross arms and blind wall bays behind foreground rooftops. |
| `garnier-south`, `garnier-nw` (~300 m) | The south view separates the green auditorium cupola, entrance arcade and loggia. The rear view shows the taller flytower gable above the administration range; Apollo is a simplified silhouette. |
| `paris-phase-two` | A high view along the Seine places the towers and domes in the surrounding city. Haze and the regional building layer make smaller façades hard to pick out at this scale. |
