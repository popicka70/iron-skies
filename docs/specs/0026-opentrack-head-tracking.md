# 0026 — OpenTrack 6-DOF Head Tracking

**Status:** done
**Updated:** 2026-12-23
**Area:** flight-model, input, rendering, ui, tools, docs

## Goal

Provide clean-room, zero-allocation, deterministic **OpenTrack UDP 6-DOF head tracking** for
cockpit view in single-player and multiplayer on Linux and Windows, enabling hands-free head
movement with any standard webcam (via OpenTrack's built-in NeuralNet tracker), IR clip,
SmoothTrack, or TrackIR relayed through OpenTrack (`0.0.0.0:4242`, accepting local loopback and LAN senders).

## Current state

- `CockpitLookModel` (`src/IronSkies.FlightModel/Control/CockpitLookModel.cs`) clamps cockpit
  yaw to `±145°` (`±2.530727 rad`) and pitch to `[-0.9, +1.25]` rad, driven by mouse drag,
  keyboard, and HOTAS HAT/axes.
- `docs/research/head-tracking-trackir.md` defines the MIT-compatible OpenTrack UDP wire
  protocol, per-aircraft canopy envelope design, and lock-free threading model.
- This spec implements Phase 1 (OpenTrack UDP 6-DOF + Settings/Controls + SP/MP cockpit
  integration + visual proof + gates).

## Requirements and constraints

### Wire Protocol (OpenTrack UDP)

- **Transport:** IPv4 UDP datagram bound to `0.0.0.0:4242` (all IPv4 interfaces; configurable port `1024..65535`), receiving both local (`127.0.0.1`) and LAN OpenTrack / SmoothTrack senders.
- **Payload:** Exactly **48 bytes**, six IEEE-754 little-endian `double` values:
  - Bytes `0..7`: `X` (cm, `+X` right / `-X` left)
  - Bytes `8..15`: `Y` (cm, `+Y` up / `-Y` down)
  - Bytes `16..23`: `Z` (cm, `+Z` aft / `-Z` forward toward panel)
  - Bytes `24..31`: `Yaw` (degrees, `+` head right -> `-YawRad` around `+cockpitBasis.Y`)
  - Bytes `32..39`: `Pitch` (degrees, `+` look up -> `+PitchRad` around `+look.X`)
  - Bytes `40..47`: `Roll` (degrees, `+` tilt right -> `-RollRad` around `+look.Z`, scaled `0.5×` and clamped to `±25°`)
- **Validation:** Reject datagrams with `Length != 48` or any non-finite (`NaN`/`Infinity`) field.
- **Timeout:** Deactivate automatically (`IsActive = false`) if no fresh packet arrives within `1.5 s`, handing control seamlessly back to mouse/keyboard/HOTAS look.

### Per-Aircraft `CockpitHeadBox` Clamping

Translation (`X, Y, Z` cm -> metres) is clamped strictly inside `CockpitHeadBox` before
offsetting the eye along `cockpitBasis`:

| Envelope | Aircraft IDs | Lateral (`±X`) | Vertical (`Y`) | Fore/Aft (`Z`) |
| --- | --- | --- | --- | --- |
| `TightFighter` | `spitfire-mk9`, `spitfire-mk14`, `bf109-g6`, `bf109-k4`, `fw190-a8`, `fw190-d9`, `me262-a1a` (and default) | `±0.11 m` | `[-0.07, +0.08] m` | `[-0.16, +0.06] m` |
| `BubbleCanopyFighter` | `p51d-25`, `p47d-25`, `tempest-v`, `typhoon-1b` | `±0.14 m` | `[-0.08, +0.10] m` | `[-0.18, +0.08] m` |
| `TwinCockpit` | `mosquito-fb6`, `p38j`, `bf110-g4`, `ar234-b2`, `a20g`, `b17g`, `b24j`, `b25j`, `b26b`, `c47`, `halifax-b3`, `he111-h16`, `ju52-3m`, `ju88-a4`, `lancaster-b1` | `±0.15 m` | `[-0.09, +0.11] m` | `[-0.20, +0.08] m` |

### Determinism, Zero Allocation & Licensing

- **Engine-free & deterministic:** `HeadTrackingModel.cs` lives under
  `src/IronSkies.FlightModel/Control/` using `double` and `DeterministicMath` only (zero
  `System.Math`, `MathF`, `float`, `Parallel`, or `Task.Run`).
- **Zero-alloc hot paths:** `HeadTrackingPacketParser.TryParseOpenTrackUdp`,
  `HeadTrackingModel.Evaluate`, and `OpenTrackUdpReceiver.TryCopyLatestSample` allocate 0 bytes.
- **Simulation isolation:** `AircraftSimulator.Step` never reads head-tracking state. Automated
  determinism tests (`--takeoff-test`, `--mission-test`, `--strike-test`, `--gunner-test`,
  `--formation-test`, `--structures-test`, `--perf-box`, and `--lock-cockpit-look`) bypass head
  tracking so golden hashes stay bit-identical.
- **MIT clean-room:** Implemented with .NET `Socket` + `BinaryPrimitives` only; no TrackIR NDA
  SDK or GPL code.

### Player Quick-Start Guide: Webcam + OpenTrack (Linux & Windows)

1. Install **OpenTrack** (no IR clip or headset required if using a webcam).
2. In OpenTrack **Input**, select **`neuralnet tracker`** (standard RGB webcam) — or PointTracker /
   SmoothTrack / LinuxTrack if using an IR clip, phone, or TrackIR.
3. In OpenTrack **Output**, select **`UDP over network`**, set Remote IP to **`127.0.0.1`** (same PC) or this machine's LAN IPv4 address (another PC or phone running OpenTrack / SmoothTrack) and Port **`4242`**, then click **Start**.
4. In Iron Skies **Settings** (main menu or in-game Esc menu), enable **`Head tracking (OpenTrack UDP)`**,
   verify port **`4242`**, and toggle **`6-DOF head translation`** as desired.
5. In the cockpit (`C`), press **`F8`** (`FlightAction.HeadTrackToggle` / `HotasButton.HeadTrackToggle`)
   to pause/resume head tracking, or **`Kp5` / `Home`** (`LookCenter` / `CameraCenter`) to recenter.

## Plan

1. [x] Author Spec 0026 and register in `docs/specs/README.md`, `docs/ROADMAP.md`, and `docs/research/head-tracking-trackir.md`.
2. [x] Implement engine-free `HeadTrackingModel.cs` (`HeadTrackingRawSample`, `CockpitHeadBox`, `HeadTrackingPose`, `HeadTrackingPacketParser`, `HeadTrackingModel`) and `HeadTrackingModelTests.cs`.
3. [x] Implement zero-alloc `OpenTrackUdpReceiver.cs`, `GameSettings`, `FlightInput`, `HotasInput`, locale strings, and `Launcher.cs` / `InGameMenu.cs` UI controls.
4. [x] Integrate 6-DOF cockpit camera, hotkeys, and determinism bypass in `Main.cs` and `MultiplayerMain.cs`.
5. [x] Add `tools/test_opentrack_udp.py`, capture and inspect the 3 proof JPEGs under `docs/media/cockpits/opentrack/`, and run all required gates.

## Acceptance and verification

- `dotnet test` (including `HeadTrackingModelTests` with `0 B` allocation probes and `HudCompassAndFovTests`)
- `python3 tools/test_opentrack_udp.py --self-test`
- Visual proof JPEGs inspected in `docs/media/cockpits/opentrack/`:
  - `spitfire-lean-left-look-right.jpg`
  - `p51d-lean-forward-over-shoulder.jpg`
  - `settings-head-tracking.jpg`
- `tools/run_gates.sh --jobs 2 --only build,unittest,python,licenses,destruction`
- `python3 tools/check_takeoffs.py --jobs 1 --only spitfire-mk9`
- `./tools/cockpit_smoke_test.sh spitfire-mk9`

## Risks / decisions

- **All-interface IPv4 bind (`0.0.0.0`):** Enables both same-machine OpenTrack (`127.0.0.1`) and remote LAN senders (OpenTrack on a second PC, SmoothTrack on a phone) with zero extra configuration. The socket only opens while head tracking is explicitly enabled, reads into a fixed 64-byte buffer, drops any datagram whose length is not 48 bytes or contains non-finite values, clamps output inside `CockpitHeadBox`, and never transmits a reply.
- **Phase-2 Windows FreeTrack (`FT_SharedMem`) deferred:** Kept out of Spec 0026 to keep Phase 1 cross-platform and focused; OpenTrack's UDP output works identically on Linux and Windows.

## Remaining work

- Phase 2 (Windows `FreeTrack 2.0` shared-memory bridge `FT_SharedMem`) and Phase 3 (full 10-cockpit corner audit sweep) in `docs/research/head-tracking-trackir.md` remain future work.

## Changelog

- 2026-12-09 — `4bf45b25` — Spec 0026 created; `HeadTrackingModel` + `HeadTrackingModelTests` added.
- 2026-12-09 — `7bb23b85` — `OpenTrackUdpReceiver`, `[head_tracking]` settings/CLI, `F8` toggle, `en.json`, and `Launcher`/`InGameMenu` UI.
- 2026-12-09 — `8e015245` — Single-player (`Main`) and multiplayer (`MultiplayerMain`) 6-DOF cockpit camera integration.
- 2026-12-09 — final — Added `tools/test_opentrack_udp.py`, 3 verified `1280x720` visual proof JPEGs (`docs/media/cockpits/opentrack/`), and passed all gates.
- 2026-12-14 — `feature/0038-l7-head-tracking` — Spec 0038 L7: the receiver keeps every packet in a lock-free ring (`HeadTrackingSampleRing`) and `HeadTrackingModel` samples the packet timeline at render time (`--head-tracking-sampling latest|interpolate`, default `interpolate`).
- 2026-12-23 — `feature/0026-opentrack-lan-bind` — Bound `OpenTrackUdpReceiver` to `IPAddress.Any` (`0.0.0.0:<port>`) so remote OpenTrack / SmoothTrack senders on the LAN work alongside local `127.0.0.1`.
