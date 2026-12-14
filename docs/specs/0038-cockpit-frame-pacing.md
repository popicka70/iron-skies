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
| **L1** `0038-l1-interpolation` | Render-pose interpolation between physics ticks (SP and MP local aircraft, camera, cockpit) | Opus | P0 | [ ] |
| **L2** `0038-l2-cockpit-spikes` | Remove the 15 Hz rear-view-mirror spike (no re-render while off screen, cheap pass when visible), move `SpitfireSoundscapeSynth` off the frame, check the other hero cockpits | Opus | P0 | [x] |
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
- **Motion:** judder RMS (`shown_ms` − `frame_ms`) ≤ `0.3 ms` (today `1.3–3.0 ms`).
- **Budget:** *amended after P0* — VSync on is only a rate cap in the owner's windowed session, so the CPU-side "±1 refresh" share cannot fail. Criterion: in the modelled on-screen cadence each scenario shows ≥ `95 %` of frames for the same number of refreshes, or the report names the setting that restores it (cap at a refresh divisor, fullscreen with variable refresh, or a lower preset).
- `tools/run_gates.sh` full gate green; takeoff goldens and replay hashes unchanged.

## Risks and decisions

- **Merging to `main` waits for the owner.** Interpolation and pacing change how flight feels; the integration branch is pushed for a morning test.
- **Interpolation adds up to one tick (`4.17 ms`) of visual latency.** Accepted trade for even motion; extrapolation is the alternative if the owner feels the delay.
- **`Ultra` at 4K cannot reach 160 Hz on this GPU.** The fix is an explicit budget rule or cap, not a hidden downgrade.
- **Evidence is from one AMD/RADV machine.**

## Remaining work

1. L1–L4 running (wave 1); then L5–L7 as lanes finish; review each (re-measure, read diff, gates).
2. Owner check, cannot be measured from the game: whether the monitor switches to variable refresh in fullscreen (`Vrr: Automatic` applies to fullscreen windows only; the owner plays windowed), and whether closing the desktop system monitor removes the 1 Hz `+4 ms` frame.
3. INT: merged matrix, full gate, results table here, wiki delta in `rendering-and-performance.md`.

## Changelog

- 2026-12-13 — `feature/0038-frame-pacing` — Spec opened with the owner-configuration baseline and the `--no-cockpit-mirror` diagnostic.
- 2026-12-13 — `feature/0038-frame-pacing` — P0: `--pacing-trace`, `tools/pacing_bench.sh`, `tools/pacing_report.py`, `tools/opentrack_feed.py`; full baseline matrix and H2 bisect replace the first-pass table (Sofia had crashed at spawn; the unexplained `~3.3 ms` did not reproduce).
- 2026-12-13 — `feature/0038-frame-pacing` — P0 reviewed by the orchestrator (three scenarios re-measured); acceptance amended: spike criterion relative to the mirror-less control, budget criterion on the modelled on-screen cadence.
- 2026-12-14 — `feature/0038-l2-cockpit-spikes` — L2: mirror re-rendered only while on screen and through a cheap pass (lite environment, unshadowed sun copy, no merged city blocks after review; `3.2 → 0.6 ms` GPU per re-render on `Ultra`, `0.2 ms` without any structures — owner decision), soundscape synthesis on a worker thread (`_Process` p50 `0.93 → 0.21 ms` `Ultra`); results under L2 results.
