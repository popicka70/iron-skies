# Spec 0179 — Fleet-Wide Modular Camouflages, National Markings & Immatriculations (All 49 Aircraft)

- **Status:** done
- **ADR:** [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)
- **Follows:** [Spec 0178](0178-bf109-modular-camouflage-markings-and-immatriculation.md) (Bf 109 family)
- **Scope:** Extends the 3-layer modular livery system to all **46 remaining WW2 & WW1 aircraft** (**49 / 49** fleet coverage, including WW1 `fokker-dr1` and `albatros-dva`), adds GPU object-space procedural camouflage synthesis (9 historical pattern families + D-Day stripes, Sky tail bands, anti-glare & squadron/Jasta trim) to avoid ~700 MiB monolithic texture bloat (ADR-0013), adds twin-fin (`b24j`, `b25j`, `bf110-g4`, `halifax-b3`, `lancaster-b1`, `p38j`, `pe2`, `tu2`), twin-boom (`p38j`), and tailless flying-wing (`ho229-v3`) projection support, and expands the shared national markings catalog to **21** air forces (incl. WW1 *Eisernes Kreuz*) and **30** curated immatriculation entries (+ custom code).

## Architecture Extension

- **Dual-Mode Base Camouflage (Zero Texture Bloat):**
  - Per-aircraft bespoke base PNG textures (`texture` field in `livery.json`, e.g. the 12 Bf 109 BC7 camos) continue to work unchanged.
  - Procedural GPU base camouflages (`pattern` field in `livery.json`) evaluate authentic WW2 camouflage patterns directly in `airframe_pbr_core.gdshaderinc` using rest-pose `(v_local_pos, v_local_n)` normalized to each airframe's exact dimensions, while inheriting 100% of each aircraft's existing 4K `normal_tex` panel lines & rivets (`nm_groove` crevice relief), Cycles `baked_ao`, exhaust/oil streaks, wing-root boot scuffing, rain wetness, and battle damage — adding **0 MiB** of per-aircraft base PNG bloat across all 44 newly enabled aircraft.
  - Every aircraft also offers `"original-baked"` (`useOriginalTexture: true`) to view its shipped 4K hand-baked skin unaltered whenever desired.
- **Twin-Fin, Twin-Boom & Flying-Wing Projection:**
  - `AircraftLiveryPlacement` adds `FinAbsXCenter` (`0` for single-fin, outboard `|x|` for twin-fin), `FuseAbsXCenter` (`0` for single-fuselage, `2.40 m` for twin-boom `p38j`), and per-airframe `AirframeHalfSpan`, `AirframeNoseZ`, `AirframeTailZ`, `AirframeWingY` measured directly from `damage.json` and `*_lod0.glb`.

## Expanded Fleet Content (ADR-0015 Original)

- **National Markings (`20` sets, `< 1 MiB` total):** `raf-1944`, `raf-1940`, `usaaf-1944`, `usaaf-1942`, `vvs-1943`, `vvs-1941`, `slovak-snp-1944`, `slovak-svz-1941`, `slovak-svz-1939`, `czechoslovak-1945`, `polish-1944`, `free-french-1944`, `luftwaffe-1944`, `luftwaffe-1941`, `hungarian-mkhl`, `romanian-arr`, `italian-anr`, `finnish-1945`, `swiss-1944`, `none` (strictly zero banned political emblems; verified by `tests/python/test_livery_assets.py`).
- **Immatriculations (`28` presets + Custom Code + None):** RAF squadron codes (`DU-N` No. 312 Czech Sqn, `RF-D` No. 303 Polish Sqn, `JE-J`, `ZD-B`, `WS-J`, `EG-F`, `KM-B`), USAAF codes (`G4-C`, `VF-T`, `KI-S`, `42-31909`, `44-14419`), Soviet VVS bort numbers (`White 14`, `White 27`, `Red 01`, `Yellow 45`), Slovak SNP & SVZ (`SNP White 2 Božík`, `SNP White 1 Tri Duby`, `SNP B-530`, `SVZ White 7`, `SVZ White 13`), Luftwaffe (`Yellow 7`, `Black 1`, `Green 1`, `White 1`, `Black 8`, `Red 4`, `Chevron <+`), Hungarian `V.8+24`, Swiss `J-704`, `None`, and `Custom Code...`.
- **Per-Aircraft Camouflages (`10–13` historical schemes per aircraft across all 47 aircraft):**
  - RAF Fighters (`12` each): Day Fighter, D-Day Stripes, Battle of Britain, Desert MTO, Sicily/Italy, PRU Blue, Coastal Command White, Night Fighter, SEAC Jungle, Lend-Lease Winter Whitewash, High-Speed Silver, Original Baked.
  - RAF Bombers (`10` each): Bomber Command Night, Night D-Day, Coastal GR White, Desert Night, Tiger Force White/Black, Early Temperate, Pathfinder Dark, Winter Whitewash, Post-War Metal, Original Baked.
  - USAAF Fighters (`12` each): Natural Metal, NMF + D-Day, Red Tails Trim, Yellow Nose Trim, Blue Nose Trim, Olive Drab/Neutral Grey, OD + D-Day, Pacific OD/Medium Green, Desert Sand, Soviet Lend-Lease, Winter Whitewash, Original Baked.
  - USAAF Bombers/Transport (`11` each): Natural Metal, NMF + D-Day, Olive Drab/Neutral Grey, OD + D-Day, MTO Desert, Night Carpetbagger Black, Pacific Sea Tri-Color, RAF Lend-Lease, VVS Lend-Lease, Winter Whitewash, Original Baked.
  - Luftwaffe (`13` each; Bf 109 keeps its 12 bespoke BC7 PNGs): RLM 74/75/76, Heavy Carpathian Mottle, RLM 70/71/65 Splinter, RLM 81/82/76, RLM 81/83/76 Forest, *Nachtjäger* RLM 76 Squiggle, Night RLM 22 Black, *Trop* Spotted, *Trop* Sand, Maritime RLM 72/73, Winter Whitewash, Bare Metal Factory, Original Baked.
  - Soviet VVS (`12` each): AMT-11/12 Air-Superiority Grey, AMT-4/6 Green/Black, 3-Tone Ground-Attack, Early Solid A-24m Green, Winter Whitewash Worn, Polar Winter Clean, Night Witch Black/Green, Naval Grey, Steppe Summer, 1st Czechoslovak Carpathian, Post-War Silver, Original Baked.
  - WW1 Central Powers (`12` each — `fokker-dr1`, `albatros-dva`): Jasta 11 Richthofen Crimson, Fokker Streaked Olive, Lothar Red & Yellow, Jasta 7 Jacobs Jet Black, Jasta 10 Voss Olive & Yellow, Jasta 5 Green Tail, Jasta 18 Raben Red/White, Jasta 15 Prussian Blue, Albatros Varnished Plywood / Mauve & Green, Late-War Lozenge, Winter Whitewash, Original Baked.

## Checklist

- [x] Expand `tools/textures/build_livery_markings.py` to 20 national markings atlases + 30 immatriculations (28 presets + `none` + `custom`).
- [x] Extend `AircraftLiveryModel.cs`, `airframe_pbr_core.gdshaderinc`, `AircraftLiveryGlyphRasterizer.cs`, and `AircraftLiveryRuntime.cs` with GPU procedural camouflage synthesis, twin-fin/twin-boom/flying-wing support, ORM ghost suppression, `metal = raw_metal` PBR sync, disjoint `instance_index(0..4)` across exterior shaders, and `original-baked` pass-through.
- [x] Build `tools/textures/build_fleet_liveries.py` and generate geometry-measured `livery.json` for all 44 remaining aircraft (47/47 coverage, `~1.1 MiB` total `game/assets/liveries/` footprint).
- [x] Reimport new markings atlases with BC7 + mipmaps and visually inspect 24+ Gallery proof shots across RAF/USAAF/Luftwaffe/VVS fighters, heavy bombers, twin-fins, twin-boom (`p38j`), merged-glass transport (`c47`), jets (`me262-a1a`, `me163-b1a`), flying wing (`ho229-v3`), and biplane (`po2`).
- [x] Pass expanded unit tests, `test_livery_assets.py` (47/47 + `instance_index` guard), `test_export_presets.py`, and full 15-check `tools/run_gates.sh`.
- [x] Update docs/wiki, merge PR to `main`, and rebuild owner checkout.
