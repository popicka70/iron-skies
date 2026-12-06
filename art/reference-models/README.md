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

**Excluded:** Blend Swap blend 17571 "Spitfire 1.0" (archive id 84424) — CC BY-SA 3.0 (share-alike is outside the
project's licence rules); the author also asks to be contacted before game use.

Attribution, if any of these is used in a shipped asset: "Bf 109 G-2 model by František
Němec (Blend Swap blend 16630), CC BY 3.0" and "Spitfire model by KirkJames (Blend Swap blend 14373),
CC BY 3.0", plus a note of the changes made.
