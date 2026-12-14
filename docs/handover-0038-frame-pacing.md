# Handover — spec 0038 cockpit frame pacing (written 2026-12-14 06:30 CET, updated after the merge)

A snapshot for whoever continues after the reboot (the same orchestrator in a new session, or another model). The specification with every table is [`specs/0038-cockpit-frame-pacing.md`](specs/0038-cockpit-frame-pacing.md); standing orchestration rules are in [`agent-orchestration.md`](agent-orchestration.md). This file is the state at the reboot, what each experiment showed, and what is left. Delete it once section 6 is done. **Update 2026-12-14 08:15:** the final matrix and the fullscreen runs are in the spec, the owner approved, and the branch is merged to `main`; sections 5 (open decisions) and 6 (items 2–7) remain current.

## 1. State at the reboot

- **Merged to `main` on 2026-12-14 (`998398e6`)** after the final 25-run matrix, the fullscreen runs and the owner's approval. Nothing is running.
- The merge holds the harness and seven lanes: P0, L1, L2, L3, L4, L6, L7, L8. The integration branch `feature/0038-frame-pacing`, its worktree and all lane worktrees and branches were removed after the merge (local and remote).
- **Full gate on the merged lanes: `GATE PASSED — 12 check(s)`** (2026-12-14 06:15; 2,851 unit tests, 709 Python tests, take-off goldens, destruction hash `77E3D1D587FD8C2A`, deterministic gunner, net smoke). After the merge to `main` only the build and the unit tests were re-run (docs-only commits in between).
- The game assembly in the main checkout is built from the merged tree.
- Lane L5 (separate rendering thread) was **evaluated and rejected** (worse p99/max, `RenderingServer` sync stalls with GPU render-time queries, RD RID leaks at exit). Keep `Safe`.
- The 14 GB of anti-aliasing frame dumps from spec 0037 were deleted; spec 0038 traces and logs remain under `~/.cache/iron-skies/0038-*`.

## 2. The problem and how it was measured

The owner sees stutter from the cockpit when looking sideways, worse over cities and in heavy weather. The owner's real configuration had never been benchmarked: `Ultra`, a near-4K window (renders 3608×2030) on a 160 Hz display, Spitfire Mk IX cockpit, OpenTrack head tracking at 250 packets per second.

Lane P0 built the measuring tool: `--pacing-trace` (one CSV row per frame), `tools/pacing_bench.sh` (scenario matrix) and `tools/pacing_report.py`. Three numbers are used throughout:

- **Spike** — frame time p95 minus p50, with VSync off.
- **Motion error** — how far the drawn aircraft pose advances per frame against how long the frame lasts.
- **On-screen cadence** — for how many display refreshes each frame stays on screen (modelled from frame timestamps; Godot exposes no present timing).

Noise floor of the harness: spike ±0.2 %, frame p50 ±0.1 %, trace overhead +0.04 %.

## 3. Experiments and conclusions

| Lane | Question | Conclusion | Status |
| --- | --- | --- | --- |
| P0 | What does the stutter consist of? | Four separate causes, below. The "unidentified 3.3 ms" of the first pass was outside load and did not reproduce | merged, re-measured |
| L1 | Is motion uneven because the picture is drawn at whole 240 Hz ticks? | Yes. Drawing at render time removes it | merged, re-measured |
| L2 | What causes the periodic spike in the Spitfire cockpit? | The rear-view mirror, all of it | merged, re-measured |
| L3 | Where does the `Ultra` GPU time go at 4K? | SSAO + SSIL, city buildings, MSAA 4×, storm clouds | merged, re-measured |
| L4 | What do VSync modes, frame caps and fullscreen do? | Windowed VSync only caps the rate; a cap at a refresh divisor evens the cadence | merged, re-measured |
| L6 | What are the long single frames? | Airfields built in one go; garbage collection | merged on the lane's numbers and gate; orchestrator re-run not done |
| L7 | Does head tracking add view judder? | Yes; fixed by sampling the packet stream at render time | merged, re-measured |
| L8 | Why does the game clock run fast with VSync on? | Godot's frame-time smoothing; now switched by a policy | merged, re-measured |
| L5 | Does a separate rendering thread help? | No — worse p99/max, `ViewportGetMeasuredRenderTime` sync stalls (`17.5 ms`), RD RID exit leaks; rejected | tested, rejected |

### 3.1 Cause 1 — the rear-view mirror (L2)

- The Spitfire mirror re-rendered the whole world 15 times a second, **also when it was off screen** — the owner's sideways view. Each update cost 3.2 ms of GPU and delayed a frame by about 2.5 ms.
- Now it does not render while its glass is outside the view (0 renders looking sideways). When visible it draws a lighter pass: 0.62 ms per update.
- Orchestrator re-run, London clear, sideways, spike with mirror / without: `High` 0.49 / 0.61 ms, `Ultra` 1.26 / 0.86 ms (start of the night: 2.84 and 3.62 ms). Forward on `Ultra`: 0.89 / 0.70 ms.
- The cockpit sound synthesis moved to a worker thread: main-thread time per frame on `Ultra` 0.93 → 0.21 ms. No audio skips in flight on either path.
- The other hero cockpits (Bf 109 K-4, P-51D, Fw 190 D-9, Mosquito) have no such spike.

### 3.2 Cause 2 — motion drawn at whole physics ticks (L1)

- The simulation steps at 240 Hz and the picture was drawn at the latest whole tick, so the world advanced by 1 or 2 ticks per frame at 160 fps, or 4 or 5 on `Ultra`.
- Aircraft, cameras, tracers and stores are now drawn at render time. Default mode is extrapolation (no added latency); interpolation is available by flag.
- Orchestrator re-run at a held 160 fps: drawn motion per frame was off the refresh period by **2.083 ms before, 0.005 ms after**.
- The simulation is untouched: take-off goldens and replay hashes are unchanged, headless runs keep the old path.

### 3.3 Cause 3 — the GPU is far over the refresh budget on `Ultra` (L3, L4, L8)

- `Ultra` over London needs 16.8 ms of GPU per frame in clear weather and 23.8 ms in the storm, against 6.25 ms per refresh.
- Windowed on KWin/Wayland, VSync on is only a 160 fps cap. At about 56 fps each frame stays on screen for 2, 3 or 4 refreshes in a mix (21 / 72 / 7 %).
- **Attribution (L3), `Ultra` clear:** SSAO + SSIL together 6.1 ms, city buildings 5.1 ms, MSAA 4× 4.0 ms; storm clouds 6.0 ms.
- **Shipped, no visible difference in the crops:** half-resolution SSAO and a checkerboarded cloud march. Orchestrator re-run: clear 16.76 → 15.97 ms, storm 23.78 → 19.52 ms.
- **Proposed, behind `--uhd-ultra-budget` (off):** a 4K rule for `Ultra`. Without SSAO and SSIL: 10.72 ms clear (orchestrator), 14.2 ms storm (lane).
- **Frame caps (L4):** a cap at a refresh divisor the GPU can hold makes the cadence uniform — `Ultra` at 53 fps: 92 % of frames on screen for exactly 3 refreshes. A cap the GPU cannot hold does nothing. Nothing helps the `Ultra` storm at 39 fps.
- **`auto` cap (L8):** picks the largest divisor currently held. Orchestrator re-run on `Ultra`: frames off the common on-screen duration 34.2 % → 7.6 %, at 53 fps instead of 58.
- **Fullscreen:** the compositor switches the output to variable refresh (`VRR_ENABLED=1` read from the driver). It costs about 7 % frame rate because it renders the full 3840×2160.
- **Game clock (L8):** with VSync on and frames that are not refresh multiples, Godot's smoothing ran the game clock up to 0.7 % fast (orchestrator re-run: 1.0035). A policy now switches smoothing on only while a cadence is held: 0.9999.

### 3.4 Cause 4 — long single frames (L6)

- The "55–60 ms OSM focus stall" was an airfield being built in one piece whenever one came within 28 km, in clear weather too. Airfields now build in 1.5 ms slices. Lane numbers: longest frame 67.7 → 23.7 ms.
- Main-thread allocation over London fell from 2.26 to 0.75 MB/s.
- Garbage collection still pushes 2–3 frames per minute out by 4–21 ms on `High`. The allocation now comes from worker threads in the streaming decoders.

### 3.5 Head tracking (L7)

- The game used the newest OpenTrack packet each frame, with no filtering.
- The view is now interpolated along the packet timeline at render time. Orchestrator re-run at 250 Hz: view-step error 31.8 % → 9.8 % of the ideal step, lag 2.8 → 4.8 ms. At 60 Hz: 120.8 % → 9.4 %, lag 9.1 → 17.5 ms.

### 3.6 Start and end of the night, owner's configuration

Spitfire cockpit sideways over London, clear, VSync off, 3608×2030. "After" is the final merged tree (the two runs of the stopped final matrix).

| Preset | | Frame p50 / p95 ms | Spike ms | Motion error ms | fps |
| --- | --- | --- | --- | --- | --- |
| `High` | before | 7.46 / 10.29 | 2.84 | 1.73 | 130 |
| `High` | after | 7.37 / 7.89 | 0.52 | 0.34 | 136 |
| `Ultra` | before | 17.29 / 20.91 | 3.62 | 2.14 | 56 |
| `Ultra` | after | 16.04 / 17.15 | 1.11 | 0.45 | 62 |

## 4. Acceptance status

| Criterion (spec, as amended) | Status |
| --- | --- |
| Spike equal to the mirror-less control, no periodic train | Met looking sideways. Looking forward the mirror leaves +0.2 ms on the spike (orchestrator) to +1.1 ms (lane, storm `Ultra`) because the default keeps the near city in the mirror |
| Motion matches a held refresh to ≤ 0.1 ms | Met: 0.005 ms |
| ≥ 95 % of frames on one on-screen duration, or a named setting | Not met by default. Best measured: 92 % with a divisor cap. The `Ultra` storm has no setting that fixes it short of the 4K budget rule or variable refresh |
| Full gate green, goldens unchanged | Met on the final tree |

Three acceptance numbers were amended during the night, each with its reason in the spec: the spike target became relative to the mirror-less control, the motion target moved to the held-refresh metric, and the budget target moved to the modelled on-screen cadence.

## 5. Decisions for the owner

1. ~~Merge to `main`~~ — done 2026-12-14.
2. ~~**City in the mirror.**~~ **Decided 2026-12-14:** keep current default (near buildings only, `0.62 ms` per update; no buildings above about 1.4 km over ground).
3. ~~**4K rule for `Ultra`** (`--uhd-ultra-budget`)~~ **Decided 2026-12-14:** keep off by default.
4. ~~**Frame-rate limit default:**~~ **Decided 2026-12-14:** changed from `off` to `auto` (`DisplayPacingModel.DefaultFrameRateCap = FrameRateCapSetting.Auto`).
5. ~~Fullscreen with variable refresh~~ — the owner checked it on the monitor on 2026-12-14 and found it fine; it is the recorded cure for the uneven cadence.
6. **Pose mode:** extrapolation (default) or interpolation (`--pose-mode interpolate`, up to 4 ms of visual latency, never draws a state the simulation did not produce).
7. **Head-tracking sampling:** interpolated (default, +2 ms at 250 Hz) or newest packet (`--head-tracking-sampling latest`).
8. ~~**GC tuning:**~~ **Decided & shipped 2026-12-14:** `DOTNET_GCgen0size=0x400000` verified on current `main` (`25.64 → 11.14 ms` max `High`, `34.91 → 22.91 ms` max `Ultra`, `0` pauses `>10 ms`, `0` Gen2 over 240 s) and shipped via Linux/Windows launch wrappers (`tools/launch.sh`, `tools/launch.cmd`, `tools/launchers/iron-skies.*`, `Dockerfile`).
9. **The two shipped `Ultra` savings** can be vetoed: `--ssao-full`, `--cloud-checker 1`.

## 6. Follow-up status (updated 2026-12-14)

1. ~~**Final pacing matrix:**~~ **done 2026-12-14** (`0038-followups/final` on `ce89a70e`: London clear `Ultra` `p50=15.41 / gpu50=15.03 / max=17.37 ms`, `High` `6.69 / 6.45 / 20.18 ms`, `st_forest_ms` max `0.51–0.68 ms`, `>1.5×` `0.0–0.1 %`, `auto` cap `disp≠` `2.5–7.1 %` on clear/High storm).
2. ~~**Lane L5:**~~ **done & rejected 2026-12-14** (see spec `L5 results`; keep `Safe`).
3. ~~**Open stall on `Ultra`:**~~ **fixed 2026-12-14 (`543cfe5d`)** — `ForestLayer.WriteBulk` `SetInstanceTransform` (`count <= 512`) GPU readback stall removed, large uploads capped `1/frame`, `StepRoadside` offloaded to `Task.Run`, `TiledDetailTerrain.HeightAt` lock split (`st_forest_ms` max `15.05 → 0.51–1.45 ms`).
4. ~~**GC & decoder pooling:**~~ **done (`a348b5af` + launch wrappers)** — `StructureCell.Decode` zlib/mask buffers & `WaterwayData` pooled (`4.72 → 4.16 MB/s`, 60 s Ultra GC `3/2 → 2/1`), and `DOTNET_GCgen0size=0x400000` shipped in Linux/Windows/Docker launch wrappers (120 s A/B on `main`: `>10 ms` GC pauses `3 → 0`; 240 s soak `0` Gen2).
5. ~~**.NET runtime config:**~~ **checked 2026-12-14** — exported builds emit `System.GC.Concurrent=true` and `System.Runtime.TieredCompilation=false` (`IronSkies.Game.runtimeconfig.json`).
6. ~~**Per-tick visual block:**~~ **fixed 2026-12-14 (`e7b25cb6`)** — world-streamer `SetFocus` moved to `UpdateWorldStreamerFocus()` once per rendered frame (`Main.cs`, `MultiplayerMain.cs`; London `physics_ms` `0.916 → 0.883 ms` Ultra).
7. ~~**City buildings GPU investigation:**~~ **done 2026-12-14 (`ce89a70e`)** — London structures (`+5.16 ms` Ultra) broken down by pass & bucket; fixed `Bridges` `shadows: true` bug and added 8 km `BridgeQuadrants` (`Ultra gpu50` `16.03 → 15.10 ms`, `High` `7.14 → 6.51 ms`, PSNR `63.1 dB`). Remaining `Roof*`/`Blocks_Q*`/`Bridges` depth+opaque (`~3.4 ms`) deferred for future work.
8. **Remaining non-blocking docs tidy:** move per-lane spec tables into `docs/architecture/rendering.md` when closing spec 0038.

**Not verified by anyone:**

- Whether the monitor actually switches to variable refresh in fullscreen.
- The cloud checkerboard under fast head turns.
- Airfields built in slices against the old build, pixel for pixel (same code and order, not compared).
- Head tracking in a windowed multiplayer client.
- The cockpit sound by ear after the move to a worker thread.
- The source of a `+4 ms` frame about once a second that comes from outside the game; a desktop system monitor is suspected.
- L8's description of Godot's smoothing internals comes from the engine source as remembered, not from a check on this machine.

## 7. How to fly it and compare

```bash
cd /home/pavel/GitHub/iron-skies            # everything is on main
dotnet build game/IronSkies.Game.csproj --disable-build-servers   # already built
./tools/launch.sh                                                 # Linux wrapper (DOTNET_GCgen0size=0x400000); Windows: tools\launch.cmd
```

Flags for a side-by-side comparison (all optional, after `--`):

| Flag | Effect |
| --- | --- |
| `--pose-mode latest` | motion at whole ticks, as before |
| `--pose-mode interpolate` | interpolation instead of extrapolation |
| `--head-tracking-sampling latest` | newest OpenTrack packet, as before |
| `--mirror-exp legacy` / `no-structures` / `structures` | mirror content variants |
| `--soundscape-main-thread` | cockpit sound synthesis on the main thread, as before |
| `--ssao-full`, `--cloud-checker 1` | undo the two `Ultra` savings |
| `--uhd-ultra-budget` (`--uhd-ultra-budget-mode keep-ao`) | proposed 4K rule for `Ultra` |
| `--frame-cap auto` / `third_refresh` / `half_refresh` | frame-rate limit (also in the settings menus) |
| `--frame-delta-smoothing on` | Godot's smoothing always on, as before |

## 8. Resume notes for the orchestrator

- **Briefs:** `~/.cache/iron-skies/orchestration/briefs/0038-*.md`; `0038-common.md` is binding for every lane.
- **GPU lock:** every `godot`, build, test and gate goes through `flock /tmp/iron-skies-gpu.lock`; build with `--disable-build-servers`, or the compiler server keeps the lock. `tools/pacing_bench.sh` takes the lock itself.
- **Scratch data:** `~/.cache/iron-skies/0038-<lane>/` per lane; orchestrator re-runs in `~/.cache/iron-skies/0038-frame-pacing/{p0-review,l1-review,l4-review,l7-review,l2-review,int-review,final}`.
- **L6 probes** are saved, not committed: `~/.cache/iron-skies/0038-l6-gc/probe-final.patch` and `L6Probe.cs.final`.
- **Stale worktree:** `iron-skies-wt/merge-main` sits at an old commit with 246 phantom staged changes. Merge to `main` from the main checkout, or reset that worktree first.
- **Spec length:** the spec's "Current state" now holds every lane's full results (about 700 lines). When the work closes, move the detail to `docs/architecture/rendering.md` or an appendix and keep the summary.
