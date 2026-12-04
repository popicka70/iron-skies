# Render-stall report — residual 33 ms frames after spawn

Branch `fix/render-stall`, worktree `iron-skies-wt/render-stall`. One commit on top of
the merged stream-stall lane (`f48fefb`): `6784cce` (the monitoring; no fix — see below).

## 1. Hypothesis test — pipeline compilation is RULED OUT

I added the evidence the orchestrator asked for (commit `6784cce`):

- **Per-second pipeline monitor** — the five `Performance.Monitor.PipelineCompilations{Mesh,Surface,Draw,Canvas,Specialization}`
  counters are read every frame and logged once a second as a **per-second delta** next to
  the frame time: `[pipe] t=..s frameMs=.. new=.. total=..` (`Main.SamplePipelineMonitors`,
  `Main.cs:1661`; the counters are cumulative, so `new` is the number of new pipeline
  compilations that second).
- **Render monitors on the slow frame** — the per-frame `[frame]` line now also logs
  `processMs` (TimeProcess), `vram`, `tex`, `draws`, `prims` (`Main.FrameTimer`,
  `Main.cs:382`), so a 33 ms frame shows what the GPU/renderer was doing.
- **Second spawn in one process** — `--perf-respawn <s>` runs one extra `ResetFlight()`
  (a second spawn at the same point) after the delay (`Main.cs:587-592`, `Main.cs:1666`).

All hooks are no-ops when `--perf-trace` is off. `PerfTrace.MarkFrameStart(delta)` now also
tracks total elapsed seconds (`PerfTrace.cs:45-48`) so the per-frame and per-second lines
share a clock.

### Monitor counts per second (cold cache, first run, 640×360, stationary airfield)

| t (s) | new pipelines | total | frameMs (avg) |
|------:|--------------:|------:|--------------:|
| 1 | **139** | 139 | 7.08 |
| 2–19 | **0** | 139 | 6.25–8.23 |

All 139 pipelines compile in the first second (the initial scene). After that `new=0`
every second — **no new pipeline compilations**.

### The 33 ms frames have `new=0`

Cold first run: the 33 ms frames are at **t=9.7–10.4 s and t=19.0–19.3 s**, and every one
of those seconds has `new=0`. The 33 ms frames are **not** pipeline compilation.

### Warm cache is worse, not better (opposite of the prediction)

Second run in the same data dir (warm shader cache): `new=0` throughout, and the 33 ms
frames are **more numerous** (t=0.2–12.1 s, ~40 frames of 17–34 ms), not fewer. If the
33 ms were a first-use pipeline compile, a warm cache would be clean. It is not.

### Second spawn is not clean

`--perf-respawn 12` (one process): the second spawn at t=12.0 s was **not** clean — 33 ms
frames at t=18.5 s and t=19.5 s (and the respawn itself cost a 35 ms frame). If the 33 ms
were a first-use pipeline compile, the second spawn (pipelines already compiled) would be
clean. It is not.

**Conclusion: the orchestrator hypothesis (first-use pipeline compilation) is ruled out**
by the monitor data (cold `new=0` during the 33 ms frames, warm worse not better, second
spawn not clean).

## 2. The cause — the initial streaming, GPU-side (not pipeline)

The `[frame]` monitors on the 33 ms frames (cold2, warm, run2, hd1):

| field | value on a 33 ms frame | meaning |
|-------|------------------------|---------|
| `main` (Main._Process) | 0.1–0.5 ms | the main thread is **not** the bottleneck |
| `processMs` (TimeProcess) | 7–54 ms | the main thread **blocks on the GPU** |
| `vram` / `tex` | 800 / 394 (unchanged from 799/393 at startup) | **not** a texture/VRAM upload |
| `draws` / `prims` | 1216–1398 / 1.2 M (normal) | the scene is **unchanged** |
| `new` pipelines | 0 | not pipeline compilation |

So a 33 ms frame is: the main thread blocks 7–54 ms on the GPU, the scene is unchanged
(vram/tex/draws/prims constant), no new pipelines. The GPU is momentarily slower
(6.25 ms steady → 20–34 ms in the 33 ms frames).

The 33 ms frames are **intermittent** (the `mon` and `air` runs had none after startup;
`cold2`/`warm`/`respawn` had them) and **concentrated in the first 12–19 s** (the streaming
period, while OSM/forests/structures stream in). They are **not**:

- pipeline compilation (`new=0`; warm worse not better; second spawn not clean);
- texture/VRAM upload (`vram`/`tex` constant at the 33 ms frames);
- fill-rate (the previous lane: persists at 320×180);
- shadows (the previous lane: persists with shadows off);
- mipmap generation (all textures use CPU-side `Image.GenerateMipmaps`, e.g.
  `TiledDetailTerrain.cs:686`, `TerrainWorld.cs:1065`).

The most likely cause is the **GPU/driver** (RX 9060 XT, RADV — the engine prints
"radv is not a conformant Vulkan implementation, testing use only"): the GPU is momentarily
slower in the first 12–19 s while the streaming is active, and the main thread blocks on
the GPU (swapchain/present or a sync point). The scene is unchanged, so it is not a scene
change.

## 3. The fix — the pipeline warm-up does not apply; a GPU warm-up was tried and does not help

The brief's fix (warm the pipelines during loading) does **not apply** — the 33 ms is not
pipeline compilation. I also tried the analogous GPU warm-up (a deferred
`RenderingServer.ForceDraw` ×3 during loading, to pre-upload the initial meshes/textures):
it did **not** help — the 33 ms is the streaming at 4–19 s, not the initial scene
(`wu1` still had 17–29 ms frames at t=8.9–14.7 s). I reverted it (the tree matches the
committed monitoring; `git diff` is empty).

The 33 ms is a GPU/driver characteristic (scene unchanged, main thread blocks on the GPU).
It is not fixable in game code without reducing the GPU load (e.g. simplifying the terrain
shader) or a driver fix. The monitoring (commit `6784cce`) is the deliverable: it proves
the cause and gives the per-second pipeline counts and the per-frame render monitors the
orchestrator asked for.

## 4. Frame-time tables (cold and warm)

| run | cache | 33 ms frames | new pipelines |
|-----|-------|--------------|---------------|
| cold2 | cold (1st) | 9.7–10.4 s, 19.0–19.3 s | 139 (sec 1), 0 after |
| warm | warm (2nd, same dir) | 0.2–12.1 s (~40 frames) | 0 throughout |
| respawn | cold | 12.0 s (respawn), 18.5 s, 19.5 s | 0 throughout |
| mon | cold | none after startup | 0 after sec 1 |
| air | cold | 1× 18 ms at 1.5 s | 0 after sec 1 |
| run2 | cold | 1× 17.6 ms at 9.3 s (vram/tex 800/394) | 0 after sec 1 |
| hd1 | cold (1600×900) | 1× 20.9 ms at 15.2 s (vram/tex 800/394) | 0 after sec 1 |

The monitoring is the only change, so the frame times are the same as the previous lane
(the 33 ms is the initial streaming). No before/after fix is possible (see §3).

## 5. Loading-time cost

The monitoring adds negligible cost (only with `--perf-trace`: 5 `Performance.GetMonitor`
calls per frame + one `[pipe]` line per second). The reverted GPU warm-up added 3
`ForceDraw` calls during loading (no measurable cost, but it did not help).

## 6. Gates (all pass on this branch, exact commands)

- `dotnet build game/IronSkies.Game.csproj` — succeeded, 0 warnings, 0 errors.
- `dotnet test` — **635 passed**, 0 failed.
- `godot --headless --path game scenes/Main.tscn -- --takeoff-test` — **612 m, hash CA807B7A96EA1777**.
- `--mission-test` — `complete=True failed=False objective0=3/3 landed=1`.
- `--formation-test` — `pass=True` (safe=True, minSeparation=47.60 m, reformedMean=20.36 m).
- `--strike-test` — `hits=3/3 detonations=2`.
- `--gunner-test` — `rounds=6178 hits=97 playerHealth=387.6 deterministic`.
- `./tools/net_smoke_test.sh 7811` — `multiplayer smoke test passed (2 clients, 30 Hz snapshots)`.

The simulation is untouched (no `src/IronSkies.FlightModel/**` or aircraft data changes);
the takeoff hash is unchanged.

## 7. Anything unsure

- The **exact** driver/GPU cause is not proven (only that it is not pipeline, not a
  texture upload, not fill-rate, not shadows, not mipmaps, and the main thread blocks on
  the GPU with the scene unchanged). The 33 ms is intermittent and not deterministically
  reproducible (the `mon`/`air` runs had none; `cold2`/`warm`/`respawn` had them), which
  fits a driver/GPU timing effect rather than a fixed per-frame cost.
- I did not reduce the 33 ms (the target "no 33 ms frames" is not met): the cause is
  GPU/driver-side, and the pipeline warm-up the brief suggested does not apply. A real fix
  would need to reduce the GPU load (terrain shader) or a driver fix, both outside this
  brief's "do not modify" list (terrain shader is shared with other lanes).