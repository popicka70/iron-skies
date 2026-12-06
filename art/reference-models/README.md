# Third-party reference models

Open-licence 3D models collected for the photoreal exterior aircraft research
(`docs/ROADMAP.md` M5, `docs/research/aircraft-photoreal/`). They are **reference and
evaluation material**, not shipped assets: nothing here is exported into the game.
The owner decides per type whether a model is reused, adapted or only consulted
(no aircraft rebuild before that decision).

Rules: only public domain, CC0, CC BY or MIT-style licences. Each folder keeps the
licence and attribution, and anything inside the original download that the licence
did not cover (third-party textures, unattributed blueprints) is removed before commit.

| Folder | Model | Author | Licence | Source | Removed before commit |
| --- | --- | --- | --- | --- | --- |
| `bf109-g2-nemec/` | Messerschmitt Bf 109 G-2 (school project, 2015; 84 objects, ~27k triangles) | František Němec | CC BY 3.0 | Blend Swap blend 16630, `blendswap.com/blend/16630` (archive id 82379) | War Thunder fan skins (`.dds`, prop strips), unattributed blueprint JPEGs, environment HDRI, the author's system-info text block |
| `spitfire-kirkjames/` | Vickers-Armstrongs Spitfire (2015; 20 objects, ~22k triangles; gear on layer 3, texture by the author, packed) | KirkJames | CC BY 3.0 | Blend Swap blend 14373, `blendswap.com/blend/14373` (archive id 77454) | five packed blueprint images of unknown source |

| `spitfire-panko10/` | Supermarine Spitfire (built from blueprints; 16 objects, ~80k triangles) | panko10 | CC BY 4.0 (blend page, 2026-12-06) | Blend Swap blend 29564, `blendswap.com/blend/29564` | two small packed textures of unknown origin (the page calls the model untextured) |
| `spitfire-jimbo45uk/` | Spitfire "WW2 Fighter" (render-oriented; 15 objects, ~25k triangles) | jimbo45uk | CC BY 3.0 (licence file) | Blend Swap blend 8202, `blendswap.com/blend/8202` (archive id 66690) | all packed images: P-51D cockpit placards in SGI `.rgb` (FlightGear-style, likely GPL), web reference images, a sky photo, the UV texture painted from Wings Palette profile art |
| `mosquito-panko10/` | de Havilland Mosquito DH.98 (built from blueprints; 23 objects, ~58k triangles) | panko10 | CC BY 4.0 (blend page, 2026-12-06) | Blend Swap blend 27207, `blendswap.com/blend/27207` | two small packed textures of unknown origin |
| `p51b-cypherbeta/` | North American P-51B base mesh (19 objects, ~15k triangles) | CypherBeta | CC0 1.0 (licence file) | Blend Swap blend 7433, `blendswap.com/blend/7433` (archive id 61871) | references to the author's local blueprint files (not included in the download) |
| `p51d-lp41/` | North American P-51 Mustang, rigged flight controls and gear (105 objects, ~46k triangles; the author's own colour/bump maps kept) | lp41 (Pat Leroux) | CC BY 3.0 (licence file) | Blend Swap blend 19450, `blendswap.com/blend/19450` (archive id 87846) | packed blueprints, sky photos, an sIBL Grand Canyon HDRI (sIBL archive: non-commercial), a Wildtextures leather image, stock grunge/rust/denim textures |

**Excluded:**
- Blend Swap blend 17571 "Spitfire 1.0" (archive id 84424) — CC BY-SA 3.0 (share-alike is outside the
project's licence rules); the author also asks to be contacted before game use.
- Blend Swap blends 8084 (Arado Ar 234), 8374 (Me 262) and 8235 (P-38), by Emmanuel Baranger (Helijah): CC0 on Blend Swap, but the Read-Me inside each archive says "This files are GPL" (FlightGear models). Conflicting licence → excluded unless the author confirms CC0.
- Blend Swap blend 24390 (Handley Page Halifax, uploader account archived): CC BY 4.0 on the page, but its packed texture set matches Helijah's FlightGear models (same names and layout) → likely GPL origin, excluded.

Attribution, if any of these is used in a shipped asset — the pattern "<model> by <author> (Blend Swap blend <n>), <licence>, modified", e.g. "Bf 109 G-2 model by František
Němec (Blend Swap blend 16630), CC BY 3.0" and "Spitfire model by KirkJames (Blend Swap blend 14373),
CC BY 3.0", plus a note of the changes made.
