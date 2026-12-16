---
updated: 2026-12-16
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

- **Reimport before any GLB visual check:** Running Godot directly after editing/rebuilding `.glb` models serves stale cached meshes from `game/.godot/imported/`. Always run `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` first.
- **Isolate Godot with an absolute `XDG_DATA_HOME`:** Never invoke `godot` without an **absolute** `XDG_DATA_HOME` (e.g. `XDG_DATA_HOME="$PWD/build/gates/xdg"` or `"$HOME/.cache/iron-skies/<lane>/xdg"`). Per the XDG Base Directory spec, a relative `XDG_DATA_HOME` is ignored and Godot silently falls back to `~/.local/share/godot/app_userdata/Iron Skies/settings.cfg`, tainting takeoff goldens and active theatre selection.
- **Serialize GPU & Blender locks:** Always wrap GPU/windowed Godot captures in `flock /tmp/iron-skies-gpu.lock ...` and Blender builds/checks in `flock /tmp/iron-skies-blender.lock blender ...`. Never take `/tmp/iron-skies-gpu.lock` inside `--headless` gates.

## Owner Feedback & Lessons Learned

- **`ArrayPool<byte>.Shared` 1 MiB cap trap (`ForestTileData.cs`):** .NET `ArrayPool<byte>.Shared` refuses to pool arrays `> 1 MiB` (`1,048,576` bytes), so gzip decompression buffers for 2–12 MiB forest tiles silently fell straight onto the LOH on every tile crossing. Use a dedicated `ArrayPool<byte>.Create(16 * 1024 * 1024, 4)` (`DecodePool`) with a realistic `3×` initial estimate for multi-MB tile decoders, and pool `8.4 MB` height tiles in `TiledDetailTerrain._samplePool`.
- **Daytime `sky_atmosphere.gdshader` `time_sec` cubemap trap (`SkyAtmosphereApplier.cs`):** Writing `time_sec` on the sky `ShaderMaterial` every frame during non-calm daytime weather forces Godot Forward+ to re-bake the sky reflection/irradiance cubemap every frame even though `time_sec` is only sampled for night star twinkle. Gate `ParamTimeSec` on `NightFactor > 0.005f || aurora.Active` and dirty-check all sky/terrain weather uniforms (`TerrainWorld.SetSkyAndSun`, `WeatherVisualController`).
- **Gen2 catalog object-graph bloat & premature `GC.Collect(2)` (`CompactStructureCatalog.cs`, `Main.cs`):** Storing ~1.08M+ catalog entries as `Dictionary<long, List<Entry>>` with per-entry `string` paths keeps ~8–10M managed references permanently in Gen2, inflating Gen1 pause scans to `28–38 ms`. Pack static catalogs into reference-free value-struct arrays (`CompactStructureCatalog`) and run `GC.Collect(2)` in `Main.CompactHeapForFlight()` **after** all spawn streamers (`_terrain`, `_forests`, `_structures`, obstacles, `_airfields`) finish, not inside `ForestStreamer.Prewarm()`.
- **4K UHD SSAO + MSAA 2× frame-budget trap (`GraphicsQualityApplier.cs`):** On 4K viewports (`>= 4.5M` px), `High` preset SSAO (`2.30 ms`) + MSAA 2× (`1.71 ms`) consume `4.01 ms` alone and knock 160 Hz (`6.25 ms`) cards into oscillating VSync drops. Use `GraphicsQualityApplier.IsUhdHighViewport` to switch 4K `High` (`Automatic` anti-aliasing) to FXAA + disable SSAO + `SoftMedium` shadows (`9.70 -> 6.29 ms / 159.0 fps`) while leaving `<= 1440p` and `Ultra` unchanged.
- **`--look-yaw` / `--look-pitch` units & HOTAS D-pad trap (`Main.cs`, `HotasInput.cs`):** Both `--look-yaw` and `--look-pitch` take **radians** (`-1.5708` for 90° right, `-0.18` for ~10° down toward the landscape), NOT degrees — passing `-90` for yaw wraps wildly. Unrecognized HOTAS/flight sticks (e.g. VKB Fat Mamba) often hold latched switches on raw button indices `11`–`14` (`JoyButton.DpadUp/Left`), so `HotasInput.Poll` must gate the unbound D-pad HAT fallback with `Input.IsJoyKnown(device)` and automated test/benchmark modes lock camera look against live peripherals.
- **`--forests-test` hangs without quit limit:** Always pass `--quit-after` or a bounded route script when invoking `--forests-test`; bare `--forests-test` stays running indefinitely.
- **`Trim*` vs `Look*` key collision (`FlightInput.cs`):** Users frequently bind Numpad `Kp2/4/6/8` to elevator/aileron trim, which collides with default `LookDown/Left/Right/Up`. Keep camera look checks guarded with `!FlightInput.ConflictsWithFlightAction(...)` so trimming never pitches external cameras straight up.
- **Worktree cleanup order:** Always run `git worktree remove <path>` **before** `git branch -d <branch>`; Git refuses to delete a branch checked out in any worktree. Note worktrees must never commit `game/default_bus_layout.tres` or `game/assets/terrain/*.import` touched by `godot --import` — run `git checkout -- game/default_bus_layout.tres game/assets/terrain` after imports.
- **`pgrep -f` self-match trap:** Always anchor `pgrep -f` patterns with `^` (e.g., `^godot `). Unanchored `pgrep -f` matches the shell waiting loop itself and hangs forever.
- **Conflict guard before builds/gates:** Running `dotnet build` or Godot on an unresolved conflict leaves the previous `IronSkies.Game.dll` on disk and silently tests stale code. Always check `git diff --diff-filter=U` (automated in `tools/run_gates.sh`).
- **Scripted `--autopilot` uses `SteadyCruiseAutopilot` (`Main.cs`, `SteadyCruiseAutopilot.cs`):** Never route low-altitude showcase/capture `--autopilot` through AI `BomberPilot`, which enforces a hardcoded `< 300 m` `0.3 rad` pull-up and full-authority stick gains; `SteadyCruiseAutopilot` preserves the auto-trimmed cruise throttle and slew-rate-limits stick/rudder at `0.30 / s`.
- **Missing local build in main checkout after merge:** `game/IronSkies.Game.csproj` and `game/.godot/imported/` must be rebuilt + reimported in `/home/pavel/GitHub/iron-skies` after merging branches to `main`, or the owner launches stale binaries when testing locally.
- **`--globe` auto-trim UTM30 easting overflow (`Main.cs`):** `GlobeFlight.ContactAt(point)` expects local offsets from `_integrationFrame.Origin`, whereas `_sim.State.Position` holds UTM30 grid coordinates before `ResetPoseFromGrid`. Calling `AirborneSpawnTrimmer.SolveAndSettle` directly with far eastern/southern UTM30 coords (e.g. Giza) throws `ArgumentOutOfRangeException: Outside supported extended zone-30 grid`; zero horizontal `(X, Y)` to `(0, 0, Z)` across `SolveAndSettle` and restore before `ResetPoseFromGrid`.
- **Never place `.gdignore` in exported terrain/asset directories:** Godot skips `.gdignore` directories during export packing even when paths are listed in `export_presets.cfg` `include_filter`. Keep `game/assets/terrain/` `.gdignore`-free and rely on `tools/run_gates.sh` skipping `--import` when no Godot-imported resource changed (or `--force-import`).
- **Structure manifest bounds filtering (`StructureStreamer.cs`, `StructureObstacleField.cs`):** Regional theatres (`HalfExtent < 1,000,000 m`) filter `game/assets/terrain/*/structures/manifest.json` using header `origin` + `boundsMeters` (read from the leading 16 KiB prefix) before deserializing cells, and `Main.cs` hands `StructureStreamer`'s parsed catalog to `StructureObstacleField.FromPreloaded` so manifests are never parsed twice. Any new structure generator format must keep `origin` and `boundsMeters` near the top of `manifest.json` (or omit both so `TryReadManifestBounds` falls back safely to unbounded).
- **Airfield catalog compilation & QA (`tools/airfields/`):** Never hand-edit `game/assets/airfields/airfields.json` alone — edit `tools/airfields/profiles.json` or `tools/airfields/regions/*.json`, recompile with `python3 tools/airfields/build_airfield_catalog.py`, and verify with `--check` plus `python3 tools/check_airfields.py --landmarks --dem --water` (catches DEM slope `> 4–5%`, water hits, landmark collisions, and legacy `airfield` drift). Start locations for airfields are generated dynamically from `AirfieldCatalog` via `StartLocationCatalog.FromAirfieldCatalog` — do not duplicate airfields in `start_locations.json`.
- **Zero-allocation hot-path probes (`AllocationProbe.cs`):** Always wrap hot-path allocation assertions in `AllocationProbe.MinAllocatedBytes(...)` instead of a bare single `GC.GetAllocatedBytesForCurrentThread()` bracket; .NET tiered-JIT OSR bookkeeping occasionally charges ~7 KiB once on the measuring thread.
- **Unclamped negative gun/turret cooldown trap (`WeaponSystem.cs`, `GunnerSystem.cs`):** Never decrement `Cooldown -= dt` unconditionally while a gun or bomber turret is idle/out of range — flying 20–30 s before firing builds `-30 s` debt and dumps the entire magazine at 240 RPS/slot on first trigger pull or range entry. Clamp idle `Cooldown` to `>= 0.0` and skip per-part `FindChild` scans in `AircraftVisual.SyncAirframeDamage` (single pass via `CachePartNodes`).
- **Runtime SDFGI freeze on `Ultra` (`GraphicsQualityApplier.cs`):** Because Spec 0031 sets `GIMode.Disabled` on all terrain, forest, water, and structure meshes, toggling `environment.SdfgiEnabled = true` at runtime freezes Godot on Vulkan SDFGI shader compilation + 6-cascade voxelization with negligible outdoor benefit; keep `environment.SdfgiEnabled = false` at runtime and cap runtime shadow atlas size at `4096`.
- **`CombatVisual` bounded `CustomAabb` frustum-cull trap (`CombatVisual.cs`, `Main.cs`, `MultiplayerMain.cs`):** `MultiMeshInstance3D` nodes with a bounded `CustomAabb` (such as tracers, smoke ribbons, and impacts) must live in render-origin-shifted coordinates (`TopLevel = true` + `SimBridge.ToGodot(pos, RenderOrigin)`), never raw absolute ENU under `_worldRoot`, or Godot frustum-culls them everywhere beyond the AABB radius from `(0, 0)`.
- **End-on cockpit tracer slit collapse (`spitfire_tracer.gdshader`, `tracer_streak.gdshader`, `tracer_smoke.gdshader`):** Expanding `skip_vertex_transform` tracer/smoke quads purely along 1D `cross(seg_dir, view_dir)` collapses nearly-collinear cockpit views (`foreshorten -> 0`) into a zero-height horizontal slit; always expand along BOTH `right_dir` and `along_dir` with an axial capsule floor when `foreshorten` is small.
- **Render-thread `Texture2Drd` Set 3 invalidation / white sea (`VolumetricCloudsCompositorEffect.cs`, `water_plane.gdshader`):** Never call `rd.FreeRid()` synchronously on a `Texture2Drd`-backed RID or mutate `TextureRdRid` inside `CompositorEffect._RenderCallback` (`PreTransparent`); on window resize/maximize or quality changes, synchronously freeing `cloud_vol_tex` invalidates `water_plane.gdshader` Set 3 descriptors and substitutes Godot's `(1,1,1,1)` white fallback texture. Defer-retire replaced RIDs by 6 frames and publish fresh `Texture2Drd` instances on the main thread.
- **`MultiMesh.SetInstanceTransform` synchronous GPU readback stall (`ForestStreamer.cs`):** Calling `SetInstanceTransform` even once on a populated/large-capacity `MultiMesh` (`count <= 512` upload shortcut) triggers Godot Forward+ `_multimesh_make_local -> RD::buffer_get_data` (`12–15 ms` main-thread stall). Always bulk-upload via `MultiMesh.Buffer = _sharedBuffer` and cap large layers (`count > 512 || cap >= 16384`) to `1/frame`.
- **Godot `--render-thread separate` sync & RID leak trap (`project.godot`):** Experimental in Godot 4.7.2; `ViewportGetMeasuredRenderTime*` (`FrameClockGovernor` / traces) stalls `_Process` on `RenderingServer` (`0.41 → 17.50 ms`), `VolumetricCloudsCompositorEffect` leaks RD RIDs on exit (`free_rid` must run on render thread), and frame pacing/max regresses. Keep `Safe`.
- **Regional single-file `ortho.jpg.bin` `[164, 201, 131]` fallback patches (`check_ortho_tiles.py`, `rebuild_regional_ortho.py`):** Older single-file regional orthos (like `france-northwest-1944`) can contain Sentinel-2 mosaic holes filled with flat light green `RGB(164, 201, 131)` that appear beyond the streamed 3×3 `europe-30m-tiles-1944` window as `mid_tex` takes over. Validate both tiled and single-file bundles with `tools/check_ortho_tiles.py` and rebuild single-file regional orthos from clean 30 m tiles via `tools/rebuild_regional_ortho.py`.

## Key Entry Points

- Release gate runner: `tools/run_gates.sh` (`--changed main`, `--quick`, `--force-import`)
- Parallel Python test runner: `tools/run_python_tests.py`
- Docs health gate: `tools/check_docs.py`
- Wiki context resolver: `tools/wiki_for_paths.py`

## Verification

- Per-commit: run targeted checks for the modified subsystem only.
- Before merging any branch to `main`, run `./tools/run_gates.sh --changed main` (or full `./tools/run_gates.sh` for flight-model, aircraft data, `Main.cs`, multiplayer, or releases) and confirm clean `git status` after `--import`.
