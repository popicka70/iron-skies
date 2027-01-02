# Roadmap

Effort figures assume a small part-time team (2–4 contributors). They are planning
estimates, not commitments. Every milestone ends with a demo build and a written
retrospective in `docs/retro/`. The playable M0 slice is written up in
[retro/m0.md](retro/m0.md).

---

## M0 — Bootstrap (2–4 weeks)

**Goal:** prove the toolchain and get a simulated aircraft moving.

- [x] Repository, MIT licence, CI (`dotnet test`, Godot build)
- [x] Specification and architecture decision records
- [x] `IronSkies.FlightModel` skeleton: ISA atmosphere, aero coefficients, 6-DOF integration
- [x] Godot project boots on Linux (Windows export pending)
- [x] Flyable aircraft over a real 40 × 40 km heightmap
- [x] Spitfire LF Mk IX data set, table-driven aero and engine power curve
- [x] Terrain pipeline: Copernicus DEM → 16-bit heightmap → 40 km mesh + ground queries
- [x] Chunked LOD terrain streaming (1 km chunks, 25–200 m, 10 km radius, far base mesh)
- [x] Sentinel-2 orthophoto (10 m) + landcover masks draped on the terrain
- [x] OSM roads/hedgerows + woods/buildings draped around the demo spawn
- [x] Golden-replay determinism unit test (cross-platform CI replay pending)
- [x] Multi-device HOTAS configuration: axes, buttons, calibration, deadzone, inversion
- [x] Basic HUD (speed, altitude, RPM) — done, expand with engine gauges

**Acceptance:** the test aircraft takes off, climbs, stalls, and lands without NaNs;
simulation runs at 240 Hz with a stable 60 FPS render; CI is green on both OSes.

---

## M1 — Flight core (6–8 weeks)

**Goal:** one aircraft that feels and performs like a real one.

> **Terrain workstream:** [specs/0001-continental-terrain.md](specs/0001-continental-terrain.md).
> The checklist below is the milestone view; the spec has the current step and acceptance.

- [x] Coefficient tables for the Spitfire Mk IX and Bf 109 G-6
- [x] Both aircraft flyable in single-player (placeholder airframes)
- [x] Engine model (RPM, manifold pressure, boost timer, coolant/oil, radiator, fuel burn)
- [x] Full Merlin 66 supercharger stages and mixture leaning
- [x] Spring-damper gear, brakes, tail-wheel steering and taildragger takeoff
- [x] Trim, flaps and retractable gear (position/rate modelled; animation next)
- [x] Damage primitives: structure, control surfaces, engine, fuel leak
- [x] Hit-zone component damage (engine, wings, fuel)
- [x] Engine seizure, fuel fires and damaged-wing roll bias
- [x] Per-surface control jams (trim, rudder, aileron, elevator)
- [x] Fire growth, extinguishing and structural burn damage
- [x] Damage smoke and fire effects
- [x] Impact effects, decals and fleet contrails (all 26 aircraft via `FleetContrailModel` / `FleetContrailFx`)
- Wind, turbulence, gusts
- Validation harness: compare climb/speed/turn/stall vs published data
- [x] **Advanced flight characteristics and stability ([spec 0023](specs/0023-flight-handling-and-stability.md)):**
      hands-off cruise stability via asymmetric airframe rigging (`finOffsetDeg`, `engineSideCantDeg`,
      `wingWashInDiffDeg`, P-factor/swirl), MIL-F-8785C Level 1 dynamic stability (`ClR`, `CnP`,
      `CyR`, `CmAlphaDot`) to eliminate hard-turn wobbling, high-Q control stiffening, smooth
      pre-stall buffet/wing-drop/spin dynamics, and flap/gear trim + differential braking across all
      26 aircraft (`FleetEnvelopeTests` 184/184 green). Research audit in
      [`docs/research/flight-handling-and-stability.md`](research/flight-handling-and-stability.md).
- [x] **Airframe damage and ground contact ([ADR-0017](adr/0017-airframe-damage-and-ground-contact.md),
      [spec 0027](specs/0027-airframe-damage-and-ground-contact.md), [spec 0034](specs/0034-combat-simulation-and-structural-damage.md)):**
      ground-contact physics (`ADR-0018`), 32-part OBB hitboxes & cascades, coolant/oil overheat seizure,
      sourced 26-aircraft `V_ne`/`V_fe`/`V_le`/over-G structural limits with mass/CoG shifts, `ammunition.json`
      belts, and `TypeAirframeDamage` multiplayer sync shipped (`Spec 0034` Phases 1–6).
- [x] **Regional variable weather and continental weather maps ([spec 0024](specs/0024-regional-variable-weather.md)):**
      continental weather maps across Europe (wind, clouds, thunderstorms, fog, rain, snowstorms)
      loaded from standalone external drop-in preset files without rebuilding, selectable in the
      single-mission launch dialog and synced from online hosts/servers to clients.
- [x] Replay recording/playback of solo flights
- [x] First-person cockpit: 3D cabin model and chase/cockpit/top views with orbit/look
- [x] 400 km regional theatre with data-driven extents, multi-date imagery and a 40 km high-res inset
- [x] 4,000 km Europe continental base (ETOPO1 + NASA Blue Marble) with composite 400/40 km detail
- [x] Offset Alpine layer from Copernicus GLO-30 at 50 m with an Alps start location
- [x] Pyrenees 400 km GLO-30 layer and general mountain start-location catalog
- [x] Remaining European ranges: Scandes, Carpathians, Apennines, Dinarides, Pindus, Iberia, Massif Central, UK, Iceland
- [x] Mountain patch manager (dynamic load/unload and memory budget)
- [x] Europe-wide 500 m GLO-90 height layer and plan for 250 m/tiled detail
- [x] Europe-wide 250 m detail layer
- [x] Major European rivers as flowing water surfaces (Natural Earth 1:10m + river shader)
- [x] Local OSM waterway patch and carved river channels (airfield clear zone excluded)
- [x] Streamed OSM 16 km tiles (roads/water/woods/buildings, near/mid/far LOD, 100 km corridor)
- [x] Streamed 90 m GLO-90 height near-field (3×3 tiles, ~9 MB)
- [x] Streamed 30 m compressed GLO-30 height tiles (~78 MB ring)
- [x] Sentinel-2 ortho tiles on the 64 km grid (regional 30 m, 192 km inset)
- [x] 120 m Sentinel-2 fallback ring and mixed-resolution stitching
- [x] Continental ortho coverage (full 120 m set + 30 m rings for all 17 ranges)
- [x] Floating-origin rebasing (ADR-0006)
- [x] Async terrain/ortho tile loading (remove 64 km transition hitches)
- [x] In-engine telemetry graphs
- Audio: procedural engine/prop sound driven by RPM and load; wind and gunfire

**Acceptance:** both aircraft meet §7.4 tolerances; a pilot can complete a 30-minute
sortie with engine management; deterministic replays reproduce exactly.

---

## M2 — Photoreal vertical slice (10–14 weeks)

**Goal:** a screenshot that could be mistaken for a modern sim.

- Art pass over the existing 40 × 40 km theatre (no hand-placed terrain meshes)
- Geomorphing/skirts to remove LOD seams; streaming budget instrumentation
- [x] OSM woods and extruded buildings (2 km patch around the spawn)
- [ ] Larger OSM settlement/wood coverage across the theatre
- [ ] EU-Hydro continental river network and vector-detail streaming
- [x] Animated water normals + fresnel on the sea
- [ ] Detail normals and 3D vegetation
- Splat-blended ground, forests via MultiMesh, water, roads
- [x] Airfield: marked 1.2 km strip, hangar, tower, windsock
- [x] Revetments and static props
- [x] Procedural cumulus cloud layer
- [x] Physical sky, sun/moon, SDFGI, volumetric fog, weather presets
- Scanned PBR material library; aircraft exterior + cockpit at final quality
- [x] Post-processing stack, quality presets, benchmark scene
- [x] **Ground photorealism Milestone A ([ADR-0025](adr/0025-ground-photorealism-pipeline.md), [spec 0043](specs/0043-ground-photorealism-milestone-a.md)):** continuous aerial perspective, sky-filled shadow lift + `AgX`, project-original PBR building/road `Texture2DArray`s, 3-octave + midground terrain detail, and wet/soft shorelines
- [x] **Ground photorealism Milestone B1 ([ADR-0025](adr/0025-ground-photorealism-pipeline.md), [spec 0044](specs/0044-ground-photorealism-milestone-b1.md)):** foliage normal/thickness atlases, backlit subsurface translucency & continuous *bocage* hedgerows, weather-reactive ground/roads/roofs/trees, and `< 270 m AGL` GPU-instanced 3D ground clutter
- [x] **Ground photorealism Milestone B2 ([ADR-0025](adr/0025-ground-photorealism-pipeline.md), [spec 0045](specs/0045-ground-photorealism-milestone-b2.md)):** OSM/structure-driven `512×512` `ground_mask_pages` contact-AO/urban/verge splat cache (`GroundSurfaceMaskRasterizer` + `TerrainGroundMaskCache`), `8_urban_residential`/`9_urban_industrial` slices, Sentinel-2 ghost suppression, and `10,240 m` periodic Voronoi rotated arable furrows (`3608×2030` London `High` `gpu50=6.69 ms`, `143.0 fps`) (optional `2–4 m/px` airfield ortho packs separate)
- [x] **Ground photorealism Milestone C1 ([ADR-0025](adr/0025-ground-photorealism-pipeline.md), [spec 0046](specs/0046-ground-photorealism-milestone-c1.md)):** seamless airfield shoulder blending, weathered industrial skylights & pitched roof ridges, Beer-Lambert water depth/shoreline reeds/dual-lobe glint, and soft sky-matched rain streaks + low-AGL grass variety (`3608×2030` London `High` `gpu50=6.72 ms`, `143.3 fps`)
- [x] **Ground photorealism Milestone C2 ([ADR-0025](adr/0025-ground-photorealism-pipeline.md), [spec 0047](specs/0047-ground-photorealism-milestone-c2.md)):** edge-sharpened rural cadastral strip parcels with Sentinel-2 regional `macro_tint` and optional `2–4 m/px` open-portal airfield ortho pack builder/loader (`tools/build_airfield_ortho.py`, `AirfieldOrthoPack`; `3608×2030` London `High` `gpu50=6.72 ms`, `142.2 fps`)
- [x] **Continental coastlines, coastal cliffs, satellite-fused forests & world-baked distant-LOD imagery ([ADR-0026](adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md), [specs 0048](specs/0048-southern-england-coastlines-sea-and-cliffs.md)–[0053](specs/0053-europe-rollout-wave3-mediterranean-east-and-packaging.md)):** Complete pan-European rollout (`49` structure regions, `41` refined `.water` packs `<= 300 m`, `42` coastal cliff corridors, `43/43` WorldCover-fused forest regions `24,589` tiles / `43.08M` polys, and `17,716` macro-sharded baked distant-LOD blocks with `--globe` parity).
- [x] Damage/impact effects, tracers, smoke, fire, fleet contrails and wingtip vortices (all 26 aircraft)

**Acceptance:** 1080p/60 FPS on GTX 1060 6 GB at "high"; < 4 GB VRAM; no visible LOD
popping in normal flight; an external art review calls it "convincing".

---

## M3 — Multiplayer (8–10 weeks)

**Goal:** two players dogfight over the internet without visible lag artefacts.

- [x] Headless server + ENet transport (UDP, 30 Hz snapshots)
- [x] Client input frames, prediction with snapshot blending, remote interpolation
- [x] Server-authoritative health/damage and 5-second respawn
- [x] Headless two-client smoke test in CI
- [x] Per-player aircraft selection (Spitfire / Bf 109) over the network
- [x] Distance-based interest management (15 km), compact quantised snapshots
- [x] 64-client load test: ~1.6 MB/s, ~6 ms/tick (delta + mix + damage)
- [x] Ack-based delta snapshots: ~25 KB/s/client at 64 players
- [x] Lag-compensated hitboxes: 240 Hz pose history + view-delay rewind
- [x] LAN server discovery and browser, direct connect, `--name`
- [x] Password challenge/response and `[PW]` browser marker
- [x] Internet server registry, whitelist and admin commands
- [x] Load test: 16 players at ~120 KB/s outbound, 0.9 ms/tick
- [x] Finer relevance tiers to cut below ~17 KB/s/client
- [x] Input validation (finite controls, sequence, rate limit) and divergence recovery
- [x] Admin commands, kick/ban and whitelist
- [x] Launcher (Single Player / Online split, always-available Language bar, dedicated-only MP) and executable CLI dispatch ([spec 0123](specs/0123-launcher-online-split-and-language-bar.md))
- [x] Docker image and dedicated-server deployment workflow
- [x] VPS setup script, unprivileged container with external world packs, measured host size (`deploy/server/`)
- [x] OIDC online authentication (Google default + custom OIDC issuers) with encrypted ECDH/AES-GCM token envelope, direct JWKS verification, and in-game owner/admin moderation
      ([ADR-0062](adr/0062-oidc-online-authentication.md), accepted; [spec 0125](specs/0125-oidc-core-server-and-deploy.md) & [spec 0126](specs/0126-oidc-client-login-and-admin-ui.md) done; supersedes [ADR-0061](adr/0061-server-access-with-invites-and-player-keys.md))
- [x] Online server gameplay content: Theatre Operations, Ready Room & Briefing Map, planesets, airfields/spawnpoints, targets, dynamic sub-missions, weather, living AI, supply logistics, transport sorties, persistent dynamic front, 6-theatre WW2 operation playlist (1940–1945), OIDC Pilot & Squadron Logbook, and Admin theatre rotation
      ([ADR-0063](adr/0063-online-server-gameplay-content.md), accepted; Phase 1 [spec 0127](specs/0127-online-theatre-operations-and-ready-room.md), Phase 2 [spec 0128](specs/0128-online-living-ai-tasks-and-gci.md) + [spec 0073](specs/0073-online-continental-traffic.md) steps 1–4, Phase 3 [spec 0129](specs/0129-online-logistics-and-dynamic-front.md), and Phase 4 [spec 0130](specs/0130-online-playlist-and-oidc-logbook.md) all done)
- [ ] Leave client textures out of the server package (about 23 MB of 141 MB: splash, forest atlases, terrain detail)
- [ ] Rare C# exception `Handle is not initialized` in `WheelContactShadows.ComputeSubtreeAabb` (`MeshInstance3D.Mesh`) while a
      remote aircraft is built: seen once in 16 headless clients of 1.3.2 with the primitive fallback model; the client went on
- [x] Join a `--globe` server from the launcher: it asks the server for its mode first
- [x] Joining no longer freezes the client (6.6 s on `--globe`, 2.8 s flat) or gets it dropped: structures
      stream in after the welcome, and the server allows 30 s of silence until the first control input.
- [x] Control inputs are no longer lost in the first seconds after a join (Godot `CreateServer` `maxChannels` bug).
- [x] The `--globe` server no longer pauses for a second when the first player joins: it traced all dam reservoirs
      and flood valleys on its first tick, and now does so before it listens (first tick 1,007 -> 54 ms).

**Acceptance:** 16-player session at 60 ms RTT shows no rubber-banding; hits register
within one tick; server CPU < 50% of one core per 16 players; 8-hour soak test clean.

---

## M4 — Persistent Normandy (10–12 weeks)

**Goal:** a real-world theatre that survives restarts and can be edited.

- Geodata pipeline: Copernicus DEM + OSM + Sentinel-2 → 40 × 40 km theatre bundle
- [x] Persistence: SQLite world DB, CAS chunk store, delta journal, backup/restore
- [x] In-engine map editor: place/remove objects, paint ground, save deltas
- Airfields and landmarks for the Normandy map; mission spawn points
- [x] Weather/time-of-day persistence per session
- [x] Streaming performance pass for a 40 km traversal

**Acceptance:** rebuild the theatre from pinned sources reproducibly; server restart
preserves destroyed objects and player-placed items; 40 km flight at 60 FPS with
continuous streaming.

---

## M5 — Content and 1.0 (ongoing)

- [x] AI wingmen (0-3) in single-player
- [x] Replay recording/playback of solo flights
- [ ] Third flyable aircraft
- [x] Bomber intercept formation (placeholder Ju 88) and AI wingmen
- [x] Multiple AI bandits (0-6) with per-aircraft damage and smoke
- [x] Objective/mission framework with Supply Dump Strike and Free Hunt
- [x] Mission editor + 10 scripted missions; lightweight campaign
- [x] Settings: master volume, fullscreen and persistence
- [x] Key rebinding, HUD scale and invert-pitch accessibility
- [x] UI/UX pass and broader accessibility
- [x] **Game icon** (owner, 2026-12-06): the game has no icon (the desktop entries use the generic
      `applications-games` one and `project.godot` sets none). Draw an original icon in the splash's style
      (generated by a script like `tools/textures/gen_splash.py`, licence registered), at the usual sizes
      (16–512 px PNG + SVG), set as `config/icon` for the window/taskbar and in the Linux `.desktop` entries
      and the Windows `.exe` export. — *Done in repo (`tools/textures/gen_icon.py`, SVG + 16–512 px PNG +
      `.ico` in `game/assets/ui/icon/`, `config/icon` & `config/windows_native_icon` in `project.godot`,
      Windows export `.ico` in `export_presets.cfg`, ADR-0015 registered); the owner's local Linux `.desktop`
      entry points at the SVG since 2026-12-07.*
- [x] **Redo `README.md` and every image on it** (owner, 2026-12-06): rewritten for the current
      game (icon at top, Spitfire LF Mk IX showcase hero, nine fresh 1280×720 captures in
      `docs/media/readme/` with regeneration index covering Paris landmarks, Rhine valley,
      Siebengebirge forest, Pripyat swamp, WGS84 globe view, Alps, hero Spitfire cockpit,
      formation patrol and golden-hour Normandy coast; current build/content instructions,
      honest status, spec-driven workflow, and ADR-0015 / ODbL / Copernicus / GHSL credits;
      obsolete `m0-*` and old exterior aircraft references removed).
- [x] **Mountain ranges: stable shape and rocky surface** (owner, 2026-12-07): (1) terrain LOD must not visibly change a
      mountain's shape on approach — measure the silhouette/height change per LOD transition, keep coarse levels faithful to
      peaks and ridges (no resampling that drops summits), and morph between levels over distance instead of switching;
      (2) rocky terrain must read as rock, not murky upscaled grey hills — slope/altitude-driven rock material (triplanar
      rock, strata, cracks, scree at slope feet, snow/rock boundary), blended with the ortho colour at range; not
      photo-accurate, but rocky. **Order (orchestrator):** (1) first — rock detail on a shape-shifting surface would make the
      change more visible; (2) after (1) merges. (1) starts when an agy slot frees after the airfield round 2 merge
      (2026-12-07); nothing else touches terrain code then. *Step (1) done 2026-12-07: CDLOD clipmap + crest-preserving far levels + geomorphing — far pops 31/32 → 0/32, peak error 4–14× smaller (`tools/check_terrain_lod.py`). Step (2) done 2026-12-07: procedural triplanar rock/scree/snow-ledge material with detail normals (`docs/media/terrain/rock-*.jpg`).*
- [x] **Destructible buildings with online sync** (owner, 2026-12-07): any building destructible, a few damaged
      states per building type, per-area limits, server-authoritative state synced online with delay tolerated —
      prioritise nearby aircraft, sync only players in the vicinity, catch up on the next area load; single-player
      uses the same world state. Research done and reviewed (2026-12-07, Antigravity):
      [`docs/research/destructible-buildings/`](research/destructible-buildings/README.md) — recommends sparse
      per-2 km-cell state keyed by whole-building ids (stable across build hosts), 1-byte state, 512 buildings/cell
      then 125 m razed-sector promotion, a separate paced channel (4 KB/s per client, cell-revision acks,
      interest rings 3/8/24/42 km), procedural gutted/rubble kit meshes and an L2 damage mask; 6 phases in
      [spec 0022](specs/0022-destructible-buildings.md). Owner decisions 2026-12-07: 1,024 tracked buildings
      per cell, bridges/dams later, session-only state, bombs and rockets only (no gun damage). — *Phases 1–6
      complete (2026-12-09): engine-free `WorldDestructionState` + `StructureDamageResolver` + `ObstacleIndex`
      ruin clearance, ENet Channel 2 `DestructionNetProtocol`/`DestructionInterestScheduler`, L0/L1/L2/landmark
      visual ruins + `StructureDamageFx`, single-player flat & `--globe` integration, `--destruction-test` gate,
      and 64-client stress/soak verification (`tools/net_destruction_test.sh`).*
- [x] **Photorealistic exterior aircraft — redo types with reference models in repo** (owner, 2026-12-06; owner go-ahead 2026-12-08 for types with open-licensed models in `art/reference-models/`): all 7 aircraft with verified CC0/CC BY 3D base models in `art/reference-models/` are rebuilt end-to-end (`spitfire-mk9` (`mgg8` CC0), `fw190-a8` (`mgg8` CC0), `me262-a1a` (`mgg8` CC0), `p51d-25` (`lp41` CC BY 3.0), `bf109-g6` (`GRIP420` CC BY 4.0), `mosquito-fb6` (`jpo1703` CC BY 4.0), and `tempest-v` (`manilov.ap` CC BY 4.0)), matching the showcase pipeline (`build_*.py`, split control surfaces/gear/canopy, 4K PBR skins, gallery snapshots, `check_licenses.py`, `validate_aircraft.py`). Full 26-type source register: [`docs/research/aircraft-photoreal/README.md`](research/aircraft-photoreal/README.md).
- [x] **HUD cleanup & graphical compass** (owner, 2026-12-08): top-left legacy telemetry label `_hud` hidden by default via `HudMessagePolicy.ShouldShowLegacyTelemetryText` (debug toggle on `F11` / `--debug-hud-text`), and zero-allocation top-center `HudCompassPanel` / `HudCompassModel` (`5°`/`10°` ticks, cardinals/`30°` labels, `000°`..`359°` readout, home bearing bug) wired for flat and `--globe` true headings in SP/MP (`docs/media/ui/hud-compass.jpg`).
- [x] **Cockpit gate: measure all glass, and holes, on every type** (PR #135 `ce2058b84`, PR #155 `c7922345d`): fixed silent joined-pane skips in `check_glazing` (`HoodPane*`/`QuarterPane*`/`ArmourPane*`), closed the final `glazing_fit` failures (`i16`, `mosquito-fb6` → `0/47` glazing failures), configured `[see_through]` on all `47/47` aircraft, and added `tools/cockpit_geometry/fleet_audit.py` (`47 aircraft, 0 errors`); all closed-cockpit extended-head slits were subsequently sealed and gated in the see-through item below.
- [x] **Cockpit gate: `[bar_ends]` on every type** (PRs #135, #155, #156, #161 `f79cd1654`): all `47/47` aircraft strictly gated (`gate = true` / default-true on Bf 109 F/G/K) with `0` free canopy bar ends and global `*shadow*` support-proxy exclusion in `tools/cockpit_geometry/bar_ends.py` (`BarEndTests.test_shadow_proxies_never_count_as_bar_supports`).
- [x] **Bf 109 F-2 and G-6 windscreen roof** (owner, 2026-12-27): glazed roof behind a separate cross-bar, bow 10 cm further
  aft, one straight side rail, inside and outside; the F-2 lost its `WindVentBar`. Test: `tests/python/test_bf109_windscreen.py`.
- [x] **Bf 109 windscreen, small** (owner, 2026-12-27): sharp upper corners of the bow, a large bolt at the top of each pillar and
  a smaller one at its foot on all three, gusset plates in the corners of the G-6; K-4 sheet metal under the side rail in camouflage.
- [x] **Bf 109 F to K: the hood is too wide at the sill** (PR #159 `a8405d808`): narrowed hood sill width from `0.720` to `0.5900 m` across `bf109-f2`, `bf109-g6`, and `bf109-k4` (exterior hull opening, sills, cockpits, gear/LODs, snapshots), `8/8` cockpit geometry PASS on all three, regression-locked in `tests/python/test_bf109_windscreen.py`.
- [x] **Cockpit stations for the other aircraft** (spec [0139](specs/0139-p51d-cockpit-stations.md)): `[layout]` with measured cockpit stations is now gated across all **`47/47`** flyable aircraft (`p51d-25`, 20 Wave 2 aircraft across PRs #163 and #167–#174, and the remaining 26 Wave 3 aircraft across PRs #178–#184 and #186–#188; `1,833` measured `[[layout.item]]` entries), regression-locked in `tools/cockpit_geometry/fleet_audit.py --static` and `tests/python/test_cockpit_geometry.py` (`FleetConfigCoverageTests.test_all_shipped_cockpit_configs_gate_layout_stations`).
- [x] **P-51D-25 exterior against NAA 109-00-109** (2026-12-27, spec [0140](specs/0140-p51d-exterior-outline.md)): windscreen, hood, spine, fin and tailplane follow the drawing, the cockpit moved with them.
- [x] **Hull liner and `--cockpit-audit` miss merged hull parts** (found and fixed 2026-12-27): both looked for five exact node names, `MergeStaticSurfaces` had renamed the parts. Now one rule by position and material (`HullSkinModel`), with a test over all 47 models.
- [x] **Audit the bombers again after spec [0138](specs/0138-bomber-shape-review.md)** (2026-12-28): verified `17/17 PASS` on `main` (`92b534111` for the first 15; `3b62f1875` for `halifax-b3` and `pe2`) — `13/17` at `0.000 %` `unlined`, max `0.008 %` (`po2`, all `< 0.03 %`), `0` see-through hull holes across rearward and leaning views.
- [x] **La-7: slit in the spine behind the rear canopy** (found and fixed 2026-12-27): the fairing behind the canopy is a sheet of its own, and its aft edge ended 2 to 13 mm above the hull, so the pilot saw a line of sky under the dark arch. `[[lay]]` in `gear.toml` brings the edge down and closes it with a lip; `tools/check_spine_slits.py` measures such slits on every aircraft with `Fuselage*` parts, and the unit tests hold the limit.
- [x] **La-7: fin tip and panel rings** (found and fixed 2026-12-27). Tip: the hinge cove stood 37 mm in front of the leading edge and the rudder had a flat top. `[[tip]]` in `gear.toml` gives fin and rudder one outline, checked by `tools/check_fin_tip.py`. Rings: they never jogged. `MeshReadback` read the packed tangents as `Vector4`, which gives zeros, so every merged aircraft skin had wrong tangents, and on a rotated texture patch a groove looked like a ridge. It affected the whole fleet; `MergeTest` checks it now, in the build gate.
- [x] **La-7 outline has no score** (PR #188 `397f7ae21`): closed without CC BY-SA via an independent Public Domain `art/aircraft/la7/side_profile.toml` digitised from U.S. War Dept. `FM 30-30` (pp. 479–480, 1954 PD), 4 PD Monino Kozhedub `27 white` photographs, and 1945 NKAP specs (`tools/check_side_profile.py`: `0/68` points off, `554 mm` total), plus all four tail/paint fixes in `tools/blender/refine_la7.py` and `tools/blender/build_la7_skin.py` (watertight top rudder horn balance with `tools/check_fin_tip.py` `0.0/0.0/0.0 mm` across LOD0–2, continuous lower rudder below the tailplane closing the dark slit, continuous unstepped diagonal white fin-top and whole-rudder `27 white` paint, and white aerial post relocated to the upper fin shoulder). `blueprint.json` 3-view raster overlap remains intentionally omitted under ADR-0015 (the side outline is gated by `side_profile.toml`).
- [x] **Fin tips of other aircraft** (all 11 resolved/verified): `p51d-25` verified real shielded horn balance (`122.9 mm` step matches NAA 109-00-109); fighters + Ju 52 (`fw190-a8` `2.4 mm`, `il2m3` `2.9 mm`, `hs129` `0.0 mm`, `ju52-3m` `0.0 mm`) in PR #140 (`e7ccd2a93`); bombers in PRs #138 (`wellington-bx` `0.8 mm`), #144 (`b26b` `0.0 mm`), #149 (`he111-h16` `0.0 mm`), #151 (`ju88-a4` `1.4 mm`), #152 (`il4` `0.4 mm`); `c47` (`2.3 mm`, `[[tip]]` hard-gated) in PR #157 (`09a0aebd1`).
- [x] **Il-2: relief along one texture axis is inverted** (found and fixed 2026-12-27): `build_il2m3_skin.py` wrote the green channel of the normal map with the wrong sign, so half of its panel lines were ridges. The map is baked again from the kept bake buffers; paint, ORM and shape are the same. `tools/check_normal_maps.py` (unit tests) measures the sign on every aircraft; the other 46 are right.
- [x] **Cockpit normal maps: green is inverted in 40 of 47 cockpits** (PR #137 `83ef1b9d0`): fixed the height-to-normal sign across all 40 cockpit builders and rebuilt GLBs, extended `tools/check_normal_maps.py` and `tests/python/test_normal_maps.py` to cover `*_cockpit.glb` (`47` exterior + `263` cockpit materials ok, `3` normal-mapless cockpits skipped, `0` failures).
- [x] **See-through check from more head positions** (found 2026-12-27 on the P-51D-25; closed 2026-12-28): `EXTENDED_HEADS` implemented in `tools/cockpit_geometry/see_through.py` (PR #135 `ce2058b84`), and all `45/45` closed cockpits are sealed to `0.0/0.0 deg²` across baseline + `EXTENDED_HEADS` and strictly gated (`[see_through] require_extended_heads = true`) via PRs #155 and #163–#167 (`po2` and `i16` open-cockpit exempt; glazed-nose `ar234-b2`, `he111-h16`, and `ju88-a4` declare `deck_objects = []`), locked by `FleetConfigCoverageTests.test_all_closed_cockpits_gate_extended_see_through_heads` in `tests/python/test_cockpit_geometry.py` and `tools/cockpit_geometry/fleet_audit.py --static`.
- [x] **P-51D-25 below the canopy against NAA 109-00-109** (2026-12-27, spec [0141](specs/0141-p51d-below-canopy.md)): main wheels 31 cm forward with their contact points, raked scoop inlet, exhaust row, belly, blade mast, trim tab.
- [x] **P-51D-25 moving elevators and gun soot** (PR #136 `88dfb4410`, spec [0141](specs/0141-p51d-below-canopy.md)): full-span moving `ElevatorL/R`, aligned wing gun soot, and remaining Spec 0141 polish completed (`check_side_profile` `0/99`, `audit_gear` PASS).
- [x] **Side outline of the other aircraft** (spec [0140](specs/0140-p51d-exterior-outline.md)): `art/aircraft/<id>/side_profile.toml` (independently digitised from strictly PD/CC0/CC BY drawings, manuals, and calibrated museum photos — zero mesh sampling, zero CC BY-SA/NC/ND) now covers all **`47/47`** flyable aircraft (`p51d-25`, 20 Wave 2 aircraft across PRs #163 and #167–#174, and 26 Wave 3 aircraft across PRs #178–#184 and #186–#188; `tools/check_side_profile.py` `47/47` passing with `0` points off), regression-locked in `tests/python/test_side_profile.py` (`SideProfileTests.test_every_flyable_aircraft_has_a_side_profile`).
- [x] **Cockpit FOV zoom control** (owner, 2026-12-08): `CockpitFovModel` (`Wide 88°`, `Normal 72°`, `Zoom 42°`) with critically-damped smoothing in cockpit camera mode only; default `[` / `\` / `]` rebindable `FlightAction` presets or `HotasAxis.CockpitFov` selectable in Settings (`Launcher.cs` + `InGameMenu.cs`, `GameSettings.CockpitFovControlMode`; `docs/media/ui/cockpit-fov-zoom.jpg`).
- [x] **Armoured windscreen refraction — second pass (periscopic over-nose lift)** (2026-12-12,
      [research §3.1](research/armored-windscreen-refraction.md)): the "imperceptible" shift
      came from the eye datum, not the optics. The Fw 190 A-8/D-9 used a generic eye 38 / 58 mm
      under the cowl crown, so the crown stayed above the reticle even through the glass.
      - **Now:** with hero eyes (0.762 / 0.780 m) and `ReflectorPane`s centred on them, the Fw
        190 A-8/D-9 show operational periscopic clearance over the cowling:
        - Refraction off (`--no-glass-refraction`): the crown grazes the '+' (−0.17° / −0.11°).
        - Refraction on (default): the ~23–25 mm lift drops it 1.09° / 1.26° under the '+',
          a ~25 px shift at 30° zoom (`docs/media/cockpits/windscreen-refraction/fw190-*-zoom-ab.jpg`).
      - The runtime fade band now lies outside the glass, so every level or −2° aim through the
        armour gets the full shift.
      - `measure_windscreen_geometry.py --check` holds all 14 fighters to nose ≤ −1° through the
        glass, weight 1 and a clear crosshair. The Me 262, Spitfire IX/XIV and Mosquito eyes
        were fixed in the same pass.
      - The `settings.armored_glass_refraction` toggle stays (default on) for A/B review.
- [ ] *(optional, research)* **Per-pane periscope portal:** exact regional refraction through
      `ArmourPane` only, reproducing the image step at the frame bar that eye-point compensation
      omits. Measured cost: a windscreen-cropped `SubViewport` portal adds **+1.05 ms GPU**
      (+1.70 ms full-frame) on the RX 9060 XT. It also needs linear-tonemap HDR, matched
      TAA/FXAA history, its own render layer and its own fog/shadow state
      ([research §4.2](research/armored-windscreen-refraction.md)). Only worth doing if GPU
      headroom becomes free. A first-person-only cowling hack is no longer needed.
- [x] **OpenTrack 6-DOF head tracking ([spec 0026](specs/0026-opentrack-head-tracking.md))** (2026-12-09): clean-room OpenTrack UDP (`127.0.0.1:4242`, 48-byte `double[6]`) receiver for webcam NeuralNet / IR clip / SmoothTrack / TrackIR via OpenTrack, per-aircraft `CockpitHeadBox` canopy clamping, zero-alloc engine-free `HeadTrackingModel`, Settings UI & `F8` pause toggle / `Kp5` recenter across SP and MP cockpits.
- [x] **Single-mission Time of Day / night flight** (owner, 2026-12-08): `TimeOfDayModel` presets (`Midday 12:00` default, `Dawn 05:30`, `Morning 09:00`, `Dusk 19:30`, `Night 23:30`) + hour spinner in `Launcher.cs` Single Player dialog wired to `LaunchConfig.TimeOfDayUtcHours` / `--time-of-day`, plus cockpit night instrument flood lighting when solar elevation ≤ 0° (`docs/media/ui/single-mission-time-of-day.jpg`, `docs/media/ui/night-cockpit.jpg`).
- [x] **Airframe faults found by the gear work ([spec 0136](specs/0136-landing-gear-from-real-geometry.md))** (all 6 resolved/audited): B-17G low-wing root & straight rear keel (PR #145), Lancaster deepened inner nacelles & skin-cut doors (PR #147), Ar 234 glass-nose audited & preserved with tail rework (PR #148), B-24J wing-height audited & deliberately preserved (PR #150), C-47A NASA wing/nacelles & `11.16 m` wheelbase (PR #157), Halifax deepened inner nacelles & skin-cut doors (PR #158), and Spitfire IIa fuselage lengthened `8.68 → 9.120 m` / wheelbase `5.32 → 6.16 m` (PR #160).
  List with effects: [evaluation](research/landing-gear/README.md#faults-of-the-airframe-that-the-gear-work-found-and-did-not-change).
- [x] **North Africa map expansion ([spec 0025](specs/0025-north-africa-theatre.md))** (owner, 2026-12-08): expanded continental `--globe` map coverage across the Mediterranean into North Africa (`25°–37.5° N`, `10° W–35° E`) — `22` historical city starts, `8` 1941–44 desert/coastal airfields (`desert-alg`), `desert-clear` & `khamsin-dust` weather presets, `26°–32° N` geodetic DEM/Sentinel-2 tiles, `4` Africa OSM structure bundles (`tunisia-1944`, `libya-1944`, `egypt-delta-1944`, `algeria-morocco-1944`, `133,634` cells), `6` authored colour-only PBR landmarks (`giza-great-pyramid`, `cairo-citadel`, `alexandria-qaitbay-citadel`, `tripoli-red-castle`, `tunis-zitouna-mosque`, `algiers-casbah-citadel`), and Phase 3c `water-north-africa-1944` (`10,363` OSM water tiles, 1944 dam/canal filters, depression-aware `-43.88 m` Lake Qarun, `0` seams >1 m); optional Atlas `50 m` patches and forests remain future polish.
- [x] **Multilingual European localization & ATC/radio framework ([ADR-0029](adr/0029-multilingual-localization-and-radio-comms.md), [spec 0060](specs/0060-multilingual-european-localization-and-atc-comms.md))**: 29 European WW2 locale bundles (`game/assets/locale/*.json`, `707` keys each, `1.14 MiB`), `NotoSans-Regular.ttf` OFL fallback (`607 KiB`, zero missing Latin-Ext/Cyrillic/Greek glyphs), engine-free `LocalizationCatalog` with BCP-47/legacy aliases + zero-alloc cached `Translate`/`TranslateForLocale`, complete dialog coverage (Launcher, InGameMenu, Gallery, MapEditor, Kneeboard, LoadingScreen, FlightInput/HOTAS, MP status, 46 `country.*` keys), independent persisted `GameSettings.Language` & `GameSettings.RadioLanguage` (`"auto"` default; `--lang`/`--radio-lang`), engine-free `RadioCommsModel` (`31` ATC/radio events, voice-clip fallback chain) + `RadioCommsService`, and `tools/check_locales.py` parity/glyph gate (`LocalizationModelTests`, `RadioCommsModelTests`, `test_locales.py`).
- [x] **Installer/archives, auto-update check (optional), crash reporting (opt-in)**: Linux/Windows release & minimal exports (`tools/export_builds.sh`), SHA-256 terrain pack installer (`tools/fetch_assets.py`), engine-free SemVer 2.0.0 manifest verifier (`UpdateCheckModel`), privacy-scrubbed diagnostic exporter (`CrashReportBundle`, `DiagnosticEventRing`, `CrashReporterService`), strictly opt-in settings (`CrashReportingEnabled`/`AutoUpdateCheckEnabled` default `false`), and offline CLI verification (`--write-diagnostic-bundle`, `--check-update-url`).
- Store pages (itch.io; Steam only if the project chooses to pay the fee)
- [x] **Performance and stability hardening, 1.0 release notes**: `StabilityHealthReport` (`NaN`/`Inf`, frame-time, heap/GC invariants), zero-allocation ring buffer and 10,000-step deterministic `AircraftSimulator` soak test (`DiagnosticsAndUpdateTests`, `tools/diagnostics_smoke_test.sh`), and [`docs/RELEASE-NOTES-1.0.md`](RELEASE-NOTES-1.0.md).
- [x] **Combat simulation, fleet payloads & in-flight structural failure ([research](research/combat-and-armament/README.md), [ADR-0019](adr/0019-weapons-ballistics-and-payloads.md)–[0021](adr/0021-combat-visuals-tracers-and-audio-sync.md), [spec 0034](specs/0034-combat-simulation-and-structural-damage.md)):** Phase 0–5 + Phase 6 runtime debris/cutout framework complete (`stores.json`, fleet `loadouts.json`, quadratic ballistics & `ammunition.json`, 32-part hitboxes, overspeed/over-G failure, `TypeAirframeDamage` sync, and clamped tracers/muzzle/debris FX).
- [x] **Living World & Tactical Systems — Wave 1 & Wave 2 runtime wiring ([ADRs 0031](adr/0031-realistic-ai-tactical-flight-formations.md)–[0037](adr/0037-strategic-property-buildings-and-hazard-destruction.md), [specs 0062](specs/0062-continental-railway-network.md)–[0068](specs/0068-realtime-multi-domain-ai-traffic.md)):** Engine-free cores, 9 JSON catalogs, Channel 2/3 wire protocols (`RailNetProtocol` `31`, `AaaNetProtocol` `32`/`33`, `EntityNetProtocol` `34`–`38`, `HazardNetProtocol` `39`/`40`), `EntityInterestScheduler` (`<= 6 KB/s` nominal, `10 KB/s` burst, live `TrainConsist.CarCount` lookup), 4-channel ENet, `Main.LivingWorld.cs` / `NetworkServer.LivingWorld.cs` / `NetworkClient.LivingWorld.cs` / `MultiplayerMain.LivingWorld.cs` partial-class wiring, persisted `[general] traffic_density` + Launcher Settings UI across all 29 locales (`--traffic-density`, `--no-aaa`), and `--living-world-test` headless gate. *Deferred follow-ups:* real PBF ingestion in `tools/mapgen/build_road_network.py`, continental `ISRD`/`ISRN`/`ISSP` `.pck` baking, and GPU visual showcase captures.
- [ ] **Online continental traffic ([ADR-0039](adr/0039-online-continental-traffic-server.md), [spec 0073](specs/0073-online-continental-traffic.md)):** the wire protocol exists, but the server has no traffic actors and clients draw none. Share the single-player simulation with the server, then scale it to all of Europe.
- [ ] **Photoreal rendering ([ADR-0040](adr/0040-photoreal-rendering-architecture.md); [specs 0074](specs/0074-photoreal-reference-review.md)–[0081](specs/0081-sea-and-inland-water.md)):** reference review, physical light, composed ground, building kits, vegetation, materials and water. Stops after spec 0077 if the pilot area does not win the review.
- [ ] **Living weather ([ADR-0041](adr/0041-living-weather-and-cloud-light.md); [specs 0082](specs/0082-weather-data-and-shared-cloud-field.md)–[0087](specs/0087-weather-effects-on-flight-and-combat.md)):** cloud types, shared cloud field, cloud light, changing weather, storms, icing, and AI and flak that respect cloud.
- [x] **Damage-coupled flight dynamics, systems & multi-zone fire ([ADR-0068](adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md), [research](research/combat-damage-flight-and-fire.md); [specs 0156](specs/0156-damage-coupled-aerodynamics-and-mass-properties.md)–[0160](specs/0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)):** mass/CoG & wing-cascade fixes across all 47 aircraft with hybrid strip-delta damaged aero & decomposed empennage stability (`0156`), split control linkages / stick-free fly-by-tab / 7 structural archetypes / cumulative fatigue / reduced-$V_f$ flutter (`0157`), explicit `coolingType`, radiator/oil-cooler/prop/gear/drop-tank hitboxes, orifice fuel leaks, pressurized glycol flash-boil, viscous oil seizure, prop governors, radials & jets (`0158`), 4-class physical fire, Antoine ullage explosions, thermal spar softening $k_T(T)$, firewall/cockpit injury & finite historical extinguishers replacing infinite `X` (`0159`), and off-Ch0 `TypeAirframeDamageExt = 56` MP sync, snapshot-safe reconciliation, OBB bomb/flak blasts, cooling-correct plumes, windscreen oil & cockpit smoke, 3D cockpit `Instruments`/oil pressure, unlatched audio, damage-aware AI & 47-aircraft data validation (`0160`) — all 5 pillars shipped (`5,213` unit tests, `47/47` `check_damage_data.py`, `48/48` takeoffs, MP smoke/wreck & GPU QA green).
- [x] **Realistic WW2 AAA fire control, atmospheric ballistics & human tracking limits ([ADR-0069](adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md), [research](research/ww2-aaa-fire-control-and-ballistics.md); [specs 0161](specs/0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md)–[0164](specs/0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md)):** true 3-DOF ISA/G1 `AaaProjectilePool` firing-table ballistics, clockwork/date-gated VT/*Zerleger* fuzes, swept OBB direct hits & Poisson $1/r^2$ OBB shrapnel retiring premature bursts and hitscan spheres (`0161`); articulated heavy mount slew/zenith dead cones, radar ground-clutter floors, stereoscopic $R^2$ error, noisy $\alpha\text{–}\beta$ directors, `t_dead + t_flight` commit & *Predicted*/*Box Barrage*/*Sperrhöhe* doctrine (`0162`); light/medium AAA human tracking lag, visual/stadiametric range-estimation error, sight tiers, tracer walk-in/jink reset, cyclic reloads & mobile SPAA/train/naval AAA (`0163`); and synchronized muzzle-to-burst `flak_burst.gdshader`/tracer visuals retiring fake cosmetic flak, AAA acoustics, live MP sun/wind + `TypeAaaBallisticEvent = 58`, Soviet PVO/USN catalog + airfield rings, and aperiodic bomber flak-evasion AI (`0164`).
- [ ] **WW2 Strategic Oil Refineries — Ploiești (Romania) & European Oil Campaign ([ADR-0037](adr/0037-strategic-property-buildings-and-hazard-destruction.md), [spec 0169](specs/0169-ww2-european-and-romanian-refineries-plan.md)):** multi-phase plan extending the shipped `astra-romana` and `concordia-vega` Ploiești landmarks with the remaining 5 Operation Tidal Wave / 15th AF Romanian refineries (`Româno-Americană`, `Columbia Aquila`, `Unirea Speranța / Standard`, `Creditul Minier Brazi`, `Steaua Română Câmpina`), Ploiești 5th Flak Division + chemical smoke screens, the Reich synthetic "Big Four" (`Leuna–Merseburg`, `Pölitz`, `Brüx/Most`, `Blechhammer`), Danube/Ruhr crude & synthetic refineries (`Vienna–Lobau`, `Bratislava–Apollo`, `Budapest`, `Wesseling`, `Gelsenkirchen` GLB), and dedicated Ploiești & European Oil Campaign SP/Online operations.
- [ ] **World War I (1914–1918) Era Expansion ([ADR-0072](adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md), [research](research/ww1-aircraft-and-rotary-physics.md); [specs 0175](specs/0175-ww1-core-era-rotary-physics-and-weapons.md)–[0177](specs/0177-ww1-entente-nieuport17-sopwith-triplane-and-camel.md)):**
  - **Phase 1 (active, Specs 0175–0177):** Multi-era architecture (`AircraftEra.Ww1`/`Ww2`, `AircraftNationality.France`), rotary-engine gyroscopic/blip-switch/castor-oil physics, brakeless tail-skid gear model, WW1 machine-gun belts, and 5 iconic Wave 1 Western Front fighters (**Fokker Dr.I**, **Albatros D.Va**, **Nieuport 17 C.1**, **Sopwith Triplane**, **Sopwith F.1 Camel**) with full 4K PBR ADR-0015 skins and open-cockpit 3D hero cockpits.
  - **Phase 2 (future):** Late-war Western Front roster (**Fokker D.VII**, **SPAD XIII**, **Royal Aircraft Factory S.E.5a**, **Bristol F.2B Fighter**, **Gotha G.V** / **Handley Page O/400**).
  - **Phase 3 (future):** Dedicated 1917–1918 Western Front theatre pack (Flanders / Somme / Verdun no-man's-land trench overlays, tethered observation balloons, Zeppelins, period Archie AA batteries, grass aerodromes, and WW1 Online Theatre Operations).
- [ ] **WW2 Global Airwar Asset Expansion — Pacific, Mediterranean, Naval & Ground Forces ([ADR-0077](adr/0077-ww2-global-airwar-asset-expansion.md); [specs 0194](specs/0194-axis-pacific-and-italian-airwar-foundation.md)–[0205](specs/0205-ww2-ground-forces-wave2-armor-artillery-and-fortifications.md)):**
  - **Foundation ([spec 0194](specs/0194-axis-pacific-and-italian-airwar-foundation.md)):** `AircraftNationality.Italy`, 10 Japanese IJA/late-IJN & Italian ammunition belts, 10 bombs & `it-f200-torp` aerial torpedo, clean IJA/Italian modular insignia atlases (`ija-1942`, `ra-1940`, `anr-1944`, `icbaf-1944`), and clean-room donor intake playbook conventions.
  - **Wave 1 Hero Aircraft — strictly one aircraft per spec/PR ([specs 0195](specs/0195-aircraft-aichi-d3a1-val.md)–[0201](specs/0201-aircraft-fiat-cr42-falco.md)):** Full Tier A implementations of `d3a1` (Aichi D3A1 Val), `g4m1` (Mitsubishi G4M1 Betty), `a6m5` (Mitsubishi A6M5 Zero), `ki43` (Nakajima Ki-43-II Hayabusa), `mc202` (Macchi C.202 Folgore), `sm79` (Savoia-Marchetti SM.79 Sparviero), and `cr42` (Fiat CR.42 Falco), followed by the `0206+` single-aircraft queue in [ADR-0077](adr/0077-ww2-global-airwar-asset-expansion.md) (floatplanes/flying boats gated behind a dedicated floatplane hydrodynamics spec).
  - **Naval Fleet Waves 1–2 ([specs 0202](specs/0202-ww2-naval-fleet-wave1-carriers-capital-and-escorts.md)–[0203](specs/0203-ww2-naval-fleet-wave2-amphibious-submarines-and-coastal.md)):** `VesselClass.AircraftCarrier`, `VesselClass.LandingCraft`, multi-theatre carriers, battleships, cruisers, destroyers, amphibious craft, submarines, and procedural ADR-0015 priority gap hulls (`IJN Akagi`, `USS Essex`, `LST`, `Daihatsu`, `S-Boot`, `Gato`, `T2` Oiler); carrier flight-deck landing/launch operations follow in a dedicated spec.
  - **Ground Forces & AAA Waves 1–2 ([specs 0204](specs/0204-ww2-ground-forces-wave1-aaa-searchlights-and-radars.md)–[0205](specs/0205-ww2-ground-forces-wave2-armor-artillery-and-fortifications.md)):** Generalized per-equipment 3D `AaaSiteRenderer`, multi-theatre AAA/searchlights, procedural WW2 radars & barrage balloons, and Soviet/German/US/UK/Japanese/Italian armor, artillery, V-1/V-2 rocket sites, coastal bunkers, and airfield logistics.

**Acceptance:** a new player installs, configures a joystick, and completes a first
mission without reading documentation; 64-player official server stable for a week.

---

## Post-1.0 candidates

VR (OpenXR), macOS, additional theatres (Kuban, Channel, Mediterranean), 8v8 ranked,
dynamic campaign, mod SDK and workshop, replay cinema, Vulkan renderer extensions for
higher fidelity, FSR 2 as a non-experimental anti-aliasing choice (fix its history loss on
render-origin rebases first; spec 0037).
