# 0007 — Chase (fly-by) camera orbits at a fixed radius

**Status:** done
**Updated:** 2026-11-28
**Area:** rendering, input

## Goal

Make the flying game's chase ("fly-by") camera a rigid orbit around the aircraft's
centre of gravity. Right-drag spins the camera around the aircraft at exactly the
distance set by the mouse wheel; the aircraft stays centred and the same size at every
orbit angle, and the nose-on (front) view is reachable. This matters because the
external view is how the player and the art pipeline judge the aircraft, and the current
camera cannot show the front at all.

## Current state

The chase camera lives in `game/scripts/Main.cs` (`UpdateCamera`, the `Chase` branch;
`_chaseYaw`/`_chasePitch`/`_chaseDistance`). `--chase-yaw/--chase-pitch/--chase-distance`
and the mouse-wheel zoom set the orbit. The offset direction is built correctly from
the aircraft's horizontal back axis, world up and the orbit angles, so the *offset*
length is exactly `_chaseDistance`.

Two defects remain in how that offset is applied:

1. **World-space position smoothing.** The camera position is exponentially lerped
   toward the desired point with a time constant of ~1/6 s
   (`1 - exp(-6 * delta)`). Because the desired point moves with the aircraft, the
   camera settles ~`speed / 6` metres behind it — about 20–30 m at cruise speed. The
   error is along the aircraft's velocity, so relative to the aircraft the camera is
   displaced by a different vector at every orbit angle:
   - yaw 0 (astern): the lag pushes the camera farther away (~35–50 m);
   - yaw ±90: the aircraft is displaced sideways in frame and farther away;
   - yaw 180: the lag cancels the 26 m front offset, so the camera sits on or behind
     the aircraft and **the front view is unreachable** even though the maths places
     it in front.
2. **Aim point 8 m ahead of the CoG** (`position + forward * 8`). This offsets the
   aircraft from the frame centre in every non-axial view and reinforces the
   perception that the distance changes as the camera orbits.

## Requirements and constraints

- The camera must stay at a constant Euclidean distance from the aircraft CoG for any
  yaw/pitch while the aircraft is flying. Only the mouse wheel (and the `--chase-*`
  CLI, `Home`, `R` resets) may change `_chaseDistance`.
- The terrain clamp stays as a safety: if the orbit would put the camera below
  `ground + 3 m`, it is raised. This is the only allowed distance deviation away from
  the ground, and it must not be smoothed through the terrain.
- Aim at the aircraft CoG so the model stays centred at every angle.
- Keep the aircraft-relative orbit (yaw 0 = astern) and the existing pitch limits
  (`-12°…85°`); do not change the cockpit/top cameras.
- Right-drag must be able to spin through a full turn regardless of window size; the
  cursor is captured during the drag and released on button-up and on focus loss.
- Determinism and the flight model are untouched; no `src/` changes. No new assets.

## Plan

1. [x] Rigid orbit: build the camera position directly from the current aircraft state
       (no world-position lerp), aim at the CoG, keep the single terrain clamp and
       delete `_snapCamera`.
2. [x] Capture the mouse during the right-drag orbit so yaw can pass 180° on any window
       size; restore the cursor on release and focus loss.
3. [x] Verify with `--air-start --chase-yaw {0,90,180,270}` screenshots (same apparent
       size, aircraft centred, 180 shows the nose), the build, `dotnet test`, the takeoff
       and mission smoke tests, and the multiplayer smoke test.

## Acceptance and verification

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test

godot --headless --path game scenes/Main.tscn -- --takeoff-test   # ~832 m
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
./tools/net_smoke_test.sh 7801
```

Visual: with the same `--chase-distance`, four `--screenshot` runs at yaw 0/90/180/270
and `--chase-pitch 15` show the aircraft at the same pixel size and centred; the
yaw 180 frame shows the propeller/nose. A temporary debug print measured the
camera→CoG distance at exactly **26.00 m** for yaw 0/90/180/270 at pitch 15° and for
pitch −12°/60° at yaw 45°, against a requested `--chase-distance 26`.

## Risks and decisions

- Removing the world-space smoothing is deliberate: smoothing a moving target is what
  breaks the orbit. The aircraft visual and the camera both read the same sim state, so
  the relative view stays smooth without a lerp (the terrain streams behind it).
- The ground safety clamp can still shorten the view close to the terrain; it is a
  hard clamp, not a smoothed distance change.
- Mouse capture is scoped to the right-drag in `Main.cs`; the gallery keeps its own
  cursor handling.

## Remaining work

None — closed 2026-11-28. The chase camera is rigid; the only distance deviation is the
`ground + 3 m` safety clamp close to the terrain.

## Changelog

- 2026-11-28 — spec created; branch `feature/0007-chase-camera-orbit`.
- 2026-11-28 — `Main.UpdateCamera` (chase branch) places the camera directly on the
  orbit sphere and aims at the CoG; removed the world-space lerp, `_snapCamera` and the
  now-dead camera shift in `UpdateRenderOrigin`. Debug measurement 26.00 m at every
  tested yaw/pitch; yaw 180 renders the nose at the same size as yaw 0.
- 2026-11-28 — right-drag captures the mouse for unbounded orbit yaw and restores it on
  release, application focus-out and window focus-out. Verified: build clean,
  `dotnet test` 115/115, takeoff 832 m, mission `landed=1`, `--precision-test` PASS,
  multiplayer smoke test passed, licences clean.
