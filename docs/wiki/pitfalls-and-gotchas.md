---
updated: 2026-12-12
covers:
  - "tools/**"
  - "game/scripts/**"
  - "src/**"
related_adrs:
  - "0001"
  - "0007"
  - "0009"
related_specs:
  - "0004"
  - "0026"
  - "0032"
---

# Operational Pitfalls & Gotchas

Hard-won debugging lessons so agents never repeat the same mistakes. Delete a bullet once the underlying trap is permanently removed.

## Non-Negotiable Invariants

- **Reimport before any GLB visual check:** Running Godot directly after editing/rebuilding `.glb` models serves stale cached meshes from `game/.godot/imported/`. Always run `XDG_DATA_HOME=build/gates/xdg godot --headless --path game --import` first.
- **Isolate Godot `XDG_DATA_HOME`:** Never invoke `godot` without `XDG_DATA_HOME=...` (use `build/gates/xdg` or `~/.cache/iron-skies/<lane>/xdg`). Unisolated Godot runs overwrite `~/.local/share/godot/app_userdata/Iron Skies/settings.cfg` and make takeoff goldens flaky.
- **Serialize GPU & Blender locks:** Always wrap GPU/windowed Godot captures in `flock /tmp/iron-skies-gpu.lock ...` and Blender builds/checks in `flock /tmp/iron-skies-blender.lock blender ...`. Never take `/tmp/iron-skies-gpu.lock` inside `--headless` gates.

## Owner Feedback & Lessons Learned

- **`ArrayPool<byte>.Shared` 1 MiB cap trap (`ForestTileData.cs`):** .NET `ArrayPool<byte>.Shared` refuses to pool arrays `> 1 MiB` (`1,048,576` bytes), so gzip decompression buffers for 2–12 MiB forest tiles silently fell straight onto the LOH on every tile crossing. Use a dedicated `ArrayPool<byte>.Create(16 * 1024 * 1024, 4)` (`DecodePool`) for multi-MB tile decoders.
- **`--look-yaw` / `--look-pitch` units & HOTAS D-pad trap (`Main.cs`, `HotasInput.cs`):** Both `--look-yaw` and `--look-pitch` take **radians** (`-1.5708` for 90° right, `-0.18` for ~10° down toward the landscape), NOT degrees — passing `-90` for yaw wraps wildly. Unrecognized HOTAS/flight sticks (e.g. VKB Fat Mamba) often hold latched switches on raw button indices `11`–`14` (`JoyButton.DpadUp/Left`), so `HotasInput.Poll` must gate the unbound D-pad HAT fallback with `Input.IsJoyKnown(device)` and automated test/benchmark modes lock camera look against live peripherals.
- **`--forests-test` hangs without quit limit:** Always pass `--quit-after` or a bounded route script when invoking `--forests-test`; bare `--forests-test` stays running indefinitely.
- **`Trim*` vs `Look*` key collision (`FlightInput.cs`):** Users frequently bind Numpad `Kp2/4/6/8` to elevator/aileron trim, which collides with default `LookDown/Left/Right/Up`. Keep camera look checks guarded with `!FlightInput.ConflictsWithFlightAction(...)` so trimming never pitches external cameras straight up.
- **Worktree cleanup order:** Always run `git worktree remove <path>` **before** `git branch -d <branch>`; Git refuses to delete a branch checked out in any worktree. Note worktrees must never commit `game/default_bus_layout.tres` or `game/assets/terrain/*.import` touched by `godot --import` — run `git checkout -- game/default_bus_layout.tres game/assets/terrain` after imports.
- **`pgrep -f` self-match trap:** Always anchor `pgrep -f` patterns with `^` (e.g., `^godot `). Unanchored `pgrep -f` matches the shell waiting loop itself and hangs forever.
- **Conflict guard before builds/gates:** Running `dotnet build` or Godot on an unresolved conflict leaves the previous `IronSkies.Game.dll` on disk and silently tests stale code. Always check `git diff --diff-filter=U` (automated in `tools/run_gates.sh`).
- **Missing local build in main checkout after merge:** `game/IronSkies.Game.csproj` and `game/.godot/imported/` must be rebuilt + reimported in `/home/pavel/GitHub/iron-skies` after merging branches to `main`, or the owner launches stale binaries when testing locally.

## Key Entry Points

- Release gate runner: `tools/run_gates.sh`
- Docs health gate: `tools/check_docs.py`
- Wiki context resolver: `tools/wiki_for_paths.py`

## Verification

- Before merging any branch to `main`, run `./tools/run_gates.sh --jobs 2` in an isolated merge worktree and confirm clean `git status` after `--import`.
