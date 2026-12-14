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
| **L4** `0038-l4-pacing-settings` | VSync mode and frame-rate cap settings (launcher + in-game, five locales); measure caps at refresh divisors and fullscreen/VRR; recommended default for high-refresh displays | Sonnet | P0 | [ ] |
| **L5** `0038-l5-render-thread` | A/B Godot's separate rendering thread; adopt only if clean | Sonnet | P0 | [ ] |
| **L6** `0038-l6-gc` | Allocation audit over cities (`2.28 MB/s` over London), Gen0 budget A/B, the `55–60 ms` OSM focus stall | Sonnet | P0 | [ ] |
| **L7** `0038-l7-head-tracking` | Measure view judder with a synthetic 30/60/120 Hz OpenTrack feed; fix filtering if it shows | Sonnet | P0 | [ ] |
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

1. L1 merged; L2–L4 and L7 running; then L5, L6 as lanes finish; review each (re-measure, read diff, gates).
1a. Frame clock: Godot's delta smoothing runs the game clock `1.0–1.3 %` fast when VSync is on and frames are not refresh multiples (L1 finding 3) — decide the policy once L4's cap/fullscreen numbers are in.
2. Owner check, cannot be measured from the game: whether the monitor switches to variable refresh in fullscreen (`Vrr: Automatic` applies to fullscreen windows only; the owner plays windowed), and whether closing the desktop system monitor removes the 1 Hz `+4 ms` frame.
3. INT: merged matrix, full gate, results table here, wiki delta in `rendering-and-performance.md`.

## Changelog

- 2026-12-13 — `feature/0038-frame-pacing` — Spec opened with the owner-configuration baseline and the `--no-cockpit-mirror` diagnostic.
- 2026-12-13 — `feature/0038-frame-pacing` — P0: `--pacing-trace`, `tools/pacing_bench.sh`, `tools/pacing_report.py`, `tools/opentrack_feed.py`; full baseline matrix and H2 bisect replace the first-pass table (Sofia had crashed at spawn; the unexplained `~3.3 ms` did not reproduce).
- 2026-12-13 — `feature/0038-frame-pacing` — P0 reviewed by the orchestrator (three scenarios re-measured); acceptance amended: spike criterion relative to the mirror-less control, budget criterion on the modelled on-screen cadence.
- 2026-12-14 — `feature/0038-l1-interpolation` — L1: render-time poses (`RenderPoseTrack`, `--pose-mode`, default `extrapolate`, physics jitter fix `0`) for aircraft, cameras, tracers and stores in SP and MP; `refresh_judder` in `pacing_report.py`; delta-smoothing clock finding and `--frame-delta-smoothing` diagnostic.
- 2026-12-14 — `feature/0038-frame-pacing` — L1 merged after the orchestrator's re-run (held refresh: `latest` 2.083 ms, `interpolate` 0.044 ms, `extrapolate` 0.005 ms); motion criterion amended to the held-refresh metric.
