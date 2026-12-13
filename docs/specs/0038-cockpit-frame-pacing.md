# 0038 — Cockpit frame pacing: stutter when looking sideways

**Status:** active
**Updated:** 2026-12-13
**Area:** rendering, simulation boundary, input, settings, tools

> **Related:** [`0033`](0033-forest-gc-and-megacity-gpu.md), [`0037`](0037-temporal-aa-experiment.md), [`0026`](0026-opentrack-head-tracking.md), [ADR-0007](../adr/0007-csharp-runtime.md), [`../wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md), orchestration: [`../agent-orchestration.md`](../agent-orchestration.md).

## Goal

The owner sees stutter **from the cockpit when looking sideways**, worse over cities and in heavy weather (2026-12-13). Find every cause with measurements taken in the owner's real configuration, fix what can be fixed without lowering simulation fidelity, and leave a pacing benchmark that would have caught it. "Done" is: the owner's configuration shows no periodic frame-time spikes, motion per frame matches real time per frame, and frame time stays inside a stated budget or the game tells the player which setting to lower.

## Current state (measured 2026-12-13, `main` @ `c5f8eeed`)

**The owner's configuration was never benchmarked.** Saved settings: `graphics_quality="ultra"`, windowed on a 3840×2160 **160 Hz** display (`6.25 ms` per refresh), `spitfire-mk9`, head tracking on with 6-DOF. Specs 0029–0033 and 0037 measured `High`, mostly a P-47 or chase view.

Baseline — Spitfire hero cockpit, sideways `90°` (`--look-yaw -1.5708 --look-pitch -0.18`), `500 m`, window `3608×2030`, VSync off, 25 s, RX 9060 XT / RADV (`~/.cache/iron-skies/0038-frame-pacing/baseline.sh`):

| Scenario | `render-gpu` p50 / p99 ms | frame p50 / p95 / p99 ms |
| --- | --- | --- |
| London, `High`, clear | `7.14 / 7.41` | `7.53 / 10.82 / 11.43` |
| London, `High`, clear, `--no-cockpit-mirror` | `7.16 / 7.40` | `7.50 / 10.80 / 11.20` |
| London, `High`, storm (`11-channel-november-storm`) | `9.11 / 9.55` | `9.51 / 12.81 / 15.46` |
| London, **`Ultra`**, clear | `16.97 / 17.30` | `17.56 / 23.25 / 24.24` |
| London, `Ultra`, clear, `--no-cockpit-mirror` | `16.98 / 17.28` | `17.31 / 20.88 / 21.23` |
| London, **`Ultra`**, storm | `24.28 / 25.04` | `27.39 / 31.61 / 32.37` |
| Sofia (owner's start), `Ultra`, clear | `13.43 / 13.70` | `13.82 / 17.52 / 18.40` |
| *Reference: P-47D cockpit, London, `High`, clear (spec 0037)* | `6.33 / 6.62` | `6.69 / 7.19 / 7.32` |

What this already shows:

- **H1 — GPU far over the refresh budget on `Ultra`.** `13–24 ms` per frame against `6.25 ms`: 2–4 refresh intervals per frame, so VSync alternates between frame rates. Cities cost `+3.5 ms` (London vs Sofia), storm `+7.3 ms` on `Ultra` and `+2.0 ms` on `High`. `Ultra` keeps MSAA 4× at 4K; only `High` has a 4K budget rule.
- **H2 — periodic spikes the GPU timer does not see.** In the Spitfire cockpit frame p95 exceeds p50 by `3.3 ms` (`High`) and `5.7 ms` (`Ultra`) while `render-gpu` stays flat; the P-47 cockpit shows `0.5 ms`. The rear-view mirror `SubViewport` (15 Hz re-render of the whole world, `SpitfireCockpit.BindRearViewMirror`) accounts for `~2.4 ms` of the `Ultra` spike; the remaining `~3.3 ms` periodic cost is unidentified.
- **H3 — no interpolation between physics ticks (from code, not yet measured).** The simulation steps at 240 Hz and the camera/aircraft are drawn at the latest whole tick (`FixedStepClock` keeps a remainder the render pose never uses), so the sim time shown per frame differs from the real frame interval by up to one tick (`4.17 ms`).
- **H4 — no pacing controls.** `GameSettings` has no VSync mode or frame-rate cap; `project.godot` sets neither.
- **H5 — head tracking (unmeasured).** Looking sideways with OpenTrack means a turned head: tracker sample rate and filtering act directly on the view.
- **H6 — GC and streaming commits (known, small).** Spec 0033 left `5–6 ms` Gen1 pauses.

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
| **P0** `0038-p0-harness` | Pacing harness: per-frame trace (`--pacing-trace`), `tools/pacing_bench.sh` scenario matrix, `tools/pacing_report.py` metrics incl. motion-judder and spike periodicity; VSync-on runs; synthetic OpenTrack feed; baseline table | Opus | — | [ ] |
| **L1** `0038-l1-interpolation` | Render-pose interpolation between physics ticks (SP and MP local aircraft, camera, cockpit) | Opus | P0 | [ ] |
| **L2** `0038-l2-cockpit-spikes` | Identify and remove the periodic Spitfire-cockpit spikes (mirror + the unidentified `~3.3 ms`), check the other hero cockpits | Opus | P0 | [ ] |
| **L3** `0038-l3-gpu-budget` | Attribute `Ultra`/`High` GPU cost at 4K per feature; propose and implement a 4K rule for `Ultra` and storm-weather savings with measured image impact | Sonnet | P0 | [ ] |
| **L4** `0038-l4-pacing-settings` | VSync mode and frame-rate cap settings (launcher + in-game, five locales), sensible default for high-refresh displays | Sonnet | P0 | [ ] |
| **L5** `0038-l5-render-thread` | A/B Godot's separate rendering thread; adopt only if clean | Sonnet | P0 | [ ] |
| **L6** `0038-l6-gc` | Per-frame allocation audit in the cockpit path, Gen0 budget A/B | Sonnet | P0 | [ ] |
| **L7** `0038-l7-head-tracking` | Measure view judder with a synthetic 30/60/120 Hz OpenTrack feed; fix filtering if it shows | Sonnet | P0 | [ ] |
| **INT** | Orchestrator: merge lanes, re-run the full matrix, full gate, report | Fable | all | [ ] |

Step 0 (done): baseline above, `--no-cockpit-mirror` diagnostic, this spec.

## Acceptance and verification

Measured with `tools/pacing_bench.sh` on the merged integration branch, owner's configuration:

- **Spikes:** frame p95 − p50 ≤ `1.0 ms` with VSync off in every scenario (today `3.3–5.7 ms`).
- **Motion:** RMS difference between sim time advanced and real frame interval ≤ `0.3 ms` (today up to one `4.17 ms` tick).
- **Budget:** each scenario either holds a stable frame interval with VSync on (≥ `99 %` of frames within ±1 refresh of the median) or the report names the setting that restores it.
- `tools/run_gates.sh` full gate green; takeoff goldens and replay hashes unchanged.

## Risks and decisions

- **Merging to `main` waits for the owner.** Interpolation and pacing change how flight feels; the integration branch is pushed for a morning test.
- **Interpolation adds up to one tick (`4.17 ms`) of visual latency.** Accepted trade for even motion; extrapolation is the alternative if the owner feels the delay.
- **`Ultra` at 4K cannot reach 160 Hz on this GPU.** The fix is an explicit budget rule or cap, not a hidden downgrade.
- **Evidence is from one AMD/RADV machine.**

## Remaining work

1. Launch P0; review; merge into `feature/0038-frame-pacing`.
2. Launch L1–L4, then L5–L7 as lanes finish; review each (re-measure, read diff, gates).
3. INT: merged matrix, full gate, results table here, wiki delta in `rendering-and-performance.md`.

## Changelog

- 2026-12-13 — `feature/0038-frame-pacing` — Spec opened with the owner-configuration baseline and the `--no-cockpit-mirror` diagnostic.
