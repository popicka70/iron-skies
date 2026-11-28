# 0004 — Aircraft gallery and chase-camera fixes

**Status:** done
**Updated:** 2026-11-28
**Area:** rendering, tools, UI

## Goal

Give the player (and the art pipeline) an **in-game aircraft gallery**: a menu-accessible
scene that shows every shipped aircraft on a display stand, switchable without restarting
the game, photographable from any direction and any distance. It exists so the art review
and future geometry passes can be done inside the game engine instead of by restarting
`--air-start` runs, and so snapshots for the review docs can be taken in one batch run.

Two defects in the existing chase ("fly-by") camera are fixed as part of this work:

1. The camera distance from the aircraft changed with the aircraft's pitch attitude
   (the horizontal offset used a world-axis rotation of the aircraft's backward axis
   mixed with the aircraft's up vector, so the two were not orthogonal once the aircraft
   pitched).
2. The CLI `--chase-yaw` value was parsed as radians while `--chase-pitch` is parsed as
   degrees, so scripted views (e.g. nose-on at 180) were unreachable.

"Done" means:

- A gallery scene (`scenes/Gallery.tscn`) reachable from the main menu and via `--gallery`.
- All four airframes (Spitfire LF Mk IX, Bf 109 G-6, Ju 88 A-4, P-51D-25) selectable at
  runtime.
- Right-mouse-drag orbits, mouse wheel changes distance, predefined views selectable
  from a list (front, rear, both sides, top, 3/4 angles).
- A snapshot button saves a clean PNG of the current view; a CLI batch mode
  (`--gallery-shot-all`) renders every aircraft × every view in one run.
- The chase camera keeps constant distance at any aircraft attitude, and front views are
  reachable; snapshot tooling produces a camera-framed image series.

## Current state

- Aircraft LOD0 GLBs load via `AircraftVisual.Build(id)`; contract nodes
  (`Propeller`, `Gear*`, …) are resolved by name. Gear and flaps can be exercised via
  `UpdateExternal(rpm, flap, gear, delta)`.
- Main menu (`Launcher.cs`) dispatches scenes; `--screenshot` exists in `Main.cs` but
  only captures the flying view, once, after a delay.
- `tools/capture_aircraft_snapshots.sh` (uncommitted at spec creation) launches the game
  once per view per aircraft (28 launches) and lost all angle information to the
  chase-yaw radian bug; framing was poor.
- Chase camera lives in `Main.cs` (`_chaseYaw/_chasePitch/_chaseDistance`,
  `ApplyCameraLook`, camera positioning block).

## Requirements and constraints

- Reuse `AircraftVisual` so the gallery shows exactly what ships (materials, LOD0,
  damage decals off).
- Gallery runs on the local GPU like the game; no headless-only path.
- Determinism and the flight model are untouched; no changes to `src/`.
- Snapshots must not include menu UI or HUD (UI hidden during capture).
- Snapshots land in `docs/media/aircraft/snapshots/` (git-ignored? No — they are review
  artefacts and are committed as JPEGs, consistent with existing review sheets).
- Licence rules unchanged; no new assets, no new third-party code.

## Plan

1. [x] Fix the chase camera in `Main.cs`: constant-distance offset built from a
       world-horizontal back vector plus world-up height component; `--chase-yaw`
       parsed as degrees; `LookAt` up-vector guarded for near-vertical views.
2. [x] Gallery scene + script (`scenes/Gallery.tscn`, `scripts/Gallery.cs`): procedural
       sky/sun/fog/ground, aircraft list, nine predefined views, RMB-drag orbit, wheel
       and slider zoom, gear-down static pose, AABB-grounded placement, clear-frame
       snapshot button (S), aircraft re-selection without restart.
3. [x] Menu integration: "Aircraft Gallery" button in `Launcher.cs`; `--gallery` CLI flag;
       `--gallery-aircraft <id>`, `--gallery-view <name>`, `--gallery-yaw/pitch/distance`,
       `--gallery-shot <file>`, `--gallery-shot-all <dir>`, `--gallery-keep-ui` for
       scripted capture and UI checks.
4. [x] Rewrite `tools/capture_aircraft_snapshots.sh` to drive the gallery batch mode;
       regenerate `docs/media/aircraft/snapshots/` (36 JPEGs).
5. [x] Verify: build, `dotnet test` 115/115, gallery boots from menu and via `--gallery`,
       batch capture produces 4 aircraft × 9 views, takeoff test 832 m, licences clean.
       *(2026-11-28)*

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj` clean.
- `dotnet test` 115/115.
- `godot --headless --path game scenes/Main.tscn -- --takeoff-test` → success at ~832 m.
- Gallery boots both from the menu and via
  `godot --path game -- --gallery --gallery-shot-all /tmp/gallery-shots` producing one
  PNG per aircraft × view.
- Snapshot images show the aircraft centred, no HUD/UI, gear down.
- Chase camera: `--chase-yaw 180 --chase-pitch 0` yields a nose-on framing in the flying
  game; distance constant across pitch attitudes.

## Risks / decisions

- Gallery uses the same GLBs as the game; no separate art path to maintain.
- A procedural sky/disc ground is used instead of the terrain heightmap — gallery must
  stay independent of the streamed world so it works offline and fast.
- The flying chase camera keeps its gameplay feel (smoothing, terrain clamp); only the
  offset maths and the yaw units change.
- PNG snapshots from the gallery are review artefacts; the capture script downscales to
  JPEG like the existing review sheets.

## Remaining work

None — spec closed 2026-11-28. Follow-on accuracy work is tracked in
[`0005-aircraft-visual-differences.md`](0005-aircraft-visual-differences.md).

## Changelog

- 2026-11-28 — gallery, menu entry, CLI capture modes, chase-camera fix and the
  regenerated snapshot set are complete and verified. During the first in-engine review
  the game was found to be loading **stale Godot GLB imports** (cache from 06:44–07:19,
  GLBs rebuilt at 10:11), so the hero-pass models had never been shown in-engine; the
  capture script now runs `godot --headless --path game --import` first.
- 2026-11-28 — spec created; branch `feature/0004-aircraft-gallery`.
