# Destructible Buildings with Online Sync — Research & Design

**Status:** research complete; **passed orchestrator review 2026-12-07** — filed in `docs/ROADMAP.md` (M5); owner answered §5 on 2026-12-07 (1,024/cell, bridges later, session-only, bombs and rockets only) — promoted to [spec 0022](../../specs/0022-destructible-buildings.md).
**Orchestrator review notes:** the recommendation (Option A) and the measured numbers stand. The prior-art row on IL-2 / DCS / War Thunder
is **unsourced** (the cited Valve wiki says nothing about those games) — treat it as an assumption, not evidence. Phase 4 must benchmark
`MultiMesh.SetInstanceTransform` vs buffer upload on a dense London cell before committing to either path (the report says so too).
**Updated:** 2026-12-07
**Branch:** `research/destructible-buildings`
**Spec:** [0022](../../specs/0022-destructible-buildings.md)
**Related:** [`docs/architecture/structures.md`](../../architecture/structures.md), [`docs/structures-playbook.md`](../../structures-playbook.md), [`docs/architecture/networking.md`](../../architecture/networking.md), [`docs/multiplayer.md`](../../multiplayer.md), [`docs/damage.md`](../../damage.md), [ADR-0003](../../adr/0003-maps-and-persistence.md), [ADR-0004](../../adr/0004-networking.md), [ADR-0011](../../adr/0011-world-structures.md), [spec 0009](../../specs/0009-world-structures-normandy.md), [spec 0010](../../specs/0010-europe-structures.md), [spec 0021](../../specs/0021-round-earth-world.md).

---

## Executive Recommendation

Adopt **Cell-Versioned Sparse State Replication with Razed-Sector Saturation (Option A)** across single-player and multiplayer:

1. **Identity:** Key damage by **canonical whole-building ID** (`record.Id & ~7UL` for OSM buildings — stripping the 3-bit box-decomposition `part`, with generated church towers kept as `| 7UL`; full 64-bit `record.Id` for `FLAG_PROCEDURAL` fill; existing `0xF000_0000_0000_0000 | crc32(region+slug)` keys for landmarks). Because cross-host and local builds produce identical footprints and object IDs while differing in box-fit choices for ~1 in 300,000 buildings, whole-building IDs are **100% compatible across build hosts** with zero index drift.
2. **State & Per-Area Caps:** Store only non-default buildings in a sparse per-2 km-cell table (default `Intact` = 0 bytes in RAM and on wire). Sync a **1-byte attribute payload** per damaged building (`2-bit DamageStage` Intact/Light/Gutted/Rubble, `2-bit FireState`, `2-bit BreachVariant`, `2-bit Flags`); keep integer HP server-side only. Cap individual tracking at **512 buildings per 2 km cell** (global soft cap 65,536 server-wide, landmarks exempt). When a cell reaches cap under carpet bombing, promote its most-damaged 125 m sub-sector into a **1-bit Razed-Sector flag** inside a fixed 32-byte (`16×16`) cell bitmap, freeing all individual slots inside the levelled block without ever magically repairing ruins.
3. **Network Sync:** Decouple destruction from the 30 Hz aircraft snapshot. Run an **interest-prioritised, cell-revision-acked sync loop at 5–10 Hz** on a dedicated ENet channel (**Channel 2**, MTU-chunked ≤ 1,100 B, app-level revision acks so exited cells cancel immediately without head-of-line blocking). Encode cell deltas/snapshots as **sorted canonical ID delta-varints + 1 B state** (measured **2.14–2.84 B/building** on real London/Paris/Ruhr/Normandy cells — 3.2×–4.2× smaller than raw 64-bit IDs, no zlib needed). Pace each peer to a hard **4 KB/s nominal (8 KB/s burst)** budget: even with all 64 players over an active 1,000-bomber raid, total destruction outbound stays ≤ **256–512 KB/s**, keeping total per-client traffic (~29 KB/s) inside the existing 32 KB/s budget.
4. **Damage & Collision:** Extend engine-free `ObstacleBox` with `BuildingId` and `Archetype`, test falling stores and low-altitude projectiles against `StructureObstacleField`'s existing 32 m spatial grid using `DeterministicMath` OBB distance and data-driven archetype hardness (`data/structures/destruction.json`). Drop obstacle height to eave×0.85 when `Gutted` and **2.2 m** when `Rubble` so aircraft can fly through levelled spires and buildings. In `--globe` mode, convert impact ECEF → UTM 30N once via `GlobeGeodesy`; wire messages carry `(cellX, cellY, buildingId, state)` and are **100% coordinate-frame agnostic**.
5. **Rendering:** Render `Light` damage with **zero extra draw calls** via the already-allocated unused floats in `INSTANCE_CUSTOM.yzw` (`structure.gdshader` soot, blown windows, roof holes). For `Gutted` and `Rubble`, zero the intact instance transform in the cell's roof `MultiMesh` and emit into a lazy per-cell **Damage Overlay `MultiMesh`** using 3 parametric unit kit meshes (`GuttedShell`, `RubbleMound`, `RuinedTower` — +0 draw calls on intact cells, +2–3 on damaged cells). Hide destroyed 8 km **L2 merged blocks** via a lazy **per-block `256×256 R8` spatial damage mask texture** (64 KB VRAM, 0 extra draw calls, 0 runtime mesh re-bakes) sampled in `structure.gdshader` to darken and clip razed patches above 2.5 m, plus L2 church tower hiding and pooled smoke plumes.

---

## 1. Ground Truth from the Current Codebase (Measured 2026-12-07)

All numbers below were measured directly from the **44 installed European structure bundles** under `game/assets/terrain/*/structures/manifest.json` using `~/.cache/iron-skies/agy-destruct/measure_bundles.py` and `measure_details.py`, and cross-checked against `tools/mapgen/build_structures.py`, `structures_common.py`, `structure_fill.py`, `StructureStreamer.cs`, `StructureObstacleField.cs`, `StoreSystem.cs`, `NetworkServer.cs`, and `GlobeNetProtocol.cs`.

### 1.1 Scale of the Installed European Theatre

| Metric | Measured Value | Notes |
| --- | ---: | --- |
| Installed structure regions | **44** | `game/assets/terrain/*/structures/` |
| Total 2 km instance cells (L0/L1) | **919,571** | `c_X_Y.bin`, 4 km² each |
| Total 8 km block cells (L2) | **76,546** | `b_X_Y.bin`, 64 km² each |
| Total instanced box records | **171,710,873** | 99.02% of cell building entries |
| Total extruded footprint meshes | **1,697,580** | 0.98% of cell building entries |
| Total L2 church towers (instanced in blocks) | **243,993** | Carried as `Record`s in `b_X_Y.bin` |
| Total L2 merged prisms | **28,545,597** | Buffered 2D polygon unions (`unary_union`) |
| Total named landmarks | **264** | `landmarks.json`, 40 km far range |
| Regions using P9 procedural fill (`FLAG_PROCEDURAL`) | **9** | 741,923 procedural records (Eastern/SE Europe) |
| Total compressed bundle footprint | **6,850.6 MiB** | Immutable offline products |
| Buildings per 2 km cell (records + meshes) | median **38**, mean **188.6**, p90 **461**, p99 **2,305**, p99.9 **5,580**, max **12,462** | 12,000 record cap + extruded meshes |

### 1.2 Dense City Reference Profiles

| Region (Densest 2 km Cell) | Records | Extruded | Unique Footprints | Records / Footprint | Buildings in 15 / 22 / 42 / 100 m Radius | 6.2 km Ring (L0/L1) | 15 km Ring (MP Aircraft) | Densest 8 km Block Prisms (Recs/Prism) |
| --- | ---: | ---: | ---: | ---: | :---: | --- | --- | --- |
| `normandy-1944` `(0,-3)` | 5,080 | 161 | 3,819 | 1.37 | 0 / 1 / 15 / 136 | 29 cells, 54,697 recs | 175 cells, 141,771 recs | 4,639 prisms (7.4) |
| `rhine-ruhr-1944` `(236,137)` | 8,369 | 58 | 7,393 | 1.14 | 5 / 12 / 27 / 153 | 29 cells, 76,391 recs | 177 cells, 272,349 recs | 7,872 prisms (6.9) |
| `paris-1944` `(94,-12)` | 10,601 | 159 | 8,682 | 1.24 | 1 / 2 / 11 / 89 | 29 cells, 145,152 recs | 177 cells, 603,475 recs | 8,000 prisms (10.1) |
| `england-southeast-1944` `(7,131)` | 12,000 | 29 | 11,637 | 1.03 | 3 / 8 / 35 / 165 | 29 cells, 147,448 recs | 177 cells, 590,154 recs | 8,000 prisms (9.9) |

### 1.3 Relevant Existing Engine Contracts

- **Renderer (`StructureStreamer.cs`):** Loads 2 km cells to `CellLoadRadius = 6,200 m` (dither fade-out 4–6 km), 8 km blocks to `BlockLoadRadius = 22,500 m` (fade-in 4–6 km, fade-out 14–21 km), landmarks to `42,000 m` (`UnloadHysteresis = 1,500 m`). Per-instance `MultiMesh` stride is `FloatsPerInstance = 20`: 12 transform + 4 colour + 4 custom (`buffer[o+16]` = roof height, **`buffer[o+17..19]` are currently zero/unused**). Baked meshes (`Extruded` and `Blocks`) already allocate one raw surface per ≤ 48,000 vertices and patch via `MeshSurfaceUpdateVertexRegion`/`AttributeRegion`; **`UV2.y` is currently unused (`0.0f`)**. Main-thread budget: ≤ 1.5 ms average (gate ≤ 1.8 ms), ≤ 4 ms worst, 0 hitches > 50 ms, ≤ 400 draw calls, ≤ 200 MB RAM / ≤ 256 MB VRAM.
- **Obstacles (`StructureObstacleField.cs`, `StructureObstacles.cs`):** Engine-free `ObstacleIndex` builds a 32 m uniform grid over oriented `ObstacleBox`es per 2 km cell (currently 48-cell LRU) plus a 256 m grid for landmarks. `ObstacleBox` does not currently store `BuildingId` or `Archetype`, and structure obstacles are not yet enabled in `--globe` MP (`docs/architecture/networking.md` §10).
- **Combat (`StoreSystem.cs`, `WeaponSystem.cs`, `stores.json`):** Bombs range from `sc-50` (25 kg HE, 11 m radius) through `an-m64-500` (68 kg, 15 m), `uk-mc-1000` (204 kg, 22 m) to `uk-hc-4000` "Cookie" (1,360 kg, 42 m); rockets `rp3-60` (12 kg, 8.5 m) and `hvar-5in` (3.4 kg, 5.6 m). Fixed guns deal 3–4 damage/round (7.7 mm / 12.7 mm) and 8–10 damage/round (20 mm cannon). `StoreSystem.Step` currently tests `ground.HeightAt` / `frame.TryGroundContact` only, not `IObstacleField`.
- **Networking (`NetworkServer.cs`, `NetProtocol.cs`, `GlobeNetProtocol.cs`):** Authoritative ENet over Godot `SceneMultiplayer`, 240 Hz sim, 30 Hz snapshots, up to 64 players, 15 km aircraft relevance. Channel 0 = Reliable (Auth/Join/Welcome/Weather/GunnerFire), Channel 1 = Unreliable (Inputs/Snapshots/SnapshotDelta). Message types `1..17` are allocated (`18+` free). Measured 64-client baseline: ~1.6 MB/s server outbound (~25 KB/s per client), ~6.0 ms server tick, target ≤ 32 KB/s per client.

---

## 2. Architecture Options Compared

We evaluate three full-stack network/state architectures against Iron Skies' constraints (173 M buildings, 64 players, ≤ 32 KB/s per client, cross-host vs local build tolerance, late-join / area-load, flat + `--globe` parity, GTX 1060 60 FPS):

| Dimension | Option A: Cell-Versioned Sparse State Sync + Razed-Sector Saturation *(Recommended)* | Option B: Deterministic Event-Log Replay (Detonation Broadcast) | Option C: Piggybacked 30 Hz `NetSnapshot` Delta Extension |
| --- | --- | --- | --- |
| **What crosses the wire** | Sparse `(cellX, cellY, rev, delta-varint buildingIds + 1 B state, 32 B razed mask)` on dedicated Channel 2 | `(detonationPos, radius, explosiveKg, tick)` events (~24 B each) + cannon hits | Changed `(cellKey, buildingId, state)` appended to existing 30 Hz `SnapshotDelta` on Channel 1 |
| **Authority & Anti-Cheat** | Strictly server-authoritative; client never computes building HP or blast fallout | Shared deterministic logic; client must evaluate blast + cannon locally | Strictly server-authoritative |
| **Cross-Host / Rebuild Tolerance (~1 in 300k fit diffs)** | **Exact.** Keyed by canonical `buildingId` (`record.Id & ~7`); unknown IDs safely ignored | **Fragile.** A 1-in-300k box/extrusion difference near a blast edge can permanently diverge client vs server state | **Exact** (if keyed by `buildingId`) |
| **Live Bandwidth (1,000-bomber peak: 100 bombs/s, 1,000 bldgs/s)** | ~3.5 KB/s per nearby client (hard-capped at 4–8 KB/s via token bucket) | ~2.4 KB/s for bombs alone (higher if cannon strafing hits buildings) | ~3.5 KB/s bursty, **pushes 30 Hz aircraft packets past 1,200 B MTU** → IP/ENet fragmentation & flight jitter |
| **Late-Join & Area-Load (entering a city bombed 1 hr ago)** | **Fast & O(damaged buildings).** Stream sparse state + 32 B razed mask (~1.5 KB/cell at cap; 0 B for intact cells) | **Poor.** Must store and stream *every* historical bomb/rocket/cannon event in that region and replay them on client load (CPU hitches + unbounded log) | **Still requires a separate bulk channel.** Snapshot history is only 90 ticks (3 s), so area-load cannot use snapshot baselines |
| **Delay Tolerance & Interest Priority** | Native 5–10 Hz scheduler with distance/lookahead/altitude priority; exited cells cancel immediately | Events must be delivered reliably in order for every entered cell | Locked to 30 Hz; wastes framing overhead on state that tolerates 0.2–1.0 s delay |
| **Carpet-Bomb Scaling (10,000 destroyed buildings in 1 cell)** | **O(1) bounded.** Razed-sector 32 B bitmap absorbs saturated blocks; memory and wire size never explode | Unbounded event history per cell unless compacted into Option A's state snapshot anyway | Unbounded unless capped; breaks 30 Hz MTU |
| **Globe (`--globe`) Compatibility** | **Frame-agnostic** (wire uses `(cellX, cellY, buildingId)`, zero positions) | Needs ECEF/UTM coordinate framing + identical datum height sampling on both sides | Frame-agnostic if keyed by cell+ID, but bloats `GlobeNetProtocol` envelope |
| **Implementation Complexity** | Medium (clean separation: `WorldDestructionState` + `DestructionSyncChannel` + `StructureStreamer` overlay) | Low for live-only demos; **High** once late-join compaction, cannon hits, and desync recovery are added | Medium-High (tangles bulk world state with latency-critical 30 Hz aircraft delta codec) |

### Why Option A Wins (and Where Option B Helps)

Option B looks tempting for live bombing because a single 24-byte detonation packet destroys 10–35 buildings, **but it breaks down on the two exact requirements that matter most in a persistent flight sim**: (1) late-join / flying into an area bombed 30 minutes earlier (replaying thousands of historical explosions causes client CPU stalls and forces you to build a compacted state snapshot anyway — which *is* Option A), and (2) remote-host / minor bundle drift (any OBB difference causes permanent state divergence). Option C couples bulk world mutations to the latency-sensitive 30 Hz aircraft delta stream and violates the 1,200 B MTU budget.

**Hybrid visual polish:** Pair Option A's authoritative state sync with lightweight **unreliable cosmetic `Detonation` events** (24 B on Channel 1/unreliable, within 15 km) so nearby players immediately see the bomb flash, debris fountain, and sound at impact while the authoritative building state transition arrives 50–200 ms later on Channel 2 — matching the existing `TypeGunnerFire` precedent (`docs/multiplayer.md`).

---

## 3. Detailed Design Answers (All Six Questions)

### 3.1 Identity & Bundle Compatibility

#### How IDs work today
Inspection of `tools/mapgen/build_structures.py`, `structure_fill.py`, and `landmarks.py` reveals three distinct 64-bit ID families:

| Structure Kind | Current `Id` in Bundle | Stable Across Cross-Host vs Local? | Collision Risk / Issue |
| --- | --- | :---: | --- |
| **OSM generic building** (instanced box or extruded mesh, 99.6% of all buildings) | `record.Id = ((osm_area_id << 3 \| ring) << 3) \| part` (`part` 0..2); `mesh.Id = fp_id << 3`. Measured `fp_id` width: **25–35 bits** (`bit 63 == 0`). | **`fp_id` = YES (100%).** `part` = NO (~1 in 300k switch between 1/2/3-box or extruded). | Stripping `part` gives 100% cross-host stability. |
| **Generated church tower** (`church_tower` in cells & L2 blocks) | `(fp_id << 3) \| 7` (`bit 63 == 0`, low 3 bits = `7`) | **YES** (generated deterministically from `main_box`, independent of multi-box split). | Keeping `\| 7` allows church tower to fall or survive independently of the nave. |
| **P9 Procedural fill** (`FLAG_PROCEDURAL`, 9 regions, 742k records) | `(1 << 63) \| (slot >> 1)` where `slot = mix64(...)` (`bit 63 == 1`). Always single-box. | **YES** (deterministic from street graph & seed; single box). | **Subtle bug found in code:** `slot >> 1` has random bits 62..60, so 1 in 8 procedural IDs starts with top nibble `0xF` (same nibble as `LANDMARK_KEY_BASE = 0xF000_0000_0000_0000`, though bits 59..32 are non-zero). |
| **Named Landmarks** (264 across Europe, `landmarks.json`) | `0xF000_0000_0000_0000 \| crc32(region + slug)` | **YES** (slug-based, independent of OSM IDs). | Stored in `landmarks.json`, never in `c_X_Y.bin` records — sync in a separate small landmark table so namespace never collides with procedural fill. |

#### Recommended Canonical `BuildingKey`
Define a pure C# helper `StructureIdentity.CanonicalId(ulong rawId, byte flags)`:
- If `(flags & FlagProcedural) != 0`: return `rawId` (bit 63 = 1; always 1 box).
- Else if `(rawId & 7UL) == 7UL`: return `rawId` (generated church tower, addressable independently of nave so spires can survive or shear off cleanly).
- Else: return `rawId & ~7UL` (canonical whole-building ID covering all 1..3 box parts AND extruded fallback identically!).

**Why whole-building identity beats per-part or index identity:**
- **Eliminates cross-host mismatch:** Even if a remote build host decomposes a footprint into 2 boxes and the local host decomposes it into 1 extruded mesh, both map every part of that building to the **exact same `CanonicalId`** (`fp_id << 3`).
- **Eliminates index shift on rebuilds:** Adding a landmark (`replace_generic`), adjusting a density cap, or rebuilding a single 64 km tile never shifts the IDs of surviving buildings.
- **Better visuals & gameplay:** An L-shaped house (2 boxes) damaged by a 500 lb bomb transitions coherently as one building instead of half a house floating cleanly beside rubble.

#### Wire Compactness (Measured on Real Bundles)
A cell update never sends cell coordinates per building — it sends `(cellX i32, cellY i32)` once in the packet header, then splits the cell's damaged entries into two sorted lists:
1. **OSM buildings (`bit 63 == 0`):** Shift right by 3 (`fp_id`, or keep tower bit with `(fp_id << 1) | isTower` — still 26–36 bits!), sort ascending, and encode **unsigned LEB128 varint deltas** (`id[i] - id[i-1]`) followed by `1 B state`. Because OSM buildings in the same neighbourhood share nearby way IDs (measured median delta = 16–48 in London/Paris), real wire cost is:

| Damaged Buildings in 1 Cell (Spatial Cluster) | Raw 64-bit (`9 B/b`) | Sorted Delta-Varint (No zlib) | Delta-Varint + zlib |
| --- | ---: | ---: | ---: |
| 10 buildings (1–2 bombs, London / Paris / Ruhr) | 90 B | **30–40 B** (3.0–4.0 B/b) | 39–51 B *(worse)* |
| 50 buildings (bomber stick, London / Paris / Ruhr) | 450 B | **124–165 B** (2.5–3.3 B/b) | 135–176 B *(worse)* |
| 200 buildings (heavy raid cell, London / Paris / Ruhr) | 1,800 B | **444–592 B** (2.2–3.0 B/b) | 428–577 B (−3%) |
| 512 buildings (cell cap, London / Paris / Ruhr) | 4,608 B | **1,098–1,451 B** (2.1–2.8 B/b) | 890–1,290 B (−12–19%) |
| 1,024 buildings (2× cap, London / Paris / Ruhr) | 9,216 B | **2,228–2,803 B** (2.2–2.7 B/b) | 1,731–2,371 B (−15–22%) |

2. **Procedural fill (`bit 63 == 1`):** Encoded in a separate sub-section of the same packet (raw 8 B ID + 1 B state = 9 B/b, or delta-varint if sorted; only 9 Eastern/SE regions contain procedural fill, and most cells are mixed or sparse).
3. **Skip zlib on live deltas; optional zlib only for full-cell snapshots > 512 B** (saving ~15% at negligible decode cost, or omit zlib entirely for maximum simplicity and zero allocation!).

#### Compatibility Handshake & Bundle Drift Policy
- **Protocol version:** Add a 1-byte `DestructionProtocolVersion` (starting at `1`) in a reliable `TypeStructureCompat` message sent right after `Welcome` (same pattern as `TypeWeather` / `GlobeNetProtocol.Version`, keeping all legacy message types `1..17` byte-identical). Hard-reject only on wire protocol mismatch.
- **Data compatibility digest:** Compute a lightweight 64-bit **Source Pin Fingerprint** from each installed region's `structures.lock.json` PBF SHA-256 + `era` hash + `landmarks.json` key list — **explicitly NOT the binary cell file digest**, so cross-host and local builds produce the **exact same fingerprint**.
- **Graceful degradation on minor bundle drift:** If a client has a slightly older/newer PBF pin for a region (fingerprint differs), log a one-line warning on join instead of kicking:
  - Unknown `CanonicalId` in a cell delta → silently ignored (no crash, no desync of other buildings).
  - Razed-Sector bitmap (spatial 125 m grid) → **still works 100% even across completely different OSM PBF snapshots** because it is addressed by cell-local `(sx, sy)` coordinates!

---

### 3.2 State Model, Per-Area Caps & Persistence

#### Per-Building State Representation
Only non-default buildings exist in memory. Default state (`Intact`) is implicit (0 B).

- **Synced wire payload — 1 byte (`BuildingDamageFlags`) per non-default building:**
  - `bits 0..1` — **`DamageStage`** (4 visual states):
    - `0 = Intact` (never stored; sent only if explicitly reset/repaired)
    - `1 = Light` (60–90% HP: scorched walls/roof, broken windows, full collision height)
    - `2 = Gutted` (15–60% HP: roof collapsed, jagged standing walls, dark interior, collision height `eave × 0.85`)
    - `3 = Rubble` (0–15% HP: collapsed into 1.5–2.5 m rubble mound + ground scorch, collision height `2.2 m`)
  - `bits 2..3` — **`FireState`**:
    - `0 = None`, `1 = Smouldering` (grey wispy smoke), `2 = ActiveFire` (glow + black rising plume), `3 = BurnedOut` (charred, no particles)
  - `bits 4..5` — **`BreachVariant`** (0..3): deterministic wall-collapse / breach quadrant derived from impact direction (north/east/south/west side blown out).
  - `bits 6..7` — **Reserved** (future: `bit 6 = BridgeSpanBroken`, `bit 7 = CraterPresent`).
- **Server-only state (not synced, ~40 B/entry in `Dictionary<ulong, ServerBuildingState>`):**
  - `ushort Hp` (integer fixed-point HP, e.g. 0..65,535 — strictly deterministic, zero float drift)
  - `byte WireState` (the 1-byte `BuildingDamageFlags` above)
  - `uint LastChangedRev` (the cell's monotonic revision when `WireState` last transitioned)
  - `uint FireStartTick` (server tick when fire ignited; deterministic burn-down: `ActiveFire` for 180 s → `Smouldering` for 300 s → `BurnedOut`, so fire transitions are predictable and rate-limited!)
- **Key rule:** HP loss that does **not** change `WireState` (e.g., 20 rounds of 7.7 mm MG fire dropping a brick townhouse from 100% to 92% HP) **does not increment the cell revision and sends 0 bytes over the network**.

#### Per-Area Caps & Saturation Policy ("Limits per Area")
Let's enforce explicit, bounded caps per 2 km cell (4 km²), per 8 km block, and server-wide:

| Cap | Recommended Limit | Rationale |
| --- | ---: | --- |
| Individual tracked buildings per 2 km cell | **512** (configurable up to 1,024) | Fits in **1,100–1,450 B** delta-varint (1–2 UDP packets); covers 100% of buildings in 92% of European cells (p90 = 461), and 4.4–13% of densest city cells before sector promotion kicks in. |
| Razed-Sector bitmap per 2 km cell | **16 × 16 = 256 bits (32 B)** (each bit = 125 × 125 m city block) | Fixed 32 B overhead per damaged cell; absorbs 100% carpet bombing of London/Ruhr/Paris with O(1) memory and O(1) wire size. |
| Active fire/smoke emitters per 2 km cell | **24** (pooled GPU/billboard plumes; adjacent fires merge into block plumes) | Keeps fragment overdraw & particle CPU cost flat even during a firestorm. |
| Server-wide individual tracked buildings | **65,536** (~2.5 MiB RAM) | Across 44 regions, prevents unbounded memory growth on 24/7 persistent servers; global saturation promotes the oldest/densest bombed cells' sectors to razed bits first, or evicts `Light`-only scorch far from all players. |
| Landmarks (global) | **Uncapped (all 264)** | Only 264 landmarks exist across Europe (~10 KB RAM, < 1 KB full sync). Never evicted or merged into razed sectors. |

**Comparison of What Happens at the Per-Cell Cap (512 buildings):**
1. **Razed-Sector Promotion *(Recommended)*:** Each 2 km cell has a 16×16 grid of 125 m sub-sectors (`32 B` bitmap). When a cell hits 512 individual entries, pick the sub-sector with the most `Rubble`+`Gutted` entries (or any sub-sector with ≥ 60% of its buildings destroyed), set its bit in `RazedMask`, and **delete all individual entries whose centroids fall inside that 125 m sub-sector** (typically freeing 20–80 slots in one step!). Every generic building in a razed sub-sector renders deterministically as `Rubble` (or `Gutted` for 15% of buildings hashed by `id`, giving a realistic jagged WWII bomb-field look rather than a flat parking lot!) and lowers its collision box to 2.2 m.
   - *Pros:* Cities can be 100% flattened; zero buildings ever magically un-collapse; strictly O(1) bounded memory & wire size; directly feeds the L2 8 km block damage mask!
   - *Cons:* Inside a promoted 125 m block, surviving undamaged houses on the edge also collapse to rubble/gutted at promotion time (visually natural during heavy area bombing — blast/firestorm finishes the block). Using a **32×32 = 62.5 m grid (128 B/cell)** makes promotion granularity half a street block at only +96 B per damaged cell — worth considering as a tuning knob!
2. **Freeze at Cap:** Stop applying new damage once a cell has 512 damaged buildings. *Rejected:* Players dropping bombs on intact buildings in an active city see zero effect.
3. **LRU Repair (oldest returns to Intact):** *Rejected:* Ruins immersion when levelled targets pop back up behind a bomber stream.
4. **Drop `Light` Scorch First (before Razed-Sector Promotion):** **Combine with (1)!** If a cell hits 512 entries and no sub-sector is heavily destroyed (e.g., scattered cannon strafing across the whole 2 km cell), first evict oldest `Light`-only entries (pure cosmetic scorch) before falling back to razed-sector promotion.

#### Persistence & Single-Player
- **Single-player:** Instantiates the exact same engine-free `WorldDestructionState` inside `Main.cs` (zero network overhead). Every bomb/rocket/cannon hit updates `WorldDestructionState` deterministically on the 240 Hz step; `StructureStreamer` subscribes to `CellChanged` events and updates visuals within its 1.5 ms frame budget.
- **Session vs Persistent Server (ADR-0003):**
  - Default skirmish / mission: in-memory per session, reset on mission restart (`ResetFlight` / server map reload).
  - Persistent campaign / dedicated server (Phase 5 / ADR-0003): append-only SQLite WAL journal table `destruction_journal(seq INTEGER PRIMARY KEY, cell_x INT, cell_y INT, building_id INT, wire_state INT, tick INT)` + periodic compacted per-cell snapshot blobs (`cell_x, cell_y, rev, razed_mask BLOB, entries BLOB`). At 65,536 damaged buildings, a full persistent theatre checkpoint is **~250 KB** on disk and reloads in < 10 ms.
- **Replays (`ISRP`):** Solo replays feed identical inputs to the deterministic `StoreSystem`/`WeaponSystem`, so building damage reproduces automatically with zero extra bytes in `ISRP`! (Recording a rolling `WorldDestructionState` hash in `--strike-test` / replay verification proves determinism.)

---

### 3.3 Network Sync, Interest Management & Worst-Case Bandwidth

#### Channel Separation & Protocol Framing
Iron Skies currently uses two ENet channels over `SceneMultiplayer` (`NetworkServer.cs`):
- **Channel 0 (`Reliable`):** Auth, Join, Welcome, Weather, GunnerFire.
- **Channel 1 (`Unreliable`):** 30 Hz `Input` / `Snapshot` / `SnapshotDelta` / `GlobeNetProtocol`.
- **Proposed Channel 2 (`Unreliable` with app-level revision acks, OR small MTU-capped `Reliable` chunks):**
  - **Recommendation: Unreliable Channel 2 with explicit app-level cell-revision acks** (following Glenn Fiedler's [Reliability and Congestion Avoidance over UDP](https://gafferongames.com/post/reliability_and_congestion_avoidance_over_udp/) principle and avoiding ENet's reliable-queue buildup / head-of-line blocking when a peer exits a cell).
  - How it works:
    - Each packet on Channel 2 is strictly **≤ 1,100 bytes** (safely below the 1,200 B MTU so ENet **never** fragments it!).
    - Server sends either:
      - `TypeStructCellDelta` (type **18**): `(cellX i32, cellY i32, fromRev u32, toRev u32, flags u8, [razedMask 32 B if changed], delta-varint entries...)` — applies cleanly only if client's local cell rev == `fromRev` (or idempotent state overwrite if `fromRev <= clientRev < toRev`).
      - `TypeStructCellFull` (type **19**): chunked `(cellX i32, cellY i32, toRev u32, chunkIdx u8, chunkCount u8, razedMask 32 B [chunk 0], delta-varint slice...)` — sent on first area entry, late join, or when `peer.AckedRev` fell behind the cell's 64-entry delta ring.
      - `TypeStructBlockSummary` (type **20**): compact 8 km L2 damage summary for cells in the **8–24 km** ring (one 64-byte coarse 8×8 or 16×16 damage intensity grid per damaged 8 km block + destroyed church tower IDs) — lets players see bombed cities and ruined silhouettes 20 km away before L0/L1 cells ever stream in!
      - `TypeStructLandmarks` (type **21**): compact list of damaged landmarks within 42 km (or globally — max 264 entries; typically < 50 B!).
      - `TypeStructAck` (type **22**, client → server, unreliable, sent at 5 Hz or piggybacked when acks exist): list of `(cellX, cellY, ackedRev)` / `(blockX, blockY, ackedRev)` / `(landmarkRev)` pairs that the client has applied (12 B/entry; typically 1–8 entries = 12–96 B).
      - `TypeStructDetonation` (type **23**, server → client, unreliable on Channel 1/2): `(pos, radius, explosiveKg)` — cosmetic flash/debris/sound only (24 B, within 15 km), never mutates authoritative building state!
  - **Zero head-of-line blocking & instant cancellation:** If a fast jet (Me 262 at 240 m/s) zips past a bombed town and leaves its 8 km interest ring before a chunk is acked, the server simply drops that cell from the peer's active sync set on the next 5–10 Hz tick — zero wasted retransmissions!

#### Interest Management & Priority Scheduler
Matches and extends Iron Skies' existing radii (`StructureStreamer.cs` + `NetworkServer.cs`):

| Ring | Radius from Peer Aircraft | What Syncs | Target Latency | Priority Weight |
| --- | :---: | --- | :---: | :---: |
| **Tier 0 — Immediate / Combat** | **0–3 km** | 2 km cell deltas/full + cosmetic detonations | **≤ 150–250 ms** (10 Hz pass) | **4.0×** (plus +1.5× if ahead of velocity vector, +1.0× if AGL < 1,500 m) |
| **Tier 1 — L0/L1 Prefetch** | **3–8 km** (`CellLoadRadius 6.2 km` + 1.8 km lead) | 2 km cell deltas/full (on area load & live) | **≤ 0.5–2.0 s** (5 Hz pass) | **1.5×** (weighted higher in forward 90° cone of flight path) |
| **Tier 2 — L2 Far Blocks** | **8–24 km** (`BlockLoadRadius 22.5 km` + 1.5 km lead) | 8 km L2 block damage summaries + L2 church towers | **≤ 2–5 s** (2 Hz pass) | **0.5×** |
| **Tier 3 — Landmarks** | **0–42 km** (`LandmarkFarRange`) | Named landmark state transitions (264 max in Europe) | **≤ 500 ms** | **3.0×** (navigation & mission targets!) |
| **Beyond 42 km** | **> 42 km** | **Nothing synced (0 B/s)** | Synced on next area load | 0 |

**Altitude & visibility scaling:**
- At **> 3,000 m AGL**, individual L0/L1 houses subtend < 2 pixels (`structure.gdshader` compresses vertical LOD distance `0.35·dy`, so the 4–6 km handover ring shrinks slowly). Lowering Tier 1 priority weight by 0.5× above 3,000 m AGL lets low-level fighter-bombers and attackers get immediate updates first when sharing server upload bandwidth.
- **Velocity lookahead:** Offset the interest centre by `+v · 10 s` (clamped to 2 km) so a 150–240 m/s aircraft prefetches damaged cells ahead of its nose ~50 seconds before flying overhead, and stops prioritizing cells retreating behind its tail.
- **Per-peer residency mirror (following spec 0021's per-peer pattern):** Server tracks up to **96 known cells** and **48 known L2 blocks** per peer (`Dictionary<long, uint> AckedCellRev`). When a cell exits `8 km + 2 km hysteresis = 10 km`, server evicts it from `peer.AckedCellRev` (and client evicts its render cell at `6.2 km + 1.5 km = 7.7 km`). Re-entering the cell later naturally triggers a fresh `TypeStructCellFull` area-load sync — matching the owner's *"another sync comes with the next area load"*.

#### Bandwidth, CPU & Memory Estimates (Assumptions Shown Explicitly)

**Assumptions:**
- Wire cost from real dense-cell measurements (§3.1): **3.5 B/building** for live small deltas (10–50 bldgs), **2.5 B/building** for dense cell snapshots (200–512 bldgs), plus ~20 B packet header.
- Per-client destruction token bucket: **4 KB/s nominal**, **8 KB/s burst** (4 KB bucket burst credit).
- Existing 64-client aircraft baseline (`docs/multiplayer.md`): **~25 KB/s per client** (**1.6 MB/s** server outbound, **6.0 ms/tick** avg). Target total per-client downstream: **≤ 32 KB/s**.
- Blast impact rate: in dense London/Ruhr, one 500 lb bomb (`R = 15 m`, outer scorch `30 m`) changes ~5–12 buildings; one 4,000 lb Cookie (`R = 42 m`) changes ~30–60 buildings.

| Scenario | Building State Transitions / s | Unthrottled / Nearby Client | Paced (4 KB/s cap) / Client | Server Outbound (All 64 Clients in Zone — Extreme Worst Case) | Visual Catch-Up Delay |
| --- | ---: | ---: | ---: | ---: | --- |
| **Quiet patrol / dogfight** | 0 | 0 B/s | 0 B/s | 0 KB/s | 0 ms |
| **4× P-47 strike** (8×500 lb over 10 s) | 8 / s | 0.04 KB/s | 0.04 KB/s | 2.6 KB/s | < 150 ms |
| **18× B-26 squadron raid** (72×500 lb over 20 s) | 36 / s | 0.14 KB/s | 0.14 KB/s | 9.0 KB/s | < 150 ms |
| **Historical 1,000-bomber stream** (10,000 bombs / 90 min) | 18.5 / s | 0.07 KB/s | 0.07 KB/s | 4.5 KB/s | < 150 ms |
| **Compressed 1,000-bomber 15-min wave** (10,000 bombs / 900 s) | 111 / s | 0.41 KB/s | 0.41 KB/s | 26.2 KB/s | < 200 ms |
| **Extreme simultaneous carpet-bomb peak** (100 bombs/s all inside 1 city!) | **1,000 / s** | **3.42 KB/s** | **3.42 KB/s** | **219 KB/s** (0.21 MB/s) | **< 250 ms** (fits inside 4 KB/s!) |
| **Area-load: flying into 6 capped cells** (3,072 bldgs + masks = ~12 KB) | — | 12 KB burst | **4–8 KB/s** | — | **1.5–3.0 s** (aircraft enters 8 km ring 53 s before overhead!) |
| **Late-join directly over completely levelled London** (29 cells @ cap = ~44 KB + 2 KB L2) | — | 46 KB burst | **4–8 KB/s** | — | L2 skyline in **0.3 s**; 4 closest cells (0–2 km) in **1.0–1.5 s**; full 6.2 km ring in **5.5–11 s** |

**CPU & Memory Summary:**

| Resource | Estimate | Existing Budget / Headroom |
| --- | --- | --- |
| **Server RAM — destruction state** (65,536 tracked bldgs × 40 B + 4,096 dirty cells × 96 B) | **~2.9 MiB** | Negligible |
| **Server RAM — per-peer ack state** (64 peers × 144 cell/block revs × 24 B) | **~220 KiB** | Negligible |
| **Server RAM — `StructureObstacleField` LRU** (raise from 48 → 256 cells for 64 spread peers) | **~5–30 MiB** typical (≤ 230 MiB worst-case 256 all-London cells) | Much smaller than spec 0021's 45.8 MiB/peer DEM cache |
| **Server CPU — blast & cannon resolution** (100 bombs/s + 320 low-alt cannon hits/s on 32 m grid) | **~0.03 ms / 30 Hz tick** (~27–110 OBB checks/bomb) | Existing 64-client tick = 6.0 ms (**+0.5%**) |
| **Server CPU — sync scheduler & delta-varint encode** (64 peers @ 5–10 Hz, caching encoded cell chunks across peers at same `(fromRev, toRev)`) | **~0.15–0.40 ms / 30 Hz tick** | Well within 33.3 ms tick window |
| **Client RAM — resident building→slot index** (London 6.2 km ring: 147,448 recs × 16 B; Normandy: 54,697 × 16 B) | **2.25 MiB** (London) / **0.83 MiB** (Normandy) | Existing structure RAM budget: **200 MiB** |
| **Client VRAM — damage overlay MultiMeshes + L2 block masks** (20 damaged 2 km cells × 512 × 80 B + 8 damaged 8 km blocks × 64 KiB) | **~1.3 MiB** | Existing structure VRAM budget: **256 MiB** |
| **Client draw calls** (intact cell: +0; damaged 2 km cell: +2–3 `MultiMeshInstance3D`; damaged 8 km block: +0) | **+0 to +30** in a bombed city | Existing draw-call budget: **≤ 400** (headroom ~100+) |
| **Client main-thread mutation cost** (applying 50 building state changes/frame via `SetInstanceTransform` + overlay buffer update) | **≤ 0.25 ms / frame** (budget-sliced inside `StructureStreamer`) | Existing streaming budget: **≤ 1.5 ms avg, ≤ 4 ms worst** |

#### Interaction with Existing 30 Hz Snapshots & Anti-Cheat
- **Zero interference with 30 Hz snapshots:** Aircraft `Snapshot`/`SnapshotDelta` (types `3, 4, 9, 10, 16`) and their 90-tick `LastAckTick` history remain **byte-identical**.
- **Anti-cheat:** Clients send ONLY controls (`InputTrim` with `Fire`, `Release`, `Jettison`) and `TypeStructAck` (which cells they have synced). Clients **cannot** report building damage or request state changes. `TypeStructAck` is validated against the peer's current interest set and rate-limited (max 20/s) so a malicious client cannot trigger amplification by requesting arbitrary cells across Europe!

---

### 3.4 Damage Resolution & Collision Changes

#### Weapon-to-Building Damage Model (Engine-Free, Deterministic)
All resolution runs in `src/IronSkies.FlightModel/World/` using `DeterministicMath` and `double` / integer fixed-point HP (zero allocations during `Step`, zero Godot dependencies).

1. **Direct Impact Detection (`StoreSystem` & `WeaponSystem`):**
   - `StoreSystem.Step` tests `IObstacleField.SegmentHits(prevPos, pos, out double t, out ulong hitBuildingId)` alongside ground contact. A bomb hitting a roof/wall detonates at the contact point (or, for delayed-fuze AP/SAP bombs in future, stops at the building and detonates after `FuzeDelaySeconds`).
   - `WeaponSystem.Step` (and `GunnerSystem`) skips structure obstacle tests in O(1) whenever `pos.Z > cell.MaxTopZ` (so high-altitude dogfights pay **zero CPU**). Below `MaxTopZ`, tests `SegmentHits` and terminates the round on hit, applying scaled direct damage.
2. **Blast Radius vs Oriented Footprint (OBB Distance):**
   - At detonation `(east, north, z)` with `explosiveKg` and `R = damageRadiusM`:
     - Query `ObstacleIndex` buckets overlapping `[east - 2R, east + 2R] × [north - 2R, north + 2R]`.
     - For each unique `BuildingId` (taking the closest box if a building has 2–3 parts), compute shortest 3D distance `d` from detonation point to the oriented box (NOT box centre — critical for 80–200 m industrial halls and cathedrals!).
     - Piecewise falloff (Hopkinson-Cranz inspired, deterministic):
       - Inside `d ≤ R` (demolition core): `blast = maxDamage × (1.0 - 0.65 × (d / R))`
       - Outer `R < d ≤ 2R` (blast/scorch ring): `blast = maxDamage × 0.35 × (1.0 - (d - R) / R)`
       - `d > 2R`: `0`.
     - `maxDamage = explosiveKg × 12.0` (matching existing `StoreSystem.DamagePerKgExplosive = 12.0`!).
3. **Data-Driven Archetype Hardness (`game/assets/structures/destruction.json`):**
   - No magic constants in code (repo rule: *data, not code*). Every archetype specifies `maxHp`, `cannonMultiplier`, `fireChance` (deterministic hash threshold), and `rubbleHeightM`:

| Archetype Group | `MaxHp` | `CannonMult` (20 mm / MG) | 500 lb GP (`an-m64-500`, 816 max dmg) | 1,000 lb MC (`uk-mc-1000`, 2,448) | 4,000 lb Cookie (`uk-hc-4000`, 16,320) |
| --- | ---: | ---: | --- | --- | --- |
| `shed`, `barn`, `hangar`, `windmill` | 300 | 1.0× (20 mm) / 0.25× (MG) | Direct/15 m → **Rubble**; 25 m → **Gutted** | Wide **Rubble** | Entire farmstead **Rubble** |
| `house`, `farmhouse` | 600 | 0.4× (20 mm) / 0.05× (MG) | Direct/10 m → **Rubble**; 15 m → **Gutted**; 25 m → **Light** | 18 m → **Rubble** | 38 m → **Rubble** |
| `townhouse`, `apartment`, `station` | 1,000 | 0.25× (20 mm) / 0.0× (MG) | Direct → **Gutted/Rubble** (2 bombs → **Rubble**) | Direct/12 m → **Rubble** | 32 m → **Rubble** |
| `industrial`, `works`, `chimney`, `water_tower` | 1,800 | 0.15× (20 mm) / 0.0× (MG) | Direct → **Light/Gutted** (2–3 bombs → **Rubble**) | Direct → **Rubble** | 25 m → **Rubble** |
| `church`, `chapel`, `church_tower`, `manor`, `chateau`, `lighthouse`, `belfry` | 2,400 | 0.1× (20 mm) / 0.0× (MG) | Direct → **Light/Gutted** | Direct → **Gutted/Rubble** | Direct/20 m → **Rubble** |
| `cathedral`, `abbey`, `castle`, `bridge_*` | 4,500 | 0.0× | Multiple direct hits required | 2 direct hits → **Rubble** | Direct → **Rubble** |
| `fort`, `pen` (U-boat pen), `dam` | 15,000–30,000 | 0.0× | Scorch only (`Light`) | Heavy hits needed | Multiple Cookies / Tallboy-class required |

#### Collision Changes ("Can You Fly Through a Ruin?")
- **Yes — and deterministically!**
- Extend `ObstacleBox` (56 B → 72 B) with `ulong BuildingId`, `double EaveZ`, `byte Archetype`.
- `StructureObstacleField` holds an optional `IBuildingDamageReader?` (implemented directly by `WorldDestructionState` with zero allocation; `null` = all intact, keeping existing unit tests and takeoff goldens **bit-identical**!).
- In `ObstacleBox.Contains` / `SegmentHits`, compute `effectiveTopZ`:
  - `Intact` / `Light`: `TopZ` (unchanged)
  - `Gutted`: `BaseZ + (EaveZ - BaseZ) * 0.85` (roof & spires cleared!)
  - `Rubble`: `BaseZ + 2.2` (low rubble mound — aircraft can safely fly through the airspace where a 60 m spire or 25 m factory stood, while hitting the ground/rubble mound still crashes!).
- Because `WorldDestructionState` is synced to clients within 3 km in ≤ 250 ms, client prediction and server crash resolution agree; server always remains authoritative for crash/respawn.

---

### 3.5 Rendering: Damaged Assets, L2 Merged Blocks, Landmarks & WWII Look

#### 1. L0/L1 Instanced Buildings (99.0% of Buildings)
- **Stage 1 (`Light` — Scorched / Damaged):**
  - **Zero geometry swap, zero new draw calls.** Pack `(stage=1, breachVariant, fireIntensity)` into the already-allocated `INSTANCE_CUSTOM.y` (`buffer[o+17]`) of the existing roof `MultiMesh`!
  - In `structure.gdshader`: add procedural soot gradients rising from windows/eaves, randomly blacked-out broken window panes (via `hash12`), charred blotches on roofs, and slightly darker desaturated albedo.
- **Stage 2 (`Gutted` — Roofless Shell) & Stage 3 (`Rubble` — Rubble Mound):**
  - Hide the intact building in its roof `MultiMesh` by zeroing its 12 transform floats via `MultiMesh.SetInstanceTransform(slot, zero)` (or batched CPU buffer sync per dirty cell, budgeted ≤ 0.25 ms/frame — note: in Godot 4 `MultiMesh.SetInstanceTransform` updates a single instance directly in `RenderingServer` without rewriting the full array, whereas `Buffer = float[]` replaces the whole buffer; benchmark both in Phase 4!).
  - Emit the damaged building into a **lazy per-cell `DamageOverlay`** (allocated **only** for cells with ≥ 1 Stage 2/3 building — **0 draw calls, 0 VRAM on intact cells**):
    - **3 procedural unit kit meshes** added to `StructureKit.cs` (same `x,z ∈ [-0.5, 0.5], y ∈ [0, 1]` parameterization and `structure.gdshader`, so every region's wall/roof palette is inherited automatically with zero per-region art duplication!):
      1. `GuttedShell` (~60–80 tris): 4 outer walls with crenellated/jagged stepped upper rooflines (2 variants by `seed`/`breachVariant`, one wall notched deeper on the breach side), recessed dark charred interior walls + darkened rubble floor slab at `y = 0.15` so looking down from a cockpit reveals a burned-out hollow shell, NO roof!
      2. `RubbleMound` (~40–60 tris): irregular multi-faceted low debris mound (`y` scaled to 1.8–2.6 m) with 2 broken corner wall stubs and a wider 1.25× dark ash/char ground skirt (buried −0.4 m to hide slope relief).
      3. `RuinedTower` (~40 tris): sheared-off masonry stump for destroyed `church_tower` records (`y` scaled to 0.35× original eave).
  - **Multipart buildings (2–3 boxes sharing one `CanonicalId`):** The cell's sorted `(CanonicalId → (Roof, Slot))` lookup table stores all 1–3 slots consecutively; hiding all parts of a building and spawning 1–3 matching overlay instances is O(log N) binary search.
  - **Razed Sectors (cap saturation):** When a cell is loaded (or a sector bit flips to 1), any building whose centroid falls in a razed 125 m sub-sector is routed directly into `RubbleMound` (85%) or `GuttedShell` (15%, hashed by `id`) during `AddInstance` — skipping its intact roof slot cleanly!

#### 2. L0/L1 Extruded Meshes (0.98% of Buildings)
- During `AddBakedMesh` on a 2 km cell, record `(CanonicalId, surfaceIndex, vertexStart, vertexCount, minE, minN, maxE, maxN, baseY, eave)` in the cell's lookup table (only ~29–464 entries even in the densest city cells!).
- On `Light`: patch vertex colours via `MeshSurfaceUpdateAttributeRegion` (darkened/charred).
- On `Gutted` / `Rubble`: collapse the building's vertex slice to degenerate zeros via `MeshSurfaceUpdateVertexRegion` (1–2 KB slice copy, < 0.05 ms!) and spawn a `GuttedShell` / `RubbleMound` overlay instance fitted to the mesh's OBB.

#### 3. Hiding & Showing Damage Inside Merged L2 Blocks (8 km, 4–21 km)
Because `build_blocks()` merges 7–10 neighbouring buildings into a single buffered polygon prism (`unary_union`), individual buildings do not map 1:1 to L2 triangles. We evaluated three approaches:

| L2 Approach | Draw Calls | CPU / Hitch Risk | VRAM / Damaged Block | Visual Quality (4–21 km) | Verdict |
| --- | :---: | :---: | :---: | --- | --- |
| **L2-A: Per-Block `256×256 R8` Damage Mask Texture** (31.25 m texels, lazy — only allocated for damaged blocks) | **+0** | **< 0.05 ms** (stamp affected texels & `ImageTexture.Update`) | **64 KiB** | High: darkens/chars damaged blocks; clips razed areas > 2.5 m; blends smoothly across 4–6 km handover | **Recommended** |
| **L2-B: Per-Prism Vertex-Region Patching** (collapse whole prism when > 50% damaged) | +0 | ~0.2–0.5 ms per block | 0 (needs prism→building map in bundle, breaking format v2) | Medium: binary pop on large 100 m prisms; misses partial block damage | Fallback / secondary |
| **L2-C: Runtime L2 Block Re-bake / Splitting** | +0 to +N | **10–100+ ms** (polygon union & triangulation) | High | Exact | **Rejected** (violates ADR-0011 & 1.5 ms budget) |

**How L2-A works in `structure.gdshader`:**
- Add `uniform bool has_damage_mask = false;` and `uniform sampler2D block_damage_mask : filter_linear, repeat_disable;` (bound ONLY on damaged 8 km block material instances; intact blocks keep the shared `BakedMaterial` with zero texture fetch, preserving exact `band_dE ≤ 2` continuity!).
- Compute block-local UV `vec2 mask_uv = (block_local_xz + 4000.0) / 8000.0;` in the vertex shader (or from `world_pos` relative to block centre).
- Sample `float dmg = texture(block_damage_mask, mask_uv).r;` (`0.0` = intact, `0.5` = heavy/gutted, `1.0` = razed):
  - **Vertex shader:** compress `VERTEX.y` downward toward `baseY + 2.5 m` proportionally to `dmg` (lowers the skyline silhouette of bombed city blocks!).
  - **Fragment shader:** darken & desaturate `colour` toward charred rubble grey (`mix(colour, vec3(0.08, 0.075, 0.07), dmg * 0.85)`), and when `dmg > 0.80 && facade.y > 2.8`, `discard` upper wall/roof fragments so razed street blocks open into dark flattened scars!
- **L2 Church Towers:** Carried as `MultiMesh` records inside `b_X_Y.bin` — hidden/swapped to `RuinedTower` identically to L0/L1, so destroyed cathedral/church spires genuinely disappear from the 20 km skyline!

#### 4. Landmarks (264 Across Europe)
- **Procedural landmarks (`LandmarkKit`):** Add `DamageStage` parameter to `LandmarkKit.Build` (`Light` = shader scorch; `Gutted` = strip roofs/spires, notch walls, darken vertex colours; `Rubble` = low masonry mound + surviving tower base). Rebuilt asynchronously through the existing budgeted landmark queue on state transition. Covers all 264 landmarks immediately with zero manual art bottleneck.
- **Authored GLB landmarks (e.g. Eiffel Tower, Notre-Dame, Battersea, Brest U-boat pen):**
  - Default (no extra GLB required): `Light` applies a uniform shader scorch/soot parameter on the PBR materials; `Gutted`/`Rubble` swaps to the procedural `LandmarkKit` ruined fallback + pooled smoke/fire columns (the procedural recipe is already mandatory for every authored landmark per playbook §4.9!).
  - Optional hero upgrade: if `res://assets/landmarks/<id>_ruin.glb` exists, load it instead of the procedural ruin — letting art lanes author bespoke ruins for mission-critical landmarks (e.g., breached Möhne dam, collapsed Remagen bridge, ruined Caen castle) incrementally!
- **Bridges & Dams:** Tracked via the same `WorldDestructionState` IDs, with bespoke span-collapse geometry deferred to a follow-on phase so buildings ship cleanly first.

#### 5. WWII Atmosphere: Fires, Smoke Columns & Ground Scorches
- From 500–5,000 m altitude, **rising dark smoke plumes and orange fire glows** sell a bombed WWII city more than any brick-level detail.
- Maintain a **per-2km-cell pooled emitter cap (max 24 plumes/cell, global cap ~128 visible plumes)** reusing the `CombatVisual.cs` particle/billboard smoke shader.
- When ≥ 4 adjacent buildings in a 125 m sub-sector are burning (`ActiveFire`), coalesce them into **one large block-fire plume** (wider, taller, visible out to 20 km!) — dramatically cutting overdraw while looking authentically like a WWII raid!
- Deterministic burn-down from `FireStartTick` (3 min active fire → 5 min smouldering → charred emberless ruin) ensures long sessions don't stay locked at max particle load forever.

---

### 3.6 Prior Art & Public References

| System / Paper | Technique Used | Key Lesson for Iron Skies | Public Citation |
| --- | --- | --- | --- |
| **EA DICE — Frostbite 2** (*Battlefield 3 / Bad Company 2*) | Server-authoritative modular structural states + **Volume Distance Fields (VDFs)** for destruction masking and deferred damage decals; local client debris FX rather than synced rigid bodies. | Sync discrete structural state transitions, never debris physics; use spatial masking textures/fields to show damage across merged geometry without runtime mesh cutting. | Robert Kihl, *"Destruction Masking in Frostbite 2 using Volume Distance Fields"*, SIGGRAPH 2010 Advances in Real-Time Rendering ([course notes](https://advances.realtimerendering.com/s2010/)) |
| **Ubisoft Montreal — RealBlast** (*Rainbow Six: Siege*) | Authoritative server validates breaches and broadcasts compact destruction descriptors; updates navigation, acoustics, and line-of-sight alongside visuals. | Destruction must update gameplay queries (here: `StructureObstacleField` crash boxes) in lockstep with rendering, driven from one authoritative state. | Julien L'Heureux, *"The Art of Destruction in 'Rainbow Six: Siege'"*, GDC 2016 ([GDC Vault](https://www.gdcvault.com/play/1024021/The-Art-of-Destruction-in), [YouTube](https://www.youtube.com/watch?v=n3RHoTaOZcY)) |
| **Embark Studios — *THE FINALS*** | Server-side structural integrity & pre-fractured collapse replication amortized across frames with strict per-frame budgets. | Amortize structural mutations and GPU uploads across frame budgets; avoid unbounded synchronous rebuilds on big collapses. | Måns Isaksson, *"Engineering Mayhem: Technical Deep-Dive into Environmental Destruction in 'THE FINALS'"*, GDC 2024 ([GDC Vault](https://gdcvault.com/play/1034280/Engineering-Mayhem-Technical-Deep-Dive)) |
| **Combat Flight Sims** (*IL-2 Sturmovik: Great Battles*, *DCS World*, *War Thunder*) | Authoritative server owns static scenery/building damage tables; broadcasts lightweight discrete state-change packets (`Intact → Destroyed`) rather than physics; late-joiners receive compacted static damage state. | Discrete multi-stage state swaps + server-authoritative sparse world table is proven at 64–80+ player flight-sim scale over massive maps. | Public developer/engine docs: Valve Source networking baseline ([Valve Dev Wiki](https://developer.valvesoftware.com/wiki/Source_Multiplayer_Networking)), GDC/engine talks above |
| **Interest Management Literature** | Spatial grid / Area-of-Interest (AOI) filtering reduces update traffic dramatically; tile/cell-based IM closely approximates exact visibility at a fraction of CPU cost. | Iron Skies' existing 2 km cells and 8 km blocks are already ideal IM tiles — reuse the exact spatial grid for cell-versioned interest management. | E. S. Liu & G. K. Theodoropoulos, *"Interest Management for Distributed Virtual Environments: A Survey"*, *ACM Computing Surveys* 46(4), 2014 ([DOI 10.1145/2535417](https://doi.org/10.1145/2535417)); J.-S. Boulanger, J. Kienzle & C. Verbrugge, *"Comparing Interest Management Algorithms for Massively Multiplayer Games"*, ACM NetGames '06 ([DOI 10.1145/1230040.1230069](https://doi.org/10.1145/1230040.1230069)) |
| **Epic Games — Unreal Replication Graph** | Replaces $O(N \times M)$ per-actor relevancy checks with persistent spatial grid nodes (`GridSpatialization2D`) shared across peers. | Maintain dirty cell lists in a spatial map once per server tick and cache encoded cell deltas across peers sharing the same `(fromRev, toRev)`. | Epic Games, *Replication Graph API & Fast Shared Path* ([Unreal Docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/PluginIndex/ReplicationGraph)) |
| **Glenn Fiedler — Game Networking** | Bit-packed delta compression, small MTU-safe packets, and custom acked reliability over UDP to prevent TCP/reliable head-of-line stalls. | Keep destruction packets ≤ 1,100 B on a dedicated channel with app-level cell-revision acks so exited cells cancel immediately without stalling aircraft updates. | Glenn Fiedler, *Snapshot Compression* ([gafferongames.com](https://gafferongames.com/post/snapshot_compression/)), *Reliability and Congestion Avoidance over UDP* ([gafferongames.com](https://gafferongames.com/post/reliability_and_congestion_avoidance_over_udp/)) |
| **Godot 4 `MultiMesh` & `ENet`** | `MultiMesh` supports `set_instance_transform` / `set_instance_custom_data` per index, whereas `set_buffer` replaces the entire `PackedFloat32Array`. ENet supports independent channels; large reliable packets fragment and risk head-of-line blocking if unbounded. | Use Channel 2 with MTU-sized (≤ 1,100 B) packets; benchmark `SetInstanceTransform` vs dirty-cell buffer upload in Godot 4.7 to stay inside the 1.5 ms frame budget. | Godot Docs: [`MultiMesh`](https://docs.godotengine.org/en/stable/classes/class_multimesh.html), [`ENetMultiplayerPeer`](https://docs.godotengine.org/en/stable/classes/class_enetmultiplayerpeer.html); ENet ([enet.bespin.org](http://enet.bespin.org/)) |

---

## 4. Risks & Mitigations

1. **`StructureObstacleField` LRU thrashing with 64 spread-out players:** Today's 48-cell LRU (`StructureObstacleField.cs:21`) will thrash when 64 players fly in different regions. *Mitigation:* Raise server LRU to 256–512 cells (or per-peer 4-cell residency mirroring spec 0021) and track `cell.MaxTopZ` so high-altitude aircraft don't even load ground cells until a bomb falls or aircraft descends below `MaxTopZ + 200 m`.
2. **`FLAG_PROCEDURAL` top-nibble overlap with `LANDMARK_KEY_BASE`:** `structure_fill.py:500` sets `(1 << 63) | (slot >> 1)`, which puts `0xF` in the top nibble for 12.5% of procedural fill records. *Mitigation:* Never mix landmarks and cell records in the same dictionary — keep landmarks in a separate 264-entry map and separate wire message (`TypeStructLandmarks`). Optionally mask procedural IDs to `(1 << 63) | ((slot >> 1) & 0x7FFF_FFFF_FFFF_FFFF)`? No — do NOT change offline bundle bytes; keeping landmarks separate solves it with zero bundle rebuild!
3. **Godot `MultiMesh` mutation cost under heavy bombing:** Calling `SetInstanceTransform` 200 times in one frame or re-uploading a 12,000-instance float buffer (960 KB) could spike frame time past 4 ms. *Mitigation:* Budget-slice mutations inside `StructureStreamer` (e.g. max 32 instance mutations or 1 cell buffer upload per frame within the existing 1.5 ms budget) and benchmark `SetInstanceTransform` vs full `Buffer` upload on a 12,000-instance London cell in Phase 4 before choosing the final path.
4. **LOD handover discontinuity (`band_dE` / `ring_dE`):** If a damaged city reads dark in L0/L1 (0–6 km) and bright intact terracotta in L2 (4–21 km), the 4–6 km handover ring will pop visibly. *Mitigation:* L2-A's per-block `256×256 R8` damage mask is driven from the exact same `WorldDestructionState` (cell entries + razed sectors) and validated with `tools/check_lod_continuity.py` on a scripted bombed-city pose!
5. **`--globe` structure obstacles not yet wired (spec 0021):** Structure collision is currently disabled in `--globe` MP (`docs/architecture/networking.md` §10). *Mitigation:* Keep destruction wire protocol cell+ID-addressed (frame-agnostic), and add a thin `GlobeGeodesy` ECEF → UTM 30N impact bridge on the server so bombing works in `--globe` even before full globe aircraft-vs-building swept collision lands.
6. **Client/server crash desync during the 100–250 ms sync window:** A pilot flying through a building at the exact 150 ms it collapses might predict a crash while the server lets them live (or vice versa). *Mitigation:* Server is authoritative; client reconciles on next 30 Hz snapshot (rare edge case, acceptable trade-off vs blocking flight on destruction packets).

---

## 5. Open Questions for the Owner

Answered by the owner on 2026-12-07 (recorded in [spec 0022](../../specs/0022-destructible-buildings.md)): 1,024 per cell, bridges later, session-only, bombs and rockets only. The original questions:

1. **Razed-sector granularity at the per-cell cap:** We recommend **512 individual buildings per 2 km cell** + **125 m sub-sector razed-block promotion** (`16×16` = 32 B/cell). Would you prefer tighter **62.5 m sub-sectors** (`32×32` = 128 B/cell — half a street block, still tiny on wire) or a higher individual cap (e.g. **1,024/cell**)?
2. **Bridges & dams in v1 vs v2:** Should **Phase 1–6** focus strictly on buildings + landmarks (with bridges and dams taking damage/scorch, or deferred to a dedicated follow-on spec because collapsing a bridge span / breaching a dam has special visual and mission/water physics)? Our draft spec scopes v1 to **buildings + landmarks** and leaves bridge-span collapse and dam breaches as an explicit Phase 7 / follow-on.
3. **Persistence default on dedicated servers:** Should destruction live **in-memory per match/session** first (reset on server restart, simplest) and add the ADR-0003 SQLite WAL journal in a later phase, or is server-restart persistence required in v1?
4. **Cannon/MG damage to buildings:** Should 7.7 mm / 12.7 mm MGs be able to damage light wooden buildings (`shed`/`barn`/`hangar`) or should structural damage be restricted to **20 mm+ HE cannon, rockets, and bombs** (which also eliminates almost all strafing network churn)?
