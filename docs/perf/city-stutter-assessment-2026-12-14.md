# City-Stutter Diagnostic Assessment (Turning + Fast Camera Swing, 2026-12-14)

Root-cause investigation of heavy stuttering reported during low-altitude flight over large cities while looking sideways / swinging the camera with OpenTrack, turning hard in free flight against 2 opponents in fullscreen mode, even after lowering graphics presets.

## 1. Context & Test Setup

- **Reported scenario:** Free flight over a large European city at low altitude, turning hard against 2 bandits, swinging the view rapidly via OpenTrack in fullscreen mode, with heavy stuttering persisting after lowering graphics settings (`Medium` in `settings.cfg`).
- **Hardware & OS:** `AMD Ryzen 7 5800X3D` (8C/16T), `AMD Radeon RX 9060 XT (RADV GFX1200)`, Mesa `26.2.8`, Godot `4.7.2-stable`, 4K `3840×2160` `160 Hz` display in fullscreen (`VRR_ENABLED=1` verified on `crtc 437` via [`drm_vrr_probe.py`](../../tools/drm_vrr_probe.py)).
- **Flight & camera harness:** `spitfire-mk9` (`1x90gal-slipper`), `europe-1944`, London (`capital-london`, `300–450 m` AGL) and Brussels (`landmark-brussels-hotel-de-ville`, `350–450 m` AGL), June weather (`06-normandy-overlord-front`) plus clear-weather A/B, sustained banked turn (`--demo-controls 0.25,0.03,0.04,1.0`) and autopilot controls, wide fast OpenTrack sweep via [`opentrack_feed.py`](../../tools/opentrack_feed.py) (`±115°`–`±120°`, `1.8–2.2 s` period, ~`225–292 deg/s` RMS at `250 Hz` and `60 Hz`), plus live read-only UDP capture of the running OpenTrack process on `127.0.0.1:4242`.
- **Telemetry & profiling:** `--pacing-trace` (parsed via [`pacing_report.py`](../../tools/pacing_report.py)), `--perf-trace` (pipeline compilation and streaming subsystem counters), `--gpu-profile` (per-pass GPU breakdown), and A/B ablations (`--bandits 0`, clear sky, `--no-structures`, windowed VSync-off, default GC vs `DOTNET_GCgen0size=0x400000`).

## 2. Direct Verdicts

1. **Is it .NET GC?** **Yes — it is the primary cause of the `50–52 ms` macro-freezes.** Both `/home/pavel/Desktop/Iron Skies.desktop` and `~/.local/share/applications/iron-skies.desktop` invoked `/home/pavel/.local/bin/godot` directly without `DOTNET_GCgen0size=0x400000` (bypassing [`launch.sh`](../../tools/launch.sh)), leaving .NET on its default `48 MB` Gen0 budget. Lowering graphics quality does not eliminate GC pauses (`Low` still hit `5.59 ms` pauses with `gen0=4M`).
2. **Are our cities too detailed?** **Partially — they drive a >2× GPU swing (`6×–9×` draw-call swing) on every camera sweep across all presets.** Over central London, `StructureStreamer` holds `8.6M` triangles, `132,385` building instances, and `752` `GeometryInstance3D` nodes (`797 MB`). Swinging the view `±120°` while banked swings `draw_calls` from `~170–240` to `1,300–1,734` and pushes GPU time across the `6.25 ms` (`160 Hz`) VSync ceiling even on `Low` and `Medium` at 4K.
3. **Is it a limitation of Godot?** **Mostly no.** Mid-flight Vulkan pipeline compilations were `0–1` after startup (`--perf-trace`), and `render_cpu_ms` stayed `0.5–0.9 ms`. The main causes are engine-user code: running per-frame visual/FX/camera/weather updates on every `240 Hz` physics tick, 2-bandit catch-up cascades, synchronous obstacle cell decodes on cache miss, and .NET GC allocation pressure. Godot contributes only via the lack of built-in city occlusion culling and the inability to set `DOTNET_GCgen0size` from inside C# (and `godot --path game` ignoring `.runtimeconfig.json`).

## 3. Measured Results Across 13 Runs (R1–R3, 4K `3840×2160`)

| Run (`20–25 s` window, 2 bandits unless noted) | FPS | `p50` ms | `p95` ms | `p99` ms | `max` ms | `gpu` min–max ms | `draw_calls` min–max | `phys/tick` ms | Judder RMS ms | Max GC pause ms | Total alloc MB/s |
| --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: | ---: | ---: | ---: |
| `brussels_med_fs_swing_2b_gen0` (`gen0=4M`, autopilot) | 150.8 | 6.73 | 7.93 | 8.38 | 14.22 | `5.6–7.6` | `593–1680` | 0.529 | 0.63 | 6.75 | 2.95 |
| `london_med_fs_swing_2b_defaultgc` (default GC, autopilot) | 148.0 | 6.79 | 7.94 | 8.47 | 24.65 | `5.6–7.7` | `620–1747` | 0.542 | 0.76 | 15.31 | 6.10 |
| `london_med_fs_swing_2b_gen0` (`gen0=4M`, autopilot) | 147.9 | 6.79 | 7.95 | 8.53 | 14.29 | `5.6–7.7` | `631–1732` | 0.545 | 0.65 | 9.05 | 6.37 |
| `r2_low_london_turn` (`Low`, clouds, `gen0=4M`, turning) | 149.4 | 6.87 | 8.40 | 9.02 | 13.51 | `3.7–8.7` | `169–1302` | 0.763 | 0.87 | 5.59 | 1.42 |
| `r2_med_london_turn_defgc` (`Medium`, clouds, **default GC**, turning) | 133.5 | 7.51 | 9.70 | 10.73 | **50.14** | `4.5–10.6` | `182–1529` | 0.764 | 0.98 | **36.12** | 2.14 |
| `r2_med_brussels_turn_60hz` (`Medium`, clouds, **default GC**, 60 Hz HT, turning) | 138.7 | 7.21 | 8.97 | 10.40 | **52.23** | `4.5–9.9` | `173–1305` | 0.730 | 1.00 | **35.67** | 4.94 |
| `r2_high_london_turn_gen0` (`High`, clouds, `gen0=4M`, turning) | 126.0 | 8.07 | 10.42 | 11.42 | **27.67** | `4.8–10.6` | `190–1642` | 0.771 | 0.78 | 4.96 | 1.50 |
| `r2_ultra_london_turn_gen0` (`Ultra`, clouds, `gen0=4M`, turning) | 56.8 | 17.77 | 22.58 | 24.12 | **32.97** | `11.4–24.1` | `237–1734` | 0.729 | 1.13 | 3.39 | 1.37 |
| `r3_a_high_0b` (`High`, clouds, `gen0=4M`, **0 bandits**, turning) | 129.4 | 7.82 | 9.86 | 10.67 | **12.31** | `4.8–10.7` | `187–1356` | **0.392** | **0.41** | 8.08 | 1.84 |
| `r3_b_high_clear_2b` (`High`, **clear sky**, `gen0=4M`, turning) | 142.8 | 6.96 | 8.65 | 9.55 | 17.82 | `3.8–9.5` | `193–1503` | 0.546 | 0.54 | 8.39 | 1.72 |
| `r3_c_high_win_vsync_off` (`High`, clouds, `3608×2030` windowed, VSync off, auto cap 80 fps) | 81.1 | 12.50 | 13.44 | 14.36 | 16.62 | `5.4–14.5` | `191–1597` | 0.749 | 0.57 | 5.71 | 1.68 |
| `r3_d_high_no_structures` (`High`, clouds, `gen0=4M`, **`--no-structures`**, turning) | 148.5 | 6.81 | 8.38 | 9.17 | **10.43** | `4.8–9.2` | `181–1125` | 0.744 | 0.76 | 2.54 | 1.17 |
| `r3_e_med_gpu_profile` (`Medium`, clouds, `gen0=4M`, `--gpu-profile`, turning) | 135.9 | 7.41 | 9.43 | 10.64 | **21.31** | `4.6–10.1` | `180–1528` | 0.776 | 0.75 | 8.07 | 1.84 |

### Per-Pass GPU Swing on `Medium` 4K (`r3_e_med_gpu_profile`, 19 post-warmup `--gpu-profile` blocks)

| Render pass | Mean ms | Min ms | Max ms | Swing ms |
| --- | ---: | ---: | ---: | ---: |
| `Render Opaque Pass` | 2.50 | 1.78 | 3.30 | +1.52 |
| `Render 3D Transparent Pass` | 1.45 | 1.38 | 1.53 | +0.15 |
| `Render Depth Pre-Pass` | 0.66 | 0.33 | 0.99 | +0.66 |
| `Glow` | 0.50 | 0.50 | 0.51 | +0.01 |
| `Tonemap` | 0.45 | 0.45 | 0.46 | +0.02 |
| `Process Pre Transparent Compositor Effects` | 0.42 | 0.38 | 0.61 | +0.23 |
| `Copy Screen Texture` | 0.23 | 0.19 | 0.30 | +0.11 |
| `Render Directional/SpotLight Shadows` | 0.14 | 0.04 | 0.27 | +0.23 |
| **Total GPU reported** | **7.44** | **4.76** | **9.79** | **+5.03** |

## 4. Root Causes (Ranked by Impact)

### 4.1 .NET GC Pauses (`36 ms` pause → `50–52 ms` freeze)
- Under default GC (`48 MB` Gen0 budget, active when launching Godot directly instead of [`launch.sh`](../../tools/launch.sh)), streaming + weather + combat allocates `1.4–6.4 MB/s` across threads plus a steady `2.1–2.6 KB/frame` on the main thread even when streaming queues are empty.
- Gen1 collections pause the process for `15.3–36.1 ms`, causing `50.14 ms` (`r2_med_london_turn_defgc`) and `52.23 ms` (`r2_med_brussels_turn_60hz`) stalls regardless of quality preset.
- Even with `DOTNET_GCgen0size=0x400000`, Gen0/Gen1 pauses still reach `5–9 ms` every few seconds (`5.59 ms` on `Low`), exceeding one `160 Hz` (`6.25 ms`) frame budget.

### 4.2 Per-Physics-Tick Visual Updates & 2-Bandit Catch-Up Cascades (`70–100 ms` stutter bursts)
- In [`Main.PhysicsLoop.cs`](../../game/scripts/Main.PhysicsLoop.cs) and [`Main.FrameLoop.cs`](../../game/scripts/Main.FrameLoop.cs), `SyncVisualsAndCameraAfterTick()` runs **inside every `240 Hz` `_PhysicsProcess` tick** (`2–8×` per rendered frame). Each tick updates player + 2 enemy `AircraftVisual.UpdateFrom`, contrails, ground contact, `WeatherVisualController.Update`, `UpdateCamera` (including OpenTrack drain), audio, and [`AircraftVisibilityFx.cs`](../../game/scripts/AircraftVisibilityFx.cs) (`EndFrame` marshalling `MultiMesh.Buffer` `float[2560]` uploads).
- The `0` vs `2` bandits A/B (`r3_a_high_0b` vs `r2_high_london_turn_gen0` / `r3_e_med_gpu_profile`) shows `physics_ms/tick` nearly doubles (`0.392 → 0.744–0.776 ms/tick`) and motion judder nearly doubles (`0.41 → 0.75–1.00 ms`).
- **Catch-up cascade:** when any frame stretches to `14–20 ms`, Godot runs `4–8` catch-up physics ticks across the next several frames (`6.0–10.6 ms` pure `_PhysicsProcess` CPU), turning a single hiccup into 3–5 consecutive `16–34 ms` frames (`70–100 ms` visible stutter) with `gc=0` and `stream_ms=0` (e.g., `r3_e_med_gpu_profile` at `t = 18.41–18.48 s`: `13.94 → 16.85 → 19.92 → 21.31 → 12.61 ms`, `physics_ms = 6.03–7.65 ms`).

### 4.3 Synchronous City Obstacle Cell Decodes for Bandits Outside the Player Prewarm Ring
- [`Main.PhysicsLoop.cs`](../../game/scripts/Main.PhysicsLoop.cs) calls `obstacleField.QueuePrewarm` only around the player's position (`3,000 m` radius), not around AI enemies.
- In [`StructureObstacleField.cs`](../../src/IronSkies.FlightModel/World/StructureObstacleField.cs), any cache miss in `Cell(key)` calls `BuildCell(key)` **synchronously on the main thread inside `_PhysicsProcess`**, running unpooled `File.ReadAllBytes` + zlib `StructureCell.Decode` + `StructureObstacles.FromCell`, stalling ticks and dumping megabytes into Gen0/Gen1 when low-flying bandits or projectiles cross un-prewarmed `2 km` city cells.

### 4.4 City Draw-Call & GPU Swing Crossing the `160 Hz` VSync Ceiling
- Swinging the camera `±120°` while banked over London swings `draw_calls` `6×–9×` and more than doubles `gpu_ms` on every swing across **all** presets (`Low` `3.7–8.7 ms`, `Medium` `4.5–10.6 ms`, `High` `4.8–10.7 ms`, `Ultra` `11.4–24.1 ms`).
- In fullscreen `160 Hz` VSync+VRR (`max_fps=0`), frame times continuously cross the `6.25 ms` VSync ceiling (`~5–6 ms` looking outward/upward ↔ `8–11 ms` looking across the city), producing `10–29%` off-modal display cadence swings (`disp≠`) and `0.75–1.13 ms` judder under fast lateral screen-space motion.

### 4.5 Secondary Findings
- **OpenTrack UDP vs CPU:** Live capture of the running OpenTrack on `127.0.0.1:4242` measured `250.1 Hz`, packet interval `3.07–4.53 ms`, and `HeadTrackingModel` had `0.0%` stale poses. However, the `opentrack` process used `~122%` CPU (`56.4%` + `43.2%` across two threads), competing for scheduling headroom during CPU bursts.
- **Weather `_Process` hitch:** Every London June-weather run (including `--bandits 0` and `--no-structures`, absent in clear-sky `r3_b`) showed a one-off `4.7–5.5 ms` `_Process` hitch around `t ≈ 6.1–6.3 s` with `~3 KB` allocation.
- **`FarTerrainLod` rebuilds:** Rapid altitude changes during turns trigger `1.5–3.4 ms` `st_far_ms` spikes on ring commits.

## 5. Recommended Fix Order

1. **Move per-frame visuals out of `240 Hz` `_PhysicsProcess` into `_Process` (once per rendered frame):** run `AircraftVisual.UpdateFrom`, contrails, `AircraftVisibilityFx`, `WeatherVisualController`, `UpdateCamera`, and audio once per rendered frame so catch-up ticks only advance physics/AI (`~0.15–0.35 ms/tick`) and cannot multiply visual/marshal work by `4–8×`.
2. **Eliminate synchronous `StructureObstacleField` cell loads & prewarm around AI aircraft:** prewarm around enemy positions and/or queue async loads on miss instead of blocking `_PhysicsProcess` with `File.ReadAllBytes` + `StructureCell.Decode`.
3. **Eliminate remaining steady main-thread (`2.1–2.6 KB/frame`) and worker-thread allocations + keep `DOTNET_GCgen0size=0x400000` active via [`launch.sh`](../../tools/launch.sh):** ensure desktop/application launchers run `launch.sh`, audit steady per-frame allocations, and pool `StructureCell.Decode` output buffers.
4. **Cap city draw-call/GPU swing on `Low`/`Medium`/`High`:** tighten `StructureDetailScale`, near-to-L2 handover distances, and city network/shadow triangle budgets on lower presets so `Low`/`Medium` stay below `6.25 ms` (`160 Hz`) even when looking sideways over central London or Brussels.
