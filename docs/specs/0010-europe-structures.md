# 0010 — World structures across Europe

**Status:** proposed (starts when spec 0009 steps 13–15 are done; P1–P8 may start now)
**Updated:** 2026-11-28
**Area:** tools, terrain, rendering, packaging

## Goal

Bring the Normandy level of detail — 1944-filtered buildings with roofs and facades,
roads, railways, bridges, dams and landmarks, streamed with distance LOD — to the whole
`europe-1944` theatre. Two tiers: **Tier A** (full detail) for every region where
missions fly low; **Tier B** (major roads, main railways, merged town blocks, landmarks)
everywhere else, so no part of the continent is empty from 1–3 km up. The work is long,
so it is split into small, independent sub-tasks that any agent can resume from this
file and the [playbook](../structures-playbook.md).

## Current state

- Reference implementation: [spec 0009](0009-world-structures-normandy.md) — Normandy
  44 km square, steps 1–12 done: pipeline (`tools/mapgen/build_structures.py`,
  `network.py`, `fetch_structure_sources.py`, `structures_common.py` format v2),
  checker, 25 unit tests, runtime (`StructureStreamer`, `StructureKit`,
  `StructureNetwork`, `structure.gdshader`, `network.gdshader`).
- Measured density: Normandy 254k footprints → 177k kept, 30k road/rail ways, 425
  bridges; bundle 8.0 MiB for 1,936 km² ≈ **4.2 KiB/km²**.
- Limits of the current code for a continent: one theatre heightmap per bundle; the
  whole region is held in memory (fine to ~100k km², not for France); one bundle
  directory per theatre; per-region archetype defaults are hard-coded in
  `build_structures.py` (`DEFAULTS`); no procedural fill where OSM is sparse; no
  packaging for structure bundles.
- Approach and recipes: [`docs/structures-playbook.md`](../structures-playbook.md).

## Requirements and constraints

- **Budgets per frame** unchanged (playbook §3.7, architecture doc): streaming ≤ 1.5 ms
  average, ≤ 4 ms worst, 0 hitches; GTX 1060 target.
- **Size:** Tier A ≤ 6 KiB/km² compressed; Tier B ≤ 0.15 KiB/km² (≈ 1.5 GiB for the
  continent, to be validated by C1). Every region is an optional download; the
  minimal client ships Normandy only. Record every size here.
- **Licences:** OSM (ODbL) and GHSL (CC BY 4.0) only, plus project-authored kit. Any
  other source (historic maps, national cadastres) needs a licence check and a register
  entry before use.
- **Era:** the theatre date is June 1944 unless a region row says otherwise. Wartime
  damage states are out of scope here (spec 0009 remaining work / ADR-0003).
- **Reproducible:** every region pins its PBF snapshot(s) and GHSL tiles by SHA-256.
- **Resumable:** each build tile writes a done-marker and a JSONL log line; a rerun
  skips finished tiles.

## Plan

Each item is one commit on a `feature/0010-<short>` branch unless noted. Mark `[~]`
when in progress, `[x]` when merged, and add a changelog line.

### Phase 0 — finish the reference (tracked in spec 0009)

0.1 [ ] 0009 step 13 landmarks (`landmarks.toml` schema + kit) — required by R*.6.
0.2 [ ] 0009 step 14 dam archetype — required by R06.
0.3 [ ] 0009 step 15 obstacle query — required before multiplayer uses structures.
0.4 [ ] 0009 step 16 isolated structure telemetry + fixed-altitude test path — required
       by every R*.8.

### Phase 1 — pipeline at continental scale

P1 [ ] **Region defaults to data.** Move `DEFAULTS` (eave, roof mix, pitch per
   archetype) and `TAG_ROOFS` overrides into `[archetypes.<name>]` tables in
   `era/<region>.toml`; Normandy values unchanged (byte-identical bundle check).
P2 [ ] **Region configs.** `regions/<id>/structures.toml` + `structures.lock.json`
   (bounds as lat/lon, snapped outward to the 8 km grid; list of Geofabrik extracts;
   era; palette; tier). Ownership rule: a region writes only cells whose south-west
   corner lies inside its snapped bounds. Normandy becomes `regions/normandy`; the
   theatre config stays as a pointer for compatibility.
P3 [ ] **Multi-PBF fetch.** `fetch_structure_sources.py --region <id>` downloads several
   extracts, pins each, and reports total size; GHSL tiles from region bounds.
P4 [ ] **Tiled, resumable, parallel build.** Split the region into 64 km build tiles
   (+2 km read margin). One pass per PBF with `osmium extract --config` (osmium-tool;
   pyosmium fallback) writes per-tile extracts to `~/.cache/iron-skies/tiles/`; workers
   build tiles independently (`--workers N`, memory cap), write cells they own, a
   `tiles/<x>_<y>.done` marker and a JSONL log line; a final merge writes the manifest.
   Normandy output must stay identical.
P5 [ ] **Height source for estimates.** Replace the theatre heightmap sampler with a
   continental one (30 m tiles → 90 m tiles → 250/500 m → 2 km base) used for elevation
   estimates and bridge valley depth.
P6 [ ] **Golden fixture.** A hand-written `tests/data/structures/mini.osm` (≈40
   buildings, roads, a rail bridge, a church, a castle) and an end-to-end test that runs
   the builder on it and checks the counts and the checker — no network, runs in CI.
P7 [ ] **Runtime multi-bundle catalog.** `StructureStreamer` discovers every
   `game/assets/terrain/structures-<region>/manifest.json` (and the legacy theatre
   path), merges catalogs by cell key (ownership guarantees no duplicates; warn on
   conflicts) and picks the palette per region.
P8 [ ] **Packaging.** `package_terrain.py --structures <region>` produces
   `structures-<region>.tar.xz` with SHA-256 in the manifest; `fetch_terrain_bundle.py`
   installs it; export presets unchanged (bundles stay optional).
P9 [ ] **Procedural fill** for sparse OSM: where GHSL 1975 built-up > 0.2 and OSM
   building density < 20 % of what GHSL implies, generate village layouts along roads
   from `place=*` nodes (archetype mix from the era file, `FLAG_PROCEDURAL`,
   deterministic seed from the cell key). Unit tests on a synthetic village.
P10 [ ] **Tier B product.** Continental pass writing only blocks: primary/secondary
   roads, main railways (no sidings), merged prisms for settlements ≥ village with
   12 m simplification, church/cathedral towers and landmarks. Runtime: Tier B blocks
   load only where no Tier A block exists.
P11 [ ] **Server/obstacle at scale.** Lazy cell loading with an LRU for the obstacle
   query (mirrors the 128-tile height LRU).
P12 [ ] **Region perf gate.** `tools/structures_flight_paths.py --region <id>` emits the
   three densest-city flight paths; `--structures-test` flies them; `check_telemetry.py
   --budget structures` gates the result.

### Phase 2 — Tier A regions

Every region runs the playbook §4.2 checklist; tick the columns in the table. Columns:
**1** config + era + palette, **2** fetch + pin, **3** build + checker (numbers in Notes),
**4** landmarks, **5** review JPEGs, **6** perf run, **7** package, **8** docs.

| # | Region | Approx. bounds (lat, lon) | Geofabrik extracts | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | Normandy (Calvados core) | 49.0–49.42, −0.68–−0.06 | france/basse-normandie | x | x | x | | x | x | | x | spec 0009; 177k bldg |
| R02 | Normandy rest + Cotentin + Seine valley | 48.4–50.1, −2.0–1.8 | france/basse-normandie, haute-normandie | | | | | | | | | Rouen, Cherbourg, Le Havre |
| R03 | Paris & Île-de-France | 48.1–49.25, 1.4–3.6 | france/ile-de-france | | | | | | | | | `max_levels` 8, mansard/zinc; Eiffel Tower, Notre-Dame |
| R04 | South-east England & London | 50.7–52.0, −1.5–1.5 | great-britain/england (subset) | | | | | | | | | Channel airfields, Thames bridges, St Paul's |
| R05 | Pas-de-Calais & Picardy | 49.6–51.1, 1.4–3.2 | france/nord-pas-de-calais, picardie | | | | | | | | | V-1 sites, brick mining towns |
| R06 | Belgium & Netherlands | 50.6–53.5, 2.5–7.2 | belgium, netherlands | | | | | | | | | Arnhem, Nijmegen bridges; step gables |
| R07 | Rhine–Ruhr | 50.3–52.0, 6.0–9.0 | germany/nordrhein-westfalen | | | | | | | | | Möhne, Eder, Sorpe dams (0.2); Cologne Cathedral |
| R08 | Brittany & Loire | 46.9–48.9, −4.8–0.0 | france/bretagne, pays-de-la-loire | | | | | | | | | granite/slate palette; Saint-Nazaire, Lorient |
| R09 | North Germany (Hamburg–Bremen–Berlin) | 52.0–54.5, 8.0–14.5 | germany/niedersachsen, bremen, hamburg, berlin, brandenburg | | | | | | | | | brick Gothic |
| R10 | Southern Germany & Austria | 47.2–50.3, 8.0–16.5 | germany/bayern, baden-wuerttemberg, austria | | | | | | | | | Schweinfurt, Regensburg; alpine palette |
| R11 | England rest & Wales | 50.0–54.0, −5.8–1.8 | great-britain/england, wales | | | | | | | | | East Anglia bomber bases |
| R12 | Italy central & south | 40.5–42.5, 11.5–16.0 | italy/centro, sud | | | | | | | | | Rome, Cassino, Anzio; terracotta |
| R13 | Italy north (Po valley) | 44.0–46.5, 7.0–13.5 | italy/nord-ovest, nord-est | | | | | | | | | keep trams in Milan |
| R14 | Southern France (Provence) | 43.0–44.5, 4.5–7.6 | france/provence-alpes-cote-d-azur | | | | | | | | | Operation Dragoon |
| R15 | Denmark & southern Norway | 54.5–60.5, 5.0–12.8 | denmark, norway (subset) | | | | | | | | | wooden churches |
| R16 | Czechia, Poland west, Silesia | 49.0–54.5, 12.0–19.5 | czech-republic, poland (subset) | | | | | | | | | P9 fill likely |
| R17 | Romania & Balkans (Ploiești) | 43.5–46.5, 20.0–27.0 | romania, serbia, bulgaria (subset) | | | | | | | | | refinery archetype; P9 fill |
| R18 | Mediterranean islands | Sicily, Sardinia, Corsica, Malta, Crete | italy/isole, france/corse, malta, greece (subset) | | | | | | | | | |
| R19 | Scotland & northern England | 54.0–58.7, −6.5–−1.0 | great-britain/scotland, england (subset) | | | | | | | | | |
| R20 | Eastern Front (Belarus, Ukraine, Baltic) | 49–58, 21–35 | belarus, ukraine, baltic | | | | | | | | | mostly P9 fill + Tier B |

Order is gameplay priority; R02–R07 first. A region may be split further when its
build exceeds 4 h or its bundle exceeds 600 MiB — split along the 8 km grid and add rows.

### Phase 3 — Tier B continent

C1 [ ] Pilot Tier B on France; measure KiB/km² and draw calls at 3,000 m; adjust the
   simplification and the settlement threshold until within budget.
C2 [ ] Build Tier B for the whole theatre in 512 km chunks (resumable via P4).
C3 [ ] Package Tier B as `structures-continent-tier-b.tar.xz`; record size.
C4 [ ] Review: flight from Normandy to Berlin at 3,000 m with telemetry; no empty
   regions inside the land mask, no seams at Tier A/B boundaries.

### Phase 4 — closing

E1 [ ] Update `architecture/structures.md`, `terrain-and-maps.md`, `building.md`
   (bundle list and sizes), AGENTS current state; close the spec.

## Acceptance and verification

Per sub-task, the commands in the playbook. Per region:

```bash
python3 tools/mapgen/fetch_structure_sources.py --region <id>
python3 tools/mapgen/build_structures.py --region <id> --workers 8
python3 tools/check_structures.py game/assets/terrain/structures-<id>/manifest.json   # 0 issues
python3 -m unittest discover -s tests/python
godot --headless --path game scenes/Main.tscn -- --structures-test --region <id> --telemetry
python3 tools/check_telemetry.py <log> --budget structures                             # PASS
```

Always green before merge: `dotnet test`, `dotnet build game/IronSkies.Game.csproj`,
`python3 tools/check_licenses.py`, takeoff 832 m, mission landed=1, net smoke.

Region done = all eight columns ticked, numbers in Notes (footprints, kept %, records,
lines, bridges, MiB, KiB/km², perf), JPEGs committed.

## Risks and decisions

- **One projection for the continent (UTM 30N).** Far-east regions get scale error
  (~4 % at 16° from the central meridian) and grid convergence; acceptable because
  terrain, ortho and simulation use the same frame (ADR-0006). Do not reproject
  structures differently from terrain.
- **OSM is modern and uneven.** Cadastre imports (FR, NL, BE, DK, ES) are complete;
  UK, IT, DE good; the east is sparse → P9 procedural fill and Tier B carry it.
- **Things that no longer exist** (the Ludendorff Bridge at Remagen, demolished bridges
  and stations, lost industrial sites) need manual landmark entries
  (`source = "manual"` in `landmarks.toml`) — never invented geometry in code.
  **Places already destroyed by June 1944** (Rotterdam centre 1940, Coventry centre
  1940, Monte Cassino abbey Feb 1944) appear intact from modern OSM; they need ruin
  overrides, deferred to the damage-state work (ADR-0003).
- **Build cost.** France alone is ~4 GiB of PBF and tens of millions of footprints;
  without P4 a build cannot finish. P4 is the critical path.
- **Package size.** Tier A everywhere would be ~40 GiB; hence tiers and optional
  per-region bundles.

## Remaining work

1. P1 (region defaults to data) and P6 (golden fixture) — small, unblock everything.
2. P2–P4 (region configs, multi-PBF fetch, tiled build) — critical path.
3. Spec 0009 steps 13–16 in parallel (landmarks, dams, obstacle query, telemetry).
4. R02 as the first rollout region using the playbook unchanged; fix the playbook where
   it was unclear.

## Changelog

- 2026-11-28 — (this commit) — spec created: tiers, pipeline sub-tasks P1–P12, regions
  R01–R20, Tier B C1–C4, playbook.
