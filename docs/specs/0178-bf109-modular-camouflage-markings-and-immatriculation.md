# Spec 0178 — Bf 109 Modular Camouflage, National Markings & Immatriculation

- **Status:** active
- **ADR:** [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)
- **Scope:** Engine-free livery catalog/rasterizer (`IronSkies.FlightModel`), `airframe_pbr_core.gdshaderinc`, `AircraftVisual`, `GameSettings`, `Launcher` (Single Player & Online), `Gallery`, `Main`, `MultiplayerMain` (`TypePlayerLivery = 59`), 29-locale UI parity, and initial Bf 109 family (`bf109-g6`, `bf109-f2`, `bf109-k4`) camouflage, national marking, and immatriculation libraries.

## Motivation

The 1944 Slovak National Uprising (SNP) saw Slovak insurgent pilots of the *Kombinovaná letka* operating Messerschmitt Bf 109 fighters from Tri Duby with Slovak national roundels and tactical markings applied over factory camouflage. Decoupling **Basic Camouflage**, **National Markings**, and **Immatriculation** lets pilots combine any historical base paint with any air force's markings and any squadron/personal tactical code independently — starting with the Bf 109 family (`bf109-g6`, `bf109-f2`, `bf109-k4`) on an architecture directly extensible to all 47 aircraft.

## Curated Bf 109 Content Library (ADR-0015 Original Procedural Art)

### 1. Basic Camouflages (`12` unmarked schemes per Bf 109 variant)
Generated deterministically via `tools/textures/build_bf109_camos.py` from the existing 4K UV geometry bake buffers (`pos.npy`, `nrm.npy`, `tag.npy`, `ao_raw.png`) at `2048×2048` BC7 (shared across `bf109-g6`, `bf109-f2`, `bf109-k4` in `game/assets/aircraft/<id>/camo/<camo_id>.png`):

1. `rlm-74-75-76-standard` — Standard 1943–44 Day Fighter (RLM 74/75 angular splinter over RLM 76 soft mottle)
2. `rlm-74-75-76-heavy-mottle` — Eastern / Carpathian Heavy Mottle (dense RLM 74/75/02 flank blotches & *Wellenmuster*)
3. `rlm-70-71-65-early` — Early-War 1940–41 Splinter (RLM 70/71 high-contrast dark green splinter over RLM 65)
4. `rlm-02-71-65-bof` — 1940–41 Transition Grey-Green (RLM 02 Grau / RLM 71 Dunkelgrün over RLM 65 Hellblau)
5. `rlm-79-80-78-trop` — Mediterranean / North Africa *Trop* Spotted (RLM 79 Sandgelb with RLM 80 Olivgrün blotches over RLM 78)
6. `rlm-79-78-sand` — Mediterranean Clean Desert Sand (RLM 79 Sandgelb over RLM 78 Himmelblau)
7. `rlm-81-82-76-late` — Late-War 1944–45 Reich Defense (RLM 81 Braunviolett / RLM 82 Bright Green over RLM 76)
8. `rlm-81-83-76-forest` — Late-War Dark Forest / Ardennes (low-contrast RLM 81 / RLM 83 Dunkelgrün over RLM 76)
9. `winter-whitewash` — Eastern / High Tatras Winter Distemper (weathered washable white *Kalk* over RLM 74/75/76)
10. `rlm-76-75-high-alt` — High-Altitude Low-Vis Pale Grey (overall RLM 76 with light RLM 75/74 cloud wisps)
11. `night-rlm-22-75` — *Wilde Sau* Night Fighter (matte RLM 22 Schwarz over dark grey-mottled flanks)
12. `bare-metal-factory` — Factory / Natural Alclad Prototype (bare brushed aluminium panels with RLM 02 primer accents)

### 2. National Markings (`10` fleet-shared `1024×1024` 2×2 RGBA atlases)
Generated via `tools/textures/build_livery_markings.py` into `game/assets/liveries/markings/*.png` and indexed in `game/assets/liveries/markings.json` (strictly zero banned political tail emblems):

1. `slovak-snp-1944` — Slovak National Uprising 1944 (*Kombinovaná letka*, Tri Duby): white-outlined blue insurgent roundel bearing the red/white Slovak patriarchal double cross + red-white-blue rudder stripes
2. `slovak-svz-1941` — Slovak Air Force (SVZ 1941–1944, *Letka 13*): blue cross with white border and red circular centre dot
3. `slovak-svz-1939` — Slovak Air Force (SVZ 1939–1940): red Slovak double cross on white-outlined blue disc
4. `luftwaffe-1944` — Luftwaffe 1944 Late-War: white-outline upper-wing Balkenkreuz, black-and-white lower-wing/fuselage Balkenkreuz, clean tail fin
5. `luftwaffe-1941` — Luftwaffe 1941–1943 Early-War: full black-and-white Balkenkreuz on wings and fuselage, clean tail fin
6. `hungarian-mkhl` — Royal Hungarian Air Force (MKHL): white cross on black square + red-white-green rudder stripes
7. `romanian-arr` — Royal Romanian Air Force (ARR): King Michael's yellow cross + blue-yellow-red rudder stripes
8. `swiss-1944` — Swiss Air Force 1944 Neutrality: white cross on red squares & rudder
9. `czechoslovak-1945` — Liberated Czechoslovak Air Force 1945: blue-white-red wedge roundel
10. `none` — Unmarked / Clean Factory Finish

### 3. Immatriculations & Tactical Markings (`13` curated presets + Custom Code)
Defined in `game/assets/liveries/immatriculations.json` and rasterized deterministically at runtime by `AircraftLiveryGlyphRasterizer` (non-mirrored port & starboard strips + fin Werknummer + optional theatre band / nose / spinner accent):

1. `snp-white-2-bozik` — SNP 1944 Rudolf Božík (`White 2`, `W.Nr. 161742`, Tri Duby tricolour spinner accent)
2. `snp-white-1-cyprich` — SNP 1944 *Kombinovaná letka* (`White 1`, Slovak tricolour rear band)
3. `snp-b530` — SNP 1944 Insurgent Serial (`B` / `530`, white-outlined)
4. `svz-white-7` — Slovak SVZ *Letka 13* (`White 7`, `W.Nr. 161742`, yellow Eastern Front band & lower cowl)
5. `svz-white-13` — Slovak SVZ *Letka 13* (`White 13`, yellow Eastern Front band)
6. `lw-yellow-7-ii` — Luftwaffe II. Gruppe (`Yellow 7` + `-` bar, `W.Nr. 412358`, yellow lower cowl, RLM 70 white-spiral spinner; default `bf109-g6`)
7. `lw-black-1-i` — Luftwaffe I. Gruppe (`Black 1`, `W.Nr. 8102`, yellow lower cowl, white-spiral spinner; default `bf109-f2`)
8. `lw-green-1-iii` — Luftwaffe III./JG 27 (`Green 1` + `~` wave, `W.Nr. 330204`, RLM 25 green RV band, white-spiral spinner; default `bf109-k4`)
9. `lw-white-1` — Luftwaffe White 1 (`White 1`, `W.Nr. 15919`, white-spiral spinner)
10. `lw-black-8-iii` — Luftwaffe III. Gruppe (`Black 8` + `+` cross, yellow lower cowl)
11. `lw-red-4-rv` — Luftwaffe Reich Defense (`Red 4`, red fuselage band)
12. `hungarian-v8` — Hungarian MKHL (`V.8` / `+24`, yellow nose & band)
13. `swiss-j704` — Swiss Air Force (`J` / `704`, red-white neutrality band)
14. `none` — Clean / No Tactical Markings
15. `custom` — Player-entered custom tactical code (up to 6 alphanumeric/symbol characters) and colour (`white`, `yellow`, `black`, `red`, `green`, `blue`).

## Package Size Budget (ADR-0013)

- `10` fleet-shared `1024×1024` RGBA insignia atlases: `< 1.0 MiB` total.
- `12 × 3 = 36` unmarked `2048×2048` base camouflage PNGs (BC7-imported): target `<= 55 MiB` total committed PNGs (`<= 1.6 MiB` average each; `<= 4.0 MiB` BC7 `.ctex` VRAM per active camo), with `0` extra bytes for existing GLB meshes or non-Bf 109 aircraft.

## Implementation Checklist

- [x] **P1 — Architecture & Data Core (`IronSkies.FlightModel`):**
  - `AircraftLiverySelection`, `AircraftLiveryCatalog`, `AircraftLiveryConfig`, `AircraftLiveryGlyphRasterizer` (deterministic pure C#, `0 B/frame` steady-state), `NetProtocol.TypePlayerLivery = 59`, and unit tests (`4/4` `AircraftLiveryTests`).
- [x] **P2 — Original Art Assets (`bf109-g6`, `bf109-f2`, `bf109-k4`):**
  - `tools/textures/build_livery_markings.py` -> `9` insignia atlases (`384 KiB` total) + `game/assets/liveries/{markings,immatriculations}.json`.
  - `tools/textures/build_bf109_camos.py` -> `12` unmarked `2048²` BC7 base camos for each of `bf109-g6`, `bf109-f2`, `bf109-k4` (`48 MiB` total) + `game/assets/aircraft/<id>/livery.json` + BC7 `.import` settings + `docs/assets-and-licensing.md` registration.
- [x] **P3 — Shader & Runtime Integration:**
  - `game/assets/shaders/airframe_pbr_core.gdshaderinc` 3-layer projection & tactical trim blending (zero overhead when disabled).
  - `game/scripts/AircraftLiveryRuntime.cs` + `AircraftVisual.Materials.cs` (`ApplyLivery`, LOD0/1/2 + damage preservation).
- [x] **P4 — Persistence, UI, Gallery, CLI, MP Sync & 29 Locales:**
  - `GameSettings` per-aircraft `[livery]` persistence + CLI flags (`--camo`, `--markings`, `--immatriculation`, `--immat-code`, `--immat-color`).
  - Independent pickers in Single Player (`Launcher.SinglePlayerUi.cs` / `Launcher.LiveryUi.cs`), Online (`Launcher.OnlineUi.cs`), and live 3D Gallery (`Gallery.LiveryUi.cs` + `--gallery-camo`/`--gallery-markings`/`--gallery-immatriculation`).
  - `NetworkClient` / `NetworkServer.Livery.cs` / `MultiplayerMain.Livery.cs` `TypePlayerLivery = 59` peer sync.
  - 29-locale parity across all `game/assets/locale/*.json` (`1,372` keys, `0` missing glyphs).
- [ ] **P5 — Verification, Visual Review & Docs:**
  - Mandatory Godot `--import`, BC7 texture check, Gallery verification snapshots (Slovak SNP 1944 Bf 109 G-6 port/starboard/top/UI, Slovak SVZ winter whitewash, Trop desert + Luftwaffe Yellow 7, Bare Metal + Czechoslovak + Custom `SK-44`, Bf 109 F-2 Hungarian, Bf 109 K-4 Swiss port/starboard, and Launcher SP UI inspected), `dotnet test`, Python tests, `tools/run_gates.sh`, L2 wiki update (`docs/wiki/aircraft-pipeline.md`), PR merge & checkout rebuild.
