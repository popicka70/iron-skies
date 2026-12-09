# Head-Tracking & TrackIR Integration Research

Date: 2026-12-09. Phase 1 (OpenTrack UDP 6-DOF head tracking) is implemented under [Spec 0026](../specs/0026-opentrack-head-tracking.md) (`HeadTrackingModel` in `src/IronSkies.FlightModel/Control/HeadTrackingModel.cs`, `OpenTrackUdpReceiver` in `game/scripts/Input/OpenTrackUdpReceiver.cs`, built on `CockpitLookModel` in `src/IronSkies.FlightModel/Control/CockpitLookModel.cs`). Phase 2 (Windows FreeTrack 2.0 shared memory) and Phase 3 (per-aircraft corner audits) remain future work.

## 1. Purpose & Scope

In WW2 dogfighting and formation flying, continuous situational awareness ("checking six", tracking a bandit across a high-G deflection turn, peeking around canopy mullions and armour headrests) depends on fast, natural 3-DOF/6-DOF head movement. With `CockpitLookModel` expanding cockpit yaw to `±145°` and pitch to `[-51.6°, +71.6°]` (`[-0.9, +1.25]` rad) alongside keyboard/mouse/HAT panning, the next logical step is hands-free optical/inertial head tracking.

This report surveys the PC flight-sim head-tracking ecosystem, evaluates licence compatibility with Iron Skies' MIT codebase and Linux-first target, specifies the open wire and shared-memory protocols, and designs a deterministic, zero-allocation 6-DOF integration layer on top of `CockpitLookModel`.

## 2. Ecosystem & Hardware Survey

| Solution | Hardware / Input | OS Support | Output Protocols | Notes for Flight Sims |
| --- | --- | --- | --- | --- |
| **NaturalPoint TrackIR 4 / 5** | Proprietary 120 Hz IR camera + passive retro-reflective Vector Clip or active TrackClip Pro | Windows (official driver); Linux via LinuxTrack / OpenTrack USB driver | Proprietary encrypted TrackIR SDK; FreeTrack 2.0 (`NPClient.dll` / `FTHeap`); OpenTrack relay | Gold standard for low latency (8.3 ms) and sunlight rejection, but official SDK is closed/NDA. |
| **OpenTrack** | Webcam (Aruco, NeuralNet), IR LED clips, SmoothTrack, TrackIR (via LinuxTrack/libusb), UDP senders | Linux, Windows, macOS (GPLv2 / ISC components; external process) | **OpenTrack UDP** (48-byte `double[6]`), FreeTrack 2.0 (`FTHeap`), Wine/Proton bridge, Virtual Joystick | De facto open-source hub on both Linux and Windows; normalizes hardware differences, curves, filtering, and recenter hotkeys outside the game. |
| **DelanClip / TrackHat / DIY IR** | 3-point IR LED clip + modified PS3 Eye (60–120 Hz) or IR webcam | Linux, Windows (via OpenTrack / LinuxTrack) | OpenTrack UDP, FreeTrack 2.0 | Low-cost (~£30–50) 6-DOF IR tracking with near-TrackIR responsiveness. |
| **AI Webcam Tracking (OpenTrack NeuralNet / AITrack)** | Standard 30–60 fps RGB webcam (no headgear) | Linux, Windows | OpenTrack UDP, FreeTrack 2.0 | Zero-hardware entry point; higher latency (~30–50 ms) and lighting sensitivity, suitable for casual play. |
| **Smartphone IMU / ARKit (SmoothTrack, HeadTrack)** | iOS/Android phone facing the pilot | Cross-platform (streams to OpenTrack or directly over LAN UDP) | OpenTrack UDP (`udp/4242`) | Uses Apple ARKit / ARCore depth/face pose; streams directly in OpenTrack's 48-byte UDP format. |
| **LinuxTrack (`liblinuxtrack`)** | TrackIR 4/5, Wiimote, webcam (via USB/V4L2) | Linux, macOS (MIT / GPL depending on component) | `liblinuxtrack.so` C API, or OpenTrack input plugin | Useful on Linux for driving TrackIR 5 hardware directly without Windows; works cleanly when configured as an OpenTrack input feeding OpenTrack UDP. |

## 3. Licensing & MIT Compatibility

Iron Skies enforces **open code (MIT) and clean licensing** (`AGENTS.md`, `docs/adr/0015`, `tools/check_licenses.py`):

1. **NaturalPoint TrackIR SDK is incompatible:**
   - Obtaining the official TrackIR SDK requires signing a developer NDA with NaturalPoint.
   - The TrackIR protocol uses an encrypted handshake and per-title developer keys embedded in `NPClient.dll` / `NPClient64.dll`.
   - It is Windows-only, proprietary, and cannot be distributed in an MIT-licensed open-source repository or compiled into Linux builds.

2. **Open protocols and clean-room IPC are MIT-compatible:**
   - **OpenTrack UDP** is a plain, unencumbered 48-byte UDP datagram containing six little-endian IEEE-754 `double` values. Implementing a receiver in C# using `System.Net.Sockets.Socket` requires zero third-party code or GPL dependencies.
   - **FreeTrack 2.0 shared memory (`FTHeap` / `FREETRACK_MUTEX`)** on Windows is an open, documented clean-room IPC layout (used by OpenTrack, FaceTrackNoIR, and FreeTrack). Reading it via .NET `MemoryMappedFile.OpenExisting` / Win32 P/Invoke requires no proprietary SDK or GPL DLLs, and does not link GPL code into Iron Skies.
   - **LinuxTrack (`liblinuxtrack`)**: While `liblinuxtrack` exposes a C header, requiring `liblinuxtrack.so` at link time adds a Linux-only distro packaging dependency, whereas recommending **OpenTrack -> OpenTrack UDP** gives Linux players one unified interface supporting TrackIR 5, PS3 Eye IR clips, NeuralNet webcam, and SmoothTrack alike. (Optional `dlopen` of `liblinuxtrack` can remain out of scope unless user demand justifies it.)

## 4. Protocols & Wire / Memory Specifications

### 4.1 Primary Interface (Linux + Windows): OpenTrack UDP

- **Transport:** IPv4/IPv6 UDP datagram, default bind `127.0.0.1:4242` (configurable port and optional bind address for LAN SmoothTrack setups, e.g., `0.0.0.0:4242`, defaulting to loopback `127.0.0.1` for safety).
- **Packet layout:** Exactly **48 bytes** (6 × 8-byte IEEE-754 little-endian `double`):

| Byte Offset | Field | Units | Sign / Axis Meaning in OpenTrack |
| --- | --- | --- | --- |
| `0..7` | `X` | centimetres (`cm`) | Lateral translation (`+X` right, `-X` left) |
| `8..15` | `Y` | centimetres (`cm`) | Vertical translation (`+Y` up, `-Y` down) |
| `16..23` | `Z` | centimetres (`cm`) | Longitudinal translation (`+Z` back/aft, `-Z` forward toward panel) |
| `24..31` | `Yaw` | degrees (`°`) | Head yaw (`+` right or configurable in OpenTrack; verify mapping sign at runtime) |
| `32..39` | `Pitch` | degrees (`°`) | Head pitch (`+` up, `-` down) |
| `40..47` | `Roll` | degrees (`°`) | Head roll/tilt (`+` tilt right, `-` tilt left) |

- **Validation & resilience:**
  - Reject packets where `bytesReceived != 48`.
  - Reject any pose where `!double.IsFinite(...)` on any of the 6 doubles.
  - Apply configurable axis sign/inversion flags if a user's OpenTrack profile differs, with sensible defaults matching OpenTrack's default Accela/PointTracker output.
  - **Stale-signal timeout:** Track last valid packet timestamp (`Stopwatch.GetTimestamp()`). If no packet arrives for `> 1.5 s` (user paused tracking or closed OpenTrack), smoothly decay tracker contribution or hold/release back to manual look cleanly according to user preference.

### 4.2 Windows Optional Phase-2 Bridge: FreeTrack 2.0 Shared Memory

On Windows, OpenTrack (using the *freetrack 2.0 Enhanced* output plugin) and TrackIR tools populate a named shared memory section so games work zero-config without enabling UDP:

- **Shared memory name:** `"FT_SharedMem"` (mutex `"FT_Mutext"` — note the historical spelling `"FT_Mutext"` in the FreeTrack spec).
- **Layout (`FTHeap`, packed C struct):**
  - `int32 DataID` (incremented monotonically per new frame — allows lock-free change detection or brief mutex acquire with `0 ms` timeout)
  - `int32 CamWidth`, `int32 CamHeight`
  - `float Yaw, Pitch, Roll` (radians in FreeTrack 2.0!)
  - `float X, Y, Z` (millimetres in FreeTrack 2.0!)
  - `float RawYaw, RawPitch, RawRoll, RawX, RawY, RawZ`
  - `float[4][2] Points`
- **Units difference:** OpenTrack UDP sends `(cm, deg)` as `double`, while FreeTrack `FTHeap` sends `(mm, rad)` as `float`. The Iron Skies receiver normalizes both into metres (`m`) and radians (`rad`) in one canonical `HeadTrackingPose` value type before passing to the camera model.
- **Safety:** Guard behind `OperatingSystem.IsWindows()` and open read-only (`MemoryMappedFileRights.Read`); never block the render thread waiting on `FT_Mutext` (try `WaitOne(0)` or read `DataID` sequence check with fallback if contended).

## 5. Cockpit 6-DOF Camera Integration Design for Iron Skies

### 5.1 Coordinate Mapping onto `CockpitLookModel`

In `Main.cs` and `MultiplayerMain.cs`, the cockpit basis (`cockpitBasis`) has:
- `+X` = aircraft right wing
- `+Y` = aircraft dorsal up (pilot spine axis)
- `+Z` = aircraft aft (behind the pilot; `-Z` is forward through the gunsight)

Head rotation (`CockpitLookModel` + optional head roll) applies strictly in local cockpit coordinates:
1. **Yaw:** `CockpitLookModel.ClampYaw(yawRad)` -> `[-145°, +145°]` (`±2.530727 rad`), rotated around `cockpitBasis.Y` so turning the head during a bank rotates cleanly around the pilot's spine.
2. **Pitch:** `CockpitLookModel.ClampPitch(pitchRad)` -> `[-0.9, +1.25]` rad (`[-51.6°, +71.6°]`), rotated around `look.X`.
3. **Roll (head tilt):** Soft clamp `[-25°, +25°]` (`±0.4363 rad`), rotated around `look.Z` after yaw and pitch. Keeping roll optional/scaled (default `0.5x` or toggleable) prevents disorientation in steep climbs while letting pilots tilt naturally when looking over the sill.

### 5.2 Per-Aircraft 3-DOF Head Translation Envelope

Unclamped 6-DOF translation (`X, Y, Z`) lets the camera clip through canopy glass, armoured headrests, or fuselage coaming (`_camera.Near = 0.05f`). Each cockpit datum in `Main.cs` (`eyeHeight`, `aft`, and aircraft-specific eye vectors in `FighterCockpit.cs`) should pair with a symmetric/asymmetric `CockpitHeadBox` in aircraft-local metres:

| Aircraft Class | Lateral `dx` (m) | Vertical `dy` (m) | Fore/Aft `dz` (m) | Rationale |
| --- | --- | --- | --- | --- |
| **Bubble-canopy fighters** (`p51d-25`, `p47d-25`, `tempest-v`, `typhoon-1b`) | `±0.14` | `[-0.08, +0.10]` | `[-0.18, +0.08]` | Wide lateral lean to look past nose/wing root; tight aft limit (`+0.08`) stops at headrest/seatback. |
| **Framed/razorback canopies** (`spitfire-mk9`, `spitfire-mk14`, `bf109-g6`, `fw190-a8`, `me262-a1a`) | `±0.11` | `[-0.07, +0.08]` | `[-0.16, +0.06]` | Narrower greenhouse/Malcolm hood clearance keeps camera `>= 0.06 m` inside glazing (`Near = 0.05 m`). |
| **Twin-seat / wide cockpit** (`mosquito-fb6`, `p38j`, bombers) | `±0.15` | `[-0.09, +0.11]` | `[-0.20, +0.08]` | Extra room to lean laterally toward port window or gunsight offset (`MosquitoEye.X`). |

Translation clamping uses smooth soft-knee clamping near the envelope boundary (or hard `DeterministicMath.Clamp` inside `CockpitHeadBox`) before adding `cockpitBasis.X * dx + cockpitBasis.Y * dy + cockpitBasis.Z * dz` to `eye`, after `_seatHeight` and `SpitfireCockpitMotionModel` pilot-life offsets.

### 5.3 Coexistence, Arbitration & Determinism

- **Strictly render-layer only:** `AircraftSimulator.Step` never reads head-tracking state. `--takeoff-test`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, and replay hashes remain 100% deterministic and bit-identical even if a head tracker is active on the user's machine.
- **`--lock-cockpit-look` override:** Automated screenshot and cockpit smoke harnesses (`tools/cockpit_smoke_test.sh`, `--look-yaw`, `--look-pitch`, `--lock-cockpit-look`) MUST ignore live head-tracker input so CI/visual-proof renders are never perturbed by a plugged-in tracker.
- **Arbitration with Mouse / Keyboard / HAT:**
  - When head tracking is **enabled and actively receiving packets** (not paused, not timed out): tracker pose acts as the base cockpit look offset; optional additive trim from mouse/HAT or automatic suppression of mouse-drag conflict (configurable: `TrackerOnly` vs `TrackerPlusTrim`).
  - Pressing `FlightAction.LookCenter` (`Kp5` / `Home`) or `HotasButton.CameraCenter` sets a software zero-offset (`trackerZeroPose`) so the player can recenter without leaving the game, even if OpenTrack's own hotkey isn't mapped.
- **`CockpitFovModel` & `SpitfireCockpitMotionModel` coexistence:**
  - `CockpitFovModel` (`Wide 88°` / `Normal 72°` / `Zoom 42°`) stays independent: leaning forward (`-dz`) physically moves the eye closer to the reflector gunsight while FOV zoom narrows angular magnification.
  - `SpitfireCockpitMotionModel` (`PilotLifeOffsets`: engine vibration + G-load head sag) adds cleanly on top of the head-tracked eye position and pitch, or optionally reduces G-sag amplitude (`0.5x`) when 6-DOF tracking is live so physical head movement and virtual G-head-drop don't fight.

### 5.4 Lock-Free Zero-Allocation Threading Model

`Main._Process` must never block on socket I/O or allocate managed memory per frame:
- A dedicated background `Thread` (`IsBackground = true`, started only when `GameSettings.HeadTrackingEnabled` is true and stopped cleanly on `_ExitTree`) loops on `Socket.ReceiveFrom` into a single pre-allocated `byte[64]` buffer.
- After validating `received == 48` and `IsFinite`, it writes `X, Y, Z, Yaw, Pitch, Roll, TimestampTicks` into a double-buffered struct (or `Interlocked` sequence-locked struct — two `long` sequence counters around a `HeadTrackingRawSample` value type).
- `Main._Process` polls the latest sample with **zero locks, zero sockets calls, and zero heap allocations**.

### 5.5 Settings, UI & Controls

Persist under `[head_tracking]` in `user://settings.cfg` (`GameSettings.cs`):
- `enabled` (`bool`, default `false`)
- `protocol` (`"opentrack_udp"` | `"freetrack_win"` | `"auto"`, default `"opentrack_udp"`)
- `udp_port` (`int`, default `4242`, range `1024..65535`)
- `yaw_scale`, `pitch_scale`, `roll_scale`, `translation_scale` (`float`, default `1.0`, `roll_scale = 0.5`)
- `enable_6dof_translation` (`bool`, default `true`)
- `enable_roll` (`bool`, default `true`)
- `smoothing_hz` (`float`, optional exponential low-pass cutoff; default `0` = raw, trust OpenTrack's Accela filter)
- Add `FlightAction.HeadTrackToggle` (pause/resume tracking in-flight) and `HotasButton.HeadTrackToggle`, while reusing `FlightAction.LookCenter` / `HotasButton.CameraCenter` for in-game zeroing.

## 6. Phased Spec Roadmap & Verification Plan

| Phase | Scope | Key Deliverables | Verification |
| --- | --- | --- | --- |
| **Phase 1: OpenTrack UDP + 6-DOF Clamp** | Linux & Windows | `HeadTrackingModel` in `IronSkies.FlightModel` (6-DOF clamping, `CockpitHeadBox`, software zeroing, smoothing, timeout); `OpenTrackUdpReceiver` in `game/scripts/Input/` (zero-alloc background reader); `GameSettings` + Settings UI toggle/port + `Main`/`MultiplayerMain` wiring. | xUnit tests (`HeadTrackingModelTests` incl. `AllocationProbe == 0`, envelope clamping, NaN safety, zeroing); Python synthetic OpenTrack UDP sender smoke test verifying `--lock-cockpit-look` immunity and live camera movement; `run_gates.sh` full pass. |
| **Phase 2: Windows FreeTrack 2.0 Bridge** | Windows native zero-config | Read-only `FreeTrackMemoryReceiver` (`FT_SharedMem` / `FT_Mutext`) behind `OperatingSystem.IsWindows()`, `"auto"` protocol selection (prefer UDP if packets arrive, else `FT_SharedMem`). | Cross-compile check (`export_builds.sh` Windows + Linux), unit test for `FTHeap` byte-layout parser using a synthetic `MemoryMappedFile` / span fixture. |
| **Phase 3: Per-Aircraft Head-Box Tuning & Canopy Audits** | All cockpit aircraft | Author `CockpitHeadBox` bounds in aircraft/cockpit definitions (`FighterCockpit.cs` / aircraft JSON), verify extreme `±145°` yaw + max `dx/dy/dz` corners in `spitfire-mk9`, `p51d-25`, `bf109-g6`, `fw190-a8`, `p47d-25`, `typhoon-1b`, `tempest-v`, `me262-a1a`, `p38j`, `mosquito-fb6`. | Automated corner-pose screenshot sweep (`--air-start --camera cockpit --lock-cockpit-look`) inspected to confirm zero canopy/headrest clipping and unobstructed gunsight lean-in. |
