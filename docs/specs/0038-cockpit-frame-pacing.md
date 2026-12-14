# 0038 — Cockpit frame pacing: stutter when looking sideways

**Status:** active
**Updated:** 2026-12-14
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

### L3 results

Lane `0038-l3-gpu-budget`, 2026-12-14, one RX 9060 XT (RADV), windowed `3840×2160` request rendering `3608×2030` (7.32 M px), Spitfire cockpit looking sideways (`--look-yaw -1.5708 --look-pitch -0.18`) over London at 500 m, `--autopilot`, VSync off. "GPU" is `viewport_get_measured_render_time_gpu` of the main viewport (the `gpu_ms` column of the P0 table; the 15 Hz mirror viewport is not in it) at p50. **Outcome:** before this lane `Ultra` cost `16.86 ms` (clear) / `23.98 ms` (storm) here, against a `6.25 ms` refresh. `6.1 ms` of it is one shared pre-pass for SSAO + SSIL, `4.0 ms` is MSAA 4×, `5.1 ms` is the London structures and, in the storm, `6.0 ms` is the cloud march. Two savings whose frames are indistinguishable from the old ones are shipped (SSAO at half resolution, cloud march checkerboard 2: `16.00 / 19.60 ms` now), and the 4K rule is implemented behind `--uhd-ultra-budget` for the owner to decide (`ao-off`: `10.73 / 14.22 ms`, targets `≤ 12.5 / ≤ 18.75`).

**Tools (all new flags default off).** `tools/gpu_attribution.sh sweep|ablate|profile|frames|report <dir> …` (`--list` prints every variant and its flags; sweep/ablate use `tools/pacing_bench.sh`, so the isolated profile and the GPU lock apply), `tools/gpu_attribution_report.py` (tables, `compare` = PSNR, `sheet` = crop sheet ≤ 1200 px), diagnostic flags in `game/scripts/GpuBudgetDiagnostics.cs` (`--no-ssil --no-glow --no-shadows --no-precipitation --ssao-half|--ssao-full --ssao-quality --shadow-atlas|-distance|-filter --no-shadow-blend --volfog-size --cloud-steps|-light-steps|-checker|-scale|-max-extent --hide-nodes|--hide-material --gpu-sweep --uhd-ultra-budget`; existing: `--aa-mode --no-ssao --no-volfog --no-clouds --no-structures --no-forests --no-forest-shadows --no-glass-refraction --no-cockpit-mirror`).

**Method and noise.** A first attempt that applied the variants one after another in a flying process drifted `0.1 ms` per step (the autopilot leaves the dense city), so the attribution uses `--gpu-sweep`: after the hand-off the simulation is paused (`SceneTree.Paused`, rendering continues), each variant is applied, `3 s` settle, `4 s` GPU p50, and `base` is re-measured at the end of every chunk. Five `base` steps in one process agree within `0.013 ms`; across processes `base` p50 is `16.86–16.90` (clear) and `23.88–23.92 ms` (storm); `base-r2` repeats in the table below are within `±0.02 ms`. The sweep's `base` equals the P0 per-process number (`16.87` vs `16.76–16.87`). Frame comparisons use the same paused view (`--gpu-sweep-shots`, lossless viewport image like `--frame-dump`) or `--fixed-fps 60` `--frame-dump` for motion; the A/A repeat of a paused view is `61–70 dB` PSNR (frame-indexed jitter of the temporal fog and cloud passes: the image is not bit-stable even when nothing moves), of a fixed-timestep dump `96–112 dB`.

#### Where the GPU time goes (`tools/gpu_attribution.sh profile`, Godot `--gpu-profile`, ms per frame, mean over the stable window)

| pass | ultra clear | ultra clear aa-fxaa | ultra clear l3-default | ultra clear rule-ao-off | ultra storm | ultra storm l3-default | ultra storm rule-ao-off | high clear | high storm |
|---|---|---|---|---|---|---|---|---|---|
| Prepare Render Frame | 0.02 | 0.02 | 0.02 | 0.02 | 0.05 | 0.05 | 0.05 | 0.02 | 0.05 |
| Render Depth Pre-Pass | 5.05 | 3.47 | 5.03 | 2.21 | 5.23 | 5.09 | 2.21 | 1.24 | 1.22 |
| Setup Shadows | 0.08 | 0.08 | 0.08 | 0.08 | 0.09 | 0.08 | 0.08 | 0.07 | 0.07 |
| Render Directional/SpotLight Shadows | 1.17 | 1.16 | 1.23 | 1.13 | 1.39 | 1.36 | 1.26 | 0.82 | 0.92 |
| Prepare Depth for SSAO/SSIL | 0.09 | 0.07 | 0.00 | - | 0.10 | 0.02 | - | - | - |
| Process SSAO | 1.19 | 0.40 | 0.39 | - | 1.24 | 0.40 | - | - | - |
| Process SSIL | 1.02 | 1.03 | 1.01 | - | 1.05 | 1.04 | - | - | - |
| Render 3D Cluster Elements | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 |
| Pack 3D Cluster Elements | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 |
| Render Fog | 0.10 | 0.10 | 0.09 | 0.09 | 0.22 | 0.21 | 0.20 | 0.03 | 0.10 |
| Filter Fog | 0.05 | 0.05 | 0.06 | 0.05 | 0.08 | 0.07 | 0.08 | 0.02 | 0.02 |
| Integrate Fog | 0.02 | 0.02 | 0.02 | 0.02 | 0.03 | 0.03 | 0.03 | 0.01 | 0.01 |
| Render Opaque Pass | 4.32 | 3.39 | 4.29 | 4.13 | 4.65 | 4.50 | 4.32 | 3.08 | 3.14 |
| Process Post Opaque Compositor Effects | 0.00 | 0.00 | 0.00 | - | 0.01 | 0.01 | 0.00 | - | - |
| Render Sky | 0.20 | 0.06 | 0.20 | 0.20 | 0.19 | 0.19 | 0.19 | 0.06 | 0.06 |
| Copy Depth Texture | 0.10 | 0.09 | 0.10 | 0.10 | 0.11 | 0.11 | 0.11 | 0.09 | 0.09 |
| Render 3D Transparent Pass | 0.93 | 0.82 | 0.92 | 0.92 | 1.49 | 1.46 | 1.45 | 0.82 | 1.29 |
| Resolve | 0.81 | - | 0.81 | 0.81 | 0.81 | 0.81 | 0.81 | - | - |
| Copy Final Framebuffer (SSIL/SSR) | 0.44 | 0.46 | 0.44 | - | 0.40 | 0.40 | - | - | - |
| Tonemap | 0.38 | 0.48 | 0.38 | 0.38 | 0.40 | 0.39 | 0.39 | 0.44 | 0.42 |
| Glow | 0.44 | 0.44 | 0.44 | 0.45 | 0.48 | 0.45 | 0.46 | 0.45 | 0.45 |
| Resolve Depth Pre-Pass (MSAA) | 0.51 | - | 0.52 | - | 0.54 | 0.54 | - | - | - |
| Resolve MSAA | 0.23 | - | 0.23 | 0.23 | 0.23 | 0.23 | 0.23 | - | - |
| Setup Sky | - | - | - | - | 0.15 | 0.12 | 0.09 | - | 0.06 |
| Setup Sky Resolution Buffers | - | - | - | - | 0.04 | 0.04 | 0.04 | - | 0.04 |
| Process Pre Transparent Compositor Effects | - | - | - | - | 5.78 | 2.44 | 2.43 | - | 1.08 |
| (total reported) | 17.72 | 12.90 | 16.29 | 11.12 | 24.83 | 20.68 | 14.85 | 7.29 | 9.33 |

The reported totals include the 15 Hz mirror frames (alternate blocks read `+3 ms`, consistent with the mirror viewport re-render that is L2's), so they exceed the main-viewport GPU p50 by about `0.5–1 ms`. `Ultra` is the `Render Depth Pre-Pass` (`5.05 ms`, `1.24` on `High`) plus `Render Opaque Pass` (`4.32`, `3.08`): 4× MSAA multiplies the geometry cost, and the pre-pass is not depth-only while SSAO or SSIL is on (see the next section). The cloud compositor is the only thing that differs between clear and storm in a big way: `Process Pre Transparent Compositor Effects` `5.78 ms` on `Ultra`, `1.08 ms` on `High`, nothing in clear weather (`HasActiveClouds` is false, zero dispatches).

#### Attribution: GPU p50 and change per feature

`tools/gpu_attribution.sh sweep <dir> --quality ultra --quality high --scenario clear --scenario storm` (variants as listed by `--list`; `change` is against the process's own `base`; the table is the **pre-L3 Ultra**, so `ssao-half` and `cloud-checker-2` show what the two shipped changes gain). Storm = `--weather 11-channel-november-storm`.

| variant | ultra clear: GPU p50 ms (change) | ultra storm: GPU p50 ms (change) | high clear: GPU p50 ms (change) | high storm: GPU p50 ms (change) |
|---|---|---|---|---|
| `base` | 16.87 x3 | 23.89 x3 | 7.13 x3 | 8.93 x3 |
| `aa-msaa2` | 14.64 (-2.23) | 21.45 (-2.44) | 8.30 (+1.17) | 10.27 (+1.34) |
| `aa-fxaa` | 12.88 (-3.99) | 19.53 (-4.36) | 7.14 (+0.01) | 8.96 (+0.03) |
| `aa-none` | 12.75 (-4.12) | 19.44 (-4.45) | 7.03 (-0.10) | 8.82 (-0.11) |
| `no-ssao` | 15.66 (-1.21) | 22.70 (-1.19) | 7.15 (+0.02) | 8.95 (+0.02) |
| `ssao-half` | 16.02 (-0.85) | 23.07 (-0.82) | 7.15 (+0.02) | 8.95 (+0.03) |
| `ssao-q2` | 16.49 (-0.38) | 23.49 (-0.40) | 7.15 (+0.02) | 8.93 (+0.00) |
| `no-ssil` | 15.37 (-1.50) | 22.38 (-1.51) | 7.15 (+0.02) | 8.94 (+0.01) |
| `no-ssao-ssil` | 10.76 (-6.11) | 17.71 (-6.17) | 7.15 (+0.02) | 8.95 (+0.02) |
| `no-glow` | 16.21 (-0.66) | 23.17 (-0.72) | 6.45 (-0.68) | 8.24 (-0.69) |
| `no-volfog` | 16.71 (-0.16) | 23.59 (-0.29) | 7.05 (-0.08) | 8.83 (-0.09) |
| `volfog-64` | 16.77 (-0.10) | 23.70 (-0.18) | 7.15 (+0.02) | 8.94 (+0.01) |
| `no-clouds` | 16.89 (+0.02) | 17.87 (-6.01) | 7.15 (+0.02) | 7.87 (-1.06) |
| `cloud-steps-48` | 16.89 (+0.02) | 23.73 (-0.15) | 7.16 (+0.02) | 8.94 (+0.02) |
| `cloud-light-4` | 16.87 (-0.00) | 23.91 (+0.02) | 7.14 (+0.01) | 8.92 (-0.01) |
| `cloud-checker-2` | 16.88 (+0.01) | 20.32 (-3.56) | 7.13 (+0.00) | 8.93 (+0.00) |
| `cloud-scale-025` | 16.87 (+0.00) | 19.94 (-3.95) | 7.14 (+0.01) | 8.74 (-0.18) |
| `cloud-high` | 16.87 (-0.00) | 19.15 (-4.73) | 7.13 (+0.00) | 8.89 (-0.03) |
| `no-shadows` | 15.38 (-1.49) | 22.21 (-1.68) | 6.18 (-0.95) | 7.76 (-1.16) |
| `shadow-filter-medium` | 16.72 (-0.15) | 23.64 (-0.25) | 7.14 (+0.01) | 8.91 (-0.02) |
| `shadow-filter-low` | 16.70 (-0.17) | 23.63 (-0.26) | 7.11 (-0.02) | 8.88 (-0.05) |
| `shadow-atlas-2048` | 16.70 (-0.17) | 23.60 (-0.29) | 6.96 (-0.17) | 8.69 (-0.24) |
| `shadow-atlas-8192` | 17.44 (+0.57) | 24.56 (+0.67) | 7.71 (+0.58) | 9.62 (+0.69) |
| `shadow-dist-3500` | 16.63 (-0.24) | 23.65 (-0.24) | 7.14 (+0.01) | 8.91 (-0.01) |
| `shadow-no-blend` | 16.72 (-0.15) | 23.70 (-0.19) | 7.13 (+0.00) | 8.91 (-0.02) |
| `shadow-high` | 16.40 (-0.47) | 23.40 (-0.49) | 7.13 (+0.00) | 8.91 (-0.01) |
| `no-structures` | 11.74 (-5.13) | 18.78 (-5.11) | 4.30 (-2.83) | 6.02 (-2.91) |
| `no-forests` | 16.82 (-0.05) | 23.88 (-0.01) | 7.12 (-0.01) | 8.92 (-0.01) |
| `no-forest-shadows` | 16.87 (+0.00) | 23.87 (-0.02) | 7.13 (-0.00) | 8.93 (+0.00) |
| `no-precip` | 16.89 (+0.02) | 23.88 (-0.01) | 7.13 (-0.00) | 8.91 (-0.02) |
| `base-r2` | 16.88 (+0.01) | 23.90 (+0.01) | 7.13 (-0.00) | 8.93 (+0.01) |

Per-process cross-check (each variant its own game process, `tools/gpu_attribution.sh ablate`, 12 s trace p50 of `gpu_ms`, new defaults):

| variant | ultra clear: GPU p50 ms (change) | ultra storm: GPU p50 ms (change) | high clear: GPU p50 ms (change) |
|---|---|---|---|
| `base` | 16.00 x2 | 19.60 x2 | 7.12 |
| `aa-msaa2` | 13.68 (-2.31) | - | - |
| `before-l3` | 16.86 (+0.86) | 23.98 (+4.39) | - |
| `hide-glass` | 14.60 (-1.40) | - | 6.35 (-0.76) |
| `no-glass-refraction` | 15.98 (-0.01) | - | 7.13 (+0.01) |
| `no-mirror` | 15.99 (-0.00) | - | 7.13 (+0.02) |
| `no-ssao-ssil` | 10.74 (-5.26) | - | - |
| `no-structures` | 10.79 (-5.21) | - | - |
| `uhd-ultra-budget-keep-ao` | 12.15 (-3.84) | 14.30 (-5.29) | - |
| `uhd-ultra-budget` | 10.73 (-5.27) | 14.22 (-5.38) | - |

What the table says:

1. **SSAO and SSIL are not additive.** Either one alone saves `1.2–1.5 ms`; both off saves `6.1 ms` (`16.87 → 10.76`, storm `23.89 → 17.71`). With neither on, Godot skips the normal-roughness buffer: the depth pre-pass becomes depth-only, the MSAA resolve of normals disappears (`Render Depth Pre-Pass` `5.05 → 1.24 ms` in the profile of `rule-ao-off`, `Resolve Depth Pre-Pass (MSAA)` `0.52 → 0`, SSAO `0.39`, SSIL `1.01` and its framebuffer copy `0.44` gone; the pre-pass is still `2.21 ms` against `High`'s `1.24 ms`: 4× samples). `High` at 4K already runs without SSAO, which is why it costs `7.1 ms`.
2. **MSAA is the other big switch:** 4× → 2× `-2.2 / -2.4 ms`, FXAA `-4.0 / -4.4`, no AA `-4.1 / -4.5`. (On `High` at 4K the default is already FXAA; forcing MSAA 2× costs `+1.2 / +1.3 ms`.)
3. **The London structures cost `5.1 ms` on `Ultra` (30 %) and `2.8 ms` on `High`**; forests `0.05` (none in this view), forest shadows `0.0`, precipitation `0.0` (`2,000` camera-local quads; the rain is visible in the storm and costs nothing measurable).
4. **Shadows:** all directional shadows `1.5 / 1.7 ms` (`High` `0.95 / 1.2`). The `8192` atlas of the preset is dead configuration: `GraphicsQualityApplier` caps the runtime atlas at `4096` (`Math.Min`, Ultra and High render the same atlas); forcing `8192` costs `+0.57 ms` for nothing (`--shadow-atlas 8192`), `2048` saves `0.17`. Filter `SoftHigh → SoftMedium` `-0.15`, max distance `9000 → 3500 m` `-0.24`, split blending off `-0.15`; together `-0.47 / -0.49 ms` but visible (below).
5. **Glow costs `0.66–0.72 ms` on both presets at 4K** (`0.45 ms` pass plus its chain), the same for `High` (`-0.68`). Volumetric fog `0.16 / 0.29 ms` (`High` `0.08`); halving the volume (`96³ → 64³`) saves `0.10 / 0.18`.
6. **Cockpit:** the glass of the Spitfire hero cockpit (armour pane, reflector, hood, quarter panes, gauge glazing and the exterior `Canopy`/`CanopyHoodGlass`; `--hide-nodes`, variant `hide-cockpit-glass`) costs `0.79 / 0.79 ms` (`Ultra` / `High`) in this sideways view, the whole `CockpitInteriorHero` `1.43 ms` on `Ultra`; armoured-windscreen refraction `0.0 ms` (`--no-glass-refraction`, a camera offset), the rear-view mirror `0.0 ms` in the main viewport (its own viewport renders every fourth frame: those frames show `+3 ms` in the profile, which is L2's). The coarse `--hide-material Glass` run (`-1.40 ms`) is not a glass number: it also hides fuselage and airfield meshes that carry one glass surface (fixed in the tool, the number kept here as a warning).
7. **`CloudDetailScale 1.25` and the legacy cloud billboards are not used with volumetric clouds** (`Main` creates `Cloudscape` only when the compositor is off), so the preset's "cloud detail 1.25" changes nothing; the cloud cost is the ray count (next section). `VegetationDetailScale`/forests are `0.05 ms` here.

#### Storm cost (`+7.0 ms` on `Ultra`, `+1.8 ms` on `High`)

`no-clouds` takes the storm from `23.89` to `17.87 ms` (`-6.0 ms`); the other `+1.0 ms` over clear (per-pass profile) is `Render 3D Transparent Pass +0.56` (cause not isolated; the rain volume itself is `0.0`), `Render Fog +0.12`, `Setup Sky` + `Setup Sky Resolution Buffers +0.19` (the weather path updates the sky material every 0.2 s) and `Render Directional/SpotLight Shadows +0.22`. On `High` the clouds are `1.06 ms` (`no-clouds` `8.93 → 7.87`). The ratio is the ray count, **not** the 1.25 scales: the `Ultra` march is `1804×1015` (`MaxLowResExtentUltra 1920`) with checkerboard 1 = `1.83 M` rays per frame at 64 steps; `High` is capped to `960×540` with checkerboard 2 = `0.13 M` rays at 48 steps (`14×` the rays for `5.5×` the time). Steps and light steps barely matter (`64 → 48` `-0.15 ms`, light `6 → 4` `0.0`); checkerboard 2 on `Ultra` saves `3.56 ms`, a quarter-resolution buffer `3.95`, the full `High` configuration `4.73` (`19.15 ms`, `1.27 ms` of clouds left — the `High` value).

#### Resolution scaling (`PACING_RESOLUTION=WxH tools/gpu_attribution.sh ablate … --res WxH --only base`)

| Render size | pixels | ultra clear | ultra storm | high clear | high storm |
| --- | --- | --- | --- | --- | --- |
| 1600×900 | 1.44 M | 6.63 | 7.79 | 5.96 | 7.04 |
| 2560×1440 | 3.69 M | 10.18 | 12.24 | 9.04 | 10.75 |
| 3608×2030 (3840×2160 window) | 7.32 M | 16.00 | 19.60 | 7.12 | 8.93 † |

† sweep value (`High` storm was not run per process at this size).

`Ultra` (new defaults) is `6.6 ms` at 1600×900 (one refresh at 160 Hz is `6.25 ms`), `10.2 ms` at 1440p (inside two refreshes) and `16.0 ms` at the owner's near-4K. `High` is the opposite of monotonic: below `4.5 M` px it runs MSAA 4× with SSAO (`9.04 / 10.75 ms` at 1440p), above it the 4K rule (FXAA, no SSAO, `SoftMedium`) makes it cheaper at `3608×2030` (`7.12 / 8.93 ms`) than at 2560×1440, which is the same pre-pass effect as the `Ultra` finding above. The per-pixel cost of `Ultra` at 4K is `2.2 ms/M px`, at 900p `4.6` (fixed costs: sky, fog and cloud buffers, tonemap).

#### Free wins (visually identical, implemented)

Paused-view PSNR (8-bit luma, one frame) against the unchanged frame in four views; the first row is the A/A repeat of the same view (the noise floor); the spec's bar is `≥ 45 dB`. `tools/gpu_attribution.sh sweep … --shots <dir>` then `gpu_attribution_report.py compare <dir>/base <dir>/<variant>`.

| Change against `Ultra` (pre-L3) | GPU change clear / storm | sideways | forward | chase | storm sideways |
| --- | --- | --- | --- | --- | --- |
| **A/A repeat of `base`** | — | `62.6` | `69.8` | `63.7` | `61.3` |
| **`ssao-half`** (shipped) | `-0.84 / -0.87` | `65.1` | `64.5` | `71.0` | `64.3` |
| `ssao-q2` (SSAO quality 3 → 2) | `-0.38 / -0.40` | `61.8` | `65.1` | `66.6` | — |
| `volfog-64` (fog volume `96³ → 64³`) | `-0.12 / -0.25` | `63.7` | `70.0` | `62.7` | `61.5` |
| `no-glow` | `-0.67 / -0.77` | `53.0` | `53.0` | `52.6` | `57.7` |
| `no-ssil` | `-1.49 / -1.56` | `55.7` | `55.3` | `61.9` | — |
| `no-ssao` | `-1.18 / -1.22` | `46.8` | `47.1` | `62.1` | — |
| `no-ssao-ssil` (= `ao-off`) | `-6.13 / -6.19` | `44.9` | `44.4` | `62.0` | `45.2` |
| `shadow-filter-medium` | `-0.15 / -0.25` | `44.8` | — | — | — |
| `shadow-no-blend` | `-0.15 / -0.19` | `44.5` | — | — | — |
| `shadow-dist-3500` | `-0.24 / -0.24` | `43.0` | — | — | — |
| `shadow-high` (all three) | `-0.50 / -0.44` | `37.7` | — | — | `47.4` |
| `aa-msaa2` | `-2.28 / -2.46` | `37.8` | `37.4` | `34.5` | — |

Cloud march in motion (`--fixed-fps 60 --frame-dump`, six frames, PSNR in dB against the full march; A/A of the dump `111 dB`):

| Change (`Ultra`) | GPU storm / cumulus sky | storm sideways | cumulus sky (`--weather 05-central-europe-convection`) | storm, chase camera orbiting `30°/s` |
| --- | --- | --- | --- | --- |
| **`cloud-checker-2`** (shipped) | `-3.64 / -0.44` | `55.1–56.1` | `53.6` | `62.2–62.5` |
| `cloud-high` (checkerboard 2, 48 steps, buffer cap `960`) | `-4.73 / -0.95` | `51.4–52.6` | `48.3` | `57.9–58.6` |

The shipped defaults against the old `Ultra` (`--ssao-full --cloud-checker 1`, `--fixed-fps 60 --frame-dump`, six frames): clear sideways `66.2 dB` (A/A `96 dB`), storm sideways `54.8–55.7 dB` (A/A `110 dB`).

Implemented (PSNR `≥ 53 dB` against the old frames in every view tested, the bar is `45 dB`):

- **`Ultra` SSAO at half resolution** (`GraphicsQualityProfile.SsaoHalfSize`, was full): `-0.84 ms` clear, `-0.87 ms` storm; PSNR `65.1 / 64.5 / 71.0 dB` (sideways, forward, chase) and `64.3 dB` in the storm against A/A `62.6 / 69.8 / 63.7 / 61.3`. Crops: [`ao-cockpit-sideways.png`](../media/gpu-budget/ao-cockpit-sideways.png), [`ao-cockpit-forward.png`](../media/gpu-budget/ao-cockpit-forward.png) (right tile).
- **`Ultra` cloud march checkerboard 1 → 2** (`VolumetricCloudModel.UltraQuality`): `-3.6 ms` in the London storm, `-0.44 ms` in a cumulus sky, `0` in clear weather. In `--fixed-fps 60` frame dumps with real motion against the old march: PSNR `55.1–56.1 dB` (storm sideways, A/A `111 dB`), `53.6 dB` (`--weather 05-central-europe-convection`, scattered cumulus), `62.2–62.5 dB` (storm with `--chase-orbit-rate 30`, a rotating view). Crops: [`clouds-convective.png`](../media/gpu-budget/clouds-convective.png), [`clouds-storm-cb2.png`](../media/gpu-budget/clouds-storm-cb2.png). `--cloud-checker 1` and `--ssao-full` restore the old behaviour for an A/B (`tools/gpu_attribution.sh … --only before-l3` does both). Limitation: the tests use a fixed look direction or a steady orbit; fast head turns with temporal reprojection are not covered (that is the technique `High` already ships).

Measured and **not** shipped as free: shadow filter / distance / blending (`37.7–44.8 dB`, the shadows on the road surface and between buildings change, [`shadows-9km-vs-3_5km.png`](../media/gpu-budget/shadows-9km-vs-3_5km.png)); the cloud buffer cap `960` (`48–58 dB` but visibly softer small cumulus, same sheet as above); MSAA 2× (`34.5–37.8 dB`, [`msaa4-vs-msaa2-city.png`](../media/gpu-budget/msaa4-vs-msaa2-city.png)); glow off (`52.6–57.7 dB`, `-0.7 ms`, removes the HDR bloom around sun glints, night lights, tracers — not free in general); fog volume `64³` (`61.5–70 dB`, `-0.10 / -0.25 ms`, left alone for dense-fog weather); `SSAO quality 2` (`-0.38 ms`, `61.8–66.6 dB`, left alone: half resolution already took the cheap part); `cloud-steps-48` (`-0.15 ms`, `66.9 dB` in storm, long rays through deep decks not tested).

#### 4K rule for `Ultra` (default off, owner decision): `--uhd-ultra-budget`

`GraphicsQualityApplier.IsUhdUltraBudgetViewport` (`Ultra`, `≥ 4.5 M` px, the same window/viewport test as `IsUhdHighViewport`) applies `GraphicsQualityModel.UhdUltraBudgetProfile`; `--uhd-ultra-budget-mode ao-off|keep-ao` picks the variant. Targets: clear `≤ 12.5 ms`, storm `≤ 18.75 ms`.

| Option | Settings | clear GPU p50 | storm GPU p50 | Picture against `Ultra`: PSNR sideways / forward / chase / storm | What the picture loses |
| --- | --- | --- | --- | --- | --- |
| `Ultra` before L3 | SSAO full resolution, cloud checkerboard 1 | `16.86` | `23.98` | `66.2` (clear, fixed-timestep) / `54.8–55.7` (storm) | — |
| **`Ultra` now** (default) | SSAO half resolution, cloud checkerboard 2 | **`16.00`** | **`19.60`** | — | — |
| **`--uhd-ultra-budget`** = `ao-off` | SSAO off, SSIL off; MSAA 4×, shadows, fog, clouds as `Ultra` | `10.73` | `14.22` | `44.9 / 44.4 / 62.0 / 45.2` | ambient occlusion and indirect light, nearly all of it inside the cockpit |
| `--uhd-ultra-budget --uhd-ultra-budget-mode keep-ao` | SSAO half resolution, SSIL off, MSAA 2× on Automatic AA, clouds at the `High` configuration | `12.15` | `14.30` | `37.7` sideways (MSAA 2× + no SSIL), `50.0` storm | MSAA 4× edges across the city, SSIL, small-cumulus detail |
| target | | `≤ 12.5` | `≤ 18.75` | | |

Combinations that exist only as flags (measured on the **pre-L3** `Ultra`, so storm numbers still carry the full cloud march; `cloud-checker-2` takes `-3.6 ms` off each storm number):

| Flags (`tools/gpu_attribution.sh --list` names) | clear | storm |
| --- | --- | --- |
| `rule-ao-off` (`--no-ssao --no-ssil`) | `10.74` | `17.70` |
| `rule-ao-off-msaa2` (`+ --aa-mode msaa2`) | `8.92` | `15.59` |
| `rule-fxaa-ssao-half` (`--aa-mode fxaa --no-ssil --ssao-half`) | `10.39` | `17.09` |
| `rule-fxaa-no-ssil` (`--aa-mode fxaa --no-ssil`) | `11.29` | `18.00` |
| `rule-smaa-no-ssil` (`--aa-mode smaa --no-ssil`) | `11.62` | `18.27` |
| `rule-msaa2-no-ssil` (`--aa-mode msaa2 --no-ssil --ssao-half`) | `12.16` | `19.01` |
| `rule-ao-off-cloud` (`rule-ao-off` + `--cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960`) | `10.75` | `13.02` |
| `rule-msaa2-all` (`rule-msaa2-no-ssil` + shadow filter/distance/blend + fog `64³` + the cloud flags) | `11.59` | `13.60` |
| `rule-fxaa-all` (`rule-fxaa-ssao-half` + the same) | `9.87` | `11.68` |

Reading the options: SSAO and SSIL only change pixels within `50–300 m` of the camera (`fadeOutFrom 50`, `fadeOutTo 300`), so from a cockpit at 500 m they touch the cockpit interior and the wing; that is why switching **both** off changes the frame less (`44.4–44.9 dB`, mean `0.6/255`, 3.4 % of pixels by more than `4/255`, mostly in the lower third of the frame) than MSAA 2× does (`34–38 dB`, edges across the whole city), for `6.1 ms` against `2.3 ms`. Over a chase view the AO-off frame is `62 dB` from the base. What is lost: contact darkening where the cockpit structure meets the panels ([`ao-cockpit-sideways.png`](../media/gpu-budget/ao-cockpit-sideways.png), middle tile), and indirect bounce light in the interior; low flights between buildings (< 300 m) would lose the same on the buildings, which this test does not show. Recommendation: **`ao-off`** — it meets both targets by itself (`10.73 / 14.22 ms`), leaves MSAA 4×, 9 km shadows, fog and clouds as they are, and mirrors what 4K `High` already does (SSAO off); `keep-ao` is the alternative if the owner wants AO more than the 4× edges and the storm clouds at full quality. Nothing is applied without the flag; a persisted setting or an automatic switch is for the owner and L4 to decide. A runtime switch by altitude (AO only below ~300 m AGL) is possible in principle but toggling SSAO/SSIL reallocates the normal-roughness buffers (the same class of hitch as the SDFGI toggle in the pitfalls page), so it is not proposed (not measured).

To look at it: `godot … -- --quality ultra --uhd-ultra-budget [--uhd-ultra-budget-mode keep-ao]` in a window of at least `3000×1500`.

**What this lane did not cover:** the shadow-pass cost of the structures (`5.1 ms` is the pre-pass plus opaque pass; I did not look inside the structure shaders), the `15 Hz` mirror viewport (`+3 ms` GPU on every fourth frame; L2), fullscreen with variable refresh (L4), and any machine other than this AMD GPU.

**Reproduce.** `export XDG_DATA_HOME=$HOME/.cache/iron-skies/0038-l3-gpu-budget/xdg` then: `tools/gpu_attribution.sh profile <d> --quality ultra --quality high --scenario clear --scenario storm`; `tools/gpu_attribution.sh sweep <d> --quality ultra --quality high --scenario clear --scenario storm`; rule sweep `tools/gpu_attribution.sh sweep <d> --quality ultra --scenario clear --scenario storm --chunk 9 --shots <s> --only base rule-ao-off rule-msaa2-no-ssil …`; per-process `tools/gpu_attribution.sh ablate <d> --quality ultra --scenario clear --only base before-l3 uhd-ultra-budget uhd-ultra-budget-keep-ao no-mirror hide-glass`; resolution `… ablate <d> --quality ultra --quality high --scenario clear --scenario storm --res 1600x900 --only base`; cloud motion `GPU_ATTR_EXTRA="--weather 05-central-europe-convection" tools/gpu_attribution.sh frames <d> --quality ultra --scenario clear --only base cloud-checker-2 cloud-high` (and `GPU_ATTR_EXTRA="--weather 11-channel-november-storm --chase-orbit-rate 30" … --scenario spit-chase-london-clear`) then `python3 tools/gpu_attribution_report.py compare <d>/frames/<a> <d>/frames/<b>`. Raw logs, CSVs and frames: `~/.cache/iron-skies/0038-l3-gpu-budget/runs/{a1,a3,a4,a5,a8,a9,a10,a11,a12,prof,shots}` (`a1` profile, `a3` sweep table, `a4` rule table, `a5`+`shots` PSNR frames, `a8` cloud motion frames, `a9` per-process, `a10` default before/after frames, `a11` profile of the rule and the new defaults, `a12` cockpit glass, `prof` the combined profile table).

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

### L7 results

**What filtering existed (task 2).** None. `HeadTrackingModel` kept the newest packet and returned it unchanged (sample-and-hold, evaluated once per drawn frame, no time constant, so nothing depends on the frame rate); the only smoothing in the chain is OpenTrack's own filter upstream. The receiver kept one slot, so at 250 Hz and 57 fps the packets between two frames were discarded. A 60 Hz feed on a 160 Hz display therefore moved the view on 2 of every 3 frames at best.

**Change (H5).** `OpenTrackUdpReceiver` now publishes every packet, stamped on arrival with the monotonic clock, into a lock-free ring (`HeadTrackingSampleRing`, 64 packets); `UpdateCamera` (SP and MP) drains it once per drawn frame into `HeadTrackingModel`. With `HeadTrackingSampling.Interpolate` (game default) the model keeps the last 16 packets on a regularised timeline and evaluates the pose at `now − RenderDelaySeconds`, linearly (angles the short way round, so ±180° does not sweep through 0, translation and roll too):

- *Timeline:* a small phase-locked loop on the arrival times. The packet interval is a running mean, each packet is placed one interval after the previous one and pulled toward its arrival time (gain 1/16), so arrival jitter does not become view jitter. A gap longer than the interval plus the jitter allowance (and 1.5 intervals) is read as 1–3 lost packets and keeps its place; a longer run re-locks to the arrival; four such packets in a row mean a slower tracker and the interval is learned again; a gap over 0.25 s (tracker paused, process suspended) restarts the timeline, so the view snaps to the new pose instead of gliding across the gap.
- *Delay:* one packet interval plus twice the mean arrival jitter (at most one interval more) — the least that always has a packet on both sides of the render time. It follows the tracker (16.7 ms at 60 Hz, 4 ms at 250 Hz), so no setting is needed for slow webcam versus fast IR trackers. If a packet is later than that, or lost, the last segment's motion carries on for at most one more interval, then holds.
- *Time base:* the receiver's monotonic clock (`Stopwatch`), the same clock `Evaluate` is called with once per drawn frame at the camera update of L1's last physics tick; no accumulated frame deltas.
- `--head-tracking-sampling latest|interpolate` (diagnostic, not saved) selects the old behaviour. The model's own default stays `Latest` so the previous unit tests are unchanged; `GameSettings.HeadTrackingSampling` (default `Interpolate`) is applied in `SyncHeadTrackingConfig`. Neck limit, head-box clamping, roll scale, timeout and recenter are untouched; no wobble or shake is added.

**Method.** `XDG_DATA_HOME=~/.cache/iron-skies/0038-l7-head-tracking/xdg tools/head_tracking_bench.sh <out> --preset high|ultra --hz <30|60|120|250> --jitter-ms 0,3` (one `latest` and one `interpolate` run each, 25 s window after an 8 s warm-up, one run at a time under the GPU lock, UDP port 5247). Spitfire cockpit over London, clear, 500 m, `--autopilot`, look **not** locked. Feed (`tools/opentrack_feed.py`): OpenTrack yaw `+90°` (the view 90° to the right, the game's `--look-yaw -1.5708`) `± 20°` at `0.25 Hz`, `± 3 cm` x/y/z; every packet is sampled on the regular `1/hz` clock, with `--jitter-ms 3` delivered 3 ms late `± 3 ms` (uniform, in order) like a tracker pipeline whose capture is regular and whose processing is not; the feed's own send lateness was p99 `≤ 0.04 ms` over all 32 runs, none skipped. `high` = 1600×900 window, VSync on (`157–158` fps, p50 `6.1 ms`: the 160 Hz refresh is nearly held, with the L2 mirror spike still in the scene); `ultra` = 3840×2160 window (renders ~3608×2030), VSync off (`55` fps). Logs, CSVs, `<tag>.feed.json`: `~/.cache/iron-skies/0038-l7-head-tracking/runs/{a..i}/` (`matrix-table.md` next to them); binary = `df8af6ed`. The later commit `275c1752` (relearn after a tracker rate change) and the full gate's rebuild were checked on the final binary (`runs/z1–z3`, `--suffix final`): High 60 Hz ±3 ms `130 % → 9.7 %`, zero-step `61.9 % → 0 %`, lag `12.1 → 23.6 ms`; High 30 Hz ±3 ms `206 % → 9.2 %`, `81.1 % → 0 %`, `20.4 → 40.2 ms`; Ultra 60 Hz `25.3 % → 3.5 %`, `18.3 ms` drawn lag (`+8.4`): all within the matrix's spread.

`pacing_report.py` "head sweep" (new): fits the smooth sinusoid of the sweep frequency to the drawn yaw of the same trace and scores each frame's yaw step against that sinusoid's step over the frame's `frame_ms` — **step error** (RMS degrees, and as a share of the RMS ideal step) — and counts **zero-step frames** (view moving, ideal step above 2 % of its peak, drawn yaw unchanged). Because the reference is the run's own smooth fit it measures stair-stepping and jitter, not latency; **lag** is the phase of the drawn yaw against the fed signal, taken from the feed's `start_unix_s` and the trace's `window_start_unix_ms` (frame-end time, so it includes `≈ 0.7 ms` between the camera update and the end of the idle pass, identical in both modes: the *added* latency is the difference). The metric reproduces P0 on the P0 trace (130 fps, 60 Hz feed: `0.037°`, `54 %` zero-step). `--head-table` prints one row per trace.

All numbers are `latest → interpolate`:

| Preset | Feed | fps | step error latest → interpolate (deg, % of ideal step) | view-step error against the camera-update instant | zero-step frames | drawn lag, ms (added) | head-sample age p50/p99, ms (latest) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| high | 250 Hz, ±0 ms | 157 / 158 | 0.0458 (32 %) → 0.0141 (10 %) = 3.3× | 30 % → 2.8 % | 0.0 % → 0.0 % | 2.7 → 4.8 (+2.1) | 2.0 / 4.0 |
| high | 120 Hz, ±0 ms | 157 / 157 | 0.0827 (57 %) → 0.0138 (10 %) = 6.0× | 57 % → 0.8 % | 24.9 % → 0.0 % | 4.8 → 9.1 (+4.3) | 4.2 / 8.2 |
| high | 60 Hz, ±0 ms | 158 / 158 | 0.1734 (122 %) → 0.0138 (10 %) = 12.9× | 123 % → 0.6 % | 61.9 % → 0.0 % | 9.1 → 17.4 (+8.3) | 8.6 / 16.5 |
| high | 30 Hz, ±0 ms | 158 / 153 | 0.2943 (204 %) → 0.0142 (9 %) = 21.6× | 205 % → 1.2 % | 81.1 % → 0.0 % | 17.5 → 34.1 (+16.6) | 16.5 / 33.0 |
| high | 250 Hz, ±3 ms | 157 / 157 | 0.0680 (47 %) → 0.0146 (10 %) = 4.7× | 46 % → 3.2 % | 6.6 % → 0.0 % | 5.7 → 10.7 (+5.0) | 2.3 / 8.0 |
| high | 120 Hz, ±3 ms | 158 / 157 | 0.0952 (66 %) → 0.0142 (10 %) = 6.7× | 66 % → 2.8 % | 28.2 % → 0.0 % | 7.8 → 15.1 (+7.3) | 4.1 / 11.7 |
| high | 60 Hz, ±3 ms | 157 / 158 | 0.1808 (125 %) → 0.0137 (9 %) = 13.2× | 125 % → 1.2 % | 61.7 % → 0.0 % | 12.0 → 23.5 (+11.5) | 8.1 / 19.5 |
| high | 30 Hz, ±3 ms | 158 / 158 | 0.2922 (203 %) → 0.0135 (9 %) = 21.6× | 203 % → 1.4 % | 81.0 % → 0.0 % | 20.0 → 40.2 (+20.1) | 15.9 / 35.2 |
| ultra | 250 Hz, ±0 ms | 55 / 55 | 0.0390 (10 %) → 0.0146 (4 %) = 2.7× | 9 % → 1.1 % | 0.0 % → 0.0 % | 3.4 → 5.4 (+2.0) | 2.0 / 4.0 |
| ultra | 120 Hz, ±0 ms | 55 / 55 | 0.0632 (15 %) → 0.0145 (4 %) = 4.4× | 15 % → 1.0 % | 0.0 % → 0.0 % | 5.7 → 9.8 (+4.0) | 4.0 / 8.3 |
| ultra | 60 Hz, ±0 ms | 55 / 55 | 0.0990 (24 %) → 0.0150 (4 %) = 6.6× | 24 % → 0.2 % | 0.0 % → 0.0 % | 9.9 → 18.1 (+8.3) | 8.1 / 16.5 |
| ultra | 30 Hz, ±0 ms | 55 / 55 | 0.3806 (93 %) → 0.0135 (3 %) = 28.1× | 93 % → 0.7 % | 45.4 % → 0.0 % | 18.1 → 34.8 (+16.6) | 17.5 / 32.7 |
| ultra | 250 Hz, ±3 ms | 55 / 55 | 0.0667 (16 %) → 0.0171 (4 %) = 3.9× | 16 % → 2.3 % | 0.0 % → 0.0 % | 6.4 → 11.4 (+5.0) | 2.4 / 7.3 |
| ultra | 120 Hz, ±3 ms | 55 / 55 | 0.0999 (24 %) → 0.0198 (5 %) = 5.0× | 24 % → 2.7 % | 0.0 % → 0.0 % | 8.7 → 15.8 (+7.2) | 4.2 / 11.9 |
| ultra | 60 Hz, ±3 ms | 55 / 55 | 0.1329 (33 %) → 0.0136 (3 %) = 9.8× | 32 % → 0.7 % | 2.7 % → 0.0 % | 12.9 → 24.2 (+11.3) | 8.5 / 19.0 |
| ultra | 30 Hz, ±3 ms | 54 / 55 | 0.3704 (90 %) → 0.0139 (3 %) = 26.5× | 90 % → 0.8 % | 45.0 % → 0.0 % | 21.7 → 40.8 (+19.1) | 17.4 / 35.2 |

**Findings.**

1. **The baseline is the P0 judder at every rate.** At 158 fps the newest-packet view repeats the previous pose on `62 %` of the moving frames with a 60 Hz feed (`25 %` at 120 Hz, `81 %` at 30 Hz) and its step error is `122 %` of the ideal step (`204 %` at 30 Hz): a step of nothing, then two or three frames of motion at once. At 55 fps almost no frame repeats a pose (`0–2.7 %`, except `45 %` at 30 Hz), but the sample age still swings by a whole packet interval (`8.1 / 16.5 ms` p50/p99 at 60 Hz) and the step error is `24–33 %`. A 250 Hz feed is the best case (`32 %` at 158 fps, `10 %` at 55 fps); with ±3 ms jitter packets bunch and `7 %` of the moving frames at 158 fps repeat the pose again.
2. **Interpolation removes it in all 16 cases.** Step error `3–10 %` of the ideal step, **no zero-step frame** in any run (`0.0 %`). The 60 Hz / 158 fps acceptance case: `122 % → 10 %` (**12.9×**, `13.2×` with jitter) against the required 5×, zero-step `62 % → 0 %` (< 1 %), added latency `+8.3 ms` (`+11.5 ms` with jitter) against the allowed one interval plus one frame (`22.9 ms`). 250 Hz is better than the baseline (`3.3×` at 158 fps, `2.7×` at 55 fps), not worse.
3. **The `~10 %` left at 158 fps is the time reference, not the model.** The head pose is a function of the wall clock at the camera update (inside the last physics tick); the trace's frame end moves by `~1 ms` RMS around it (`process_ms`, missed refreshes). Scored against the camera-update instant (frame end minus `process_ms`), the interpolated view follows the fed motion to `0.6–3.2 %` in all eight High runs, the newest-packet view stays at `30–205 %`. Against a perfectly regular display grid the same jitter scores `17.6 %` (60 Hz run, measured once); the truth lies between and cannot be measured from the CPU (the display timestamp is not available). A follow-up that evaluates the head at the engine's render time (as L1 does for the aircraft) would remove it, but needs a clock servo because delta smoothing distorts the engine clock (L1 finding 3); not done here.
4. **Latency.** `interpolate` is `RenderDelaySeconds = interval + 2 × mean arrival jitter` behind the newest packet, `latest` is on average half an interval behind it, so the added latency is `≈ interval / 2 + 2 × jitter`: `+16.6 ms` at 30 Hz, `+8.3 ms` at 60 Hz, `+4.0–4.3 ms` at 120 Hz, `+2.0–2.1 ms` at 250 Hz without jitter; with ±3 ms delivery jitter (mean arrival error `~1.5 ms`) `+19–20`, `+11.3–11.5`, `+7.2–7.3` and `+5.0 ms`. Absolute drawn lag against the fed signal in `interpolate`: `4.8 / 9.1 / 17.4 / 34.1 ms` at 250 / 120 / 60 / 30 Hz at 158 fps.
5. **Recommendation: `interpolate` as the default; no setting.** The delay adapts to the tracker's measured interval, so one rule serves a 30 fps webcam (`+17–20 ms`, which is its own sample interval, against a view that repeats the pose on four frames in five) and a 250 Hz IR tracker (`+2 ms`); at 60 Hz the cost is about 1.3 frames at 160 Hz for a view that moves on every frame. A smoothing-strength slider would only trade the same latency for ripple. If the owner feels the delay, `--head-tracking-sampling latest` restores today's behaviour; a smaller render delay than one interval cannot be bracketed by packets (it would extrapolate).
6. **Not fixed, by design.** If OpenTrack's own pipeline resends the camera's 30 fps poses as 250 Hz packets, the timeline is regular but the content is stair-stepped: interpolation reproduces the stairs 4 ms later (use the tracker's filter, e.g. Accela, upstream). Heavy packet loss still shows: a single lost packet is bridged exactly (`3 %` step error at 60 Hz with 2 % random loss, Python model of the timeline), a run of lost packets carries on for one interval and then holds (`36 %` at 10 % random loss, same model).

**Verification.** 24 new `HeadTracking*` unit test cases (synthetic timelines at 30/60/120/250 Hz, ±3 ms jitter, lost packet, pause and resume, rate switch, recenter, ±180° wrap, 6-DOF, zero allocation, ring order and tearing under a producer thread) next to the unchanged 10 existing ones: 34/34. Python: `tests/python/test_pacing_report.py`, `test_opentrack_feed.py`. `dotnet build game/IronSkies.Game.csproj` 0 warnings; full `tools/run_gates.sh` 12/12 (unittest `2778` passed, python `692`, take-off goldens, destruction hash `77E3D1D587FD8C2A` unchanged, net smoke).

Wiki delta proposal (`camera-and-hud.md`, "Cockpit head movement & OpenTrack"): **Head packets are sampled at render time (spec 0038 L7):** the receiver keeps every packet, stamped with the monotonic clock, in `HeadTrackingSampleRing`; `HeadTrackingModel` (`HeadTrackingSampling.Interpolate`) draws the pose at `now − RenderDelaySeconds` (one packet interval plus twice the arrival jitter, learned, so 4–40 ms) from a regularised packet timeline, once per drawn frame — never feed the view from the newest packet or from accumulated frame deltas. `--head-tracking-sampling latest` is the A/B; judge with `tools/head_tracking_bench.sh` and the `pacing_report.py` head sweep (zero-step frames, step error, lag).

### L2 results

`feature/0038-l2-cockpit-spikes`, measured 2026-12-14 with `tools/pacing_bench.sh` (3608×2030, VSync off, London 500 m, isolated profile); logs and CSVs under `~/.cache/iron-skies/0038-l2-cockpit-spikes/` (`baseline/`, `m1/`, `x1/`–`x3/`, `a1/`).

**Cost of each source** (Spitfire cockpit sideways, London clear):

| Source | `High` | `Ultra` | Evidence |
| --- | --- | --- | --- |
| Rear-view mirror, 15 Hz re-render (also off screen) | spike `3.07` vs `1.19 ms` without the mirror; spike frames wait `+2.4 ms` for the GPU | spike `3.78` vs `2.36` / `1.59 ms` (two sessions); one re-render is `3.21 ms` of mirror-viewport GPU and `0.56 ms` render CPU | `baseline/`; `x1/` (`--mirror-exp every,gpu`) |
| `SpitfireSoundscapeSynth` on the main thread | `_Process` mean `0.67 → 0.45 ms` (p50 unchanged: the mixer drains in chunks, so the fill lands on some frames only); spike `1.03 → 0.59 ms` | `_Process` p50 `0.93 → 0.21 ms`, mean `1.28 → 0.71 ms`; spike `1.16 → 0.97 ms` | `x1/*audio*` (worker vs `--soundscape-main-thread`) |
| Cockpit life, glass refraction, clouds | — | no effect (P0 bisect, not re-measured) | P0 |

**Mirror re-render, by part** (mirror-viewport GPU per render, `Ultra`, forward, re-rendered every frame): full world `3.21 ms` → lite environment (no SSAO, SSIL, volumetric fog, SDFGI, SSR) `2.64` → plus an unshadowed sun copy (no shadow cascades; draw calls per render `787 → 518`) `1.88` → plus no merged L2 blocks `0.61` / no instanced cells `1.49` → plus no streamed structures at all `0.22 ms` (render CPU `0.25 ms`). Forests cost nothing measurable (`1.86`). Every-frame re-rendering raises frame p50 by `+3.26 ms` (full) and `+0.22 ms` (all savings).

**Changes.** (1) `CockpitMirrorDriver` (end of the idle pass) re-renders the mirror only while the corners of its glass are inside the main camera's frustum widened by `5°`, and immediately on the frame it comes back into view. (2) `RearViewMirrorRig`: lite environment + empty compositor, unshadowed sun copy (the shadowed sun moves to user layer 19), and no merged L2 city blocks (`StructureStreamer.BlockLayer`, user layer 18; after the orchestrator review — the first version also dropped the building cells, `VisualLayer`, user layer 17); building cells, landmarks, terrain, forests, water, sky and aircraft stay; still 15 Hz. (3) `EngineAudio` synthesises the soundscape on a worker thread (64-sample blocks every 2 ms, one lock around every synth call; `--record-audio` and `--soundscape-main-thread` keep the main-thread path). Diagnostics, default off: `--mirror-exp legacy|full-env|shadow|structures|no-structures|every|gpu|far=|lod=` (parsed by the unit-tested `MirrorOptions`), `--soundscape-main-thread`.

**Audio underruns** (orchestrator review; `b2/`, `--seconds 60`, Spitfire cockpit sideways, London clear and storm, `Ultra` 3608×2030, two runs each; `[engine-audio] … underrun skips` lines give each increase of `GetSkips()` with its time): worker `0 / 0` (storm) and `0 / 8` (clear) skips — the 8 at `0.01 s` after `Play()`, before the worker's first block (start-up priming, while the world is still loading); `--soundscape-main-thread` `4161 / 4109` (storm) and `4149 / 4141` (clear) — about `4,000` while the main thread loads the world before its first fill (`11.5–11.7 s` after `Play()`, silence), `25–50` in the first `0.2 s` after it, and about `100` after the last frame the main thread polled (the end of the traced window, when the trace writes its CSV and screenshot; not attributed further). Neither path skipped in flight; the nine 15 s mirror runs with the worker (`b1/`) had none either. The worker stays the default.

**Head-tracking sweep** (synthetic 60 Hz feed, yaw `40 ± 60°`, period 5 s, `a1/sweep.ultra.csv`): in every cycle the mirror is requested on the first frame inside its visibility edge (at view yaw `-19.1` to `-20.3°`, the previous frame at `-20.3` to `-22.7°`, with the glass-corner test; at `-33.7°` with the earlier bounding-sphere test, `x1/sweep.high.csv`), never outside it, and every 71 ms (15 Hz on whole frames) while visible.

**Acceptance, first version** (mirror without any streamed structures, build of `27755b82`; mirror vs `--no-cockpit-mirror` in the same session, interleaved; spike = p95 − p50 in ms; the sideways cases ran once to save time on the shared GPU lock — `m1/` holds a second sideways clear pair, `High` `1.11 / 1.09`, `Ultra` `2.66 / 1.59`, with the audio still on the main thread):

| View | Preset | spike, mirror (r1 / r2) | spike, `--no-cockpit-mirror` (r1 / r2) | mean difference | mirror renders/s | frame p50 mirror / control | 15 Hz train |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sideways, clear | High | 0.58 / — | 0.56 / — | +0.02 | 0.0 | 7.37 / 7.36 | no |
| Sideways, clear | Ultra | 1.10 / — | 0.89 / — | +0.21 | 0.0 | 17.04 / 17.02 | no |
| Forward, clear | High | 0.69 / 0.64 | 0.67 / 0.60 | +0.03 | 15.0 / 15.0 | 7.41 / 7.38 | no / no |
| Forward, clear | Ultra | 1.17 / 0.95 | 0.88 / 0.90 | +0.17 | 15.0 / 15.0 | 17.35 / 17.28 | no / no |
| Sideways, storm | High | 0.93 / — | 0.95 / — | -0.02 | 0.0 | 9.07 / 9.07 | no |
| Sideways, storm | Ultra | 1.55 / — | 1.60 / — | -0.05 | 0.0 | 23.98 / 23.96 | no |
| Forward, storm | High | 3.40 / 0.92 | 0.79 / 0.95 | +1.29 | 15.0 / 15.0 | 9.06 / 9.00 | no / no |
| Forward, storm | Ultra | 1.83 / 2.47 | 1.79 / 2.37 | +0.07 | 15.0 / 15.0 | 25.17 / 25.08 | no / no |

Sideways the mirror never re-renders, so mirror and control runs execute the same work; their differences (`-0.05` to `+0.21 ms`) are the run-to-run noise, which on this busy machine is larger than P0's A/A (`±0.2 %`): `Ultra` spike frames are irregular `+2.5 ms` waits outside the game (`3–6 %` of frames, 1 s autocorrelation), and p95 jumps when their share crosses 5 %. The forward storm `High` r1 outlier (`3.40 ms`) had `11.8 %` such frames, not aligned with mirror re-renders (r2 `0.92`). The remaining cost of one cheap re-render shows as `+0.07` to `+0.32 ms` (median) on the frame two after the request (forward `High`/`Ultra` clear, `High` storm), against `+2.6 ms` before; forward frame p50 `+0.03` to `+0.09 ms`. No run has a 15 Hz train (spectral peak at 15 Hz with a 15 Hz autocorrelation peak above 0.3). Re-rendering every frame instead would cost `+0.22 ms` p50 on `Ultra`.

**Other cockpits** (`Ultra`, sideways, London clear, one run each): Bf 109 K-4 spike `0.95 ms` (p50 `16.19`), P-51D `1.19` (`16.65`), Fw 190 D-9 `1.27` (`16.41`), Mosquito FB.VI `1.31 ms` (`17.95`); no secondary-viewport renders, no 15 Hz train, spike frames follow the external 1 Hz frame (autocorrelation peak at 1 s), `_Process` p50 `0.21 ms` with the soundscape worker (`a1/audit/`). The Spitfire is the only cockpit with a live mirror. No other cockpit or HUD script uses a `SubViewport`; the contrail model re-evaluates every `65 ms` per track with staggered phases.

**Default after review: near city kept** (`b1/`, `--seconds 15`, forward London, mirror vs `--no-cockpit-mirror` in the same session, two runs each): mirror-viewport GPU per re-render `0.62 ms` (render CPU `0.31`; `--mirror-exp every,gpu`, every-frame p50 `+0.59 ms`).

| View | Preset | spike, mirror (r1 / r2) | spike, control (r1 / r2) | frame p50 mirror / control (mean) | frame two after a re-render, median | 15 Hz train |
| --- | --- | --- | --- | --- | --- | --- |
| Forward, clear | High | 0.81 / 0.79 | 2.38 / 0.56 | 7.48 / 7.44 | +0.60 / +0.60 | no / no |
| Forward, clear | Ultra | 1.24 / 1.18 | 1.01 / 1.07 | 17.52 / 17.39 | +0.55 / +0.58 | no / no |
| Forward, storm | High | 1.19 / 0.96 | 0.78 / 0.76 | 9.14 / 9.09 | +0.65 / +0.66 | no / no |
| Forward, storm | Ultra | 2.90 / 2.43 | 1.65 / 1.56 | 25.68 / 25.41 | +0.80 / +0.73 | no / no |

The `High` clear control r1 (`2.38`) is a noisy run. Each re-render adds `+0.55–0.80 ms` to the frame two after it, at 15 Hz; the spike stays above the control by more than the `0.15 ms` acceptance margin: `High` clear `+0.23` (r2), storm `+0.31`, `Ultra` clear `+0.17`, storm `+1.06 ms` (means); forward frame p50 `+0.04–0.27 ms`. The no-structures version met the margin. No run has a 15 Hz train by the spectral + autocorrelation test, but the per-re-render bump is real (`b1/*.csv`, column `subviewports`).

**No pop, but a fixed limit:** building cells fade out per pixel between `4` and `6 km` camera distance (height weighted `0.35`), where the main view hands over to the merged blocks; the mirror has no blocks, so it shows no buildings beyond that band. At 500 m the band ends `4.8°` below the horizon (the top ~9 of the 64 mirror rows of ground are bare, as in `x3/shots/sheet-clear.png`, "no L2 blocks"); in level flight, with the mirror looking at most `13°` down, the cells leave the mirror above `920–1380 m` AGL on `High`/`Ultra` (`Medium` `690–1040 m`, `Low` `510–760 m`), above which the mirror shows no city at all. Confirmed at 1500 m MSL: the default mirror shows almost no buildings where `--mirror-exp structures` shows the city (`b1/shots/sheet-alt1500.png`). Crops legacy / new default / no structures, clear and storm: `b1/shots/sheet-review.png`.

**Owner decisions.** *City in the mirror* (15 Hz, `Ultra` London, GPU per re-render / extra time on the frame two after it): near buildings only — the default (`0.62 ms` / `+0.55–0.80 ms`); none, `--mirror-exp no-structures` (`0.22 ms` / `+0.07–0.32 ms`, meets the spike criterion); all, `--mirror-exp structures` (`1.88 ms` / about `+1.9 ms`, the every-frame p50 cost). In storm the mirror shows less haze than before (no volumetric fog in the mirror). The main view is unchanged (mean colour of the city band and cockpit within `0.3/255` of the full-world build).

### L6 results

**The 55–60 ms stall is airfield construction, not OSM.** `[stream] OSM focus update 54.0–57.5 ms` times the whole focus block of `StepPhysicsTick`, and `AirfieldStreamer.SetFocus` runs inside it: `Airfield.Build` (runway strip, aprons, perimeter track, structures, props, lights) ran synchronously, `25–55 ms` each, every time an airfield came inside the 28 km load radius. A per-call probe on every call of the block (`--scenario spit-side-london-storm`, High, 30 s, probe build) gave `af:Build 54.1 ms` of `55.6 ms` (airfields) against `0.00–0.05 ms` for the OSM, forest, structure, damage-FX and flak/searchlight calls; the other `~31 ms` line in every P0 log (Denham, at 29 s) is the same function. It is **not weather-specific**: P0's clear windows (25 s) ended before the next airfield; a 60 s clear window has three (Denham `31 ms`, North Weald `55 ms`, Panshanger `33 ms`, frames of `66.5` and `41.9 ms`). Phase costs of one build (`[l6-step]`, ms, Denham / North Weald): grade `0.4 / 0.8`, **runway strip `18.1 / 38.5`** (a `SurfaceTool` grid, six vertices per cell and four interop calls per vertex), aprons `5.0 / 5.0`, perimeter track `2.5 / 3.1`, structures `0.9 / 1.0`, props `1.2 / 1.8`, night lights `1.5 / 2.3`. The first airfield of a process costs `0.45–0.6 s` (GLB model loads, the spawn hand-off) and the spawn hand-off builds seven in a row (`25–125 ms` each after the first): unchanged, it is inside the load screen.

**Change.** `Airfield.Build` now drains `Airfield.BuildSteps`, an iterator that yields after each phase and after every row of the runway, apron and track grids (same meshes, same order). `AirfieldStreamer` builds the node outside the tree, as before, one `1.5 ms` slice per frame (at least one step; charged to `StreamBudget`), and adds it, projects it and binds the cloud-shadow map when it is complete. Spawn and teleport (`immediate`) stay synchronous. The work is the same, `30–55 ms` per airfield, spread over 19–33 frames (`0.15–0.25 s`, the airfield lies 28 km away).

| Run (probe build, High, Spitfire cockpit sideways, VSync off) | Longest frames before | after |
| --- | --- | --- |
| `tools/pacing_bench.sh $OUT --scenario spit-side-london-storm --quality high --seconds 30 --no-repeat` | `67.7 ms` (`physics_ms 56.7` at t = 24.4 s; `[stream] OSM focus update 55.6 ms`) | `23.4 ms` (a Gen1 collection, `15.1 ms` pause); no frame above 17 ms comes from an airfield; slices median `1.6 ms`, worst `3.0 ms` |
| `… --scenario spit-side-london-clear --quality high --seconds 60 --no-repeat` | `66.5 ms` and `41.9 ms` (builds: `physics_ms 56.6` / `33.5`) | `26.2 ms` and `25.2 ms` (both Gen1 collections); slices median `1.6 ms`, worst `3.9 ms` (North Weald: the strip's `GenerateNormals` + `Commit`, one native call) |

Logs and CSVs: `~/.cache/iron-skies/0038-l6-gc/s1` (before), `s5` (after, `af2`); per-frame explanation of the longest frames: `big.py`, `gcframes.py` in the same directory. **Final tree, no probes** (`s12`, after build and unit tests): storm High 30 s longest frame `23.7 ms` (two collections, pauses `16.7` and `12.4 ms`), no `[stream] OSM focus update` line, p50/p95/p99 `9.22 / 12.83 / 13.38 ms`; clear High 60 s longest `24.3 ms` (a Gen1, `19.6 ms` pause), no stall line, p50/p95/p99 `7.26 / 10.27 / 11.01 ms` (P0: `7.46 / 10.29 / 10.94`), spike `3.0 ms` (the mirror's, lane L2).

**Allocation.** Method: temporary `GC.GetAllocatedBytesForCurrentThread()` probes (never committed) around every call of the visual block of `StepPhysicsTick`, every node's `_Process` that owns streaming, `AircraftVisual.UpdateFrom` and its parts, every step of a structure commit and every worker-thread work item; a table every 10 s. `spit-side-london-clear`, High, 60 s window (`--seconds 60`), main-thread allocation over the first 25 s `2.26 MB/s` (P0 `2.28`), over 60 s `1.46 MB/s`, all threads `6.7 / 5.7 MB/s`; storm, 30 s: `2.65–2.84 MB/s` (P0 `2.67`).

*Top sites, main thread, before (KB per frame, intervals 1–5 = 50 s after the spawn interval; 134 fps, so 1 KB/frame = `0.13 MB/s`):*

| # | Site | KB/frame | Note |
| --- | --- | --- | --- |
| 1 | `StructureStreamer` commit steps (`sj:CommitStep`) | `8.01` | per new surface a fresh zero `byte[]` pair (`32 B` per vertex, up to 3 MB) and, for every short last upload slice, a fresh exact-length pair (up to `300 KB`): the pools are keyed by exact length, so they almost never hit |
| 2 | `StructureStreamer.AddBakedMesh` | `2.65` | bursty (`5.6 MB` in one call: `List<T>` growth of a rented block quadrant); not changed |
| 3 | `ForestStreamer._Process` | `0.61` | steady (four `SetShaderParameter` calls and job polling); not changed |
| 4 | `tick:total` (visual block, per frame) | `0.22` | steady; `0.11` is `TerrainWorld.SetFocus` (`SetShaderParameter` with a `Vector2`); in storm the weather update adds `0.10–0.13` |
| 5 | `StructureStreamer.StartJob` | `0.21` | per job |
| 6 | `StructureStreamer.PartitionQuadrants` | `0.15` | per block job |
| 7 | `TerrainWorld._Process` | `0.09` | steady |
| 8 | `StructureStreamer.AddLine` | `0.08` | per cell |
| 9 | `sj:PrepareCommit` / `FinishCommit` | `0.02 / 0.01` | |
| 10 | everything else (HUD, cockpit, weather, audio, input, camera) | `0.00` | the whole `AircraftVisual.UpdateFrom` tree allocates `0.00 KB` |

So the allocator over a city is the structure streamer's commit path, not the cockpit (consistent with P0's `0.3 MB/s` floor over Sofia, where almost no cells stream; not re-measured). The worker threads allocate more than the main thread (they decide how often the GC runs): `w:struct.Decode` `17.6 KB/frame` (`2.3 MB/s`, one decode up to `14.6 MB`), `w:detail.DecodeHeight` `4.1` (`8.9 MB` per tile), `w:waterway.ComputeTileMesh` (storm: `11.9`, one call `84 ms`, `8.4 MB`), `w:terrain.BuildChunk` `0.5`, `w:forest.*` `0.4`; at spawn `w:farwater.Rasterize` `206 KB/frame` for 10 s.

*Removed (one site per commit; the two rows were measured together, one run before and one after both):*

| Commit | Site | Main thread, 50 s | Main thread total |
| --- | --- | --- | --- |
| `perf(structures): recycle the mesh upload slice buffers` | upload slices rent the full-size pair, upload through the `ReadOnlySpan` overloads | commit steps `8.01 → 0.04 KB/frame` (`52,850 → 266 KB`) with the next row | `1.63 → 0.60 MB/s` (60 s trace `1.481 → 0.537`); first 25 s `2.31 → 0.77` (final tree, no probes: `0.75`; storm first 25 s `2.65 → 0.99`) |
| `perf(structures): one shared zero buffer for new mesh surfaces` | one array passed as a span for every new surface | `StructureStreamer._Process 11.12 → 3.12 KB/frame` | all threads `5.42 → 4.39 MB/s` |

Not removed, with the reason: `AddBakedMesh` growth (needs the capacity estimate of a block quadrant from the decoder; bursty, `~0.35 MB/s`), the `0.1–0.6 KB/frame` steady sites (`~0.1 MB/s` together: they do not change the GC cadence), and the worker decode buffers.

**Garbage collection.** *Why a collection still happens:* the gen0 budget on this machine is `48 MB` and a collection comes every `20–30 s` at `4.8–5.8 MB/s` from **all** threads (the LOH is `3.1–4.1 GB`, mostly resident terrain, forest and structure data, not broken down further, and is not collected in these); the main thread is now `0.54 MB/s` of `4.8 MB/s`, so removing its allocation cannot stop collections. A collection's pause is the copy of what is alive when it runs: `promoted 6.1 MB → 4.1 ms`, `11.9 MB → 12.4 ms`, about `1 ms per MB`, and what is alive is the streaming pipeline (decoded cells waiting for their commit, `2.3 MB/s` of worker decode output living a few seconds). Frames over `1.5×` the median caused by a collection: **2–3 per minute** in every London run (`4–5 ms`, `12–13 ms` and `17–21 ms` pauses; storm `2` per 30 s); the longest frame of a clear 60 s window is a Gen1 (`26 ms` before and after this lane's airfield fix; `15–17 ms` of it pause).

*Knob A/B* (env var, same binary and flight as `s6`; `l6-gc` lines show what the runtime reports): 

| Setting (60 s, London clear, High) | collections (Gen0 / Gen1) | pauses | longest frame | frames > 1.5× median from GC |
| --- | --- | --- | --- | --- |
| default (`gen0 48 MB`) | 3 / 2 | `4.1, 12.4, 20.9 ms` (`37.5` total) | `26.8 ms` | 2 per min |
| `DOTNET_GCgen0MaxBudget=0x2000000` (32 MB), `0x1000000` (16 MB) | 3 / 2 | unchanged (`gen0 48 MB`): **not honoured** | `25.5`, `29.6` | 3, 2 |
| `DOTNET_GCgen0size=0x10000000` (256 MB, previous build) | 1 / 0 | `31.1 ms` | `40.0 ms` | 1 |
| `DOTNET_GCgen0size=0x1000000` (16 MB) | 7 / 3 | `2.3–8.0 ms` (`35.5` total); repeat on the final tree `3.1–12.8 ms` (`46.2`) | **`16.3 ms`**; repeat `18.6` | 2; repeat 3 |
| `DOTNET_GCgen0size=0x400000` (4 MB) | 26 / 7 | `0.6–5.2 ms`, mostly `1–2` (`52.9` total) | **`15.0 ms`** | 5 |

The same flight for **120 s** (`--seconds 120`, the acceptance window; the machine was quieter, p50 `6.75 ms`):

| Setting | collections (Gen1) | pauses | longest frame | GC frames > 1.5× median | gen2 size |
| --- | --- | --- | --- | --- | --- |
| default (`gen0 48 MB`) | 4 (3) | `3.8, 10.7, 19.4, 18.9 ms` (`52.8` total) | `27.0 ms` | 3 | `152 → 179 MB` |
| `GCgen0size=0x1000000` (16 MB) | 12 (6) | `2.5–15.0`, median `6.3` (`81.6` total) | `24.6 ms` | 6 | `→ 185 MB` |
| `GCgen0size=0x400000` (4 MB) | 45 (10) | `0.6–4.4`, median `1.7`, none above `5 ms` (`86.4` total) | **`15.2 ms`** | 6 | `→ 193 MB` |

**Owner's configuration (`Ultra`, London clear, 60 s, probe build; p50 `16.9 ms`, 56.6 fps).** Same collections, but a `2–8 ms` pause is no longer a visible frame:

| Setting | collections | pauses | frames > 1.5× median from GC | longest GC frame |
| --- | --- | --- | --- | --- |
| default | 3 | `3.4, 11.7, 18.9 ms` | 1 | `30.3 ms` |
| `GCgen0size=0x1000000` (16 MB) | 7 | `2.3–8.8 ms` | 0 | `25.0 ms` |
| `GCgen0size=0x400000` (4 MB) | 26 | `0.7–3.8 ms` (`47.4` total) | 1 (`25.6 ms`, pause `3.8` + `5.2 ms` of physics) | `25.6 ms` |

The longest frames at `Ultra` are **not** garbage collections: `35.4 / 34.3 ms` in the default run (`36.4 / 35.2` with 16 MB, `35.4 / 34.6` with 4 MB: deterministic, at t = 27.9 s and 31.2 s of the window) are `ForestStreamer._Process` taking `14–19 ms` of main-thread time (`st_forest_ms` in the trace) with zero allocation. With probes on the forest steps the time is inside `StepRoadside` (the roadside-poplar job: `17.8` and `14.3 ms`; every other forest step stays under `2.1 ms`, the `WriteBulk` uploads under `2.1 ms`). The cause inside it is not isolated (candidates: the budget is checked every 16 candidates while each calls `HeightAt`, `IsRoadsideBlocked` and `IsInResidentForest`; the bulk upload copies the whole layer capacity, `MaxPoplarMid = 24,576` instances). It is the next main-thread stall to remove at `Ultra`; not changed here. Logs: `s11`, `s11c`.


*Shipping a knob.* `DOTNET_GCgen0size` is read from the environment only (the GC has no public config name for it). Adding `System.GC.Gen0Size` to the runtime config does not help: in this launch mode (`godot --path game`, how every measurement and the dev runs start) the project's `runtimeconfig.json` is not loaded at all (`AppContext.GetData("System.GC.Concurrent")` is `null` although the generated file says `true`; the csproj's `TieredCompilation=false` very likely does not apply either, not checked), and with the property added to the file the run equals the default (`s9`: 3 collections, pauses `5.3, 12.2, 22.6 ms`, gen0 `48 MB`, `gen0size.cfg` empty). An export does carry the file (`game/.godot/mono/temp/bin/ExportRelease/linux-x64/IronSkies.Game.runtimeconfig.json`: `System.GC.Concurrent: true`, `TieredCompilation: false`), so csproj settings reach exports, but the GC would still ignore a Gen0Size property there; an exported build was not run. What remains: a launch script that exports `DOTNET_GCgen0size=0x1000000` (a `tools/` script, a `.desktop` entry), or an in-process pacer (an induced `GC.Collect(0)` every N MB of `GC.GetTotalAllocatedBytes`, `Collect(1)` every few) which is a behaviour change for the owner to decide and is not built here.

*Verdict.* The acceptance line "no GC pause > 2 ms in a 120 s steady flight" is **not met**, and the reason is structural: a collection's pause is the copy of what is alive (`~0.8–1 ms per MB promoted`; the 120 s default run promoted `6, 12, 27, 23 MB` for `3.8, 10.7, 19.4, 18.9 ms`), and what is alive is `6–27 MB` of streaming pipeline (decoded cells waiting for their commit, `2.3 MB/s` of worker decode output). The best tested setting is **`DOTNET_GCgen0size=0x400000` (4 MB)**: collections every `2.7 s` instead of every `~30 s`, no pause above `4.4 ms` (median `1.7`), longest frame of the 120 s flight `15.2 ms` instead of `27.0 ms`; the price is more collections (45 against 4; total pause `86` against `53 ms` per 120 s, `0.07 %` of the time) and a gen2 that grows faster (`+41` against `+27 MB` in 2 min; no gen2 collection happened in either, a longer flight was not run). 16 MB is in between and still has a `15 ms` pause. `GCgen0MaxBudget` has no effect, and the setting needs an environment variable, which the game cannot set for itself after the runtime has started. Collections cannot be removed from the main thread's side; that needs the worker decode output pooled (`StructureCell.Decode` records, the per-cell `float[]` instance buffers, `ReadAllBytes`), a refactor of its own and the next step.

**Per-tick visual update (measured, not restructured).** `StepPhysicsTick` runs once per physics tick, `1.8` times per frame at High (`4–5` at Ultra), and its whole visual block runs each time; only the last run before a draw is seen. Per frame at High, London clear (`1.8` ticks): the tick `0.414 ms` (`0.23 ms` per tick), of which the simulation step loop `0.087`, `AircraftVisual.UpdateFrom` `0.073` (combat FX `0.009`, wheel FX `0.005`, engines `0.014`, exterior `0.023`, cockpit `0.018`), contrails + ground contact `0.082`, camera `0.029`, weather `0.023` (storm `0.13`), terrain/forest/structure/airfield/damage-FX/flak/OSM focus `0.015 + 0.010 + 0.003 + 0.002 + 0.001 + 0.002 + 0.001 = 0.034`, audio `0.006`, store visual `0.004`, render origin `0.001`; the remaining `~0.075 ms` is input, autopilot, weather sampling and obstacle prewarm before the loop. Allocation: `0.22 KB/frame` (terrain focus `0.11`, weather in storm). Everything after the sim step could run once per frame without changing any frame (`~0.28 ms` of which `(n−1)/n` is repeated: `~0.12 ms` at High, `~0.22 ms` at Ultra) provided the per-call side effects (contrail/smoke emission per `dt`, camera impulse, audio ramps) are made `dt`-independent first; the focus calls are the safest (`0.034 ms`, positions move `0.5 m` per tick). Not done: L1's render pose, L7 and L8 depend on the order.

**Not done.** The brief's 250 m/s traversal (the Spitfire cruises at `123 m/s` and `--traversal-test` starts at the theatre's west edge, not over a city); Sofia, Ultra and storm runs after the allocation fix (only London clear High was re-measured; storm `2.65–2.84 MB/s` before); `TieredPGO` and concurrent-GC A/B (no signal expected: the pauses are blocking ephemeral collections); exported-build verification of a shipped knob (see above).

Wiki delta proposal (`rendering-and-performance.md`, streaming rules): **Airfields are built in slices** (`Airfield.BuildSteps`: any new phase of an airfield build must `yield` between rows or phases, never a 20+ ms call); **buffers handed to `MeshSurfaceUpdate*Region` come from fixed-size pools and go through the `ReadOnlySpan` overloads**, and zero placeholders are one shared array; **GC cadence is set by the allocation of all threads, pause by what is alive** (~1 ms per MB promoted): count worker allocation (`GC.GetAllocatedBytesForCurrentThread` around each work item) before blaming the main thread; the P0 trace's `alloc_main_mb_s` alone cannot see it.

### L5 results (A/B Godot separate rendering thread, 2026-12-14)

Godot 4.7.2 supports `--render-thread separate` (`RenderingServerWrapMT`, project setting `rendering/driver/threads/thread_model=2`). A/B measured on `e7b25cb6` with `tools/pacing_bench.sh` (`PACING_ENGINE_ARGS="--render-thread separate"`, 3608×2030, default `auto` cap on VSync on, uncapped on VSync off):

| Scenario | Safe `p50 / p99 / max` (spike) `proc` ms | Separate `p50 / p99 / max` (spike) `proc` ms |
| --- | --- | --- |
| `spit-side-london-clear` High VSync off | `7.27 / 8.45 / 19.62` (`0.56`) `0.26` | `7.28 / 8.35 / 18.57` (`0.59`) `0.23` |
| `spit-side-london-clear` High VSync off 60 s | `7.04 / 8.02 / 24.05` (`0.56`) `0.25` | `7.17 / 8.24 / 18.28` (`0.60`) `0.23` |
| `spit-side-london-clear` High VSync on | `12.50 / 13.44 / 16.24` (`0.58`) `0.25` | `12.49 / 13.50 / 64.01` (`0.51`) `0.44` |
| `spit-side-london-clear` Ultra VSync off (r1 / r2) | `16.06 / 17.25 / 19.52` (`0.71`) `0.24` / `16.08 / 17.31 / 19.06` (`0.67`) `0.25` | `16.11 / 17.58 / 27.36` (`0.73`) `0.22` / `16.21 / 17.64 / 26.96` (`0.70`) `0.22` |
| `spit-side-london-clear` Ultra VSync on | `18.87 / 19.93 / 20.75` (`0.64`) `0.26` | `18.88 / 20.11 / 29.64` (`0.61`) `0.42` |
| `spit-side-london-storm` High VSync off | `9.00 / 10.41 / 27.59` (`0.79`) `0.35` | `8.98 / 10.56 / 27.91` (`0.99`) `0.35` |
| `spit-side-london-storm` High VSync on | `12.51 / 13.77 / 27.49` (`0.60`) `0.38` | `12.51 / 13.65 / 23.75` (`0.63`) `0.60` |
| `spit-side-london-storm` Ultra VSync off | `19.44 / 20.98 / 25.84` (`1.00`) `0.41` | `19.61 / 21.39 / 31.42` (`1.06`) `0.42` |
| `spit-side-london-storm` Ultra VSync on | `19.41 / 21.08 / 26.00` (`1.10`) `0.41` | `19.48 / 20.81 / 27.31` (`0.79`) **`17.50`** |
| `spit-chase-london-clear` Ultra VSync off | `14.32 / 15.51 / 16.72` (`0.71`) `0.24` | `14.60 / 15.95 / 25.17` (`0.72`) `0.21` |

**Safety & thread-sync findings (`l5-separate/*.log`):**
- Godot 4.7.2 prints: `WARNING: The separate rendering thread feature is experimental... set "rendering/driver/threads/thread_model" to 'Safe'.`
- `RenderingServer.ViewportGetMeasuredRenderTimeGpu/Cpu` (used every frame by `FrameClockGovernor` under `auto` cap, `PacingTrace`, `PerfTrace`, and `RearViewMirrorRig`) triggers `WARNING: Call to viewport_get_measured_render_time_* causing RenderingServer synchronizations on every frame`, stalling `_Process` up to `17.50 ms` on `spit-side-london-storm` Ultra VSync on (`0.41 → 17.50 ms`).
- `VolumetricCloudsCompositorEffect` cleanup from the main thread emits `ERROR: This function (finalize/free_rid) can only be called from the render thread` and leaks `RenderingDevice` RIDs at exit (texture/shader/pipeline/uniform-set/framebuffer allocations).
- Even with VSync off (no `FrameClockGovernor` GPU polling), `separate` worsened `p50`, `p99`, `spike`, and `max` (`+0.3–0.4 ms` p99, `+7.8 ms` max on clear Ultra, `64.0 ms` hitch on clear High VSync on, `2→8` Gen0 GCs on 60 s High).

**Verdict: REJECTED.** Keep the default `Safe` single-thread model in `game/project.godot`.

### Final matrix on the merged tree (INT, 2026-12-14 07:20, `a14e7ce1`)

`tools/pacing_bench.sh ~/.cache/iron-skies/0038-frame-pacing/final/matrix` after a reboot, default settings, 25 runs; P0 baseline in brackets. Spike = p95 − p50, motion = P0 judder RMS, ms.

| Scenario, VSync off | Preset | frame p50 | spike | motion | longest frame |
| --- | --- | --- | --- | --- | --- |
| Spitfire side, London clear | High | `7.40` (`7.46`) | `0.56` (`2.84`) | `0.34` (`1.73`) | `18.1` (`22.2`) |
| Spitfire side, London clear | Ultra | `16.28`, repeat `16.14` (`17.29`) | `0.75`, `0.72` (`3.62`) | `0.46` (`2.14`) | `19.9` (`30.9`) |
| Spitfire side, London storm | High | `9.12` (`9.33`) | `0.88` (`3.32`) | `0.57` (`2.36`) | `22.5` (`65.6`) |
| Spitfire side, London storm | Ultra | `19.62` (`24.73`) | `1.14` (`4.38`) | `0.66` (`3.01`) | `31.5` (`88.4`) |
| Spitfire side, Sofia clear | High | `5.19` (`5.18`) | `0.42` (`1.07`) | `0.48` (`1.81`) | `13.0` (`12.8`) |
| Spitfire side, Sofia clear | Ultra | `12.62` (`13.62`) | `0.70` (`1.56`) | `1.40` (`2.48`) | `25.8` (`30.4`) |
| Spitfire forward, London clear | High / Ultra | `7.48` / `16.64` | `0.68` / `0.86` (`2.77` / `3.72`) | `0.34` / `0.43` | `13.1` / `19.5` |
| Controls: no mirror, side | High / Ultra | `7.28` / `16.15` | `0.54` / `0.74` | `0.34` / `0.45` | |
| Controls: P-47 side; chase | Ultra | `15.50`; `14.53` | `0.77`; `0.76` | `0.48`; `0.48` | |
| Head tracking (60 Hz feed) | High / Ultra | `7.39` / `16.18` | `0.53` / `0.73` (`2.90` / `3.74`) | `0.36` / `0.43` | |

| Scenario, VSync on (no cap) | Preset | fps | on-screen cadence | off the common duration | game-clock rate |
| --- | --- | --- | --- | --- | --- |
| London clear | High | 135.9 | 1×82 % 2×18 % | `17.8 %` (`23 %`) | `0.9999` |
| London clear | Ultra | 61.9 | 2×42 % 3×58 % | `41.6 %` (`26 %`) | `1.0000` |
| London storm | High | 110.2 | 1×55 % 2×45 % | `45.1 %` (`52 %`) | `1.0000` |
| London storm | Ultra | 51.4 | 3×86 % 4×13 % | `14.3 %` (`32 %`) | `1.0000` |
| Sofia clear | High | 160.0 | 1×97 % | `2.6 %` (`5 %`) | `1.0003` |
| Sofia clear | Ultra | 79.7 | 2×95 % | `4.7 %` (`20 %`) | `1.0010` |

- **Spikes: met.** Spitfire sideways equals the mirror-less control (`0.56` vs `0.54` High, `0.75`/`0.72` vs `0.74` Ultra) and forward is within `0.14 ms` of it; no 15 Hz train in any run.
- **L6 confirmed:** no `[stream] OSM focus update` stall line in any of the 25 logs; storm longest frame `65.6 → 22.5 ms` (High), `88.4 → 31.5 ms` (Ultra).
- **Budget: not met by default over London.** Uncapped, London `Ultra` now runs 62 fps, between the 80 and 53 fps divisors, and mixes 2 and 3 refreshes (`41.6 %` off the common duration — worse than P0's `26 %` at 56 fps, because the frame rate moved closer to the midpoint). The cap (`auto`: `7.6 %` at 53 fps), the 4K `Ultra` rule or variable refresh are the cures; all three are owner decisions. Sofia `Ultra` (79.7 fps) and the `Ultra` storm (51.4 fps) happen to sit next to a divisor.
- **Open:** Sofia `Ultra` motion `1.40 ms` and clock `1.0010` (streaming stalls and a cadence held just under 80 fps); longest frames of `20–31 ms` remain (GC, the roadside-tree step).
- Audio: worker underrun skips `0` in 22 runs, `1–8` at start-up in three.

### Fullscreen with variable refresh (INT, 2026-12-14, owner at the monitor)

`PACING_DRM_PROBE=1 tools/pacing_bench.sh <out> --scenario <s> --quality <q> --vsync on --extra "--pacing-window-mode fullscreen"`, 3840×2160, no cap; logs in `~/.cache/iron-skies/0038-frame-pacing/final/fullscreen`. The CRTC reported `VRR_ENABLED=1` in 26 of 27–28 samples of every run, and **the owner confirmed the result looked fine on the monitor**. "Motion error" is the modelled on-screen judder RMS: with variable refresh each frame is shown for its own duration; the fixed-160 Hz column is the windowed model for the same trace.

| Scenario | Preset | fps | frame p50 / p95 ms | motion error, variable refresh | motion error, fixed 160 Hz | game clock |
| --- | --- | --- | --- | --- | --- | --- |
| London clear | High | 129.5 | `7.73 / 8.25` | `0.36` | `2.65` | `1.0000` |
| London clear | Ultra | 57.2 | `17.49 / 18.35` | `0.48` | `2.52` | `1.0000` |
| London clear | Ultra + `--uhd-ultra-budget` | 85.2 | `11.75 / 12.40` | `0.41` | `2.09` | `0.9999` |
| London storm | High | 104.4 | `9.54 / 10.49` | `0.61` | `3.12` | `1.0001` |
| London storm | Ultra | 47.1 | `21.26 / 22.54` | `0.60` | `3.01` | `0.9998` |

**Budget criterion: met by a named setting** — fullscreen (variable refresh), VSync on, no cap. It renders about 13 % more pixels than the owner's window (`Ultra` 62 → 57 fps clear, 51 → 47 fps storm). Windowed play still needs a cap (`auto`) or the 4K `Ultra` rule for an even cadence.

### Follow-ups (2026-12-14, `feature/0038-frame-pacing-followups`)

1. **Owner decisions & `PacingTrace` fixes (`19dd26ca`):** `DisplayPacingModel.DefaultFrameRateCap` changed to `FrameRateCapSetting.Auto` (near buildings kept in mirror; `--uhd-ultra-budget` kept off). `PacingTrace` updated so VSync-off runs disable auto-cap (`Engine.MaxFps = 0`), explicit `--pacing-cap` / `--pacing-max-fps` overrides `Auto`, and `FrameClockGovernor` reconfigures after window/VSync setup (`pacing_settings_bench.sh` uncapped modes pass `--pacing-cap off`).
2. **Roadside forest stall & terrain lock (`543cfe5d`):** `[roadside-upload]` isolated both `13–15 ms` `st_forest_ms` spikes in `ForestStreamer` to `ForestLayer.WriteBulk` calling `MultiMesh.SetInstanceTransform` (`count <= 512` branch) on `_poplarMid` (`cap = 24576`), triggering Godot `_multimesh_make_local -> RD::buffer_get_data` synchronous GPU readback (`12.23 / 14.98 ms`). Fixed by always using `Buffers[buffer].Buffer = _sharedBuffer`, capping large-layer uploads (`count > 512 || cap >= 16384`) to `1/frame`, offloading `StepRoadside` filtering to `Task.Run` against `StructureStreamer.RoadsideExclusionSnapshot`, and moving `TiledDetailTerrain.HeightAt` `ReadTileSamples` outside `_fullLock`. On 60 s London clear `Ultra`, `st_forest_ms` max dropped **`15.05 → 0.79 / 1.45 ms`**, `>1.5×` frames `0.1% → 0.0%`, judder `0.74 → 0.57–0.67 ms`.
3. **Worker decode buffer pooling (`a348b5af`):** Added `ArrayPool<byte>.Shared` zlib decompression in `StructureCell.Decode` (`ParseSpan`) plus pooled file/water masks in `StructureStreamer` and `WaterwayData`. Confirmed exported builds (`IronSkies.Game.runtimeconfig.json`) emit `System.GC.Concurrent=true` and `System.Runtime.TieredCompilation=false`. On 60 s London `Ultra`, total allocation dropped **`4.72 → 4.16 MB/s`** (`-12 %`), GCs `3/2 → 2/1` (`38.2/34.5 → 32.8 ms`), max frame `34.17–39.47 → 30.13 ms` (3 new `StructureCellTests`, 2,854/2,854 unit tests).
4. **Once-per-rendered-frame streamer focus (`e7b25cb6`):** Moved `_terrain` / `_forests` / `_structures` / `_waterways` / `_airfields` `SetFocus` out of physics ticks into `UpdateWorldStreamerFocus()` in `Main.cs` and `MultiplayerMain.cs` (`_Process`, once per rendered tick, synchronous modes unchanged). London clear `physics_ms` p50 `0.916 → 0.883 ms` (`Ultra`) and `0.479 → 0.461 ms` (`High`); `net_smoke_test.sh 7801` passed.
5. **London structure GPU breakdown & bridge fix (`ce89a70e`):** `tools/gpu_attribution.sh` (`base` vs `no-structures`, 3608×2030) measured London structures at **`+5.16 ms` `Ultra`** (`Depth +2.59`, `Opaque +1.64`, `Shadows +0.89`; draw calls `1228` vs `564`) and **`+2.81 ms` `High`** (`Depth +0.92`, `Opaque +1.28`, `Shadows +0.67`). Hide-node buckets (`16.03 ms` `Ultra`): `Bridges -2.13 ms`, `Roof* -1.13 ms`, `Blocks_Q* -1.03 ms`, `Network_Q -0.40 ms`, `Extruded -0.17 ms`, `Landmark_ -0.03 ms`. Fixed a bug in `StructureStreamer.cs` where `"Bridges"` passed `shadows: true` despite `UpdateShadows()` intending no bridge shadows (`Shadows` pass `1.07 → 0.34 ms` `Ultra` / `0.77 → 0.26 ms` `High`, drawn primitives `12.1M → 6.43M`), and partitioned 8 km block `Bridges` into 2×2 `BridgeQuadrants`. Vertex sRGB linearization in `network_common.gdshaderinc` measured `+0.06 ms` `Ultra` / `-0.02 ms` `High` and was reverted. Net gain: `gpu50` **`16.03 → 15.10 ms` (`Ultra`, `-0.93 ms`)** and **`7.14 → 6.51 ms` (`High`, `-0.63 ms`)**, visual PSNR **`63.05 dB` min / `63.11 dB` mean**.

#### Final verification matrix (`ce89a70e`, `pacing_bench.sh --no-repeat`, `3608×2030`)

Logs in `/home/pavel/.cache/iron-skies/0038-followups/final`. `Auto` cap applies to windowed VSync on (`High` storm `4.4 %`, clear/Sofia/fwd `2.5–7.1 %` off modal duration, `Ultra` clear `5.0–5.8 %` at `53 fps`); `st_forest_ms` max `0.51–0.68 ms` across all 16 runs, `>1.5×` frames `0.0–0.1 %`.

| Scenario | Preset | VSync off `p50` / `gpu50` / `max` ms (`>1.5×`) | VSync on (`auto`) `p50` / `gpu50` ms (`disp≠` %) |
| --- | --- | --- | --- |
| Spitfire side, London clear | High | `6.69` / `6.45` / `20.18` (`0.0 %`) | `6.69` / `6.45` (`7.1 %`) |
| Spitfire side, London clear | Ultra | `15.41` / `15.03` / `17.37` (`0.0 %`) | `18.88` / `15.48` (`5.0 %`) |
| Spitfire side, London storm | High | `8.41` / `8.14` / `24.29` (`0.1 %`) | `12.51` / `10.15` (`4.4 %`) |
| Spitfire side, London storm | Ultra | `18.70` / `18.43` / `30.69` (`0.1 %`) | `18.76` / `18.40` (`8.1 %`) |
| Spitfire side, Sofia clear | High | `5.08` / `4.88` / `20.17` (`0.0 %`) | `6.26` / `4.96` (`2.5 %`) |
| Spitfire side, Sofia clear | Ultra | `12.39` / `12.21` / `32.60` (`0.0 %`) | `18.87` / `15.52` (`5.2 %`) |
| Spitfire forward, London clear | High | `6.98` / `6.71` / `20.65` (`0.0 %`) | `12.50` / `9.85` (`2.9 %`) |
| Spitfire forward, London clear | Ultra | `16.06` / `15.64` / `18.29` (`0.0 %`) | `18.88` / `15.72` (`5.8 %`) |

#### `DOTNET_GCgen0size=0x400000` verification & launch wrappers (`feature/0038-gc-launch-wrappers`)

Read-only A/B traces on `73cf3e09` (Spitfire side, London clear, `3608×2030`, logs in `/home/pavel/.cache/iron-skies/0038-followups/gc-verify`):

- **120 s VSync-off A/B:** `High` `gc0/1/2` `3/3/0 → 41/10/0`, max GC pause **`20.85 → 5.46 ms`**, `>10 ms` pauses `3 → 0`, max frame **`25.64 → 11.14 ms`** (`total pause 53.26 → 87.91 ms`); `Ultra` `3/3/0 → 40/11/0`, max GC pause **`20.15 → 7.49 ms`**, `>10 ms` pauses `3 → 0`, max frame **`34.91 → 22.91 ms`**.
- **60 s `Ultra` VSync-on A/B:** `2/2/0 → 24/6/0`, max GC pause **`19.25 → 4.88 ms`**, `>10 ms` pauses `2 → 0`, judder `0.52 → 0.41 ms`.
- **240 s `High` soak (`0x400000`):** `69/17/0` (`42,702` frames), **`0` Gen2 collections**, max GC pause `5.93 ms` (`12.05 ms` max frame).
- **Shipped wrappers:** `tools/launch.sh` (Linux dev), `tools/launch.cmd` (Windows dev), `tools/launchers/iron-skies.sh` / `iron-skies.cmd` / `iron-skies-server.sh` (shipped via `tools/export_builds.sh`), and `ENV DOTNET_GCgen0size=0x400000` in `Dockerfile`, all respecting any caller-supplied `DOTNET_GCgen0size`.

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
| **L2** `0038-l2-cockpit-spikes` | Remove the 15 Hz rear-view-mirror spike (no re-render while off screen, cheap pass when visible), move `SpitfireSoundscapeSynth` off the frame, check the other hero cockpits | Opus | P0 | [x] |
| **L3** `0038-l3-gpu-budget` | Attribute `Ultra`/`High` GPU cost at 4K per feature; propose and implement a 4K rule for `Ultra` and storm-weather savings with measured image impact | Sonnet | P0 | [x] |
| **L4** `0038-l4-pacing-settings` | VSync mode and frame-rate cap settings (launcher + in-game, five locales); measure caps at refresh divisors and fullscreen/VRR; recommended default for high-refresh displays | Sonnet | P0 | [x] |
| **L5** `0038-l5-render-thread` | A/B Godot's separate rendering thread; adopt only if clean | Sonnet | P0 | [x] |
| **L6** `0038-l6-gc` | Allocation audit over cities (`2.28 MB/s` over London), Gen0 budget A/B, the `55–60 ms` OSM focus stall | Sonnet | P0 | [x] |
| **L7** `0038-l7-head-tracking` | Measure view judder with a synthetic 30/60/120 Hz OpenTrack feed; fix filtering if it shows | Sonnet | P0 | [x] |
| **L8** `0038-l8-frame-clock` | Frame-clock policy (Godot's delta smoothing runs the game clock `1.0–1.3 %` fast off a held cadence), `auto` frame-rate cap at the largest refresh divisor the GPU holds, exact non-integer divisors | Opus | L1, L4 | [x] |
| **INT** | Orchestrator: merge lanes, re-run the full matrix, full gate, report | Fable | all | [x] |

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

Merged to `main` on 2026-12-14 and follow-ups closed (non-blocking future GPU headroom noted):

1. **Done (2026-12-14):** Owner decisions applied (`frame_rate_cap = auto`, near buildings kept in mirror, `--uhd-ultra-budget` off); L5 evaluated and **rejected**; `ForestStreamer` roadside stall & `TiledDetailTerrain` lock fixed (`st_forest_ms` `15.05 → 0.51–1.45 ms`); `StructureCell.Decode`/`WaterwayData` scratch & zlib buffers pooled (`4.72 → 4.16 MB/s`); exported `.runtimeconfig.json` confirmed; world-streamer `SetFocus` moved to once per rendered frame; `Bridges` shadows disabled and 8 km `BridgeQuadrants` added (`Ultra gpu50` `16.03 → 15.10 ms`); `DOTNET_GCgen0size=0x400000` verified (`>10 ms` pauses `3 → 0`, `0` Gen2 in 240 s) and shipped in Linux/Windows/server/Docker launch wrappers.
2. **Future GPU headroom (non-blocking):** Remaining London building GPU cost (`Bridges` no-shadow depth/opaque `~1.2 ms`, instanced `Roof*` `-1.13 ms`, baked `Blocks_Q*` `-1.03 ms`) plus moving per-lane result tables out of this spec into `docs/architecture/rendering.md`.

## Changelog

- 2026-12-13 — `feature/0038-frame-pacing` — Spec opened with the owner-configuration baseline and the `--no-cockpit-mirror` diagnostic.
- 2026-12-13 — `feature/0038-frame-pacing` — P0: `--pacing-trace`, `tools/pacing_bench.sh`, `tools/pacing_report.py`, `tools/opentrack_feed.py`; full baseline matrix and H2 bisect replace the first-pass table (Sofia had crashed at spawn; the unexplained `~3.3 ms` did not reproduce).
- 2026-12-13 — `feature/0038-frame-pacing` — P0 reviewed by the orchestrator (three scenarios re-measured); acceptance amended: spike criterion relative to the mirror-less control, budget criterion on the modelled on-screen cadence.
- 2026-12-14 — `feature/0038-l1-interpolation` — L1: render-time poses (`RenderPoseTrack`, `--pose-mode`, default `extrapolate`, physics jitter fix `0`) for aircraft, cameras, tracers and stores in SP and MP; `refresh_judder` in `pacing_report.py`; delta-smoothing clock finding and `--frame-delta-smoothing` diagnostic.
- 2026-12-14 — `feature/0038-frame-pacing` — L1 merged after the orchestrator's re-run (held refresh: `latest` 2.083 ms, `interpolate` 0.044 ms, `extrapolate` 0.005 ms); motion criterion amended to the held-refresh metric.
- 2026-12-14 — `feature/0038-l4-pacing-settings` — L4: VSync mode and Frame-rate limit settings (launcher + in-game, five locales, defaults unchanged), `--pacing-cap` / `--pacing-window-mode`, `tools/pacing_settings_bench.sh`, `pacing_modes_table.py`, read-only `drm_vrr_probe.py`; measured caps at refresh divisors, adaptive/mailbox and fullscreen/VRR; recommendation left to the owner.
- 2026-12-14 — `feature/0038-frame-pacing` — L4 merged after the orchestrator's re-run on top of L1 (London `Ultra` windowed VSync on: off-modal `28.0 %` uncapped, `7.7 %` with `third_refresh`; fullscreen `VRR_ENABLED=1`); lane L8 (frame clock, automatic cap) added.
- 2026-12-14 — `feature/0038-l3-gpu-budget` — L3: GPU attribution of `Ultra`/`High` at 3608×2030 per feature (`tools/gpu_attribution.sh`, `--gpu-sweep`, per-pass profile), storm cost explained (cloud ray count), `Ultra` SSAO at half resolution and cloud checkerboard 2 shipped as measured-invisible (`-0.9 ms` clear, `-4.4 ms` storm), 4K rule for `Ultra` behind `--uhd-ultra-budget` (`ao-off` `10.7 / 14.2 ms`, `keep-ao` `12.2 / 14.3 ms`) for the owner to decide.
- 2026-12-14 — `feature/0038-l8-frame-clock` — L8: frame-clock policy (`FrameClockGovernor`/`FrameClockPolicy`: Godot delta smoothing only on a held whole-fps cadence, drift guard; owner's case clock `1.0069 → 0.9999`, held refresh `0.002 ms`), `auto` Frame-rate limit (`AutoFrameCapModel`, default `off`), trace columns `engine_ms`/`smoothing`/`cap_fps`, `tools/frame_clock_table.py`; exact divisors measured as not worth building.
- 2026-12-14 — `feature/0038-l7-head-tracking` — L7: head-tracking packets sampled at render time (`HeadTrackingSampleRing`, interpolating `HeadTrackingModel`, `--head-tracking-sampling latest|interpolate`, default `interpolate`); `pacing_report.py` head-sweep metrics, jittered 6-DOF `opentrack_feed.py`, `tools/head_tracking_bench.sh`.
- 2026-12-14 — `feature/0038-frame-pacing` — L3, L7 and L8 merged after the orchestrator's re-runs on the merged tree (3608×2030, London `Ultra`): GPU p50 clear `15.97 ms` (P0 `16.76`), storm `19.52` (P0 `23.78`), `--uhd-ultra-budget` `10.72`; game-clock rate VSync on `0.9999` (forced smoothing `1.0035`); `auto` cap picks 53 fps, off-modal `34.2 → 7.6 %`; head tracking at 250 Hz step error `31.8 → 9.8 %`, lag `2.8 → 4.8 ms`. Merged tree: build 0 warnings, 2,847 unit tests, 709 Python tests.
- 2026-12-14 — `feature/0038-l2-cockpit-spikes` — L2: mirror re-rendered only while on screen and through a cheap pass (lite environment, unshadowed sun copy, no merged city blocks after review; `3.2 → 0.6 ms` GPU per re-render on `Ultra`, `0.2 ms` without any structures — owner decision), soundscape synthesis on a worker thread (`_Process` p50 `0.93 → 0.21 ms` `Ultra`); results under L2 results.
- 2026-12-14 — `feature/0038-l6-gc` — L6: the `55–60 ms` "OSM focus" stall is synchronous airfield construction (`Airfield.Build`, `25–55 ms`, clear weather too); airfields now build in `1.5 ms` slices (`Airfield.BuildSteps`, `AirfieldStreamer._Process`); structure-streamer surface/upload buffers recycled (commit-step allocation `8.01 → 0.04 KB/frame`, main thread `2.3 → 0.8 MB/s` over the first 25 s of London); allocation and GC audit with worker-thread attribution, `DOTNET_GCgen0size=0x400000` measured (longest frame of a 120 s flight `27.0 → 15.2 ms`, needs an environment variable, not shipped); `Ultra` roadside-forest stall (`14–18 ms`) found, not fixed.
- 2026-12-14 — `feature/0038-frame-pacing` — L2 and L6 merged (orchestrator re-run of L2: sideways spike `High` `0.49 ms`, `Ultra` `1.26 ms`, 0 mirror renders; forward `Ultra` `0.89` against `0.70` without the mirror). Full gate on the merged tree: 12/12. Final matrix stopped after 2 runs for a reboot (`High` spike `0.52`, `Ultra` `1.11 ms`); handover written.
- 2026-12-14 — `feature/0038-frame-pacing` — Final 25-run matrix on the merged tree: spike `0.4–1.1 ms` in every scenario (P0 `1.1–4.4`), motion `0.34–0.66 ms` over London, no airfield stall, game clock `0.9999–1.0010`; uncapped on-screen cadence over London still mixed (owner decisions).
- 2026-12-14 — `main` — Fullscreen runs: variable refresh engaged, motion error `0.36–0.61 ms` against `2.1–3.1 ms` on a fixed refresh; owner confirmed on the monitor and approved the merge. INT ticked; merged to `main`.
- 2026-12-14 — `feature/0038-frame-pacing-followups` — Owner decisions applied: `display/frame_rate_cap` default changed to `auto` (mirror near-buildings and `--uhd-ultra-budget` off confirmed); `PacingTrace` updated so VSync-off runs stay uncapped and explicit caps override `auto`.
- 2026-12-14 — `feature/0038-frame-pacing-followups` — L5 evaluated (`--render-thread separate` vs `safe`, 11 runs each): **rejected** (`p50`/`p99`/max worse, `64.0 ms` hitch on High VSync on, `17.50 ms` `_Process` sync stall with `FrameClockGovernor` GPU queries, `free_rid` render-thread errors & RD RID leaks in `VolumetricCloudsCompositorEffect`). `game/project.godot` kept on `Safe`.
- 2026-12-14 — `feature/0038-frame-pacing-followups` — Fixed `ForestLayer.WriteBulk` `SetInstanceTransform` GPU readback stall (`st_forest_ms` max `15.05 → 0.51–1.45 ms`), offloaded `StepRoadside`, pooled `StructureCell.Decode`/`WaterwayData` buffers (`4.72 → 4.16 MB/s`), moved `SetFocus` to once per rendered frame (`physics_ms` `0.916 → 0.883 ms` Ultra), fixed `Bridges` shadows bug and added 8 km `BridgeQuadrants` (`Ultra` London `gpu50` `16.03 → 15.10 ms`, PSNR `63.1 dB`), and verified final 16-run matrix (`0.0–0.1 % >1.5×`).
- 2026-12-14 — `feature/0038-gc-launch-wrappers` — Verified `DOTNET_GCgen0size=0x400000` (`>10 ms` GC pauses `3 → 0`, `max` `25.64 → 11.14 ms` High / `34.91 → 22.91 ms` Ultra over 120 s, `0` Gen2 over 240 s) and shipped Linux/Windows/server/Docker wrappers (`tools/launch.sh`, `tools/launch.cmd`, `tools/launchers/iron-skies*`, `tools/export_builds.sh`, `Dockerfile`).
