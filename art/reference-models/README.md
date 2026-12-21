# Third-party reference models

Open-licence 3D models collected for the photoreal exterior aircraft research
(`docs/ROADMAP.md` M5, `docs/research/aircraft-photoreal/`). They are **reference and
evaluation material**, not shipped assets: nothing here is exported into the game.
The owner decides per type whether a model is reused, adapted or only consulted
(no aircraft rebuild before that decision).

Rules: only public domain, CC0, CC BY or MIT-style licences. Each folder keeps the
licence and attribution, and anything inside the original download that the licence
did not cover (third-party textures, unattributed blueprints) is removed before commit.

Sketchfab "CC Attribution" is CC BY 4.0; Sketchfab ids are the model uids (`sketchfab.com/3d-models/<uid>`).

| Folder | Model | Author | Licence | Source | Removed before commit |
| --- | --- | --- | --- | --- | --- |
| `bf109-g2-nemec/` | Messerschmitt Bf 109 G-2 (school project, 2015; 84 objects, ~27k triangles) | František Němec | CC BY 3.0 | Blend Swap blend 16630, `blendswap.com/blend/16630` (archive id 82379) | War Thunder fan skins (`.dds`, prop strips), unattributed blueprint JPEGs, environment HDRI, the author's system-info text block |
| `spitfire-kirkjames/` | Vickers-Armstrongs Spitfire (2015; 20 objects, ~22k triangles; gear on layer 3, texture by the author, packed) | KirkJames | CC BY 3.0 | Blend Swap blend 14373, `blendswap.com/blend/14373` (archive id 77454) | five packed blueprint images of unknown source |

| `spitfire-panko10/` | Supermarine Spitfire (built from blueprints; 16 objects, ~80k triangles) | panko10 | CC BY 4.0 (blend page, 2026-12-06) | Blend Swap blend 29564, `blendswap.com/blend/29564` | two small packed textures of unknown origin (the page calls the model untextured) |
| `spitfire-jimbo45uk/` | Spitfire "WW2 Fighter" (render-oriented; 15 objects, ~25k triangles) | jimbo45uk | CC BY 3.0 (licence file) | Blend Swap blend 8202, `blendswap.com/blend/8202` (archive id 66690) | all packed images: P-51D cockpit placards in SGI `.rgb` (FlightGear-style, likely GPL), web reference images, a sky photo, the UV texture painted from Wings Palette profile art |
| `mosquito-panko10/` | de Havilland Mosquito DH.98 (built from blueprints; 23 objects, ~58k triangles) | panko10 | CC BY 4.0 (blend page, 2026-12-06) | Blend Swap blend 27207, `blendswap.com/blend/27207` | two small packed textures of unknown origin |
| `p51b-cypherbeta/` | North American P-51B base mesh (19 objects, ~15k triangles) | CypherBeta | CC0 1.0 (licence file) | Blend Swap blend 7433, `blendswap.com/blend/7433` (archive id 61871) | references to the author's local blueprint files (not included in the download) |
| `p51d-lp41/` | North American P-51 Mustang, rigged flight controls and gear (105 objects, ~46k triangles; the author's own colour/bump maps kept) | lp41 (Pat Leroux) | CC BY 3.0 (licence file) | Blend Swap blend 19450, `blendswap.com/blend/19450` (archive id 87846) | packed blueprints, sky photos, an sIBL Grand Canyon HDRI (sIBL archive: non-commercial), a Wildtextures leather image, stock grunge/rust/denim textures |

| `spitfire-mk9-mh434-mgg8/` | Supermarine Spitfire LF Mk IXc MH434 (ZD-B) — the exact variant; glTF + 4 colour/normal maps + palette PBR (~239k faces). **Used (2026-12-06):** adapted into `game/assets/aircraft/spitfire-mk9/model/` via `tools/blender/build_spitfire.py` (original 4K PBR MK392 JE-J skin; output Protected per ADR-0015) | mgg8 ("airmuseums") | CC0 1.0 | Sketchfab `c6ff47dfb3b245c69edf68850a95133d` | nothing (download clean) |
| `fw190-a8r6-mgg8/` | Focke-Wulf Fw 190 A-8/R6 — the exact variant; glTF (~218k faces) | mgg8 ("airmuseums") | CC0 1.0 | Sketchfab `b4ea39ed150e47398f95e45f7511c1d4` | nothing |
| `spitfire-cockpit-alexios/` | "The Spitfire Cockpit experience" — detailed Spitfire cockpit, glTF + 80 texture maps (~428k faces). **REMOVED (2026-12-06):** War Thunder rip, files deleted from the tree — see Excluded below | Alexios_Apokaukos | CC BY 4.0 (claimed; provenance suspect) | Sketchfab `fff15c46761b43049520cca82b5b4334` | nothing |
| `spitfire-mk2a-barkingdogo/` | Supermarine Spitfire Mk IIa, PBR (plane, cabin, glass; 133 objects, ~42k triangles) | barking_dogo | CC BY 4.0 | Sketchfab `a49be5ab6d624e75b55231948a31b1b3` | nothing (its blueprint references were external files, not included) |
| `bf109-f2-grip420/` | Messerschmitt Bf 109 F-2, grounded, FBX + PBR maps (~69k faces) | GRIP420 | CC BY 4.0 | Sketchfab `e48914913f2140158bee87495916d64e` (the same author's other Bf 109, `7d1527e1…`, is NC and was not used) | nothing |
| `mosquito-jpo1703/` | RAF Mosquito, COLLADA + textures (~19k faces) | jpo1703 | CC BY 4.0 | Sketchfab `05e8d41fbeda48159a78d19ac13ccf52` | nothing |
| `tempest-manilov/` | Hawker Tempest, mid-poly with textures (~25k faces) | manilov.ap | CC BY 4.0 | Sketchfab `534490e7624d41f791cad16fd6a1a7b8` | nothing |

| `me262-a2a-mgg8/` | Messerschmitt Me 262 A-2a (fighter-bomber; close to our A-1a), glTF with paint materials (~213k triangles) | mgg8 ("airmuseums") | CC0 1.0 | Sketchfab `360aa8edc6a345fc84a55b08ddfc11b4` | nothing |
| `yak9-starpovich/` | Yakovlev Yak-9 (not in the roster yet; eastern-front reference), glTF (~12k triangles, large textures) | Starpovich | CC BY 4.0 | Sketchfab `08ea8d09a2b943bead5814e1aa712684` | nothing |
| `la5-manilov/` | Lavochkin La-5 (not in the roster yet; eastern-front reference), glTF from a 3ds Max scene (~34k triangles) | manilov.ap | CC BY 4.0 | Sketchfab `c57d2bcc90bc4184aaebf8d009122a87` | nothing |
| `p47b-manilov/` | Republic P-47 Thunderbolt (razorback), glTF from a 3ds Max VRML97 scene (`P47.WRL`, 56 top-level parts, 38,172 triangles; 21 author-painted JPEGs kept only as reference — strip all materials/textures and placeholder pilot before any game build) | manilov.ap | CC BY 4.0 | Sketchfab `30002b04d490465b90c7ecbfe01e0f52` | nothing (download clean; audited 2026-12-20) |
| `wellington-bx-mgg8/` | Vickers Wellington B Mk X, glTF procedural model with embedded paint materials (~185k triangles; airmuseums.co.uk) | mgg8 ("airmuseums") | CC0 1.0 | Sketchfab `b4fa6f7ddbfa43798e79cabfdd142de3` | nothing (download clean; audited 2026-12-21) |
| `ho229-vit4ce/` | Horten Ho 229 flying wing, glTF low-poly base mesh (~11.3k triangles; refined in Blender before ship) | vit4ce | CC BY 4.0 | Sketchfab `3b3683869d484aa9b559cc1ab461524b` | nothing (strip single bundled material/image on import; audited 2026-12-21) |
| `hurricane-mk2b-nicefilms/` | Hawker Hurricane Mk IIb, COLLADA inside zip (`model.dae`, ~4.6k quads/tris; subdivided & refined in Blender) | nicefilms.ua | CC BY 4.0 | Sketchfab `668a1bac995043fa83f2d72a08714f96` | strip all bundled third-party Substance Painter textures during Blender import (audited 2026-12-21) |
| `me163-b1a-vonberlichingen/` | Messerschmitt Me 163 B-1a Komet, COLLADA (`me163b.dae`, ~1.1k tris base envelope; lofted/refined to photoreal in Blender) | vonBerlichingen | CC BY 4.0 | Sketchfab `efd3765279bf44209917c88c0c794875` | bundled `Me163b.png` texture omitted; geometry only (audited 2026-12-21) |
| *(adapted directly)* | HMS Tiger (1913) battlecruiser, glTF (~676k tris raw, 8 JPEGs). **Used (2026-12-21):** adapted into `game/assets/vehicles/vessels/hms-tiger.glb` via `tools/blender/vehicles/adapt_ccby_ships.py` (26,722 tris, 1.51 MB, 214.6 m LOA, original RN Admiralty AP 507A/B/C colour-only PBR palette) | gogiart (`agt14032013`) | CC BY 4.0 | Sketchfab `b4ec106edd744a6c862e6b6945a5d8af` | all 8 embedded JPEGs, UVs, and empty nodes stripped; opposite-normal coplanar duplicates cleaned (audited 2026-12-21) |
| *(adapted directly)* | HMS Revenge (1915) battleship, glTF (~1.15M tris raw, 3 JPEGs, SketchUp export). **Used (2026-12-21):** adapted into `game/assets/vehicles/vessels/hms-revenge.glb` via `tools/blender/vehicles/adapt_ccby_ships.py` (23,964 tris, 1.26 MB, 189.1 m target LOA, original RN Admiralty AP 507A/B/C colour-only PBR palette) | martyn169 | CC BY 4.0 | Sketchfab `b1f0e6871c814cccac69d5fa515f1273` | all 3 embedded JPEGs, UVs, 11 `edge_color*` SketchUp line/edge meshes, `skp_camera_*` / `SketchUp` empties, sub-metre fittings, and duplicate inner shells stripped (audited 2026-12-21) |
| *(adapted directly)* | Battleship (`battleship.glb`, ~121k tris raw, 12 PNGs, 3ds Max FBX export). **Used (2026-12-21):** adapted into `game/assets/vehicles/vessels/allied-battleship.glb` via `tools/blender/vehicles/adapt_ccby_ships.py` (17,472 tris, 1.14 MB, 225.0 m target LOA, original RN Admiralty AP 507A/B/C colour-only PBR palette) | Ma Ruey-Cherng (`Zmars3D` / `RueyCherngMa`) | CC BY 4.0 | Sketchfab `c2e7bbfb952e4ba8b2736aa16ee0d28d` | all 12 embedded PNGs, UVs, 581 empty nodes, and wire railing fences stripped (audited 2026-12-21) |
| *(adapted directly)* | USS North Carolina (BB-55) battleship, glTF (~18.7k tris raw, 19 images). **Used (2026-12-21):** adapted into `game/assets/vehicles/vessels/uss-nc-battleship.glb` via `tools/blender/vehicles/adapt_ccby_ships.py` (18,929 tris, 0.68 MB, 222.1 m LOA, original USN Measure 22 colour-only PBR palette) | h1ggs | CC BY 4.0 | Sketchfab `1565aa9d76784fffb0659e4a246a15aa` | all 19 embedded images (PNG/JPEG), UVs, empty nodes, and 2-poly textured `USA_Flag` quad stripped (audited 2026-12-21) |

**Excluded:**
- `spitfire-cockpit-alexios/` (Sketchfab `fff15c46761b43049520cca82b5b4334`, "The Spitfire Cockpit experience" by Alexios_Apokaukos, claimed CC BY 4.0): inspecting `source/spitfireockpit.glb` during the 2026-12-06 Spitfire showcase pass found exact War Thunder (Dagor Engine) node names (`vehicle#cockpit`, `vehicle#spitfire_mk2_seat`, `vehicle#gunsight_type1_mk2`, `vehicle#blister1`, `vehicle#blister2`, `vehicle#stick_elevator`, `vehicle#trimmer_rudder`, `vehicle#uk_gauge_compass_type_p_8`, `vehicle#uk_gauge_oxygen_regulator_type_mk_8c_6d_744`). Excluded under the repo's inbound provenance rule — not used in geometry, textures or reference; node paths `britain/spitfire-ix-early/cockpit/default/vehicle#…` are War Thunder's asset layout. The files were deleted from the tree on 2026-12-06 (they remain in private git history; purge before the repository goes public).
- Sketchfab uploads by KojfDiscord titled "(War Thunder)" — Typhoon Mk Ib, Ju 88 A-4, Fw 190 A-8, Fw 190 D-9 (and any
  other): ripped game assets; the CC BY label was set by an uploader without the rights.
- Sketchfab "Messerschmitt Me-262" by mudroljub (`322eed5ab2b54c39bab5f37e951488f0`): SketchUp-export material names
  (`edge_color…`, `escanear…`) point to a 3D Warehouse origin (its own licence, not CC) — provenance unclear, excluded.
- Sketchfab "Helijah's Me 262" by sabrezor — a re-upload of Helijah's FlightGear (GPL) model; same conflict as below.
- Sketchfab "Spitfire Texturing Challenge" downloads (`spitfire-texturing-challenge.zip`, `spitfire.zip`, the 2017
  challenge base mesh) — several uploads with different licences (some CC BY-SA); which upload the files came from
  is unclear → not used until the source page is confirmed.
- Licence fine but too low-poly to help (not added): Bf 109 E-3 and Bf 109 G-6 by arthur80cristian (2–3k faces),
  P51 by manilov.ap (5k), Bf 109 K-4 low poly by vonBerlichingen (1.9k) — all CC BY 4.0.
- Blend Swap blend 17571 "Spitfire 1.0" (archive id 84424) — CC BY-SA 3.0 (share-alike is outside the
project's licence rules); the author also asks to be contacted before game use.
- Blend Swap blends 8084 (Arado Ar 234), 8374 (Me 262) and 8235 (P-38), by Emmanuel Baranger (Helijah): CC0 on Blend Swap, but the Read-Me inside each archive says "This files are GPL" (FlightGear models). Conflicting licence → excluded unless the author confirms CC0.
- Blend Swap blend 24390 (Handley Page Halifax, uploader account archived): CC BY 4.0 on the page, but its packed texture set matches Helijah's FlightGear models (same names and layout) → likely GPL origin, excluded.
- Sketchfab `31c8572cc5e64244b15b0963edbe99cb` ("British V-class Destroyer WW1" by `fabirbige`, claimed CC BY 4.0): ripped **World of Warships** (Wargaming.net) asset (`BSD014_Vampire_1942_355`, `BM966_Fairlead_734`, `BM507_Whaler_27ft_758`, `BGM080_4in_45_MkV_skinned_277`, `BGT038_21in_Triple_Torpedo_Tube_skinned_279`). Claimed CC BY 4.0 is invalid → excluded (replaced by a 100% original ADR-0015 Admiralty V-class Destroyer built in Blender).
- Sketchfab `d4c7ff3aa3814870bda2467f4a66da05` ("Bf 109 E-7/U2 (War Thunder)" by `KojfDiscord`, claimed CC BY 4.0): ripped **War Thunder** (Gaijin) game asset → excluded.
- Sketchfab `44c721ecd70744acad964afb371bb5e4` ("Hurricane Mk IIB/Trop (War Thunder)" by `KojfDiscord`, claimed CC BY 4.0): ripped **War Thunder** (Gaijin) game asset → excluded.
- Sketchfab `940a914ac88b4bc38e77110735fbb285` ("Italian Macchi C.202 Folgore" by `42manako`, claimed CC BY 4.0): uploader states `"Not my model."`, and Collada/SketchUp export signatures (`SketchUp`, `skp_camera_Last_Saved_SketchUp_View`, `edge_color000255`) indicate a SketchUp 3D Warehouse origin with non-CC provenance → excluded.
- Sketchfab `9bdb208838724db4a06f188b4ae75bf1` ("Fiat G.55" by `helijah`, claimed CC BY 4.0): FlightGear GNU GPL v2+ model bundling shared FlightGear community cockpit instruments (`DefaultWhite_N-9_Gunsight.png`, `ai.png`, `alt.png`, `asi.png`, etc.) → excluded under ADR-0015 & the Helijah FlightGear GPL conflict rule.
- Sketchfab `c366bf1e425f494e8e90182dde77809c` ("the_third_reich_navy_large_cruiser_adm._scheer.glb" by `lxyun_2`, claimed CC BY 4.0): ripped **World of Warships** (Wargaming.net) asset (`HP_Bow`, `HP_Stern`, `HP_GGT_2`, `MP_GM016_Sleeve`, `MP_CM011_Fire_Fighting_Gear`, GUID materials, 1:15 WoWS scale). Claimed CC BY 4.0 is invalid → excluded, never opened or ingested (replaced by a 100% original ADR-0015 `cruiser-admiral-scheer.glb` built in Blender).
- Sketchfab `b6e5641126a248f39e37a0bf60663fe0` ("kms_bismarck_battleship.glb" by `MirzaArrafiERV_45`, claimed CC BY 4.0): **DirectX / NinjaRipper** rip (6 materials `0f58575d_dds`..`ceec2100_dds` 8-hex-hash DDS ripper names, 1:10 scale `[3.42, 25.13, 5.97]`). Claimed CC BY 4.0 is invalid → excluded, never opened or ingested (replaced by a 100% original ADR-0015 `battleship-bismarck.glb` built in Blender).

Attribution, if any of these is used in a shipped asset — the pattern "<model> by <author> (Blend Swap blend <n>), <licence>, modified", e.g. "Bf 109 G-2 model by František
Němec (Blend Swap blend 16630), CC BY 3.0" and "Spitfire model by KirkJames (Blend Swap blend 14373),
CC BY 3.0", plus a note of the changes made.
