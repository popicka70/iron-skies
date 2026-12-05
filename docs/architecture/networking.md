# Networking

> **Implementation status (M0 slice):** a dedicated ENet server and predicted clients
> exist in `game/scenes/Multiplayer.tscn`; see [../multiplayer.md](../multiplayer.md).
> Snapshots are compact (quantised pose, smallest-three quaternion, ~20 B/aircraft);
> interest management is a 15 km radius (self always included). Measured: 64 clients,
> 2.45 MB/s outbound, 10.9 ms/tick on a shared 16-core box. Sections 1–9 describe
> the target design; [section 10](#10-implemented-globe-transport-spec-0021)
> describes the implemented globe protocol, including acknowledged deltas and rewind.

## 1. Model

**Server-authoritative, client-predicted.** Clients send *inputs*; the server owns the
truth. The client predicts only its own aircraft, using the same deterministic FDM at the
same 240 Hz step, and reconciles against server snapshots.

```
client                                   server
  input ──► predict (240 Hz) ──► send input (30 Hz) ──► validate ──► simulate
    ▲                                                              │
    └──────────── snapshot (30 Hz, delta, interest-managed) ◄───────┘
```

Remote aircraft are rendered ~100 ms in the past and interpolated between snapshots.
The interpolation delay adapts to measured jitter (75–150 ms), never below two snapshots.

## 2. Transport

- **ENet** (UDP) via Godot's low-level `ENetConnection`/`ENetPacketPeer`.
- Channels:
  - `0` **unreliable sequenced** — snapshots (drop stale, never queue).
  - `1` **reliable ordered** — join/leave, chat, mission events, admin.
  - `2` **unreliable** — cosmetic events (tracers, muzzle flashes, impacts).
- MTU-aware fragmentation: snapshots ≤ 1200 bytes; large bursts split across ticks.
- No TCP for gameplay. HTTP only for the server browser and patch metadata.

Using the low-level ENet API (rather than `SceneMultiplayer` replication) is deliberate:
we need explicit delta encoding, interest management and hit rewinding, which the
high-level replicator does not expose.

## 3. Snapshot format

Per entity, quantised:

| Field | Encoding | Bytes |
| --- | --- | --- |
| entity id | varint | 1–2 |
| position (relative to a per-snapshot anchor) | 3 × int16, 1/32 m | 6 |
| orientation | smallest-three quaternion, 3 × int16 | 6 |
| linear velocity | 3 × int16, 1/64 m/s | 6 |
| angular rate | 3 × int8 | 3 |
| flags/health/ammo | bitfield + bytes | 2–6 |

≈ 24–30 bytes per aircraft, before delta compression. Delta encoding sends only fields
that changed versus the client's last acknowledged snapshot; unchanged entities are
omitted entirely.

**Bandwidth estimate** at 64 players with 20 relevant aircraft per client:

```
20 entities × 24 B × 30 Hz ≈ 14 KB/s downstream  (+ events ~2 KB/s)
```

Well inside a 32 KB/s budget. Distant/irrelevant aircraft are sent at 5–10 Hz with
position + orientation only.

## 4. Prediction and reconciliation

1. Client stores every input in a ring buffer tagged with a sequence number.
2. Server applies inputs in order and acknowledges the last processed sequence.
3. Client receives the authoritative state for that sequence, compares with its
   predicted state at the same sequence, and if the error exceeds thresholds
   (position > 5 cm, attitude > 0.1°) replays unacknowledged inputs from the corrected
   state.
4. Visual smoothing blends the correction over ~100 ms; the simulation itself is exact.

Because the FDM is deterministic, replay cost is bounded and corrections are rare on a
stable connection. A divergence guard resets the local aircraft if error exceeds a hard
limit (e.g. 50 m) to avoid runaway.

## 5. Lag compensation

- Server keeps a 250 ms ring buffer of hitboxes per entity (8 frames at 30 Hz).
- When a shot is reported, the server rewinds targets to `now − shooter_rtt/2 − interp_delay`,
  clamped to 250 ms, and tests against those hitboxes.
- Projectiles are simulated on the server from the rewound muzzle position; clients see
  cosmetic tracers spawned locally and corrected by hit events.
- Anti-abuse: rewind is capped, and a client reporting an implausible RTT is flagged.

## 6. Interest management

Relevance score per entity:

```
score = distance_weight + visibility_weight + mission_weight + squad_weight
```

- Always relevant: mission-critical entities, squadmates, recently fired-upon.
- 30 Hz: within 5 km or on screen. 10 Hz: 5–15 km. 2 Hz: 15–40 km (radar/spotting).
- Beyond 40 km: not replicated; the client shows a radar blip from aggregated data.
- Entities enter/leave relevance with hysteresis to avoid thrash.

## 7. Sessions and discovery

- Each server generates an Ed25519 keypair; snapshots/events are signed at session join
  (`server_token`) so the browser can flag impersonation.
- **Server browser:** servers POST a heartbeat (name, map, players, version, mods, token)
  to the registry every 30 s; clients GET a JSON list. The registry is stateless beyond
  a TTL table and is optional — direct IP connect always works.
- Join flow: version + theatre hash check → auth (optional account) → spawn → initial
  full snapshot → input stream.
- Reconnect grace: 60 s hold of the player slot with the aircraft in autopilot level flight.

## 8. Security baseline

- Server validates input ranges, rates and sequence numbers; ignores out-of-window input.
- No client authority over damage, ammo, position or score.
- Rate limiting per connection; kick/ban by account and by IP hash.
- Chat filtered client-side and server-side (configurable).
- Signed server tokens; TLS for the browser registry only.
- Kernel-level anti-cheat is out of scope (it conflicts with Linux-first and open source);
  competitive integrity relies on server authority and community moderation.

## 9. Testing

- **Loopback simulation:** two clients + server in one process, simulated latency/jitter/
  loss (netem-style shim) in CI.
- **Soak test:** 8-hour 16-bot session, assert memory/CPU stability and no desync.
- **Replay determinism:** the same input trace against server and client prediction must
  produce identical state hashes.
- **Fuzz:** snapshot decoder and input validator fuzzed with AFL++/libFuzzer harnesses
  (M3+).

## 10. Implemented globe transport (spec 0021)

The globe path is opt-in. Start the server with `--server --globe` and connect
with `--connect <address> --globe` on the same Europe geodetic data installation.
`--host --globe` gives its child server the same flag. The implementation uses
explicit byte messages over Godot `SceneMultiplayer`: reliable join, authentication,
weather and welcome on channel 0, unreliable inputs and snapshots on channel 1.
The flat path keeps its existing join, payloads and stepping. A globe join, welcome
and snapshot carry a distinct message type and an explicit version byte (currently
1). The server rejects a flat/globe mismatch or an unknown version before allocating
a simulation slot; the client displays the rejection reason. The globe welcome
includes the server-selected loadout and follows the reliable weather seed.

- **Simulation:** the server runs the solo `GlobeFlight` integrator for each aircraft
  at 240 Hz. Position, Earth-relative velocity, body attitude, fixed-gun rounds,
  defensive rounds and stores live in persistent WGS84 ECEF. Aircraft hit proxies
  use ECEF positions (including the existing lag rewind) and body-to-ECEF attitude.
  Structure obstacles are not yet globe-aware and are not enabled in globe MP.
- **Residency:** each peer owns an authoritative phase-3 DEM reader, with synchronous
  LRU eviction after four 1° fine pages and four optional UTM30 inset pages. The
  readers share the immutable Normandy raster, but no peer can evict another peer's
  pages. Only the fine tier is used for collision; no imagery, mesh, or render
  prefetch runs on the server. With the installed data, the maximum decoded
  page payload per peer is four `1201 × 1201` int16 pages plus four UTM30 pages
  (45.846 MiB with both caches full for the installed catalog), excluding shared
  terrain, indices, contact patches and transient decode buffers. Dropping the
  peer releases its caches.
- **Snapshots:** 30 per simulation second, with aircraft and combat relevance within
  15 km of the recipient. Each recipient's ECEF anchor and aircraft positions snap
  to the 0.5 m lattice before the baseline is saved. The anchor's three binary32
  components represent that lattice exactly across the Earth; aircraft offsets
  use signed 16-bit half-metres. Attitude is a smallest-three body-to-ECEF
  quaternion, self velocity is ECEF at 0.05 m/s and angular rates remain body
  axes. Unchanged fields inherit from the acknowledged *absolute* baseline
  regardless of how the current anchor moved. Keyframes do not depend on history.
- **Combat presentation:** the aircraft entries carry target damage. A four-byte
  globe envelope wraps the compact aircraft payload and up to 48 cosmetic
  records (14 bytes each), stores first then representative tracer rounds.
  Each record carries kind, shooter/owner, anchored ECEF position (0.5 m)
  and ECEF velocity (0.1 m/s). These records are fresh at each snapshot, not
  lag-compensation or hit inputs. Local released stores are predicted; remote
  released stores are shown as generic projectiles. Detonation effects are
  not replicated separately.
- **Client:** predicts using local tangent integration and reconciles pose in ECEF
  (blend for small errors, snap beyond 30 m). It interpolates remote aircraft across
  accepted snapshots in ECEF and converts pose to the current camera-cell basis
  before casting to Godot floats. Neither a lost delta nor a render re-anchor
  changes the authoritative origin or the cached network baselines.

Globe `--telemetry` adds WGS84 latitude/longitude, EGM2008 MSL altitude, true
heading, origin epoch and the geoid grid SHA-256. The server reports the
epoch of its fixed ECEF frame (zero); render clients count origin changes.
Solo globe ISRP v5 recordings carry those datum identifiers, the terrain
catalog identities and the initial origin epoch. They retain the exact
ECEF pose axes, initial configuration and sampled wind/turbulence per step.
Legacy v1–v4 recordings remain flat. Globe file replay is a single-aircraft
controls recording, not a recording of an entire multiplayer session.
