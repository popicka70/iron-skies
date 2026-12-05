# ADR-0004: authoritative ENet server with prediction

- **Status:** Accepted
- **Date:** 2026-11-23

## Context

Multiplayer must feel responsive at 30–80 ms RTT with 64 players, while remaining
trustworthy (no client-authoritative damage) and runnable on a cheap VPS.

## Decision

- Dedicated headless server, 30 Hz network tick, 240 Hz simulation.
- **ENet** over UDP via Godot's low-level API; unreliable-sequenced snapshots,
  reliable-ordered events.
- Server-authoritative simulation; clients send inputs only.
- Client prediction + reconciliation for the local aircraft; snapshot interpolation for
  remote aircraft; 250 ms lag-compensated hitboxes.
- Quantised delta snapshots with interest management (distance/visibility tiers).

## Alternatives considered

- **Godot SceneMultiplayer replication:** convenient, but hides bandwidth control,
  delta encoding and rewind needed for a flight sim.
- **GameNetworkingSockets (Valve):** excellent, BSD-licensed, but a native dependency and
  more integration work than ENet for the same result at this scale. Keep as an upgrade
  path if ENet's congestion behaviour disappoints.
- **WebRTC/WebTransport:** browser-friendly, unnecessary complexity for native clients.
- **TCP:** head-of-line blocking is unacceptable for real-time state.

## Consequences

- We own the snapshot codec, interest management and rewind logic; this is real work
  (M3) but is well-understood.
- Deterministic FDM is a prerequisite, which ADR-0002 already provides.
- Bandwidth target ≈ 16 KB/s per client at 64 players, comfortably server-friendly.

## Addendum (2026-12-05): all-axis trim input versioning

All-axis trim follows the protocol's type-tagged extension rule. Input type 14 carries
the two additional float32 trim axes and store flags. A new server accepts legacy type 1
and type 12 packets with aileron/rudder trim at zero. See the spec 0019 addendum in
ADR-0012 for exact sizing and replay version compatibility.
