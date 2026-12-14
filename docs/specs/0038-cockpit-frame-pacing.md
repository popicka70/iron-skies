# 0038 — Cockpit frame pacing: stutter when looking sideways

**Status:** active
**Updated:** 2026-12-13
**Area:** rendering, simulation boundary, input, settings, tools

> **Related:** [`0033`](0033-forest-gc-and-megacity-gpu.md), [`0037`](0037-temporal-aa-experiment.md), [`0026`](0026-opentrack-head-tracking.md), [ADR-0007](../adr/0007-csharp-runtime.md), [`../wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md), orchestration: [`../agent-orchestration.md`](../agent-orchestration.md).

## Goal

The owner sees stutter **from the cockpit when looking sideways**, worse over cities and in heavy weather (2026-12-13). Find every cause with measurements taken in the owner's real configuration, fix what can be fixed without lowering simulation fidelity, and leave a pacing benchmark that would have caught it. "Done" is: the owner's configuration shows no periodic frame-time spikes, motion per frame matches real time per frame, and frame time stays inside a stated budget or the game tells the player which setting to lower.

## Current state (measured 2026-12-13, P0 harness, `feature/0038-frame-pacing` @ `38da7c00`)

**The owner's configuration was never benchmarked.** Saved settings: `graphics_quality="ultra"`, windowed on a 3840×2160 **160 Hz** display (`6.25 ms` per refresh), `spitfire-mk9`, head tracking on with 6-DOF. Specs 0029–0033 and 0037 measured `High`, mostly a P-47 or chase view.

**Method.** `tools/pacing_bench.sh <out-dir>` reproduces every number below in one command (default matrix, 25 runs, ~30 min). Each run: `--pacing-trace` (one CSV row per presented frame), 25 s window starting 8 s after the spawn hand-off, `europe-1944`, air start, `--autopilot`, `--no-hud`, 500 m AGL (London `--altitude 500`; Sofia `--altitude 1106`, see below), 3840×2160 window rendering **3608×2030**, RX 9060 XT / RADV, KDE Plasma Wayland, isolated profile, one run at a time under the GPU lock. `tools/pacing_report.py` computes the metrics: **spike** = frame p95 − p50; **judder** = RMS of (`shown_ms` − `frame_ms`), where `shown_ms` is the simulated time the drawn aircraft pose advanced (displacement along the velocity / speed). Logs, CSVs, screenshots and `report.txt`/`report.json`: `~/.cache/iron-skies/0038-p0-harness/baseline/` (bisect runs in `bisect/`, `bisect2/`). Every end-of-run screenshot shows the landscape (London/Thames, Sofia), never sky (`baseline/contact.jpg`).

**Noise and overhead.** A/A repeat of `spit-side-london-clear` `Ultra` VSync off: p50 `17.29 / 17.28`, spike `3.62 / 3.63 ms` (+0.2 %), judder `2.14 / 2.11 ms` (−1.2 %). Trace overhead (`--overhead`, `[globe-profile]` with and without `--pacing-trace`): frame p50/p95/p99 `17.382/20.824/21.101` vs `17.389/20.770/21.058 ms` (p50 +0.04 %), `render-gpu` p50 `16.953` both.

### VSync off

| Scenario | Preset | frame p50 / p95 / p99 / max ms | spike | judder RMS | main-viewport GPU p50 | spike period | ticks per frame |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `spit-side-london-clear` | High | `7.46 / 10.29 / 10.94 / 22.2` | `2.84` | `1.73` | `7.05` | 15.0 Hz | 1:16% 2:83% |
| `spit-side-london-clear` | Ultra | `17.29 / 20.91 / 21.48 / 30.9` | `3.62` | `2.14` | `16.76` | 15.0 Hz | 4:69% 5:31% |
| `spit-side-london-storm` | High | `9.33 / 12.65 / 13.33 / 65.6` | `3.32` | `2.36` | `8.76` | 15.0 Hz | 2:72% 3:28% |
| `spit-side-london-storm` | Ultra | `24.73 / 29.10 / 31.44 / 88.4` | `4.38` | `3.01` | `23.78` | 15.0 Hz | 5:5% 6:79% 7:15% |
| `spit-side-sofia-clear` | High | `5.18 / 6.25 / 7.46 / 12.8` | `1.07` | `1.81` | `4.88` | — | 1:74% 2:26% |
| `spit-side-sofia-clear` | Ultra | `13.62 / 15.18 / 17.75 / 30.4` | `1.56` | `2.48` | `13.18` | — | 3:71% 4:28% |
| `spit-fwd-london-clear` | High | `7.48 / 10.25 / 10.91 / 20.5` | `2.77` | `1.70` | `7.07` | 15.0 Hz | 1:16% 2:84% |
| `spit-fwd-london-clear` | Ultra | `17.51 / 21.23 / 24.08 / 30.5` | `3.72` | `2.29` | `16.97` | 15.0 Hz | 4:63% 5:37% |
| `spit-chase-london-clear` | High | `6.30 / 7.32 / 8.11 / 16.2` | `1.02` | `1.95` | `5.95` | — | 1:49% 2:51% |
| `spit-chase-london-clear` | Ultra | `15.39 / 16.46 / 18.71 / 19.9` | `1.07` | `1.89` | `15.05` | — | 3:30% 4:70% |
| `p47-side-london-clear` | High | `6.55 / 7.64 / 9.30 / 19.7` | `1.08` | `1.94` | `6.17` | — | 1:43% 2:57% |
| `p47-side-london-clear` | Ultra | `16.39 / 17.52 / 19.82 / 30.7` | `1.13` | `1.32` | `16.07` | — | 3:6% 4:93% |
| `spit-side-london-clear-nomirror` | High | `7.37 / 8.42 / 9.84 / 14.8` | `1.05` | `1.79` | `7.05` | — | 1:23% 2:77% |
| `spit-side-london-clear-nomirror` | Ultra | `17.05 / 18.15 / 20.60 / 22.2` | `1.11` | `1.32` | `16.75` | — | 4:90% 5:10% |
| `spit-headtrack-london-clear` | High | `7.47 / 10.37 / 11.31 / 23.6` | `2.90` | `1.71` | `7.04` | 15.0 Hz | 1:16% 2:84% |
| `spit-headtrack-london-clear` | Ultra | `17.32 / 21.06 / 23.86 / 32.7` | `3.74` | `2.06` | `16.74` | 15.0 Hz | 4:67% 5:32% |

"Spike period" is the spectral peak of the spike frames where there is a clear train; "—" means no periodic train (spikes are isolated: GC, streaming, the 1 Hz external frame below).

### VSync on (160 Hz)

| Scenario | Preset | frame p50 / p95 / p99 ms | fps | modelled on-screen cadence (refreshes per frame) | CPU-side intervals within ±1 refresh multiple |
| --- | --- | --- | --- | --- | --- |
| `spit-side-london-clear` | High | `7.46 / 10.25 / 10.89` | 130.3 | 1×77% 2×23% | `100.0 %` |
| `spit-side-london-clear` | Ultra | `17.40 / 20.75 / 21.33` | 55.7 | 2×20% 3×74% 4×7% | `100.0 %` |
| `spit-side-london-storm` | High | `9.34 / 12.65 / 13.39` | 104.9 | 1×48% 2×51% 3×1% | `99.8 %` |
| `spit-side-london-storm` | Ultra | `24.73 / 28.98 / 29.93` | 39.4 | 3×13% 4×68% 5×19% | `99.8 %` |
| `spit-side-sofia-clear` | High | `6.22 / 7.32 / 8.70` | 160.0 | 1×95% 2×5%, 4.7 % never shown | `100.0 %` |
| `spit-side-sofia-clear` | Ultra | `13.66 / 15.10 / 17.41` | 73.0 | 1×1% 2×80% 3×19% | `99.3 %` |
| `spit-headtrack-london-clear` | High | `7.46 / 10.33 / 11.02` | 130.5 | 1×77% 2×23% | `100.0 %` |
| `spit-headtrack-london-clear` | Ultra | `17.27 / 20.96 / 22.50` | 55.6 | 2×21% 3×71% 4×8% | `100.0 %` |

In this windowed KWin/Wayland session **VSync on does not hold the game to refresh multiples; it only caps the rate at the refresh**: Sofia `High` runs 191 fps with VSync off and exactly 160.0 fps (4,000 frames in 25 s) with it on, while London `High` runs 130.3 fps either way and its frame intervals spread continuously from 6 to 11 ms, not at 6.25/12.5 ms. What reaches the screen is therefore modelled (`pacing_report.py`: each refresh shows the newest finished frame, averaged over vblank phases): every scenario except Sofia `High` mixes two or three different on-screen durations. The acceptance number "≥ 99 % of frames within ±1 refresh of the median" is already met by all eight runs on the CPU-side intervals, so it does not detect this judder; the modelled share of frames off the modal on-screen duration (23–80 % today) does.

### Spike anatomy (H2 bisect)

`spit-side-london-clear`, `Ultra`, VSync off; spike = p95 − p50 in ms.

| Variant | spike | main-thread `_Process` p50 ms |
| --- | --- | --- |
| Spitfire, mirror on (matrix, A/A, `--suffix wallclock`) | `3.62 / 3.63 / 3.60` | `0.92` |
| `--no-cockpit-mirror` (matrix, three repeats) | `1.11 / 1.12 / 1.21 / 1.07` | `0.94–0.95` |
| `--no-cockpit-mirror --no-showcase-soundscape` (two runs) | `0.80 / 0.77` | `0.52` |
| `--no-cockpit-mirror --no-cockpit-life` | `1.08` | `0.92` |
| `--no-cockpit-mirror --no-glass-refraction` | `1.19` | `0.98` |
| `--no-cockpit-mirror --no-clouds` | `1.09` | `0.92` |
| P-47D cockpit sideways / Spitfire chase (matrix) | `1.13 / 1.07` | `0.94 / 0.84` |

In the mirror-on traces 92 % of the spike frames come exactly two frames after a mirror re-render request: the frame in between draws `+650` calls (`1,879` vs `1,225`), and the next frame waits `+2.5 ms` for the GPU (render + present wait `17.95` vs `15.47 ms`) while main-viewport GPU time stays at `16.7 ms` (the mirror is a separate viewport). The spike train is at 15.0 Hz, the mirror's update rate.

Measurement notes:

- **External load.** Two bisect runs at 22:56–22:58 (`--no-glass-refraction`, `--no-clouds`) showed spikes of `3.32` and `3.45 ms` with no mirror request, GC or streaming in the spike frames; the same flags repeated at 23:03–23:04 gave `1.19` and `1.09 ms`. The first-pass `--no-cockpit-mirror` rows (`3.6 ms` `Ultra`, `3.3 ms` `High`, taken 21:55–21:56) look like the same disturbance; with the trace, `--no-cockpit-mirror` gave `1.07–1.21 ms` in four runs. Repeat any surprising run.
- **A residual ~1 Hz frame from outside the game.** In every view (P-47, chase, no mirror) about one frame per second is `+4 ms` (`Ultra`) longer in render + present wait, with no change in GPU time, draw calls, GC or streaming. Its phase within the wall-clock second is the same in separate game processes (703–716 ms in four runs started 22:54–22:58, concentration R 0.59–1.00) and drifts about 5 ms per minute, so the source is a periodic task outside the game. `plasma-systemmonitor` and `ksystemstats` (1 s sensor polling) were running; not verified.
- **Sofia.** `--altitude` is metres MSL and the Sofia spawn ground is 606 m, so the first pass's `--altitude 500` spawned 106 m underground and measured a crash/respawn loop (`[crash] terrain impact … agl=-106.3`). Sofia now flies at 1106 m MSL (500 m AGL).
- **`[globe-stages] process` is not a per-frame main-thread time.** It reads Godot's `TimeProcess` monitor: p50 `19.7 ms` against a frame p50 of `17.4 ms` in the overhead run, while the trace's own `_Process` time is `0.92 ms`. It behaves like a per-second maximum that includes the draw; use the trace's `process_ms`.
- **A `flock … dotnet build` leaves the GPU lock held.** The Roslyn compiler server (`VBCSCompiler`) started by the build inherits the lock descriptor and keeps the lock after the build exits (it blocked this lane's runs for ~3 min). Build with `--disable-build-servers` (or `UseSharedCompilation=false MSBUILDDISABLENODEREUSE=1`) under the lock.

### Hypotheses

- **H1 — GPU over the refresh budget: confirmed.** Main-viewport GPU p50 `Ultra` `16.76 ms` London clear, `23.78` storm, `13.18` Sofia; `High` `7.05 / 8.76 / 4.88` — against `6.25 ms`. Cities cost `+3.6 ms` on `Ultra` (London vs Sofia), storm `+7.0 ms` on `Ultra` and `+1.7 ms` on `High`. With VSync on, `Ultra` London shows frames for 2, 3 or 4 refreshes (20 / 74 / 7 %), storm 3, 4 or 5 (13 / 68 / 19 %).
- **H2 — periodic Spitfire spikes: confirmed; the mirror is all of the Spitfire-specific part.** `--no-cockpit-mirror` takes the spike from `3.62` to `1.11 ms` on `Ultra` and from `2.84` to `1.05 ms` on `High`, the same as the P-47 (`1.13 / 1.08`) and the chase view (`1.07 / 1.02`). The first pass's "remaining `~3.3 ms`" is **refuted**: it does not reproduce (see External load). Of the listed candidates only the `SpitfireSoundscapeSynth` shows: it costs `0.40 ms` of main-thread time per frame (p50 `0.92` → `0.52 ms`) and `0.3 ms` of spike (`1.11` → `0.80`). Cockpit life, glass refraction and clouds: no effect (`1.08–1.19`). The `~1.1 ms` left in every view is tick-count variation (4 vs 5 ticks), streaming commits, GC and the external 1 Hz frame.
- **H3 — no interpolation: confirmed.** `shown_ms` equals `sim_ms` in every frame (judder RMS identical for both): judder RMS `1.3–3.0 ms`, p99 `3.1–5.7 ms` with VSync off (London clear `Ultra` `2.14 / 4.65`; Sofia `Ultra` p99 `11.4 ms`, where streaming stalls bunch ticks). Ticks per frame: London `High` 1 tick 16 %, 2 ticks 83 %; London `Ultra` 4 ticks 69 %, 5 ticks 31 %; storm `Ultra` 5/6/7 ticks 5/79/15 %; Sofia `High` 1/2 ticks 74/26 %.
- **H4 — no pacing controls: confirmed.** Without a cap the game runs uncapped with VSync off; VSync on (the engine default the owner runs) only caps at 160 fps in this windowed session, so any scenario between 80 and 160 fps (`High` London 130 fps, storm 105 fps) alternates 1- and 2-refresh frames on screen (23 % and 51 % 2-refresh). A cap at a divisor of the refresh (80 Hz / 53.3 Hz) would make the modelled cadence uniform; to be measured in L4.
- **H5 — head tracking: shown.** With the synthetic 60 Hz feed at `High` (130 fps) 54 % of frames repeat the previous head pose (yaw step error RMS `0.037°` at a `4.45°/s` sweep, about one frame's motion); at `Ultra` (56 fps) no frame repeats a pose but the sample is `8.2 ms` old at p50 (`16.5 ms` p99). The feed itself costs nothing (spike `2.90` vs `2.84` `High`, `3.74` vs `3.62` `Ultra` with the look locked).
- **H6 — GC and streaming: confirmed over London, small elsewhere.** Every London window has two collections (a Gen0 of `3–7 ms` and a Gen1 of `10–18 ms`; `15–25 ms` pause per 25 s), the longest frame in 12 of the 17 London clear runs; the main thread allocates `2.28 MB/s` over London (`2.67` storm) against `0.27–0.33 MB/s` over Sofia, which had no collection. Streaming commits cost `0.2` (`High`) to `0.5 ms` (`Ultra`) mean per frame over London, `4–6 ms` in single frames; over Sofia they are the only spike source (`_Process` `3.3 ms` and streaming `2.5 ms` in spike frames, single frames up to `17 ms`). Storm adds one `55–60 ms` main-thread stall inside the physics tick at the same flight time in all four storm runs (24.4 s into the window), logged as `[stream] OSM focus update 54.0–57.5 ms` (the OSM/forest/structure/airfield `SetFocus` and flak-FX block of `StepPhysicsTick`).

### L1 results

**Change (H3).** The per-tick visual update in `StepPhysicsTick` now places everything at render time instead of the latest tick. `RenderPoseTrack` (`src/IronSkies.FlightModel/Control/RenderPoseModel.cs`) keeps each aircraft's previous and latest tick and evaluates them at Godot's fixed-step remainder `Engine.GetPhysicsInterpolationFraction()`, which the engine sets before the frame's ticks (the game's `FixedStepClock` accumulator is always ~0: Godot calls `_PhysicsProcess` once per 1/240 s tick). The player and AI aircraft nodes, every camera mode (`UpdateCamera` follows `_viewPosition`/`_viewOrientation`), the cockpit view stabiliser input and everything the same update derives from the aircraft transform (cockpit, gunsight, mirror camera, world-space FX, contrails, attached stores) use that pose, so the cockpit stays rigid on the drawn airframe. Tracers, gunner rounds and falling stores are shifted by the same render-time offset (rounds not yet fired at render time are skipped); the Track camera aims at render-time targets; frames without a tick (> 240 fps) re-pose in the idle pass. Multiplayer: the local predicted aircraft and its camera get the same treatment; remotes keep `RemotePoseInterpolator`, now evaluated once per frame on a microsecond clock (their timeline trails the local one by the snapshot interpolation delay, by design). The simulation state is only read. `--pose-mode latest|interpolate|extrapolate` (diagnostic; **default `extrapolate`**); headless runs and `latest` keep the previous code path with identical expressions. A render-time pose also sets Godot's physics jitter fix to `0` (`--physics-jitter-fix` overrides; Godot's documentation recommends `0` with custom interpolation): with `0.5`, interpolate measured `1.08` instead of `0.73 ms`.

Spitfire cockpit sideways, `tools/pacing_bench.sh … --extra "--pose-mode <m>" --suffix <m>`, 3608×2030, one row per run (comma = repeat). Judder = P0 metric RMS (`shown_ms` − `frame_ms`) / frame p50 / spike, ms. "Held" = `pacing_report.py` `refresh_judder`: RMS of `shown_ms` − 6.25 ms in a VSync run that holds 160 fps, where every frame is on screen for exactly one refresh (missed refreshes excluded). Logs, CSVs, screenshots: `~/.cache/iron-skies/0038-l1-interpolation/` (`r1`–`r5`, `shots/`, `aa/`, `mp/`).

| Scenario | VSync | `latest` | `interpolate` | `extrapolate` |
| --- | --- | --- | --- | --- |
| London clear High | off | `1.71` / `7.49` / `2.99` | `0.72`, `0.73` / `7.48`, `7.47` / `3.17`, `2.89` | `0.71`, `0.71` / `7.48`, `7.47` / `3.07`, `2.95` |
| London clear Ultra | off | `2.15` / `17.29` / `3.70` | `0.78`, `0.77` / `17.23`, `17.22` / `3.74`, `3.79` | `0.67`, `0.82` / `17.27`, `17.23` / `3.75`, `3.77` |
| London clear High | on | `1.74` / `7.47` / `2.82` | `1.06` / `7.47` / `2.88` | `0.91` / `7.46` / `2.85`; smoothing off **`0.69`** / `7.47` / `2.87` |
| London clear Ultra | on | `2.60` / `17.31` / `3.51`; smoothing off `2.07` / `17.29` / `3.69` | `1.69` / `17.26` / `3.57` | `1.91` / `17.33` / `3.72`; smoothing off **`0.66`** / `17.20` / `3.85` |
| Sofia clear High, 160.0 fps | on | `2.02` / `6.23`, held **`2.083`** | `0.83` / `6.22`, held **`0.008`** | `0.89` / `6.22`, held **`0.052`**; smoothing off `0.73`, held `0.329` |

Main-thread allocation unchanged (`2.25–2.28 MB/s` London High in every mode, `0.31–0.33` Sofia); frame p50 within `−0.07…+0.02 ms` of `latest`; spike within the run-to-run spread of the same mode (`2.89–3.17` London High).

**Findings.**

1. **The tick quantisation is gone.** In every render-time run `shown_ms` follows the engine's frame clock: removing the frame-to-frame change of CPU time spent before the draw (`physics_ms + process_ms`) from the P0 residual leaves `0.019–0.027 ms` RMS (correlation `0.999–1.000`, VSync off High and Ultra, and VSync on with delta smoothing off). In the held-refresh run the drawn motion matches the display to `0.008 ms` RMS (p99 `0.004`), against `2.08 ms` for `latest`.
2. **The P0 judder metric cannot reach `0.3 ms`; its reference is CPU-side.** `frame_ms` ends after the frame's physics and `_Process` work, which varies frame to frame (`0.26 ms` per tick; `_Process` over `1 ms` in `21–26 %` of frames on High and `38–40 %` on Ultra, up to `2.7 ms`: L2's mirror/soundscape territory). A GPU-bound frame absorbs that work in its present wait (slope `−0.95…−1.06` between pre-draw time and the following wait in all nine VSync-off runs), so it does not move the frame on screen, but it moves `frame_ms`: in the 160 fps run `frame_ms` deviates `0.74–0.82 ms` RMS from the refresh while the drawn motion deviates `0.008 ms`. **Proposed acceptance fix:** judge motion by `refresh_judder` on a run that holds the refresh (Sofia High VSync on) and keep the P0 number as a trend; a pose sampled at the end of `_Process` would pass the P0 metric and add real judder.
3. **Godot's delta smoothing (on by default, VSync only) breaks the game clock when frames are not refresh multiples** — the owner's VSync-on Ultra case. London Ultra VSync on: every frame advanced exactly `18.181 ms` of engine time while real frames took `16.1–20.8 ms`, and the game clock (simulation included, also with `latest`) ran `1.0–1.3 %` fast (`0.2–0.5 %` on High). `--frame-delta-smoothing off` restores the clock (`0.9998–1.0000` in all four runs) and the residual structure of item 1 (P0 `0.66` Ultra, `0.69 ms` High; `0.020–0.027` after the pre-draw term), but at a held refresh smoothing is what makes the clock exact (`0.008` on, `0.329 ms` off). Not changed here: with a frame cap at a refresh divisor (L4) the smoothed clock and the display agree; without one, smoothing should be off. **Decision for INT/L4.**
4. **Default `extrapolate`.** On the P0 metric the two modes are within noise in every scenario (their difference is run-to-run pre-draw CPU variation), and in steady state both match the held refresh to `0.001–0.002 ms` (the extrapolate run's `0.052` comes from one swap-queue stall after missed refreshes), so the one without added latency wins (brief rule). Interpolate adds up to one tick (`4.17 ms`, mean `~2.1 ms`) but never draws a state the simulation did not produce; extrapolate draws up to one tick ahead (a round can show up to `~3.5 m` past its impact for one frame, an aircraft up to `~0.4 m` past a sudden stop at `100 m/s`). `--pose-mode interpolate` if the owner prefers it.
5. **Render-origin rebase** (`spit-chase-london-clear`, `--heading 90 --warmup 0`, across the 16 km boundary): the drawn motion is continuous (`shown_ms` `7.30 → 8.62 → 7.24` extrapolate, `7.23 → 7.81 → 7.16` interpolate, following the engine clock's longer rebase frame); the rebase frame costs `~+4 ms` outside `_PhysicsProcess`/`_Process`, which the P0 metric shows as a `±2.4–2.9 ms` pair.
6. **Determinism and gates:** `tools/aa_experiment.sh dump … --scene london-chase --only msaa2 --only msaa2-b --frames 30` with the default mode: MAE `0.000`, `85.49 dB`; headless runs force `latest`; full `tools/run_gates.sh` 12/12 (take-off goldens, destruction hash, deterministic gunner, net smoke).
7. **Visual check** (`shots/`, 1600×900, downscaled): cockpit forward identical in all three modes; cockpit firing (`--demo-cockpit-impulse recoil`) in `interpolate` and `extrapolate`: muzzle flashes sit on the cannon barrels; chase view firing in all three modes: tracers leave the wing guns and converge at the same point relative to the airframe. A windowed multiplayer client (default mode) flew with a second client connected, no errors (`mp/`).

Wiki delta proposal (`rendering-and-performance.md`, Non-Negotiable Invariants): **Render-time poses (spec 0038 L1):** never place a visual from `_sim.State` directly; aircraft, cameras and anything derived from them use the render pose (`RenderPoseTrack`, `_viewPosition`/`_viewOrientation`) and time-shifted bodies use `RenderTimeOffsetSeconds`, at Godot's fixed-step remainder with physics jitter fix `0`; `--pose-mode latest` reproduces the tick-quantised frames. Judge motion against a held refresh (`refresh_judder`), not `frame_ms`, which includes CPU-side pre-draw variation.

### L4 results

**What shipped (defaults unchanged).** Two persisted settings, `display/vsync_mode` (`on` default, `adaptive`, `mailbox`, `off`) and `display/frame_rate_cap` (`off` default, `refresh`, `half_refresh`, `third_refresh`, `60`, `90`, `120`), in the launcher Settings (a row under *Graphics quality*) and the in-game settings (under *Fullscreen*), five locales. `DisplayPacingApplier` applies them (`DisplayServer.WindowSetVsyncMode`, `Engine.MaxFps`) from `GameSettings.ApplyDisplay()` (launcher, `Main` and `MultiplayerMain` at startup, so those two carry no apply hunk) and from both menus on every change. `--globe-profile`, `--traversal-test`, `--benchmark`, `--pacing-trace` and the headless display server skip the settings, so their own VSync/cap rules keep winning; `--vsync-mode` / `--frame-cap` override one run without saving. `DisplayPacingModel.ResolveCapFps` (engine-free, unit-tested) gives the nearest whole fps of refresh/n (159.98 Hz: 160 / 80 / 53) and `0` (uncapped) when the refresh is unknown. The defaults leave the engine's own state: the launcher logs `[display] vsync=on engine=Enabled cap=off maxFps=0 refresh=159.98`. Evidence from an isolated profile: `--display-settings-selftest adaptive:half_refresh` drives the launcher options like a click and prints `engine vsync=Adaptive maxFps=80`; `settings.cfg` then holds `[display]` `vsync_mode="adaptive"`, `frame_rate_cap="half_refresh"`; a second start without flags logs `[display] vsync=adaptive engine=Adaptive cap=half_refresh maxFps=80`; a windowed multiplayer client with `--vsync-mode mailbox --frame-cap half_refresh` logs `engine=Mailbox maxFps=80`. Screenshots at 1600×900 in English and Czech (launcher `--open-settings --launcher-shot`, in-game `--menu-shot … --menu-settings`) show both rows without crowding. The refresh rate is read when the settings are applied (start, menu change, fullscreen toggle), not when the window moves to another monitor.

**Method.** `tools/pacing_settings_bench.sh <out> --set probe|windowed|fullscreen` calls `pacing_bench.sh` once per run under the GPU lock (new trace flags `--pacing-cap <setting>` and `--pacing-window-mode windowed|fullscreen|exclusive`; the trace meta gains `window_mode`); `tools/pacing_modes_table.py` makes the tables. Spitfire cockpit sideways, `europe-1944`, 25 s after an 8 s warm-up, isolated profile, 3840×2160 window (KWin maximizes it: 3608×2030 rendered; fullscreen renders 3840×2160, +14 % pixels), 159.98 Hz. **Off-modal** is the modelled share of displayed frames not at the modal on-screen duration (`pacing_report.py` model: each refresh shows the newest finished frame). **On-screen judder** is the RMS, in ms, of (time the drawn pose advances − time it stays on screen) under the same model. Both come from CPU-side idle-pass timestamps, not from the panel: they rank modes, they do not measure what the monitor shows. Logs and CSVs: `~/.cache/iron-skies/0038-l4-pacing-settings/matrix/{probe,windowed,fullscreen,fullscreen-sofia,rounding,rawcap,repeat}/`.

**What the engine reports versus what happens (Wayland, KWin, RADV).** `WindowGetVsyncMode()` returns the requested mode for all four (`Enabled`, `Adaptive`, `Mailbox`, `Disabled`), so it cannot reveal a fallback. Sofia `High` runs 190 fps uncapped and tells the modes apart:

| Mode | fps | interval p50 / p95 / p99 ms | never shown | VRR samples |
|---|---|---|---|---|
| windowed, VSync off | 190.5 | 5.18 / 6.30 / 8.32 | 16.8 % | - |
| windowed, VSync on | 160.0 | 6.23 / 7.33 / 8.72 | 4.8 % | - |
| windowed, adaptive | 160.0 | 6.22 / 7.31 / 8.84 | 4.7 % | - |
| windowed, mailbox | 190.8 | 5.18 / 6.25 / 8.26 | 16.9 % | - |
| fullscreen, VSync off | 173.7 | 5.72 / 6.91 / 8.46 | - | 24/25 |
| fullscreen, VSync on | 159.9 | 6.26 / 7.35 / 7.75 | - | 24/25 |
| fullscreen, VSync on, cap 157 | 157.0 | 6.37 / 7.52 / 7.75 | - | 23/25 |

`adaptive` behaves exactly like `on` (160.0 fps, same cadence); `mailbox` behaves like `off` (no 160 fps ceiling; 17 % of the frames are rendered and never shown). Below 160 fps both change nothing (next table).

**Windowed, 160 Hz fixed refresh.**

| Scenario | Preset | Mode | fps | interval p50 / p95 / p99 ms | on-screen cadence (refreshes per frame) | off-modal | on-screen judder RMS |
|---|---|---|---|---|---|---|---|
| London clear | High | VSync on, no cap (today) | 130.3 | 7.48 / 10.20 / 10.91 | 1×77 2×23 | 22.9 % | 2.94 |
| London clear | High | on + `half_refresh` (80) | 80.0 | 12.49 / 13.47 / 14.21 | 1×5 2×90 3×5 | 10.4 % | 2.02 |
| London clear | High | on + `third_refresh` (53) | 53.0 | 18.88 / 19.80 / 20.34 | 2×3 3×92 4×5 | 7.7 % | 2.54 |
| London clear | High | adaptive | 130.2 | 7.47 / 10.35 / 10.91 | 1×77 2×23 | 23.0 % | 2.93 |
| London clear | High | mailbox | 130.3 | 7.48 / 10.26 / 11.00 | 1×77 2×23 | 22.9 % | 2.95 |
| London clear | High | off + `half_refresh` (80) | 80.0 | 12.51 / 13.43 / 14.11 | 1×5 2×90 3×5 | 10.5 % | 2.02 |
| London clear | Ultra | VSync on, no cap (today) | 55.4 | 17.29 / 21.07 / 23.84 | 2×20 3×71 4×9 | 28.6 % | 3.85 |
| London clear | Ultra | on + `half_refresh` (80) | 55.7 | 17.29 / 20.90 / 21.62 | 2×20 3×72 4×7 | 27.9 % | 3.38 |
| London clear | Ultra | on + `third_refresh` (53) | 53.0 | 18.87 / 19.85 / 20.67 | 2×3 3×92 4×5 | 7.9 % | 2.58 |
| London clear | Ultra | adaptive | 55.8 | 17.25 / 20.86 / 21.41 | 2×20 3×72 4×7 | 27.9 % | 3.45 |
| London clear | Ultra | mailbox | 55.7 | 17.28 / 20.90 / 21.56 | 2×20 3×72 4×8 | 28.2 % | 3.48 |
| London clear | Ultra | off + `third_refresh` (53) | 53.0 | 18.87 / 19.83 / 20.64 | 2×3 3×92 4×5 | 7.7 % | 2.58 |
| London storm | High | VSync on, no cap (today) | 104.5 | 9.36 / 12.79 / 13.79 | 1×48 2×51 3×1 | 48.9 % | 3.67 |
| London storm | High | on + `half_refresh` (80) | 79.9 | 12.49 / 13.60 / 13.96 | 1×6 2×88 3×6 | 12.0 % | 2.52 |
| London storm | High | on + `third_refresh` (53) | 52.9 | 18.87 / 19.97 / 21.11 | 2×4 3×91 4×5 | 9.3 % | 3.17 |
| London storm | High | adaptive | 104.8 | 9.37 / 12.73 / 13.83 | 1×49 2×51 3×1 | 49.5 % | 3.66 |
| London storm | High | mailbox | 105.0 | 9.36 / 12.59 / 13.39 | 1×48 2×51 3×1 | 48.9 % | 3.69 |
| London storm | High | off + `half_refresh` (80) | 79.9 | 12.50 / 13.57 / 14.16 | 1×6 2×88 3×6 | 11.8 % | 2.59 |
| London storm | Ultra | VSync on, no cap (today) | 39.4 | 24.53 / 29.14 / 31.55 | 3×13 4×68 5×18 | 32.1 % | 3.92 |
| London storm | Ultra | on + `half_refresh` (80) | 39.4 | 24.56 / 29.29 / 31.55 | 3×14 4×67 5×19 | 33.2 % | 3.93 |
| London storm | Ultra | on + `third_refresh` (53), first run (outlier) | 38.3 | 26.07 / 31.49 / 32.68 | 3×11 4×62 5×27 6×1 | 38.2 % | 4.10 |
| London storm | Ultra | on + `third_refresh` (53), repeat | 39.4 | 24.67 / 28.91 / 30.25 | 3×13 4×69 5×18 | 31.4 % | 3.97 |
| London storm | Ultra | adaptive | 39.3 | 24.85 / 28.91 / 30.05 | 3×13 4×68 5×19 | 31.8 % | 4.01 |
| London storm | Ultra | mailbox | 39.3 | 24.65 / 29.41 / 31.64 | 3×13 4×67 5×19 | 32.9 % | 4.02 |
| London storm | Ultra | off + `third_refresh` (53) | 39.1 | 24.67 / 30.04 / 34.84 | 3×14 4×65 5×20 6×1 7+×1 | 35.2 % | 4.23 |

(1) A cap at a refresh divisor that the GPU holds makes the cadence uniform: London clear `High` off-modal `22.9 → 10.4 %` (80 fps) and `7.7 %` (53 fps), `Ultra` `28.6 → 7.9 %` (53 fps), storm `High` `48.9 → 12.0 %` (80 fps); on-screen judder `2.94 → 2.02`, `3.85 → 2.58`, `3.67 → 2.52 ms`; at 80 fps exactly three 240 Hz ticks fall in every frame (`ticks 3:2000`). It stays short of the 95 % budget criterion. The limiter keeps the exact average period (`12.5002 ms` for 80, `18.8676 ms` for 53) and its spread is the same with VSync off and on (p95 `13.43` / `13.47 ms`), so FIFO adds none; the 8–12 % off-modal is `_Process` jitter inside the capped frame (`process_ms` p50 `0.91`, p95 `2.48 ms`; streaming, GC and the Spitfire mirror/soundscape, see H2 and H6), which moves a present across a vblank edge. Removing that jitter (lanes L2, L6) should lift it; I did not test that. (2) A cap above what the GPU holds changes nothing: `Ultra` clear with 80 fps `55.7` vs `55.4` fps; storm `Ultra` with 53 fps `39.4` vs `39.4` fps on the repeat (the first run read `38.3` fps and `38.2 %`, outside the noise floor, so I repeated it). Storm `Ultra` (GPU `23.8 ms`) is held by no setting in the list: raw `--pacing-max-fps 40` gives `39.1` fps, `32` gives `32.0` fps with 5× at 74 % but a `44 ms` p99 (`rawcap/`). (3) The cap is the frame rate, not a lock to the refresh: refresh/3 as 53 fps (`18.87 ms`) and as 54 fps (`18.52 ms`) both show 3× at `92 %`, and 81 fps reads `81.0` fps, so a cap just above a divisor does not make the swapchain back-pressure to it in this session; nearest-integer rounding stays. (4) `adaptive` and `mailbox` equal "VSync on, no cap" in every London scenario.

**Fullscreen and variable refresh (VSync on).** KWin switches the output to variable refresh for the fullscreen window. `tools/drm_vrr_probe.py` (read-only: connector `vrr_capable`, CRTC `VRR_ENABLED`; `/sys/class/drm/*/vrr_capable` does not exist on this kernel) reads `vrr_capable=1` on DP-1 and `VRR_ENABLED=1` on its CRTC in every two-second sample of every fullscreen run except the first one or two, and `0` on the idle windowed desktop. Borderless and exclusive fullscreen are the same on Wayland: identical numbers, trace meta `ExclusiveFullscreen`, `3840x2160`.

| Scenario | Preset | Window | Cap | fps | interval p50 / p95 / p99 ms | judder (VRR) RMS | CRTC `VRR_ENABLED=1` samples |
|---|---|---|---|---|---|---|---|
| London clear | High | windowed (maximized) | none | 130.3 | 7.48 / 10.20 / 10.91 | 2.94 (fixed model) | - |
| London clear | High | borderless fullscreen | none | 124.9 | 7.82 / 10.59 / 11.15 | 1.44 | 27/28 |
| London clear | High | borderless fullscreen | 157 | 125.0 | 7.80 / 10.62 / 11.12 | 1.45 | 27/29 |
| London clear | High | exclusive fullscreen | none | 125.0 | 7.81 / 10.51 / 11.06 | 1.48 | 27/28 |
| London clear | High | exclusive fullscreen | 157 | 125.0 | 7.80 / 10.58 / 11.09 | 1.46 | 27/28 |
| London clear | Ultra | windowed (maximized) | none | 55.4 | 17.29 / 21.07 / 23.84 | 3.85 (fixed model) | - |
| London clear | Ultra | borderless fullscreen | none | 51.7 | 18.66 / 22.13 / 23.13 | 2.62 | 27/28 |
| London clear | Ultra | borderless fullscreen | 157 | 51.7 | 18.69 / 22.19 / 23.06 | 2.37 | 27/28 |
| London clear | Ultra | exclusive fullscreen | none | 51.8 | 18.64 / 22.26 / 22.99 | 2.02 | 27/28 |
| London clear | Ultra | exclusive fullscreen | 157 | 51.7 | 18.61 / 22.37 / 23.04 | 2.04 | 27/28 |
| London storm | High | windowed (maximized) | none | 104.5 | 9.36 / 12.79 / 13.79 | 3.67 (fixed model) | - |
| London storm | High | borderless fullscreen | none | 100.2 | 9.76 / 13.20 / 13.89 | 2.36 | 27/28 |
| London storm | High | borderless fullscreen | 157 | 100.3 | 9.76 / 13.10 / 13.75 | 2.40 | 27/28 |
| London storm | Ultra | windowed (maximized) | none | 39.4 | 24.53 / 29.14 / 31.55 | 3.92 (fixed model) | - |
| London storm | Ultra | borderless fullscreen | none | 36.2 | 27.09 / 31.19 / 32.31 | 3.11 | 27/28 |
| London storm | Ultra | borderless fullscreen | 157 | 36.2 | 27.12 / 31.21 / 32.10 | 3.07 | 27/28 |

With variable refresh a frame stays on screen for its own render interval, so the fixed-refresh cadence model does not apply and the cadence problem is gone by construction. What is left is the pose/tick quantisation, which lane L1 targets: modelled judder `1.44` fullscreen vs `2.94` windowed on London clear `High`, `2.0–2.6` vs `3.85` on `Ultra`, `2.4` vs `3.67` on storm `High`, `3.1` vs `3.92` on storm `Ultra` (two different models; fullscreen runs also slower). Fullscreen costs GPU time at native 4K (`High` clear `130.3 → 124.9` fps, `Ultra` `55.4 → 51.7`, storm `Ultra` `39.4 → 36.2`). A cap 3 fps under the refresh changes nothing while the game runs below 157 fps (every London row); above that the ceiling behaves as before: Sofia `High` in fullscreen stays at `159.9` fps with VSync on (`160.0` windowed), reaches `173.7` with VSync off, and a 157 cap holds `157.0` fps with p99 `7.75 ms` (Sofia table above).

**Only the owner can confirm** that the monitor's own refresh-rate readout follows the frame rate in fullscreen: the compositor requested VRR, but the panel's range, and low-framerate compensation below its floor (relevant for storm `Ultra` at `36` fps), are not visible from here.

**Recommendation (owner decision; defaults not changed).** (1) Keep `on` / `off` as the default. A static cap is wrong for some GPUs: `half_refresh` would cut `High` from 130 to 80 fps on a card that holds 130 and does nothing on one that holds 56. What fits every machine is an automatic divisor cap, the largest `refresh/n` whose period covers the measured p95 frame time; it is not built and is the next step if the owner wants a default for high-refresh displays. (2) Owner's case (`Ultra`, about 56 fps, 160 Hz VRR display): **borderless fullscreen, VSync on, no cap**. VRR was engaged in every run, the cadence is uniform by construction, no cap is needed; the price is 4–8 % of frame rate at native 4K. If staying windowed: **VSync on + `third_refresh` (53 fps)** takes London clear `Ultra` from 2×/3×/4× `20/71/9 %` to 3× `92 %` (off-modal `28.6 → 7.9 %`, judder `3.85 → 2.58 ms`) for 4 % of frame rate; `High` windowed: `half_refresh` (80 fps), if uniform cadence is worth giving up 130 fps. Storm `Ultra` is not fixable with these settings (GPU over budget, lane L3). (3) `adaptive` equals `on` and `mailbox` equals `off` on this stack; they stay in the list for other platforms and can be hidden if the owner prefers a shorter menu.

### L8 results

**What shipped.** (1) **Frame-clock policy (default behaviour).** `FrameClockGovernor` (`game/scripts/FrameClockGovernor.cs`: one node under the scene-tree root, installed by `DisplayPacingApplier.Apply`, so the launcher, single player and multiplayer clients share it; no `Main.cs`/`MultiplayerMain.cs` hunk) runs `FrameClockPolicy` (`src/IronSkies.FlightModel/Control/`, engine-free, 11 unit tests) every frame and sets `OS.DeltaSmoothing`. Smoothing starts off and is on only while the frame rate holds a whole-number cadence Godot's smoother can follow: the frame-rate cap when it paces the game, else a refresh divisor that is a whole fps (159.98 Hz: 160 and 80; 53.33 is not), with FIFO VSync (`on`; Godot smooths nothing else), at 50 fps or more (Godot's estimator floor). Every one-second window of wall-clock frame intervals, timed at the start of the engine iteration where Godot times its own delta, is tested against the candidate period P: mean within 3 % of P with hitches over 2.5 P left out, at most 10 % of frames over 1.5 P. Calibrated offline on the 34 VSync-on P0/L1/L4 traces: every held window `0.994–1.007` P, every other case `≥ 1.20` or `≤ 0.94` P. On after two held windows; off after two missed windows, at once on a window 10 % off or a cadence change (refresh, VSync, cap — including the `auto` limit's), or by a drift guard when the smoothed engine clock is more than max(25 ms, 3 P) from the wall clock at two consecutive window ends (then off for 10 s, doubling per trip up to 320 s). The launcher counts as "no cadence" (finding 4). Each switch logs `[display] frame clock smoothing=on|off cadence=… reason=held|not-held|cadence-changed|clock-drift`; `--frame-delta-smoothing on|off` still fixes it for a run; headless and `--fixed-fps` runs never install the governor (gate runs and frame dumps untouched). (2) **`auto` Frame-rate limit, default stays `off`.** Last entry of the existing option in the launcher and in-game menus (`settings.frame_rate_cap.auto`, five locales), `settings.cfg` `frame_rate_cap="auto"`, `--frame-cap auto`, `--pacing-cap auto`; `AutoFrameCapModel` (engine-free, 16 unit tests on synthetic timelines: steady, near-refresh, storm arriving, city passing, single hitch, long stall, blocked divisor, VSync off, inactive). (3) Trace columns `engine_ms` (Godot's process delta), `smoothing`, `cap_fps`; `tools/frame_clock_table.py`.

**Method.** `tools/pacing_bench.sh <out> --scenario <s> --quality <q> --vsync on --seconds 15 --no-repeat --suffix <tag> --extra "<flags>"` — 15 s windows, enough for a clock rate and cadence shares (the tick quantisation at the window ends limits the rate to ±0.03 %); Spitfire cockpit sideways, isolated profile, windowed 3608×2030 or fullscreen 3840×2160, 159.98 Hz; `python3 tools/frame_clock_table.py` and `tools/pacing_modes_table.py` on the CSVs. **Rate** = simulated seconds per real second (240 Hz ticks over the wall clock; the engine-delta rate agrees within 0.0002). **Held** = `refresh_judder` (drawn motion − 6.25 ms RMS at a held 160 fps). **On-screen** = modelled on-screen judder RMS, ms (fixed-refresh model on CPU-side timestamps; for fullscreen/VRR the plain judder RMS, marked VRR). Drawn motion follows the engine clock to ≤ 0.001 ms RMS in every run. Logs, CSVs, screenshots: `~/.cache/iron-skies/0038-l8-frame-clock/{step1,step2,step3,flight,settings}/`.

**Game clock per presentation mode** (VSync on unless noted; "before" = Godot's smoothing on, today's default; "off" = `--frame-delta-smoothing off`; "L8" = the new default):

| Mode | fps | before: rate / held or on-screen / off-modal | smoothing off | L8: smoothing / rate / held or on-screen / off-modal |
|---|---|---|---|---|
| Sofia High, held 160 | 160.0 | `1.0005` / held `0.024` / 5.7 % | `0.9999` / held `0.421` | on after 3 s / `1.0005` / held **`0.002`** / 5.0 % |
| London High uncapped | 128–129 | `1.0008` / `2.53` / 24.0 % | — | off / `0.9997` / `2.50` / 24.8 % |
| London Ultra uncapped (owner) | 55.4 | **`1.0069`**, repeat `1.0056` / `3.16`, `3.06` / 26.8, 28.4 % | L1: `0.9999` / `2.82` | off / **`0.9999`** / `2.79` / 27.2 % |
| London Ultra `third_refresh` | 53.0 | `0.9999` / `1.81` / 7.8 % | `1.0000` / `1.68` / 7.2 % | on / `0.9999` / `1.73` / 7.7 % |
| London High `half_refresh` | 80.0 | `0.9999` / `2.00` / 10.3 % | — | on / `0.9998` / `2.02` / 10.4 % |
| London Ultra fullscreen (VRR 22/23 samples) | 51.4 | **`1.0080`** / VRR `1.70` | — | off / **`0.9999`** / VRR `0.74` |
| London High VSync off | 128.8 | Godot does not smooth | — | off (no cadence) / `1.0000` / `2.51` / 24.3 % |

Noise floor: the owner's-case pair with smoothing on (`uncapped-sm-on`, `-rep`) reads rate `1.0069 / 1.0056`, on-screen `3.16 / 3.06`, off-modal `26.8 / 28.4 %`; off-modal shares move ±1.6 points run to run.

Findings:

1. **The clock is at real time in every measured mode with the default** (`0.9997–1.0005` in the 15 s runs, the window-end tick quantisation being ±0.0003; `0.9995` in the `High` flight, where a 62 ms frame lost time to Godot's 8-ticks-per-frame limit, see below): the owner's case (Ultra, ~55 fps, VSync on, windowed) goes from `1.0069` (repeat `1.0056`) to `0.9999`, borderless fullscreen with VRR from `1.0080` to `0.9999`. Godot's smoother estimates the rate as a whole fps and advances each frame by that period: the traces show it locked at 55 fps (every frame `18.181 ms`, real 55.4 fps), 54 (repeat, 54.9 real), 51 (fullscreen, 51.4 real) and 130 (High, 129.0 real; it smoothed 15 % of the frames there, the rest fell outside its own ±5 % rate check). The remaining `+0.0003–0.0005` at a held 160 fps is the estimate's 160 against the display's 159.98 Hz plus start-up catch-up frames, inside the 0.1 % budget.
2. **Held-refresh motion stays exact:** Sofia `High` `0.002 ms` RMS with the policy (L1 orchestrator re-run `0.005`; this run's Godot default `0.024`, because Godot's own 64-frame rate check had paused smoothing for the first 75 frames of the window; smoothing off `0.421`). The policy turns smoothing on 2–3 s after a cadence starts (two held windows); until then frames pass unsmoothed. The switch itself has no hitch: in a run whose window contains it (`switch/…auto-w0`, warm-up 0, London `Ultra`, `auto` picks 53 at 5.0 s, smoothing on at 7.0 s) the engine − wall difference of the frames around it stays inside the ±0.9 ms CPU-side jitter (−0.5 ms accumulated) and Godot's deltas sit on the 18.867 ms period 47 frames (0.9 s) later.
3. **At a held cap smoothing changes little:** Godot's limiter already makes the raw deltas equal to the cap period within a few µs (53 fps, smoothing off: 54 % of the deltas within 2 µs of `18.867 ms`; 80 fps in the `High` flight: `12.500 ± 0.002 ms` before and after smoothing turned on); smoothing makes it 100 %. The modelled on-screen judder does not separate the two (`1.68` off, `1.73–1.81` on). The clock is exact either way. Smoothing matters at a VSync-held refresh, where raw CPU-side intervals scatter ±1 ms (held error `0.421` off, `0.002` on).
4. **Godot's smoother cannot be reset.** Its `MainTimerSync::DeltaSmoother` (engine source, not in this repo) stops re-estimating once it has hit its estimate for ~1,200 smoothed frames; a later cadence more than 5 % away is then passed through raw by its own rate check, one within 5 % would run the clock fast — the case the drift guard exists for (10 s off, doubling). Measured consequence: none so far. In the `High` flight, after 36 s smoothed at 160 fps, the 80 fps cap still advanced every frame by exactly `12.500 ms` (finding 3: the limiter does that even raw). A held refresh that follows a long smoothed cap (an `auto` step up from 80 to uncapped) could fall back to raw deltas (held error ~`0.4 ms`); not measured. The launcher counts as "no cadence" as a precaution (it has no motion to smooth).
5. **Drift-guard false trip, fixed before the measurements above were final.** A 40 s London `High` flight with the saved `auto` limit (no trace) tripped `clock-drift` 35 s after smoothing turned on: the governor timed frames in its idle callback, after the physics ticks, while Godot times its delta before them, so a stall inside a tick is booked one frame apart by the two clocks. Frames are now timed at the first callback of each engine iteration and the guard needs the offset at two consecutive window ends; the same flight for 90 s: no trip (`settings/flight2.log`).
6. **Variable refresh** (fullscreen, `VRR_ENABLED=1` in 22 of 23 samples of both fullscreen runs): the game should run with smoothing off and no cap below the refresh rate, and it does — no whole-fps cadence below 160 is held (51.5 fps), the `auto` limit is inactive in fullscreen. Judder against the frame's own interval (the VRR model) `1.70 → 0.74 ms`. At the refresh rate itself (Sofia `High` fullscreen held 159.9 fps in L4) the policy treats it as a held 160 cadence, which is what a VRR panel at its maximum shows. **Only the owner can confirm** that the monitor's own refresh readout follows the frame rate in fullscreen, and how it behaves below its VRR floor (storm `Ultra`, 36 fps).

**`auto` Frame-rate limit.** `AutoFrameCapModel`, one-second windows of wall-clock intervals plus the main viewport's GPU time. Uncapped: after five windows that are not within 10 % of the refresh rate, it caps at the largest refresh divisor (whole fps, like the fixed refresh-relative settings) whose period is at least 3 % longer than the median window's mean interval (hitches over 2.5× the median frame left out), and never below 45 fps (at 160 Hz: 80 or 53; storm `Ultra` stays uncapped). Capped: a window misses when its mean interval is over 1.01× the period or more than 10 % of its frames are over 1.25×; two missed windows step down at once to the divisor the measured interval fits (or uncapped) and block the missed divisor for 30 s (doubling to 120 s if it is missed again); a step up needs the GPU p95 under 85 % of the next divisor's period for ten consecutive held windows and 10 s since the last change; nothing changes within 3 s of the previous change; a frame over 250 ms (spawn hand-off, loading, respawn) restarts it uncapped. Inactive in fullscreen (variable refresh on this desktop) and when the refresh rate is unknown. Each change logs `[display] auto cap fps=… divisor=… reason=pick|missed|headroom|reset`. The first version picked from the slowest of three windows; storm `High` then settled at 53 fps from the streaming-heavy first seconds after the spawn (`auto` run, 53.0 fps, off-modal 8.8 %); the median of five picks 80 there.

| Scene | Preset | off (L8 default): fps / off-modal / on-screen | `auto`: cap / fps / cadence (refreshes per frame) / off-modal / on-screen | best fixed divisor, off-modal | `auto` − best |
|---|---|---|---|---|---|
| London clear | High | 128.3 / 24.8 % / `2.50` | 80 / 80.0 / 1×5 2×89 3×5 / 10.5 % / `2.03` (both rules) | `third` 7.7 % (L4); `half` 10.3–10.4 % | +2.8 |
| London clear | Ultra | 55.4 / 27.2 % / `2.79` | 53 / 53.0 / 2×3 3×92 4×5 / 7.7 % / `1.73` | `third` 7.2–7.9 % | ≤ +0.5 |
| London storm | High | L4: 104.5 / 48.9 % | 80 / 80.0 / 1×6 2×88 3×6 / 11.7 % / `2.15` (first rule: 53 / 8.8 % / `1.85`) | `third` 9.3 % (L4); `half` 12.0 % | +2.4 |
| London storm | Ultra | L4: 39.4 / 32.1 % | none / 38.6 / 3×9 4×68 5×23 / 32.0 % / `2.72` | none held (`third` 31.4 %, L4 repeat) | +0.6 |

Within 3 points of the best fixed divisor in all four scenes (London `High` +2.8 and storm `High` +2.4, both because the largest held divisor is 80 while 53 is a little more uniform), game clock `0.9997–1.0000` in every `auto` run, one cap change per run (the pick 5 s after the spawn hand-off, before the window). Settings: `--display-settings-selftest on:auto` in the launcher (isolated profile `xdg-settings`) logs `[display] vsync=on engine=Enabled cap=auto maxFps=0` and the governor `auto cap active=True`; `settings.cfg` then holds `[display]` `fullscreen=false`, `vsync_mode="on"`, `frame_rate_cap="auto"`; a London `High` flight started without flags reads it and logs `auto cap … fps=80 divisor=2 reason=pick` (`settings/selftest.log`, `flight.log`, `flight2.log`; those two flights ran the first, three-window rule). The `Ultra` rows ran the first rule too; the median rule picks the same 53 fps on London `Ultra` (`switch/` run) storm `Ultra` was not re-run (no divisor ≥ 45 fps fits its 25 ms frames under either rule).

**60 s flight into London** (`--spawn-lat 51.5074 --spawn-lon -0.30 --heading 90`, 500 m MSL, 12 km west of the centre flying east; the window starts 8 s after the spawn; main-viewport GPU `15.1 → 16.0 ms` on `Ultra` and `5.7 → 6.5 ms` on uncapped `High` along the way; end screenshot over the Thames and the dense city, `flight/*.png`):

| Preset | `auto` changes in the 60 s window | fps | cadence (refreshes per frame) / off-modal | rate | smoothing |
|---|---|---|---|---|---|
| Ultra | 0 (picked 53 fps 5 s after the spawn, before the window; first rule: same) | 53.0 | 2×3 3×92 4×5 / 7.6 % (first rule 8.0 %) | `0.9998` | on 100 % |
| High | 1: the first pick, 80 fps at 53.5 s | 146.1 | 1×87 2×13 / 13.1 % | `0.9995` | 61 % |

`High` held 160 fps for the first 30 s (smoothing on), then ran 145–156 fps over the denser city for 23 s — within 10 % of the refresh, so `auto` stayed uncapped and the policy turned smoothing off (`not-held`) — and below 144 fps capped at 80 (smoothing back on 2.0 s later). No change after the first settle in either flight (criterion: at most one per 10 s). The `High` rate `0.9995` is one 52 ms stall inside a physics tick at 19.6 s: Godot runs at most 8 ticks per frame (`max_physics_steps_per_frame`), so the next frame advanced `35.4 ms` for `62.4 + 4.0 ms` of wall time and the game lost 27 ms — engine behaviour on every frame over 33 ms with or without smoothing (storm `Ultra` `0.9997–0.9998` for the same reason; the stall itself is lane L6's).

**Exact divisors (task 4): not worth it, not built.** 53 fps instead of 160/3 = 53.33 makes the frames 0.115 ms longer than three refreshes, so one frame in ~54 (about once per second) is shown a fourth refresh. Re-timing seven real 53 fps traces (L4, its review and L8) to exactly three refreshes (same jitter, timeline scaled by 18.752/18.868; `~/.cache/iron-skies/0038-l8-frame-clock/proto/divisor.py`) moves the modelled off-modal share by `−0.4…+0.3` points (7.7 → 7.6, 7.9 → 8.0, 9.3 → 9.1, 7.7 → 7.5, 7.7 → 8.0, 7.8 → 7.4, 7.2 → 7.1 %) and the on-screen judder by `−0.05…+0.03 ms`: the slip is buried under the `_Process` jitter that already puts 3 % of frames at 2 and 5 % at 4 refreshes. A non-integer cap would also need its own smoothing, because Godot's estimate is a whole fps (53 against 53.33 would run the clock 0.6 % fast). Model only; no precise limiter was run.

**Owner decisions.** (1) Whether `auto` becomes the default (table above): it buys a uniform cadence (off-modal `24–49 % → 8–12 %`) for frame rate (`128 → 80`, `55 → 53`, storm `High` `104 → 80`). (2) The 45 fps floor (below it `auto` leaves storm `Ultra` uncapped at 38.6 fps rather than capping at 40 or 32) and the near-refresh band (144–160 fps stays uncapped: `High` over west London, 1×87 2×13 %, rather than halving to 80). (3) In the auto runs GPU time read under a cap includes the GPU's lower clocks (L4 data: London `High` 7.05 ms uncapped, 9.55 at 80 fps, 10.24 at 53), so stepping up errs on staying down; a scene that lightens after a heavy one may stay at the lower divisor (e.g. 80 fps where 160 would hold) until the next spawn or settings change.

Wiki delta proposal (`rendering-and-performance.md`, Non-Negotiable Invariants): **Frame clock (spec 0038 L8):** Godot's delta smoothing estimates a whole fps and is exact only at a held cadence; `FrameClockGovernor` turns it on only while the frame rate holds the refresh or a capped divisor (FIFO VSync, ≥ 50 fps), never in the launcher, with a drift guard; Godot locks its estimate after ~1,200 smoothed frames, so a session follows only the first cadence it smooths. Never set `OS.DeltaSmoothing` elsewhere; `--frame-delta-smoothing on|off` overrides. Judge clock changes with `tools/frame_clock_table.py` (rate within 0.1 %).

## Requirements and constraints

- **Simulation untouched:** no change to `src/IronSkies.FlightModel/**` step results, tick rate, determinism or replay/takeoff goldens. Interpolation is a render-side read of two already-computed states.
- **Measure before and after** every change with the phase 0 harness, in the owner's configuration (`Ultra` **and** `High`, Spitfire cockpit sideways, London clear + storm, Sofia). A change without numbers is not accepted.
- **No visual downgrade by stealth:** any preset change that lowers image quality is listed with its measured gain and stays an owner decision; prefer settings and automatic rules that are visible to the player.
- **Defaults-off for diagnostics;** the owner's `settings.cfg` is never touched (isolated `XDG_DATA_HOME`).
- **One machine, one measurement at a time:** every `godot`, `dotnet build` and `dotnet test` in these lanes runs under `flock /tmp/iron-skies-gpu.lock`, so no lane's build disturbs another lane's frame-time run.
- Package size unchanged (code and settings only).

## Plan

Sub-tasks are lanes. Each lane works in its own worktree branched from `feature/0038-frame-pacing`, commits there, and reports; the orchestrator re-measures and merges into `feature/0038-frame-pacing`. Briefs: `~/.cache/iron-skies/orchestration/briefs/0038-*.md`.

| Lane | What | Model | Depends on | Status |
| --- | --- | --- | --- | --- |
| **P0** `0038-p0-harness` | Pacing harness: per-frame trace (`--pacing-trace`), `tools/pacing_bench.sh` scenario matrix, `tools/pacing_report.py` metrics incl. motion-judder and spike periodicity; VSync-on runs; synthetic OpenTrack feed; baseline table | Opus | — | [x] |
| **L1** `0038-l1-interpolation` | Render-pose interpolation between physics ticks (SP and MP local aircraft, camera, cockpit) | Opus | P0 | [x] |
| **L2** `0038-l2-cockpit-spikes` | Remove the 15 Hz rear-view-mirror spike (no re-render while off screen, cheap pass when visible), move `SpitfireSoundscapeSynth` off the frame, check the other hero cockpits | Opus | P0 | [ ] |
| **L3** `0038-l3-gpu-budget` | Attribute `Ultra`/`High` GPU cost at 4K per feature; propose and implement a 4K rule for `Ultra` and storm-weather savings with measured image impact | Sonnet | P0 | [ ] |
| **L4** `0038-l4-pacing-settings` | VSync mode and frame-rate cap settings (launcher + in-game, five locales); measure caps at refresh divisors and fullscreen/VRR; recommended default for high-refresh displays | Sonnet | P0 | [x] |
| **L5** `0038-l5-render-thread` | A/B Godot's separate rendering thread; adopt only if clean | Sonnet | P0 | [ ] |
| **L6** `0038-l6-gc` | Allocation audit over cities (`2.28 MB/s` over London), Gen0 budget A/B, the `55–60 ms` OSM focus stall | Sonnet | P0 | [ ] |
| **L7** `0038-l7-head-tracking` | Measure view judder with a synthetic 30/60/120 Hz OpenTrack feed; fix filtering if it shows | Sonnet | P0 | [ ] |
| **L8** `0038-l8-frame-clock` | Frame-clock policy (Godot's delta smoothing runs the game clock `1.0–1.3 %` fast off a held cadence), `auto` frame-rate cap at the largest refresh divisor the GPU holds, exact non-integer divisors | Opus | L1, L4 | [x] |
| **INT** | Orchestrator: merge lanes, re-run the full matrix, full gate, report | Fable | all | [ ] |

Step 0 (done): first-pass baseline, `--no-cockpit-mirror` diagnostic, this spec. P0 (done): harness and the baseline above.

## Acceptance and verification

Measured with `tools/pacing_bench.sh` on the merged integration branch, owner's configuration:

- **Spikes:** with VSync off, frame p95 − p50 in the Spitfire cockpit within `0.15 ms` of the mirror-less control (`--no-cockpit-mirror`, `1.05–1.2 ms`) in every scenario, and no periodic spike train (today `2.8–4.4 ms` at 15.0 Hz). *Amended after P0:* the original `≤ 1.0 ms` is below what any view reaches on this machine (P-47 and chase `1.0–1.1 ms`: tick-count variation, streaming, GC and a 1 Hz frame from outside the game).
- **Motion:** *amended after L1* — at a held refresh (VSync on, 160 fps) the drawn motion per frame matches the refresh period to ≤ `0.1 ms` RMS (`pacing_report.py` "judder vs refresh"; `2.08 ms` before L1, `0.005 ms` after, orchestrator re-run), and the P0 judder (`shown_ms` − `frame_ms`) at least halves in every scenario (today `1.3–3.0 ms`). The original `≤ 0.3 ms` on the P0 metric is unreachable: `frame_ms` is taken after the frame's physics and `_Process` work, whose frame-to-frame variation (`0.7–0.8 ms` RMS) is absorbed by the present wait and never reaches the screen (L1 finding 2).
- **Budget:** *amended after P0* — VSync on is only a rate cap in the owner's windowed session, so the CPU-side "±1 refresh" share cannot fail. Criterion: in the modelled on-screen cadence each scenario shows ≥ `95 %` of frames for the same number of refreshes, or the report names the setting that restores it (cap at a refresh divisor, fullscreen with variable refresh, or a lower preset).
- `tools/run_gates.sh` full gate green; takeoff goldens and replay hashes unchanged.

## Risks and decisions

- **Merging to `main` waits for the owner.** Interpolation and pacing change how flight feels; the integration branch is pushed for a morning test.
- **Interpolation adds up to one tick (`4.17 ms`) of visual latency.** Accepted trade for even motion; extrapolation is the alternative if the owner feels the delay.
- **`Ultra` at 4K cannot reach 160 Hz on this GPU.** The fix is an explicit budget rule or cap, not a hidden downgrade.
- **Evidence is from one AMD/RADV machine.**

## Remaining work

1. L1 and L4 merged; L2, L3, L7 and L8 running; then L5, L6; review each (re-measure, read diff, gates).
2. Owner check, cannot be measured from the game: whether the monitor switches to variable refresh in fullscreen (`Vrr: Automatic` applies to fullscreen windows only; the owner plays windowed), and whether closing the desktop system monitor removes the 1 Hz `+4 ms` frame.
3. INT: merged matrix, full gate, results table here, wiki delta in `rendering-and-performance.md`.

## Changelog

- 2026-12-13 — `feature/0038-frame-pacing` — Spec opened with the owner-configuration baseline and the `--no-cockpit-mirror` diagnostic.
- 2026-12-13 — `feature/0038-frame-pacing` — P0: `--pacing-trace`, `tools/pacing_bench.sh`, `tools/pacing_report.py`, `tools/opentrack_feed.py`; full baseline matrix and H2 bisect replace the first-pass table (Sofia had crashed at spawn; the unexplained `~3.3 ms` did not reproduce).
- 2026-12-13 — `feature/0038-frame-pacing` — P0 reviewed by the orchestrator (three scenarios re-measured); acceptance amended: spike criterion relative to the mirror-less control, budget criterion on the modelled on-screen cadence.
- 2026-12-14 — `feature/0038-l1-interpolation` — L1: render-time poses (`RenderPoseTrack`, `--pose-mode`, default `extrapolate`, physics jitter fix `0`) for aircraft, cameras, tracers and stores in SP and MP; `refresh_judder` in `pacing_report.py`; delta-smoothing clock finding and `--frame-delta-smoothing` diagnostic.
- 2026-12-14 — `feature/0038-frame-pacing` — L1 merged after the orchestrator's re-run (held refresh: `latest` 2.083 ms, `interpolate` 0.044 ms, `extrapolate` 0.005 ms); motion criterion amended to the held-refresh metric.
- 2026-12-14 — `feature/0038-l4-pacing-settings` — L4: VSync mode and Frame-rate limit settings (launcher + in-game, five locales, defaults unchanged), `--pacing-cap` / `--pacing-window-mode`, `tools/pacing_settings_bench.sh`, `pacing_modes_table.py`, read-only `drm_vrr_probe.py`; measured caps at refresh divisors, adaptive/mailbox and fullscreen/VRR; recommendation left to the owner.
- 2026-12-14 — `feature/0038-frame-pacing` — L4 merged after the orchestrator's re-run on top of L1 (London `Ultra` windowed VSync on: off-modal `28.0 %` uncapped, `7.7 %` with `third_refresh`; fullscreen `VRR_ENABLED=1`); lane L8 (frame clock, automatic cap) added.
- 2026-12-14 — `feature/0038-l8-frame-clock` — L8: frame-clock policy (`FrameClockGovernor`/`FrameClockPolicy`: Godot delta smoothing only on a held whole-fps cadence, drift guard; owner's case clock `1.0069 → 0.9999`, held refresh `0.002 ms`), `auto` Frame-rate limit (`AutoFrameCapModel`, default `off`), trace columns `engine_ms`/`smoothing`/`cap_fps`, `tools/frame_clock_table.py`; exact divisors measured as not worth building.
