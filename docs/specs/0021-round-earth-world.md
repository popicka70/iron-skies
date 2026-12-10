# 0021 — Round-Earth world

**Status:** done
**Updated:** 2026-12-10
**Area:** world, rendering, simulation boundary, tools

## Goal

Extend Europe through Romania, Crete and the eastern front without flat-map
scale stretch or theatre transitions. Preserve landing/contact precision and
regional assets. The two-region experiment tests Normandy and northern Italy;
it does not add new coverage or replace the default world.

## Current state

Vector assets use extended EPSG:32630 offsets; see [0001](0001-continental-terrain.md)
for the height stack and [0010](0010-europe-structures.md) for the existing
2 km cells and 8 km blocks. Render rebasing uses a 4 km cell. The default
terrain, simulation and map queries remain planar.

The opt-in Europe solo path uses `GlobeGeodesy` (pure C#, sixth-order
[Krüger series](https://doi.org/10.1007/s00190-011-0445-3)), `GlobeRender`
(WGS84 camera-cell basis), and `GlobeFlight` (ECEF position, velocity and
attitude, integrating in a per-tick local frame). Continuous render meshes
reproject through WGS84; terrain edges share a 25 m lattice at every LOD.
Source-grid UVs keep vector-layer sampling separate from geographic imagery. The runway and markings
reproject from orthometric heights; landmarks and discrete structure cells retain
tangent similarities with horizontal scale `1/k`. The shared EGM2008 crop converts
source `H` to ellipsoid `h` for ground, sea and spawn. Globe flight defaults to
ellipsoid-normal effective gravity and Coriolis; `--globe-radial-gravity` only
changes the gravity direction for diagnostics. The simulator receives a separate
geopotential height from MSL, not the integration position or ellipsoid height.

`AircraftSimulator.ReframePose` transforms pose/velocity and the previous-pose
cache before `Step`. Contact, spawn and tunnel recovery share cached ECEF
surface patches sampled from the synchronous authoritative height stack; render
LOD, camera motion and asynchronous tile arrival cannot select collision heights.
With the local globe catalog installed, the opt-in path reads shared-edge
GLO-90 orthometric tiers and Sentinel-2 `2024/Q3` atlas pages rather than the
legacy continental and mountain layers. See
[terrain and maps](../architecture/terrain-and-maps.md#globe-raster-pages).

The flat path has no reframe or external environment. Globe supports geodetic
starts, true-north displays, formations, solo combat and opt-in authoritative
multiplayer with versioned ECEF snapshots. Solo recordings carry globe frame
and datum metadata. The Milan transit remains unarmed. Structure collision and
ordnance impact/blast resolution are frame-aware via `FrameProjectedObstacleField`,
projecting per-tick `GlobeFlight` local integration frames and ECEF coordinates
into theatre-local extended UTM30 + EGM2008 orthometric MSL (accounting for origin
offset, grid convergence, Earth curvature, geoid undulation `h = H + N`, and
conformal horizontal scale `k` in `QueryRadius` and `Prewarm`). Meteorological wind
and Dryden gust axes are frame-aware via `GlobeWindMapping` and `GlobeFlight.Axes`
across solo, AI, multiplayer client and authoritative server runs; `Cloudscape`
streams two-tier world-locked tiles on the WGS84 + EGM2008 sky shell with smooth
circular horizon fade (`cloud_billboard.gdshader`). Full-session multiplayer replay
and starts outside the existing Europe bundle remain out of scope.

## Requirements and constraints

- `--globe` is opt-in until flat **and** globe gates pass. Do not alter flight-model
  physics, existing region data, its installed bundles, or take-off goldens.
- Adopt [ADR-0014](../adr/0014-round-earth-world.md): WGS84 ECEF doubles for state,
  local-level doubles at the flight-model boundary, camera-cell tangent floats
  for rendering. Convert orthometric GLO-30 EGM2008 heights with `h = H + N`
  before authoritative placement. An experiment using `N = 0` is not valid
  datum evidence and must not ship as a replacement.
- The globe wire and replay versions are opt-in; do not convert the flat
  protocol or legacy recordings. No full world rebuild or campaign in this
  phase. Do not conflate grid north, true north and magnetic north.

## Plan

| Step | Work | Acceptance |
| --- | --- | --- |
| 1 — done | Pure geodesy and two-region placement/route probe | Compare with PROJ; report similarity residuals and adjacent-edge gaps in mm for actual unit sizes and bounds. |
| 2 — prototype | Opt-in terrain and structure placement; preserve source imagery coordinates; replace visual curvature on migrated geometry | Compare matched Normandy/Milan autopilot routes, cell commit and frame p50/p95, matched captures plus 8 km horizon; check precision at cell shifts. |
| 3 — prototype | ECEF state bridge, local-level flight/ground queries and runway | Preserve body-frame model; transform pose, velocity, wind and contact; measure re-anchor error; report Normandy take-off distance/tick vs flat. |
| 2 carry-over — done | Explain the phase 2 globe/flat take-off gap with diagnostic-only factor switches | Reconstruct the flat trajectory on the same runway, account for definition and finish semantics, and retain both default goldens byte-identically. |
| 4 | Tiled geodetic height/imagery, water, forests, OSM, structures and obstruction queries | Common edges, bounded caches, full eastern coverage; use exact edges for continuous roads/water; check offsets and datum per source; retain current mapgen inputs. |
| 5 | Geodesic AI/navigation, waypoints, missions/spawns, map/HUD/compass | Geodesic distance and bearings on WGS84, local true north for instruments; end-to-end Normandy–Milan route and scenario conversions. |
| 6 — implemented | Version multiplayer snapshots, telemetry, replays and metadata/tooling | ECEF references/quantisation and frame tags; reject mixed protocols, play legacy recordings, deterministic replay/hash per mode, isolated two-client headless run. |
| 7 | Release gates and default decision | Validate all aircraft, terrains, seasons, starts and platforms; compare memory/frame budgets, contact and origin shifts; no default flip without review. |

| Production sub-task | Status |
| --- | --- |
| Phase 1 — exact continuous render meshes, far speed, horizon and uncapped baseline | Baseline and visual review done; 2× far target and live vector topology proof remain open. |
| Phase 1 carry-over — render parity | Render optimizations in place; quiet parity verification remains open. |
| Phase 2 — datum, gravity, ground contact and deterministic geodesy | Implemented; Linux fixtures, goldens and repeated replay verified. Windows replay parity remains a gate before promotion. |
| Phase 3 — paged geodetic terrain and imagery | Implemented on Linux for the eastern European catalog; quiet performance and eastern vector build-out remain open. |
| Phase 4 — geodetic navigation, missions, AI and instruments | Geodetic navigation and ECEF solo combat implemented. Short-pass parity, long strike and Linux replay verified; whole-encounter gunner damage is chaotic and is not an acceptance metric. |
| Phase 5 — multiplayer, replay files and telemetry | Implemented on Linux: versioned ECEF replication, authoritative paged contact, globe replay files and geodetic telemetry. Cross-platform and capacity release checks remain. |

## Acceptance and verification

From the worktree root, with Normandy and Italy north installed:

```bash
scratch="$HOME/.cache/iron-skies/globe"
export XDG_DATA_HOME="$scratch/xdg"
dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~GlobeGeodesyTests
dotnet build game/IronSkies.Game.csproj
godot --headless --path game scenes/Main.tscn -- --globe-check
geod +ellps=WGS84 -I -f %.6f -F %.3f <<'EOF'
49.223 -0.370 45.46 9.19
EOF
```

The UTM test references use `proj -V +proj=utm +zone=30 +ellps=WGS84`
with lon/lat pairs −3/0, −0.5/49.2, 9.19/45.46, 26.1/44.43 and 35/45;
allow 6 mm, `1e-8` scale and `2e-8` degrees convergence for the printed
references, and 10 µm inverse round-trip. ECEF test references use
`cs2cs +proj=longlat +datum=WGS84 +to +proj=geocent +datum=WGS84 -f %.6f`,
with 10 µm position and 1 µm ECEF round-trip tolerances.

```bash
godot --headless --path game scenes/Main.tscn -- --theatre europe-1944 \
    --aircraft spitfire-mk9 --globe --globe-terrain-check --air-start \
    --spawn-east 700 --spawn-north 5420
# For Milan substitute --spawn-east 761379 --spawn-north -351500.
godot --headless --path game scenes/Main.tscn -- --theatre europe-1944 \
    --aircraft spitfire-mk9 --start-location airfield --takeoff-test --globe
godot --headless --disable-render-loop --fixed-fps 240 --path game scenes/Main.tscn \
    -- --globe --gunner-globe-gate --theatre europe-1944 \
    --no-forests --no-structures --no-warmup --gunner-no-visuals
# Optional A/B: append --globe-radial-gravity, then run again without either globe flag.
godot --headless --path game scenes/Main.tscn -- --globe-takeoff-gap
tools/run_gates.sh --jobs 2
```

Matched windowed command (one GPU lock per run):

```bash
pgrep -fa 'godot.*europe-1944'
flock /tmp/iron-skies-gpu.lock timeout 100s godot --path game --resolution 1100x620 \
    scenes/Main.tscn -- --theatre europe-1944 --aircraft spitfire-mk9 \
    --start-location airfield --air-start --autopilot --bandits 0 --wingmen 0 \
    --no-forests --no-hud --globe-profile --screenshot-delay 9 --quit-after 25 \
    --spawn-east 700 --spawn-north 5420 --altitude 1050 --heading 0 \
    --screenshot "$scratch/normandy-flat.png"
magick "$scratch/normandy-flat.png" -resize '1000x1000>' -quality 85 "$scratch/normandy-flat.jpg"
```

For Milan substitute `761379,-351500` for east,north. For each globe arm add
`--globe` and change the filename to `*-globe.png`. For the horizon use Normandy,
`--globe --globe-horizon --altitude 8000 --heading 310 --chase-pitch 4`,
`timeout 110s`, `geometric-horizon.png`, and omit `--globe-profile`. This override
disables fog for inspection and extends the source radius to 380 km; the ordinary
view cap is below the geometric sea horizon at that altitude.
For the full gate run, the worktree's `build/gates/xdg` was a symlink to the
scratch profile; all Godot invocations used isolated user data.

## Risks and decisions

A similarity is a first-order approximation: variation in grid scale and
convergence and Earth sagitta produce second-order errors. Small horizontal
relative error is not a seam guarantee, particularly for roads or water.
Distinguish data tiles from render meshes: a large UTM raster can continue to
supply height samples after its geometry is split. Independently agree on
vertical reference and surface normals before measuring ground handling.
Pose and velocity must be transformed together; subtracting an origin
without rotating the basis is not a re-anchor.

## Findings

### Phase 5: authoritative ECEF multiplayer and replay files

See [networking](../architecture/networking.md#10-implemented-globe-transport-spec-0021)
for the frame, quantisation, prediction, combat payload and residency contracts.
The combat smoke stages opposing aircraft outside the Normandy inlay in
paged terrain near Bucharest. Both clients use the actual render path,
transition to the next camera cell, draw interpolated remotes and receive
server-simulated rounds and released stores. The client's loadout comes from
the server welcome; it is not also passed as a client option.

```bash
tools/net_globe_smoke_test.sh 7815 combat
tools/net_globe_smoke_test.sh 7816 combat
tools/net_globe_smoke_test.sh 7817 flat
tools/net_globe_smoke_test.sh 7818 idle
```

In the combat arms the recipients respectively accepted **527/536** and
**545/518** snapshots, dropping no packets for a missing baseline.
They finished **+4,000/−4,000 m** from their initial render cells in both
arms; each observed the other player's rounds, a released store and
authoritative damage. Both server readers held **one fine page (2.75 MiB)**
and no inset pages during each eastern run. The server received the client's
mixed-frame join attempt and refused it without spawning a pilot.

The maximum decoded page payload per peer with the installed inset is
**45.846 MiB**, excluding shared data, page indices, the contact patch cache
and transient decode buffers. Calculated from the actual inset catalog with:

```bash
python3 -c 'import json,pathlib; p=pathlib.Path("game/assets/terrain/europe-30m-tiles-1944/catalog.json"); s=json.loads(p.read_text())["tileSize"]; print(f"inset={s}^2, max decoded DEM MiB={(4*1201**2*2+4*s*s*2)/1048576:.3f}")'
```

Combat payload averaged **5,302.8/5,299.0 B/s** and
**5,446.5/5,450.9 B/s** per recipient at **30 snapshots per simulation
second**. The smoke computes each rate from cumulative bytes and packet
counts between the reported server ticks, omitting joins and departures.
The matched Normandy idle comparison (Spitfire IX and Bf 109 G-6, neither
firing, ticks 60–362) was **2,115.9/2,125.7 B/s flat** vs.
**2,248.0/2,251.2 B/s globe**. The flat benchmark also rejects a globe
client without spawning it. Rates exclude ENet/UDP overhead; this is not a
capacity or latency soak. The maximum reported interval-average server tick
cost was **12.08 ms** and **14.08 ms**, respectively. To reproduce that
metric, take the maximum `avgTick` on the `[server] players=2` lines in each
combat run's `server.log`.

The file gate records and plays an actual solo flight twice, with the
playback selecting the frame from the file rather than `--globe`. The four
flight streams matched for **1,440 ticks**: final `DCBBD475FFBE64BE`,
rolling `2C8A68A08A9D9241`. Both ISRP files had SHA-256
`4c7d7787f7e342dbfca60bd548d4b9e9ef68e1146c6ef10a007d87409afa16ec`.
Solo, multiplayer client and multiplayer server telemetry expose
latitude/longitude in degrees, orthometric altitude in metres, true
heading in degrees, frame, geoid hash and origin epoch.

```bash
scratch="$HOME/.cache/iron-skies/globe-p5"
export XDG_DATA_HOME="$scratch/xdg"
for n in 1 2; do tools/globe_replay_roundtrip.sh; done
for n in 1 2; do
  timeout 90s godot --headless --path game scenes/Main.tscn -- --globe-replay-hash \
    > "$scratch/legacy-replay-$n.log" 2>&1
  grep -E '^\[globe-(combat-tick|combat-replay|tick|replay)\]' "$scratch/legacy-replay-$n.log" \
    > "$scratch/legacy-replay-$n.hashes"
done
cmp "$scratch/legacy-replay-1.hashes" "$scratch/legacy-replay-2.hashes"
wc -l "$scratch/legacy-replay-1.hashes"
sha256sum "$scratch/legacy-replay-1.hashes"
python3 tools/check_takeoffs.py --globe --jobs 1
TMPDIR="$scratch" tools/run_gates.sh --jobs 2
```

The existing globe take-off and armed dive replay matched on all **20,761**
lines, with the unchanged SHA-256
`8652cf912d79d1dd20952e3e3e5f1792d75402c13ce54b85a748185cff3c6909`;
all **three** globe take-off rows passed unchanged.
The full unchanged flat gate passed all **10** checks: **831** .NET and
**487** Python tests, **27** take-off rows (including the default), and the
original multiplayer smoke. See `build/gates/20261205-160002/summary.tsv`.

A separate runway-start file probe also matched at **1,440 ticks**, with
final `4AC7ADDDCBC2E631` and rolling `5021398E0782B80A`. Under the same
isolated profile, it used:

```bash
out="$(mktemp -d "$scratch/replay-ground.XXXXXX")"
timeout 120s godot --headless --path game scenes/Main.tscn -- --globe \
  --theatre europe-1944 --aircraft spitfire-mk9 --start-location airfield \
  --takeoff-test --no-structures --no-forests --record "$out/ground.isrp" \
  --globe-replay-check-ticks 1440 > "$out/record.log" 2>&1
timeout 120s godot --headless --path game scenes/Main.tscn -- \
  --start-location airfield --no-structures --no-forests \
  --replay "$out/ground.isrp" --globe-replay-verify > "$out/play.log" 2>&1
for arm in record play; do
  grep -E '^\[globe-replay-file\] ticks=1440 ' "$out/$arm.log" > "$out/$arm.hash"
done
cmp "$out/record.hash" "$out/play.hash"
```

### Phase 3: geodetic pages and eastern terrain

The local catalog spans `-14 32 42 64` (west, south, east, north), including
the requested theatre and a halo that reaches parts of the North African
coast. It is not a worldwide DEM. See
[globe raster pages](../architecture/terrain-and-maps.md#globe-raster-pages)
for the offline format, cache, source adapter, and region authoring contract.

The geographic data and provenance checks use:

```bash
scratch="$HOME/.cache/iron-skies/globe-p3"
bundle="$scratch/europe-geodetic-1944"
python3 tools/build_globe_terrain.py --scratch "$scratch" --output "$bundle" \
    --bounds -14 32 42 64 --workers 24
python3 tools/check_globe_terrain.py "$bundle"
```

The build emitted **1,792 pages per level**. Byte counts are the generator's
payload totals (excluding source caches); the catalog and attribution are
separate. The first run completed the height stage in **70.6 s**. It was
restarted at higher imagery concurrency using its partial source cache; the
resumed invocation took **619.1 s**. From the first `build.log` creation to
the final `build-resume.log` write was **895 s**, including the restart interval
(`stat -c '%W %Y %n' "$scratch"/{build,build-resume}.log`). This was not a
fresh-cache benchmark: installed DEMs and regional proof imagery were reused.

| Layer | Angular intervals or pixels per degree | Bytes |
| --- | ---: | ---: |
| Orthometric height, coarse | 75 | 7,521,389 |
| Orthometric height, mid | 300 | 98,541,352 |
| Orthometric height, fine | 1,200 | 1,202,401,248 |
| Sentinel RGB + availability, wide | 225 | 157,782,015 |
| Sentinel RGB + availability, near | 900 | 2,130,340,452 |

The checker verified **3,496 byte-identical shared edges per DEM level**
and nested height posts. Near imagery covered **837,692,128 of 838,087,492
pixels (99.95283%)** over terrain above +1 m. This measures valid imagery,
not uniform acquisition colour or the absence of residual cloud.

The extended EPSG:32630 index needs no domain expansion for the requested
eastern points. The five 30–40° E references below pass a **20 µm per-axis**
forward bound, **40 µm** independent inverse ECEF bound, and **10 µm** internal
round-trip bound in `GlobeGeodesyTests`. PROJ's grid scale at 34° N, 40° E is
**1.21265833**. This is projection accuracy, not a metre-to-ground-distance
identity; continuous geometry must still be mapped pointwise.
New structures regions can opt into the geographic DEM and reuse the exact
projected offsets for their vectors. The forest canopy overview and default
waterway generation still use the legacy continental footprint or DEM;
neither an eastern vector bundle nor its ancillary masks were built here.

```bash
printf '30 44\n35 44\n40 34\n40 44\n40 62\n' | proj -f %.9f +proj=utm +zone=30 +ellps=WGS84
printf '40 34\n' | proj -V +proj=utm +zone=30 +ellps=WGS84
dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~GlobeGeodesyTests
python3 -m unittest discover -s tests/python -p test_height_source.py
```

Phase 4's spawn interface was not on this branch. `--globe-probe-spawn
latitude,longitude` is the internal diagnostic bridge to the projected start
path. It does not change scenario starts or navigation. To reproduce the old
east edge latitude/longitude from the reference origin and `5400000` m north:

```bash
printf '2691506.364 5400000\n' | cs2cs -f %.9f \
    +proj=utm +zone=30 +ellps=WGS84 +to +proj=longlat +datum=WGS84
```

Proof starts (altitude is MSL, heading is the start's grid heading):

| Site | `--globe-probe-spawn` | `--altitude` | `--heading` |
| --- | --- | ---: | ---: |
| Ploiești | `44.94,26.02` | 3000 | 180 |
| Bucharest | `44.43,26.10` | 3000 | 45 |
| Heraklion | `35.34,25.18` | 2000 | 245 |
| Kursk | `51.73,36.19` | 3000 | 120 |
| Old east edge | `45.198741457,24.950566289` | 3000 | 90 |

With the full bundle installed, repeat for each row and save `uptime` and
the matching Godot/structure-generator/.NET/gate processes before and after:

```bash
out="$scratch/full-proof"
pgrep -fa 'godot.*europe-1944'
XDG_DATA_HOME="$scratch/xdg" flock /tmp/iron-skies-gpu.lock timeout 150s \
    godot --path game --resolution 1100x620 --disable-vsync --max-fps 0 \
    scenes/Main.tscn -- --theatre europe-1944 --aircraft spitfire-mk9 \
    --start-location airfield --air-start --autopilot --bandits 0 --wingmen 0 \
    --no-hud --globe --globe-profile --globe-probe-spawn "$coords" \
    --altitude "$altitude" --heading "$heading" --screenshot-delay 62 \
    --quit-after 85 --screenshot "$out/$site.png"
magick "$out/$site.png" -resize '1000x1000>' -quality 83 "$out/$site.jpg"
```

These are **contended** runs: the before/after logs show other region builds
or gate processes. The table uses the frame percentiles and shutdown
residency in `full-proof/<site>.log`; image review used the downscaled JPEGs.
Counts are resident pages, not cumulative requests. DEM decoded MiB excludes
the optional UTM inset and the shared runway inlay.

| Site | Frame p50/p95/p99 (ms) | Ortho near/wide (mip MiB) | Render DEM fine/mid/coarse (MiB) | Render UTM30 pages (MiB) | Contact fine/UTM30 pages (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ploiești | 1.264/2.287/5.128 | 9/153 (76.46) | 16/35/209 (52.37) | 12 (104.53) | 2/0 (5.50) |
| Bucharest | 1.307/2.225/4.722 | 9/153 (76.46) | 16/12/12 (46.22) | 12 (104.53) | 1/0 (2.75) |
| Heraklion | 1.209/2.458/6.680 | 9/136 (76.46) | 16/11/11 (46.04) | 12 (104.53) | 1/0 (2.75) |
| Kursk | 0.944/1.562/2.991 | 9/126 (76.46) | 16/12/14 (46.25) | 12 (104.53) | 1/0 (2.75) |
| Old east edge | 1.028/1.814/3.684 | 9/153 (76.46) | 16/35/209 (52.37) | 12 (104.53) | 2/0 (5.50) |

Ploiești shows continuous fields and woods; Bucharest shows continuous
lowlands and broad woodland blocks, with soft bright details in the near
imagery. Heraklion's ridges run continuously to the sea, but the coastline
is visibly stair-stepped at this mesh resolution. Kursk shows a continuous
green/brown field mosaic across the rolling terrain. The old-edge flight
shows wooded hills and valleys continuing into the new coverage. No terrain
holes, cracks or obvious imagery page lines were visible in these views.

The old-edge headless probe reported a maximum indexed geometry gap of
**0.183 mm**, an imagery UV gap of **0°** across **328** pairs, and full
**80/80** near/far overlap. The largest signed far-minus-near displacement
was **−5.738 m**; the far mesh stayed below the near mesh, as required by
phase 1's intentional overlap. All **23,552** far land/sea grid samples
matched. No mapped-water edges were present at this site.

```bash
XDG_DATA_HOME="$scratch/xdg" godot --headless --path game scenes/Main.tscn -- \
    --theatre europe-1944 --aircraft spitfire-mk9 --start-location airfield \
    --air-start --autopilot --bandits 0 --wingmen 0 --no-hud --globe \
    --globe-terrain-check --globe-probe-spawn 45.198741457,24.950566289 \
    --altitude 3000 --heading 90
```

The datum/contact fixtures and all three existing globe take-off goldens
passed, with no golden edits:

```bash
XDG_DATA_HOME="$scratch/xdg" godot --headless --path game scenes/Main.tscn -- --globe-phase2-check
XDG_DATA_HOME="$scratch/xdg" python3 tools/check_takeoffs.py --globe --jobs 1
```

| Aircraft | Distance (m) | Tick | Hash |
| --- | ---: | ---: | --- |
| Spitfire LF Mk IX | 611.307 | 5123 | `1554D8A47E2E8B69` |
| C-47 | 695.151 | 6928 | `1B1F073C9ACF3BF9` |
| P-38J | 1156.321 | 7284 | `445E962876036EE4` |

The installed-bundle gameplay smoke also returned the same globe Spitfire
distance, tick and hash (`full-proof/installed-takeoff.log`):

```bash
XDG_DATA_HOME="$scratch/xdg" godot --headless --path game scenes/Main.tscn -- \
    --theatre europe-1944 --aircraft spitfire-mk9 --start-location airfield \
    --takeoff-test --globe
```

`tools/run_gates.sh --jobs 2` passed all **10** flat checks, including **805**
.NET tests, **487** Python tests and all **27** take-offs without golden
edits. The logs are in `build/gates/20261205-145110/`; the gate's isolated
`build/gates/xdg` is linked to `$scratch/xdg`. The actual coverage and proof
logs are local to the lane (`full-check.log`, `full-proof/`, `phase2.log` and
`globe-takeoffs.log`). The uncapped runs are evidence of operation, not a
quiet-machine regression benchmark.

### Phase 4 navigation and unarmed missions

`GlobeGeodesic` uses Karney's auxiliary sphere and fixed Gauss–Legendre
quadrature of the distance and longitude corrections, with a bracketed
inverse on the canonical shortest branch rather than Vincenty's divergent
antipodal fixed point. `dotnet test tests/IronSkies.FlightModel.Tests --filter
FullyQualifiedName~GlobeGeodesicTests` passes **16** cases. The references use
`geod +ellps=WGS84 -I -f %.13f -F %.9f` with the inputs in the test file:
allow **1 mm** in distance, **1e-9 rad** in azimuth and **1e-10 rad** in
direct destination coordinates. The fixtures include a 2,086 km Europe leg,
a 19,960 km near-antipodal leg, polar, dateline, coincident and sub-metre cases.

Geodetic spawns use `--spawn-lat`/`--spawn-lon` with optional `--altitude`
(MSL metres) and true `--heading`. Old offset-based spawns retain grid
headings. `M` toggles the globe navigation plot; HUD bearings, the plot and
the cockpit cards use true north, not a magnetic declination model.
`--globe --formation combat-box --globe-route milan` selects the unarmed
B-17G transit mission. The formation follows geodesic route and station
geometry in true local level, at 60 Hz guidance on the 240 Hz integration clock.
The transit leader controls the flight-path angle, not absolute pitch:
holding the latter neglected the lift angle and let its altitude fall.

The headless probes fly a B-17G long leg and B-26B replay leg with the actual
flight model and formation controllers against a portable sea-level surface
fixture, not a kinematic track. They do not verify the installed Alps packs.
The long route
gates leader/wingman horizontal arrival within **300/500 m**, **1 km**
maximum sampled deviation from the reference geodesic, and **100 m**
maximum station error with minimum separation above the formation setting.

```bash
scratch="$HOME/.cache/iron-skies/globe-p4"
export XDG_DATA_HOME="$scratch/xdg"
timeout 900s godot --headless --path game scenes/Main.tscn -- --globe --globe-formation-route-test
for n in 1 2; do
  timeout 180s godot --headless --path game scenes/Main.tscn -- --globe --globe-formation-replay-hash > "$scratch/formation-replay-$n.log"
  grep '^\[globe-formation-' "$scratch/formation-replay-$n.log" > "$scratch/formation-replay-$n.hashes"
done
cmp "$scratch/formation-replay-1.hashes" "$scratch/formation-replay-2.hashes"
sha256sum "$scratch/formation-replay-1.hashes"
python3 tools/check_takeoffs.py --globe --jobs 1
```

The two replay streams agree across all **14,400 ticks**; rolling hash
`309E0F83D4B4CDD3`, stream SHA-256
`6654962c601c26d6c495b5afc13b1a7d9515114e75445b85df9abdd333eda206`.
All **three** phase 2 globe take-off goldens stayed unchanged.

The B-17G formation passed the **833,937.557 m** route in **1,907,157 ticks**.
At arrival, the leader and wing were **298.505 m** and **419.880 m** from
Milan. Maximum sampled route deviation was **776.750 m**, maximum station
error **50.228 m**, and minimum separation **118.293 m**. The initial B-26B
trial did not arrive; the B-17G transit requires sufficient fuel and
flight-path angle feedback to hold cruise altitude without changing the
short or flat pilot settings.

The live short comparison uses the flat `tools/run_gates.sh --jobs 2`
formation subtest and this globe arm, with the isolated profile above:

```bash
timeout 540s godot --headless --path game scenes/Main.tscn -- \
  --globe --formation-test --theatre europe-1944 --no-forests
```

Both passed the unchanged combat-box gate, including succession and reform.
The flat/globe comparison is in metres:

| Metric | Flat | Globe | Gate |
| --- | ---: | ---: | ---: |
| Level station mean | 13.21 | 13.21 | ≤15 |
| Level station p95 | 15.62 | 15.66 | ≤35 |
| Turn station p95 | 45.15 | 45.33 | ≤60 |
| Reform station mean | 20.36 | 20.25 | ≤25 |
| Minimum separation | 47.60 | 47.95 | Formation minimum |

The station/separation differences are within **0.5 m** in this case; both
reformed in **53.0 s** and selected the successor in **0.004 s**.
`dotnet test --nologo` on the final code passed **822** tests.
`tools/run_gates.sh --jobs 2` passed **10/10** flat checks, including **27**
unchanged take-off rows, mission `landed=1`, strike `hits=3/3`, gunner
`rounds=11548 hits=224` (deterministic), and the two-client net smoke.
Logs: `build/gates/20261205-135943/summary.tsv`. The gate's unit run preceded
the route-only flight-path test; the separate final .NET run includes it.

For the instrument capture (one windowed run, after reimport):

```bash
pgrep -fa 'godot.*europe-1944'
flock -w 240 /tmp/iron-skies-gpu.lock timeout 110s godot --path game \
  --resolution 1100x620 scenes/Main.tscn -- --globe --theatre europe-1944 \
  --aircraft spitfire-mk9 --air-start --autopilot --spawn-lat 45.46 --spawn-lon 9.19 \
  --altitude 5500 --heading 90 --globe-nav-map --formation combat-box --formation-size 2 \
  --globe-route milan --no-forests --no-structures --no-warmup \
  --screenshot-delay 4 --quit-after 8 --screenshot "$scratch/nav-map.png"
magick "$scratch/nav-map.png" -resize '1000x1000>' -quality 86 "$scratch/nav-map.jpg"
```

The spawn log reports **45.46000000°, 9.19000000°, 5,500.00 m MSL,
90.000000°T** (legacy offsets **761,379, −348,392 m** rounded). The inspected
JPEG shows an east-pointing aircraft pointer, the cyan home fix northwest
across the plot, and the nearby Milan fix at ownship scale. The HUD prints
home bearing and distance alongside true heading and the mission objective.

### Phase 4 carry-over: solo combat

Hunt, duel, bomber intercept, strike and defensive gunners are enabled on
`--globe`. Aircraft each keep their Phase 2 flight frame, while launches,
active rounds, released stores, ground targets and impacts stay in ECEF.
The fixed tick order and projectile traversal are unchanged. Shooter-frame
aim uses local level and body axes; hit segments and damage poses share
ECEF, so a change of aircraft frame cannot create a hit sweep. Tracers,
stores and flashes convert to the camera frame only for presentation.
Local normal gravity and Coriolis apply to free-flight objects; stores
also use geopotential ISA density for their existing drag model. The game
rounds retain their original no-drag model (Phase 2 supplies no round drag
coefficient). Combat uses the authoritative ground surface, not terrain
meshes or scenery. See [ADR-0014](../adr/0014-round-earth-world.md).

Run the short-range A/B checks in the combat worktree with its isolated
profile. The mission tests force objective progress and a landing; they
test scenario wiring, not a full sortie flown by an autopilot.

```bash
scratch="$HOME/.cache/iron-skies/globe-combat"
export XDG_DATA_HOME="$scratch/xdg"
for test in mission hunt bomber strike; do
  for mode in flat globe; do
    args=()
    if [ "$mode" = globe ]; then args+=(--globe); fi
    timeout 240s godot --headless --path game scenes/Main.tscn -- \
      "${args[@]}" --"$test"-test --theatre europe-1944 --no-forests --no-structures --no-warmup
  done
done
timeout 90s godot --headless --path game scenes/Main.tscn -- --dive-strike-test
timeout 90s godot --headless --path game scenes/Main.tscn -- --globe --dive-strike-test
```

| Short scenario | Flat | Globe | Acceptance |
| --- | --- | --- | --- |
| Mission | 3/3, landed=1 | 3/3, landed=1 | Identical objective counts and completed landing |
| Hunt | 2/2, landed=1 | 2/2, landed=1 | Identical objective counts and completed landing |
| Bomber intercept | 3/3, landed=1 | 3/3, landed=1 | Identical objective counts and completed landing |
| Level strike | 3/3 on tick 1315 release, 2 detonations | 3/3 on tick 1315 release, 2 detonations | All objectives hit, exactly 2 detonations |
| Dive range fixture | 1/1, 2 detonations, closest 8.283 m | 1/1, 2 detonations, closest 8.228 m | All objectives hit, exactly 2 detonations |

The level-strike impact points moved about 1 m east at report precision;
both left only the drop tank attached.
The dive fixture uses the same fixed-step flight and combat code in both
modes, with synthetic markers and a portable ground surface. Both fired
8 rounds, hit the airborne marker on tick 15, and ended after 1,010 ticks.
A render-cell crossing occurred with a round and the stores still live;
the tracked projectile advanced 4.104400 m across that tick in both modes,
not the size of the origin shift.

For the defensive-gunner comparison, take the first closing pass through
tick 2640 separately from the entire free-running encounter. The scenario
holds the control law fixed, not the aircraft trajectories. The globe
retains the legacy solo target observation and the same start-of-tick
player damage pose; enabling velocity prediction would be a separate
gameplay change.

```bash
for run in flat globe-1 globe-2; do
  args=()
  if [ "$run" != flat ]; then args+=(--globe); fi
  timeout 420s godot --headless --disable-render-loop --fixed-fps 240 --path game \
    scenes/Main.tscn -- "${args[@]}" --gunner-test --gunner-parity-trace \
    --theatre europe-1944 --no-forests --no-structures --no-warmup --gunner-no-visuals \
    > "$scratch/$run-gunner.log" 2>&1
  grep -E '^\[gunner-parity\]|^  [a-z_]+ +rounds=|^\[gunner-test\] rounds=' \
    "$scratch/$run-gunner.log" > "$scratch/$run-gunner.metrics"
done
cmp "$scratch/globe-1-gunner.metrics" "$scratch/globe-2-gunner.metrics"
```

Through tick 2640, flat/globe had **3,256/3,264 rounds**, **15/15 hits**
and **940.0/940.0** player health. First-pass tolerance: within 1% in
rounds, identical hit count, and within 2 m in separation at that checkpoint.
Over the full encounter, flat/globe had **11,548/12,965 rounds**,
**224/91 hits**, and **85.8/636.0** player health. At tick 12,720,
the north separation was **−305.319/−207.741 m**: the aircraft are no
longer flying the same encounter geometry. The first-pass result does
not establish whole-encounter hit-count parity. The two globe runs
matched every sampled trace and every mount's final round and hit counts.

The divergence is **chaotic sensitivity from physically legitimate globe
state changes**, not a late combat-frame or re-anchor error. The opt-in
per-tick trace (`--gunner-fine-trace`) first exceeds float-scale noise at
tick 0: bomber 1's globe north offset is **+7.865007633 mm** and its east
offset is **−0.050041796 mm** relative to the flat combat-box slot. Bomber
2 differs by **+13.473381 mm north**. The player and bomber 0 agree within
4 nm at that checkpoint. These offsets come from geodetic formation-slot
placement, before the first integration, aim, target snapshot or projectile.
The first sampled combat outcome difference is at tick 4560 (flat 17 hits,
globe 15); before that both first passes retain 15 hits.

The diagnostic A/B (`--globe-gunner-flat-physics`) disables Coriolis,
uses fixed flat gravity/atmosphere/contact, and runs the globe formation
with flat slot geometry and 240 Hz cadence. It produced **8,619 rounds /
250 hits** versus the ordinary globe **12,965 / 91**. The flat sensitivity
check moved one fighter's initial east position by 1 mm and 1 cm:
0 mm, 1 mm and 1 cm produced **11,548/224**, **11,548/224** and
**11,540/216** rounds/hits. Thus a centimetre-sized state change already
changes late hits by 3.6%, while physical-mode changes bracket and can
reverse the outcome. Default flat and globe traces stayed byte-identical
before/after the diagnostics. No target-order, hit-test or damage defect was
found; a full-encounter hit total is not stable enough to be a globe gate.

Use the first closing pass as the robust globe combat acceptance metric:

```bash
timeout 180s godot --headless --disable-render-loop --fixed-fps 240 --path game \
  scenes/Main.tscn -- --globe --gunner-globe-gate \
  --theatre europe-1944 --no-forests --no-structures --no-warmup --gunner-no-visuals
```

The gate stops at tick 2640 and requires 15 hits, rounds within 1% of the
flat 3,256 reference, and combat-box separation within 2 m of the flat
checkpoint. On this worktree it reported **3,264/3,256 rounds, 15/15 hits,
1.409 m separation error — PASS**. Full-encounter totals remain useful
diagnostics only.

```bash
timeout 900s godot --headless --path game scenes/Main.tscn -- --globe --globe-strike-route-test
for n in 1 2; do
  timeout 90s godot --headless --path game scenes/Main.tscn -- --globe-replay-hash > "$scratch/replay-$n.log" 2>&1
  grep -E '^\[globe-(combat-tick|combat-replay|tick|replay)\]' "$scratch/replay-$n.log" > "$scratch/replay-$n.hashes"
done
cmp "$scratch/replay-1.hashes" "$scratch/replay-2.hashes"
sha256sum "$scratch/replay-1.hashes"
python3 tools/check_takeoffs.py --globe --jobs 1
```

The range check flew a loaded B-17G leader and its wingman to a fixed
synthetic target **410,713.837 m** from spawn, on a portable elevated
surface fixture. The geodesic route completed in **942,025 ticks**; leader
and wing arrival errors were **299.101 m** and **430.024 m**. Maximum
sampled route and station errors were **397.479 m** and **50.127 m**,
with **116.459 m** minimum separation. The leader released on tick
**938,137**; all **12** stores detonated, the closest impact was **1.736 m**
from the marker's raised center, and the objective registered **1/1**.
This tests long transit and arrival damage in one uninterrupted run,
not DEM coverage at a live target site.

The replay appends the armed dive fixture to the unchanged take-off and
climb stream. All 20,761 lines matched, SHA-256
`8652cf912d79d1dd20952e3e3e5f1792d75402c13ce54b85a748185cff3c6909`;
the combat rolling hash was `CDE046DDC8341CEE`. All three separate
globe take-off goldens remained unchanged.

`tools/run_gates.sh --jobs 2` passed **10/10** flat checks, including all
**27** unchanged flat take-off rows, formation, strike, gunner and the
two-client net smoke. The gate profile was linked to the lane's scratch
profile. Logs: `build/gates/20261205-151859/summary.tsv`.

### Phase 1 carry-over: pre-change Milan stage attribution

Run the 62 s paired command below at Milan (`761379 -351500`) with
`--globe-profile-stages` in both arms and the `globe-perf/xdg` profile.
Both arms were **contended** by active regional structure builds.
Logs: `~/.cache/iron-skies/globe-perf/stages-{flat,globe}.log`.

| Measurement (ms) | Flat | Globe |
| --- | ---: | ---: |
| Frame p95 / p99 | 33.361 / 46.596 | 34.867 / 47.777 |
| Main-thread terrain p95 | 27.892 | 29.538 |
| Main-thread structure work p95 | 0.002 | 0.303 |
| Aircraft/camera transforms and rebase p95 | 0.117 | 0.237 |
| Viewport render CPU / GPU p95 | 1.550 / 4.453 | 1.486 / 4.558 |
| Far prewarm geometry / projection / mesh submission | 3.575 / 0 / 2.031 | 3.496 / 25.933 / 4.444 |

Terrain dominates the sampled CPU work; the viewport GPU increase is small,
so the result does not support a shader rewrite. Viewport timing is for the
whole scene, not individual shaders. Mesh submission measures CPU marshaling
and the Godot call, not completion of GPU upload. Independent percentiles
cannot be added to explain the earlier quiet-run 3.5 ms gap exactly.

Globe terrain meshing now reuses the current chunk's regular height lattice
for its normal probes. In Milan the pre-change `stages-globe.log` also logged
400 detail-set change notifications and 453 preloads; a preload outside the
current 3×3 has zero height weight. Globe render invalidation now ignores
those evictions without changing tile residency or the simulation sampler.
Each post-change Milan globe run logged only the initial detail-set
notification, despite 415–441 preloads.

The retained far path overlaps exact WGS84 projection of the immutable polar
grid and sea mesh submission with main-thread DEM sampling at prewarm. Land
and sea use the same exact surface frames, coordinates, UVs and topology as
phase 1; land normals evaluate the same basis change in local coordinates
before float conversion. No shader or rebase changes. `--globe-profile-stages`
distinguishes projection wall time from time blocked on projection, and
`[far] prewarm` reports total time through mesh application. A radial
interpolation experiment was discarded: its contended 3 s headless Milan
run still took 25.9 ms for the mesh (20.460 ms in projection). The command
is the paired command below with `--headless`, no window/lock options,
`--globe-profile-stages`, and `--quit-after 3` (`startup-globe.log`).

| `--globe-terrain-check` site | Indexed near edge max (mm) | Mapped-water edge max (mm) |
| --- | ---: | ---: |
| Normandy | 0.137 | 1.381 |
| Milan | 0.173 | 2.013 |
| Poland west | 0.173 | 1.381 |
| Normandy, 380 km horizon | 0.137 | 1.381 |

Repeat the headless commands below with the `globe-perf/xdg` profile;
for the horizon add `--globe-horizon --altitude 8000 --heading 310` to
the Normandy command. The rounded near edge, mapped-water edge, and
near/far overlap values below were reproduced at all three ordinary sites.
Logs and exact invocations: `~/.cache/iron-skies/globe-perf/seams-*.{log,cmd}`.

The matched globe captures use the 500 m AGL and 8 km horizon commands
below (`before-*` and `exact-*` in the same scratch directory, with each
exact command stored alongside; the last sea submission change moved work
between threads without changing the streams). Reviewing the downscaled JPEG pairs,
Normandy retains the field grid, towns, and Channel shoreline; Milan
retains rooftops, the dark canal, and distant ridges; western Poland retains
the dense canopy and pre-existing angular water patch. The high-altitude
pair retains the same opposing shore and sea/sky gradient. This is a
visual comparison, not pixel identity.

The full `tools/run_gates.sh --jobs 2` passed all ten checks on the
render changes before moving globe sea mesh submission to the background.
The flat golden comparison passed for all aircraft; there were 787 .NET
and 484 Python tests. Log: `build/gates/20261205-133042/summary.tsv`.

For the carry-over pair table below, use the phase 1 paired command with
`XDG_DATA_HOME="$HOME/.cache/iron-skies/globe-perf/xdg"`. The quiet poll
started at 13:30 local and still found a region build on the 13:40 poll;
the fallback ran three alternating 62 s pairs per site without continuing
the full quiet wait. All fallback arms had a competing structure build
and must **not** be used as quiet acceptance evidence. Exact commands,
loads, process snapshots and raw metrics: `release-*.{cmd,before,after,log}`
in the lane scratch directory.

| Site / pair (all contended) | Flat p95 / p99 (ms) | Globe p95 / p99 (ms) | Far mesh flat / globe (ms) | Total prewarm flat / globe (ms) |
| --- | ---: | ---: | ---: | ---: |
| Milan 1 | 21.583 / 29.546 | 4.383 / 10.281 | 4.9 / 10.0 | 45.9 / 53.0 |
| Milan 2 | 25.234 / 34.102 | 4.922 / 11.173 | 5.1 / 9.4 | 47.2 / 54.0 |
| Milan 3 | 25.696 / 37.998 | 3.759 / 10.461 | 5.2 / 9.7 | 46.6 / 55.6 |
| Normandy 1 | 2.984 / 9.020 | 2.642 / 8.957 | 4.9 / 10.6 | 45.4 / 62.1 |
| Normandy 2 | 2.441 / 4.184 | 3.856 / 12.005 | 6.7 / 9.6 | 69.0 / 51.5 |
| Normandy 3 | 2.012 / 3.125 | 2.547 / 9.161 | 5.0 / 9.2 | 45.6 / 52.7 |
| Poland west 1 | 2.248 / 5.139 | 2.986 / 10.634 | 6.2 / 10.5 | 43.4 / 49.8 |
| Poland west 2 | 2.598 / 5.138 | 3.100 / 11.084 | 5.3 / 9.2 | 44.1 / 49.5 |
| Poland west 3 | 1.971 / 3.262 | 1.937 / 3.772 | 5.1 / 9.5 | 41.5 / 47.8 |

The mesh-stage ratio was 1.43–2.16×; total prewarm, including sampling and
application, was 0.75–1.37×. The mesh-stage timer now reports what remains
on the prewarm critical path after sampling, not the total CPU work. Milan
improved substantially with the redundant rebuilds removed. Normandy and
western Poland still show excess tail latency in these contended results.
Neither the quiet 2× mesh target nor the three-site 5% frame-tail target
is signed off.
### Phase 2 datum, contact and determinism

From the repository root, use `XDG_DATA_HOME="$HOME/.cache/iron-skies/globe-p2/xdg"`
for the following headless commands. The `--globe-phase2-check` probe compares
the shipped data with nine independent `cct +proj=vgridshift +grids=us_nga_egm08_25.tif
+multiplier=1` samples, including theatre and halo edges. The maximum difference
is **3.969 mm**. Somigliana's reference values at 0°, 45° and 90° agree within
**4.098e-11 m/s²**; at 49° the first kilometre reduces gravity by **0.00308525 m/s²**.
The **1,199,683-byte** gzip and both hashes are recorded in
[assets and data licences](../assets-and-licensing.md).

```bash
godot --headless --path game scenes/Main.tscn -- --globe-phase2-check
python3 tools/check_takeoffs.py --globe --jobs 1
```

The four fixture takeoffs are level **609.918 m / 4976**, 1% grade
**628.257 m / 5141**, 2% crossfall **611.062 m / 4982**, and the tile edge
**675.913 m / 5349**. The last uses two actual height tiles loaded by
`TiledDetailTerrain` in full mode; the grade changes from 1% to 1.5%.
Samples 1 μm to either side of the seam are separated by **2.00 μm**;
the largest fixture normal error before that seam is **0.00002731**
in unit-vector length (the surface includes changing geoid height).

Only after those fixtures passed, `python3 tools/check_takeoffs.py --globe
--jobs 1 --update` pinned the portable Normandy northbound runway. It uses
the checked-in GLO-30 relief plus the runway offset, starting at grid
**(700, 5420) m**, calm air, with no optional packs. Distance sums the short
ECEF ground-track chord increments on the WGS84 ellipsoid through the finish
tick (including initial climb), not UTM displacement.

| Aircraft | Ground track | Tick | ECEF state hash |
| --- | ---: | ---: | --- |
| Spitfire IX | 611.307 m | 5123 | `1554D8A47E2E8B69` |
| C-47 (heavy tail-dragger) | 695.151 m | 6928 | `1B1F073C9ACF3BF9` |
| P-38J (tricycle) | 1156.321 m | 7284 | `445E962876036EE4` |

The normal gameplay smoke below also matched the pinned Spitfire's physical
distance, finish tick and ECEF hash with the installed Europe terrain.
`tools/run_gates.sh --jobs 4` passed all ten flat gates, including all 27
takeoff runs; default Spitfire was unchanged at **615 m / 5141 /
`ADDD460CA5345386`**. Logs: `build/gates/20261205-132339/`.

```bash
godot --headless --path game scenes/Main.tscn -- --theatre europe-1944 \
  --aircraft spitfire-mk9 --start-location airfield --takeoff-test --globe
```

#### Take-off gap: globe 611.307 m / tick 5123 versus flat 615 m / tick 5141

The difference is expected; it is not a gravity bug and does not require a
golden update. The opt-in diagnostic command below used the checked-in Normandy
heightmap and the same aircraft seed, runway, pilot and 15 m AGL finish predicate
for every row. Default construction does not use the switches:

```bash
export XDG_DATA_HOME="$HOME/.cache/iron-skies/globe-gap/xdg"
dotnet build game/IronSkies.Game.csproj --nologo --no-restore
godot --headless --path game scenes/Main.tscn -- --globe-takeoff-gap
```

The direct flat path on that pinned input was **615.952744 m at tick 5141**,
whose northing progress was 614.726029 m; the command prints 615 after the
existing `F0` rounding. The globe path was **611.306582 m at tick 5123**,
with 610.118110 m northing progress. Thus the displayed **615 - 611.307 =
3.693 m** includes a non-physical definition change as well as the physical
trajectory difference. Both finish criteria use `!OnGround`, speed at least
rotation speed, positive vertical velocity and more than 15 m AGL; globe ended
at 15.007604 m AGL and flat at 15.003625 m AGL, so the criterion itself adds
no ticks.

| Globe minus flat contribution | Metres | Ticks | Measurement | Physical assessment |
| --- | ---: | ---: | --- | --- |
| Ellipsoid ground track instead of rounded grid progress | +0.952744 | 0 | Same direct-flat run: accumulated horizontal path 615.952744 m versus reported `round(614.726029)` = 615 m. | Both conventions are defined; the globe path is the correct distance travelled, flat progress is a runway-axis convenience. Globe's UTM path was 611.339469 m versus 611.306582 m ECEF chord, a −0.032887 m scale conversion. |
| WGS84 normal gravity at 49.268483° N | +1.608760 | +7 | Sequential `globe` → `flat-gravity`; 9.809733847 versus 9.806650000 m/s². | Correct. Stronger gravity lengthens the run, as expected. |
| Coriolis | +0.464742 | +2 | Sequential `flat-gravity` → same run with Coriolis removed. | Correct rotating-Earth acceleration. |
| MSL/geopotential ISA altitude | −0.000051 | 0 | Sequential addition of flat altitude. The runway starts at 55.0 m MSL; globe geopotential altitude is 55.017771 m. Density is 1.218560006291 versus 1.218562089077 kg/m³ and temperature differs by 0.000115514 K. | Correct. The 101.897445 m ellipsoid height is not fed to ISA; EGM2008 MSL/geopotential altitude is. |
| Curved authoritative runway contact | −7.134954 | −29 | Sequential addition of the flat ±0.5 m finite-difference contact. The sampled 1 m patches contain grade from −4% to +4% and crossfall from −2% to +2%; point error was 0 and normal-vector difference reached 0.015977 at a sampled grid vertex. | Correct basis for globe: penetration and normals come from the shared ECEF bilinear 1 m patches. Flat uses a centred heightfield normal, an approximation at raster vertices/small-scale relief. |
| Globe ground-aligned spawn | +0.176858 | +1 | Replace the curved placement with the level flat `CreateOnGround` pose. | Correct: globe seats every gear point on the runway patch; the flat start pose is an approximation that the spring contacts subsequently settle. |
| Reframed ECEF/local integration residual | +0.238482 | +1 | Globe frame with all flat environment/contact/spawn overrides versus the direct flat simulator. At the same tick 5141 the path residual was only 0.008530 m; the AGL threshold differed by 0.025 m and crossed on the next tick. | Expected millimetre-level frame/projection residual plus a threshold-step quantisation; not a flight-model change. |
| Wind/turbulence seed | 0 | 0 | The calm default and simulator random seed `0` produced the same path, tick and `1554D8A47E2E8B69` ECEF hash. | Correct: the seed is inert when wind and turbulence intensity are zero. |

The physical rows sum to **−4.646162 m / −18 ticks** (globe minus flat path).
The distance convention adds **+0.952744 m / 0 ticks**, giving the observed
**−3.693418 m / −18 ticks** between 615 m displayed flat and 611.306582 m
globe. Gravity and Coriolis actually make the globe run longer; the shorter
result comes from the more faithful runway contact. Therefore the globe golden
remains 611.307 m / 5123 / `1554D8A47E2E8B69`, and the flat golden remains
615 m / 5141 / `ADDD460CA5345386`. The integrated `--takeoff-test --globe`
smoke also reported 611.307 m, tick 5123 and the same ECEF hash.

`--globe-replay-hash` uses the tile-edge fixture, crosses its seam with gear
in contact, finishes takeoff at tick **5349**, then climbs for **14,400** ticks
(60 s). Two Linux runs agreed at all **19,749** ticks and re-anchors:
final **`A098780C7E7A8250`**, rolling **`1F8DFF35959EF21F`**.

```bash
scratch="$HOME/.cache/iron-skies/globe-p2"
export XDG_DATA_HOME="$scratch/xdg"
for n in 1 2; do
  godot --headless --path game scenes/Main.tscn -- --globe-replay-hash > "$scratch/replay-$n.log"
  grep -E '^\[globe-(tick|replay)\]' "$scratch/replay-$n.log" > "$scratch/replay-$n.hashes"
done
cmp "$scratch/replay-1.hashes" "$scratch/replay-2.hashes"
sha256sum "$scratch/replay-1.hashes"
```

**Windows CI parity (not run here):** use the same checkout, x64 .NET 10 SDK
and Godot 4.7.2 .NET x64 console executable as the corresponding Linux job;
build `game/IronSkies.Game.csproj -c Debug` on each job. Run the fixture probe
once, then run the replay twice. With PowerShell 7, set `GODOT_CONSOLE` to the
path of the extracted `*_console.exe` and fail on any nonzero engine exit:

```powershell
$env:APPDATA = Join-Path $env:RUNNER_TEMP 'iron-skies-globe-profile'
New-Item -ItemType Directory -Force $env:APPDATA | Out-Null
dotnet build game/IronSkies.Game.csproj -c Debug --nologo
if ($LASTEXITCODE) { throw 'Build failed' }
& $env:GODOT_CONSOLE --headless --path game scenes/Main.tscn -- --globe-phase2-check
if ($LASTEXITCODE) { throw 'Fixture checks failed' }
foreach ($i in 1..2) {
    $log = & $env:GODOT_CONSOLE --headless --path game scenes/Main.tscn -- --globe-replay-hash
    if ($LASTEXITCODE) { throw 'Globe replay failed' }
    $lines = $log -cmatch '^\[globe-(combat-tick|combat-replay|tick|replay)\]'
    if ($lines.Count -ne 20761) { throw "Replay line count: $($lines.Count)" }
    $path = Join-Path $env:RUNNER_TEMP "globe-replay-$i.hashes"
    [IO.File]::WriteAllText($path, ($lines -join "`n") + "`n", [Text.Encoding]::ASCII)
    $expected = '8652cf912d79d1dd20952e3e3e5f1792d75402c13ce54b85a748185cff3c6909'
    if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $expected) {
        throw "Replay $i differs from Linux per-tick ECEF stream"
    }
}
```

### Phase 1 render probes

Run with an isolated `XDG_DATA_HOME` from this worktree. These are the headless
probe arguments, with the east/north pairs `700 5420`, `761379 -351500`, and
`1094752 522009`, respectively:

```bash
godot --headless --path game scenes/Main.tscn -- --theatre europe-1944 \
    --aircraft spitfire-mk9 --start-location airfield --air-start --autopilot \
    --bandits 0 --wingmen 0 --no-hud --no-forests --globe --globe-terrain-check \
    --spawn-east "$east" --spawn-north "$north"
godot --headless --path game scenes/Main.tscn -- --globe-check
```

The first command reads actual indexed chunk triangles across east and north
borders. Unlike the prototype, these are float-space positions after the two
individual mesh transforms. All sampled 25/50, 50/100, 100/200 and 200/200 m
cross-sections at each site give the same result (82 samples per LOD pair).
The water row uses matching installed WS01 input vertices; the other vector
layers still use synthetic matching inputs through the production projector.
They do not verify pack topology, OSM tessellation, or bank shoulders.

| Site | Indexed near edge max/mean (mm) | Mapped-water edge max/mean (mm) | Near/far overlap abs. max/mean; largest far minus near (mm) | Far mesh prewarm (ms) |
| --- | ---: | ---: | ---: | ---: |
| Normandy | 0.137/0.056 | 1.381/0.413 (116) | 17747.311/15276.339; −9770.677 | 22.1 |
| Milan | 0.173/0.079 | 2.013/0.399 (136) | 17701.660/15484.206; −7549.797 | 23.1 |
| Poland west | 0.173/0.047 | 1.381/0.642 (92) | 24286.892/15619.171; −7646.454 | 21.1 |

All 80 sampled near/far cross-sections per site contain near geometry over
the far surface; the negative values are deliberate overlap, not a gap.
All 21,760 corresponding far-land/sea samples use identical grid coordinates.
The prewarm log excludes sampling; other worktree gates and the Denmark/Norway
generator were active. This is not the clean baseline or a 2× pass.

`--globe-check` measures installed 2 km cell corners at **zero** height:
Normandy 156.798 mm at cell `(-12,-12)`, northern Italy 155.864 mm at
`(284,-212)`, and Poland west 154.432 mm at `(466,328)`. These meet 200 mm
for the sampled datum-height envelope, not a bound on roofs, elevated
footings, landmark extremities, or airfield model vertices.

The paired profile uses the same locations, aircraft, spawn altitude and
heading in each arm; only add `--globe` for the globe arm. Run three pairs
per site, alternating the order. Before each pair poll `pgrep -fa` for
other Godot, `build_structures.py`, `run_gates.sh`, and `dotnet test` jobs
every five minutes for up to 90 minutes. Save the processes and load
average before and after each arm; mark any overlapping workload.

```bash
export XDG_DATA_HOME="$HOME/.cache/iron-skies/globe-p1/xdg"
pgrep -fa 'godot.*europe-1944'
flock /tmp/iron-skies-gpu.lock timeout 150s godot --path game --resolution 1100x620 \
    --disable-vsync --max-fps 0 scenes/Main.tscn -- --theatre europe-1944 \
    --aircraft spitfire-mk9 --start-location airfield --air-start --autopilot \
    --bandits 0 --wingmen 0 --no-forests --no-hud --globe-profile --quit-after 62 \
    --spawn-east "$east" --spawn-north "$north" --altitude 1050 --heading 0
```

The profiler uses monotonic `_Process` intervals, skips the first second
of frame samples, sets window VSync disabled and `Engine.MaxFps = 0` in
profile mode, prints the reported cap and VSync state, and reports
nearest-rank p50/p95/p99 in ms. Cell load covers read/decode/staging;
commit is total main-thread work per completed 2 km cell, not a per-frame
stall. The arms use the same flags but some rendered layers differ:
the legacy flat solo OSM node is not attached to the scene, and flat
mapped water uses its far bank mask.

All eleven pairs completed with `vsync=Disabled`, `maxFps=0` and at
least 62.0 s of wall time each. Load is the 1-minute system load average
before → after an arm; unmarked rows had no listed competitor at either
boundary. **C** marks a competitor observed at the end (a queued windowed
Godot for Normandy, another worktree's gates for Milan); use pair 4
instead of pair 1 at those sites. All time fields are milliseconds.

| Site / pair / arm | Load | Frame samples | Frame p50/p95/p99 | Cells | Cell load p50/p95/p99 | Cell commit p50/p95/p99 | Far mesh |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Normandy 1 flat | 0.98→2.58 | 60040 | 0.968/1.264/1.533 | 46 | 0.419/1.153/30.645 | 5.855/17.226/29.533 | 5.3 |
| Normandy 1 globe | 2.58→2.92 C | 57545 | 0.973/1.276/1.790 | 46 | 0.352/0.953/1.710 | 8.074/24.379/39.269 | 19.0 |
| Normandy 2 flat | 3.76→4.56 | 51361 | 1.111/1.521/2.046 | 46 | 0.507/1.406/34.204 | 6.647/18.488/32.217 | 5.5 |
| Normandy 2 globe | 4.24→3.76 | 51531 | 1.071/1.450/2.531 | 46 | 0.371/1.013/1.726 | 8.650/25.584/40.397 | 20.1 |
| Normandy 3 flat | 5.21→4.18 | 48380 | 1.116/1.867/3.327 | 46 | 0.458/1.268/33.095 | 6.209/17.836/31.266 | 5.4 |
| Normandy 3 globe | 4.18→4.76 | 41425 | 1.308/2.127/4.964 | 46 | 0.369/1.019/1.829 | 9.061/27.130/42.755 | 21.0 |
| Normandy 4 flat | 6.92→6.85 | 50143 | 1.122/1.638/2.345 | 46 | 0.469/1.818/36.499 | 6.590/19.071/32.474 | 5.4 |
| Normandy 4 globe | 5.11→6.92 | 49171 | 1.115/1.577/3.146 | 46 | 0.367/1.033/1.815 | 9.151/26.329/42.628 | 20.5 |
| Milan 1 flat | 0.74→1.82 | 7000 | 9.849/16.176/22.195 | 71 | 0.563/2.428/38.432 | 12.634/40.827/50.706 | 5.0 |
| Milan 1 globe | 1.82→4.99 C | 4859 | 12.349/25.442/35.996 | 45 | 0.392/2.008/3.905 | 17.671/54.365/66.252 | 18.0 |
| Milan 2 flat | 4.80→5.40 | 5854 | 11.169/19.875/26.925 | 66 | 0.607/2.149/47.246 | 13.045/43.871/55.022 | 5.5 |
| Milan 2 globe | 4.56→4.80 | 4934 | 13.342/23.336/30.720 | 45 | 0.511/2.136/4.100 | 20.175/59.170/73.102 | 20.1 |
| Milan 3 flat | 4.76→5.86 | 6025 | 10.551/20.203/28.309 | 66 | 0.566/2.222/42.154 | 13.036/43.147/56.383 | 5.5 |
| Milan 3 globe | 5.86→6.04 | 4796 | 13.293/23.396/30.845 | 45 | 0.465/2.168/4.119 | 19.823/59.004/73.827 | 19.6 |
| Milan 4 flat | 6.76→7.62 | 5763 | 10.731/20.691/28.575 | 60 | 0.599/2.223/48.013 | 13.067/46.601/57.694 | 6.1 |
| Milan 4 globe | 6.85→6.76 | 4893 | 13.382/24.023/31.354 | 45 | 0.555/2.288/4.256 | 20.094/60.811/74.692 | 21.1 |
| Poland 1 flat | 2.41→4.34 | 53286 | 1.000/1.819/3.173 | 72 | 0.071/0.279/40.290 | 0.681/2.056/3.085 | 5.5 |
| Poland 1 globe | 4.34→4.24 | 54425 | 1.005/1.375/3.042 | 73 | 0.078/0.167/0.597 | 1.368/3.100/4.732 | 19.5 |
| Poland 2 flat | 5.75→5.21 | 52884 | 1.057/1.554/2.268 | 72 | 0.071/0.309/0.638 | 0.681/2.238/38.632 | 6.4 |
| Poland 2 globe | 5.40→5.75 | 50374 | 1.088/1.533/2.959 | 73 | 0.079/0.200/0.615 | 1.418/3.260/5.080 | 21.2 |
| Poland 3 flat | 6.04→5.59 | 52574 | 1.060/1.563/2.354 | 72 | 0.068/0.368/40.352 | 0.699/2.127/3.518 | 5.8 |
| Poland 3 globe | 5.59→5.20 | 51517 | 1.070/1.474/2.890 | 73 | 0.067/0.272/0.568 | 1.361/3.058/5.129 | 21.2 |

Raw logs and poll histories: `~/.cache/iron-skies/globe-p1/pair-*`.
The fast Normandy/Poland values measure process cadence, not display
presentation latency. Milan's globe arm also completes fewer cell jobs
despite higher commit cost per job. Far prewarm improved substantially relative to the prototype, but is still
19.5–21.2 ms globe versus 5.4–6.4 ms flat in the retained pairs.

The phase 1 captures used the windowed command above without
`--disable-vsync --max-fps 0 --globe-profile --quit-after 62 --no-forests`;
add `--globe --screenshot-delay 9 --screenshot "$scratch/$site-500m.png"`.
Use MSL altitudes `554.000` (Normandy), `614.536` (Milan) and `592.453`
(Poland west), computed by adding 500 m to the headless ground sample.
The spawn view logs reported 499/500/500 m AGL (Normandy's simulation
ground surface differs slightly from the render sample).
For `horizon-after.png`, use Normandy, `--no-forests --globe-horizon
--altitude 8000 --heading 310 --chase-pitch 4` as in the prototype.
Downscale with `magick "$input" -resize '1000x1000>' -quality 85 "$output"`.

Reviewed the 1000×562 JPEGs in `~/.cache/iron-skies/globe-p1/`:
Normandy shows field boundaries, towns and the Channel with a distinct
blue water edge; Milan shows dense roofs, the urban waterways and distant
ridges; western Poland shows a low forest canopy and a noticeably angular
water/terrain patch. `horizon-after.jpg` replaces the prototype
`../globe/geometric-horizon.jpg` grey strip with a continuous sky gradient
above the sea and distant coast. The captures are visual checks, not
measurements of seam widths or horizon depression.

The phase 1 worktree's `tools/run_gates.sh --jobs 2` pass reported 10/10,
777 .NET tests, 479 Python tests and unchanged 27 take-off rows, including
Spitfire IX 612 m at tick 5136, `CA807B7A96EA1777`. Logs:
`build/gates/20261205-124842/summary.tsv` (final code), and
`build/gates/20261205-111044/summary.tsv` (earlier pass).

### Placement and route

The headless probe compares ECEF metres before any float conversion. Values
below are max/mean in **mm**. Installed cells are actual manifest neighbours,
sampled at five points per shared edge and each cell's four corners at zero
height. The live terrain probes use the near mesh's real loaded heights, all
15,129 vertices and 492 shared-edge samples per site (nine 1 km chunks at the
same 25 m LOD). These do not measure mixed-LOD stitching or rendered pixel gaps.

| Sample | Normandy exact residual | Normandy gap | Northern Italy exact residual | Northern Italy gap |
| --- | ---: | ---: | ---: | ---: |
| Live near chunks | 39.820 / 14.064 | 11.242 / 7.779 | 42.116 / 15.327 | 29.600 / 18.145 |
| Installed structure cells | 156.798 / 156.765 | 10.555 / 5.624 | 155.864 / 154.829 | 62.581 / 29.890 |
| Sampled bounding edges, 2 km | 156.798 / 78.382 | 10.637 / 5.666 | 155.885 / 77.366 | 63.103 / 30.104 |
| Sampled 8 km blocks | 2508.780 / 1254.109 | 172.557 / 91.601 | 2494.200 / 1238.218 | 1011.764 / 482.552 |
| Sampled 16 km water/forest/OSM scale | 10035.150 / 5016.432 | 702.930 / 371.526 | 9977.023 / 4952.871 | 4058.367 / 1934.975 |
| Sampled 64 km DEM tile scale | 160564.792 / 80262.378 | 12494.020 / 6455.002 | 159653.204 / 79234.426 | 66021.723 / 31501.504 |

The bounding-edge row uses the boundary subset for the residual and the
full regular lattice for the gap, including synthetic neighbours outside
the bounds. The 400 km sample misses exact ECEF by up to **6.272 km**
(Normandy) and **6.241 km** (Northern Italy). A unit spanning the entire 4,000 km
Europe square misses by up to **616.149 km**. The key distinction is error
relative to *unit size* versus error at adjacent edges: even the 2 km unit has
about 0.156 m of corner sagitta error, and its Italian edge gap is centimetres.
Reuse the bundle, not the similarity, at shared edges. Large patches and
continental layers should remain source rasters initially: sample/reproject
each render vertex, then page geodetic tiles only where it buys coverage,
bounded residency or shared sampling. Individually anchored discrete objects
can retain local similarity transforms.

The scripted 4,096-segment great circle follows geodetic lat/lon on WGS84 at
zero ellipsoidal height: **833,937.561 m** vs PROJ inverse geodesic
**833,937.557 m** (+4 mm). True heading **116.50251° → 123.52264°**;
PROJ's ellipsoidal bearings are **116.491573° → 123.533361°**
(arrival from the reported back azimuth plus 180°).
Across **273** render shifts, reconstructing the *same* ECEF point from the
old/new float frames differs by **0.185/0.060 mm** max/mean, below the 10 mm
budget. This validates position conversion, not a full AI flight or streamed
camera replay. A 120 m/s, 240 Hz one-tick tangent step is at most 22.4 nm above
the sampled ellipsoid due to curvature.

### Flight and performance

The flat `tools/run_gates.sh --jobs 2` run passed **10/10** checks: build/import,
773 .NET tests, 473 Python tests, licensing, all aircraft take-off goldens,
mission, formation, strike, gunner and two-client networking. Log:
`build/gates/20261205-101656/summary.tsv`.

| Normandy Spitfire IX | Reported grid progress | Finish tick | Hash | Surface chord |
| --- | ---: | ---: | --- | ---: |
| Flat | 612 m | 5136 | `CA807B7A96EA1777` | — |
| Globe, radial | 593 m | 5026 | `A887872939739B67` | 593.553 m |
| Globe, normal control | 611 m | 5134 | `746B782AB2348978` | 611.928 m |

The radial case finishes 19 m and 110 ticks sooner by the rounded legacy
criterion; changing only the local vertical restores 18 m and 108 ticks. The
geocentric vertical is about 0.19045° from the WGS84 normal at the airfield
latitude, giving about 0.03260 m/s² horizontal gravity relative to an
ellipsoid-level runway. The gear model also uses the local up direction for
contact forces. A frame change therefore changes both gravity and contact,
whereas `k = 1.00000743` accounts for only about 5 mm per 612 m. Calculation:
`python3 -c 'import math; p=math.radians(49.2); f=1/298.257223563; t=p-math.atan((1-f*(2-f))*math.tan(p)); print(math.degrees(t),9.80665*math.sin(t),612/1.00000743)'`.
The radial test re-anchors at every 240 Hz step (5,026 times); the reported
ECEF position reconstruction error rounded to `0.000000 mm`. This is not a
datum or acceleration-error bound. The remaining two-tick normal-control
difference is not isolated further; curved contact and changed ground
coordinate sampling still differ from flat.

| Autopilot route | Frame p50/p95 (ms) | Frame samples | Cell load/commit mean (ms) | Far prewarm mesh (ms) |
| --- | ---: | ---: | ---: | ---: |
| Normandy flat | 6.250 / 6.439 | 1288 | 0.627 / 9.526 | 5.4 |
| Normandy globe | 6.250 / 6.392 | 1289 | 1.390 / 8.825 | 65.3 |
| Milan flat | 6.250 / 16.667 | 1031 | 1.122 / 17.024 | 5.4 |
| Milan globe | 6.250 / 20.833 | 894 | 1.309 / 20.466 | 80.1 |

One run per arm, frame deltas after the first second through the screenshot,
45 completed cell jobs per run. Load includes file read, decode and staging
allocation. Commit is summed main-thread work per job across frame slices,
not a single-frame stall. Far prewarm mesh excludes height sampling but includes
the globe sea mesh; its roughly order-of-magnitude increase is the clear hotspot.
The capped p50, concurrent headless gates and differing unmigrated layers mean
these are smoke measurements, not throughput or release-budget evidence.

### Visual review

Reviewed the downscaled JPEGs in `~/.cache/iron-skies/globe/` at 1000×562.
`normandy-{flat,globe}.jpg` keep the same field grid, towns and coastline in
both views. `milan-{flat,globe}.jpg` keep the dense blocks and distant green
ridges; the lower-left canal is darker/more distinct in flat, consistent with
the unmigrated detailed waterway. Neither pair shows a wholesale imagery
offset or empty structure ring. Pixel inspection cannot rule out millimetre
seams. `normandy-horizon.jpg` is the ordinary capped-range comparison: it
shows the Channel and the projected coast, but a gray distance band remains
above the sea and this is not evidence of a physical sea tangent.
`geometric-horizon.jpg` is the extended 380 km run at spawn 7,945 m AGL
(8,000 m MSL): across the Channel, more of the opposing shore and a wider
ocean surface are visible. The gray sky/backdrop band is still visible, so
the shot is useful for coverage, not a quantitative horizon angle or art
sign-off. The mesher reported 24,064 far-land vertices and a 72.7 ms prewarm
build, with approximately 2.36 MiB of land/sea geometry streams.

## Remaining work

**Change approach, then go:** retain WGS84 and reuse existing inputs. Do not
roll out unit similarities for continuous surfaces or literal central gravity
as production contact. Indicative developer-days, not measured duration:

1. **In progress:** exact render projection, shared near LOD edges, horizon review
   and the uncapped paired baseline are in place. Still required: verify live
   vector topology beyond mapped-water vertices, bound real discrete-object
   extremities, and hit the 2× far-build target.
2. **Implemented on Linux; Windows parity pending:** pin and validate EGM2008,
   align contact, ISA and gravity, verify runway fixtures and rebaseline globe
   takeoffs separately. Compare the per-tick replay stream on Windows.
3. **Raster paging and contact implemented:** keep the geodetic package local
   and reproduce it from the pinned sources. Still open: quiet-machine frame
   budget sign-off, eastern vector bundle generation (including water and
   canopy inputs), and extending data coverage beyond this European catalog.
4. **4–8 days:** use geodetic waypoint IDs at mission/spawn boundaries and an
   ellipsoidal inverse/direct solver for AI; expose true bearings and geodesic
   map distances in HUD/compass, with explicit magnetic declination if needed.

3. **5–10 days:** prototype paged geodetic DEM and imagery with shared edge
   truth, then port tile routing, rivers, forests, OSM, static structures and
   collision. Reuse licensed inputs and preserve repro provenance.
4. **Implemented on Linux:** geodetic navigation, hunt, intercept, strike
   and gunners are enabled on the globe. The robust gunner acceptance check
   uses the first closing pass; assess the cost of large live engagements
   before promotion.
5. **5–10 days:** version ECEF anchored snapshots, replay metadata and telemetry,
   run globe determinism and multiplayer gates and cross-platform performance
   checks. Keep the flat goldens and default until release review.
   and gunners are enabled on the globe. Assess late-encounter gunner
   divergence and the cost of large live engagements before promotion.
5. **Implemented on Linux:** ECEF multiplayer, replay files, geodetic telemetry
   and repeatable multiplayer/replay gates. Cross-platform verification and a
   sustained multi-area capacity test remain release work; keep flat the default.

## Changelog

- 2026-12-08 — `feature/0021-globe-gust-clouds` — Made meteorological wind and
  Dryden gust axes frame-aware in `--globe` via `GlobeWindMapping` (`TrueEnuToFrame`,
  `TrueEnuToGridEnu`) and `GlobeFlight` (`Axes`, `TrueEnuToLocal`,
  `HeightAboveGround`) across player, enemies, bombers, wingmen (`Main.cs`),
  multiplayer client (`MultiplayerMain.cs`), server (`NetworkServer.cs`), and
  airfield windsocks (`Airfield.cs`), with calm/flat byte-identity and zero per-step
  allocations (`AllocationProbe == 0L`; 10/10 `GlobeWindTests` pass). Made
  `Cloudscape` frame-aware in `--globe` using two-tier world-locked tiles (`16 km`
  near / `32 km` far) anchored onto the WGS84 + EGM2008 sky shell and projected into
  `GlobeRender` with smooth circular radial fade in `cloud_billboard.gdshader`,
  rebased on 4 km origin shifts and range changes (verified via matched `1280x720`
  before/after captures at Normandy and Prague in `docs/media/globe/gust-clouds/`).
- 2026-12-08 — `feature/0021-globe-structure-collision` — Made structure obstacle
  queries (`Intersects`, `SegmentHits`, `SegmentHitsBox`, `QueryRadius`, `Prewarm`)
  and `StructureDamageResolver` frame-aware in `--globe` via engine-free
  `FrameProjectedObstacleField` / `IObstacleCoordinateMapper` / `IScaledDestructibleObstacleField`
  and `GlobeObstacleMapping` (`GlobeEcefObstacleMapper`, `GlobeTangentObstacleMapper`,
  `GlobeFlight`), wired across solo (`Main.cs`), multiplayer client (`MultiplayerMain.cs`),
  and server (`NetworkServer.cs`) with conformal scale `1/k` distance adjustment,
  zero per-step allocations, and flat-mode bit-identity preserved.
- 2026-12-06 — geodetic detail ortho (`rgb3600`) — added optional 0.5° half-degree
  Sentinel-2 Global Mosaic (`2024/Q3`, `1800²` JPEG per 0.5° = 3,600 px/deg ≈ 30.9 m
  N–S × 21 m E–W at Odessa) via `tools/build_globe_detail_ortho.py`,
  `GeodeticDetailGrid.cs`, `GeodeticImagery.cs` (2×2 window = 1°×1° = 3600² RGB8,
  51.8 MiB VRAM when resident, absent = off) and `terrain.gdshader` (`geo_detail_tex`
  with 4-bit presence feathering back to `rgb900`). Under `--globe`, `Main.cs` does not
  load `europe-30m-tiles-1944/ortho` (`_patchManager` is null), so this tier brings
  30 m detail directly to geodetic imagery. Prototype built for the Odessa area
  (`29.5–31.5° E, 45.5–47.5° N`, R30 `ukraine-south-1944`): **13 land/coastal cells**
  (of 16), **100.0 % coverage**, **6.73 MiB** (~530 KiB/cell), **65.3 s** at 4 workers
  (5.0 s/cell). Measured rollout plan from the same `S2MSI_L3__MCQ 2024/Q3` source:
  full R30 `ukraine-south-1944` (`28–35° E, 44–47.5° N`) = **74 cells, ~38 MiB, ~6 min**;
  eastern Europe (`24–42° E, 34–64° N`) = **1,941 cells, ~1.00 GiB, ~2.7 h @ 4 workers**;
  entire Europe catalog (`−14–42° E, 32–64° N`) = **4,927 cells, ~2.55 GiB, ~6.8 h @ 4 workers**.
- 2026-12-05 — `1354cf1` — Record the owner decision and prototype gates.
- 2026-12-05 — `0eba82d` — Add WGS84 geodesy, PROJ checks and the headless probe.
- 2026-12-05 — `5290a62` — Add opt-in ECEF rendering and solo flight bridge.
- 2026-12-05 — `eb74508`, `db7820d` — Share polar projection and stitch near-LOD
  edges; reproject mapped water, forest instances, OSM and structures.
- 2026-12-05 — `5e85db8` — Measure wall-clock frame and cell percentiles.
- 2026-12-05 — `0d71875` — Match sky and sea at the globe horizon; review
  the high-altitude pair and three low-altitude scenes.
- 2026-12-05 — `0ebaa42` — Explicitly disable VSync and the FPS cap in profiles.
- 2026-12-05 — `5891297`, `9f909d7` — Record the phase 1 seams, captures,
  flat gates and quiet paired baseline; retain open performance and topology gates.
- 2026-12-05 — `8902f34`, `4349a8e`, `fefe309`, `d662af5` — Attribute Milan
  CPU/GPU time, skip off-ring remeshes, and overlap exact far projection and
  sea submission with height sampling. Record contended pairs and leave quiet
  parity open.
- 2026-12-05 — `e5f2722` — Pin the theatre EGM2008 grid and deterministic geodesy.
- 2026-12-05 — `343d167` — Integrate normal gravity, curved contact and Linux
  tile-crossing replay.
- 2026-12-05 — `31927dc` — Pin the separate globe takeoffs and document Windows parity.
- 2026-12-05 — `d4f3e1b`, `c67ea4f`, `bb86f42` — Build and verify nested
  geographic raster pages, retain the shared projected region index, and page
  globe imagery and render/contact heights across the old east edge.

- 2026-12-05 — `ab3df46` — Add diagnostic-only take-off gap controls and a cumulative factor probe.
- 2026-12-05 — `5e877b6`, `7d3599c` — Add bracketed WGS84 inverse/direct
  geodesics and PROJ tests, including near-antipodal and polar inputs.
- 2026-12-05 — `433a8fc`, `0e64cb6` — Wire geodetic spawns, true-north
  instruments and flight-model formation guidance to the opt-in globe.
- 2026-12-05 — `6e5e5f0` — Verify B-17G Normandy–Milan transit and retain
  separate B-26B formation replay evidence.
- 2026-12-05 — `d6ef721`, `6bc744f` — Enable ECEF solo combat and verify
  short strike and fighter encounters, the long training strike and combat replay.
- 2026-12-05 — `c76cb99`, `347b6ff` — Attribute whole-encounter gunner
  divergence to physical chaotic sensitivity and add a first-pass globe gate.
- 2026-12-05 — `d307edb` — Add globe protocol, authoritative paged contact,
  client prediction/interpolation, server telemetry and the globe net smoke.
- 2026-12-05 — `562e8c0` — Record/play exact ECEF solo flights with datum and
  epoch metadata, emit solo geodetic telemetry and add a file round-trip gate.
- 2026-12-10 — **done**: `--globe` WGS84 terrain, structures, forests, water, weather,
  combat, replay, and multiplayer shipped (further expanded to North Africa in
  [spec 0025](0025-north-africa-theatre.md)).
