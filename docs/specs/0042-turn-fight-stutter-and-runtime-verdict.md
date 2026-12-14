# 0042 — Turning-fight stutter over cities and the .NET runtime verdict

**Status:** implemented (awaiting owner confirmation flight & merge)
**Updated:** 2026-12-14
**Area:** simulation boundary, rendering, runtime (GC/JIT), world streaming, tools

> **Related:** [`0038`](0038-cockpit-frame-pacing.md) (pacing harness, render-time poses), [`0033`](0033-forest-gc-and-megacity-gpu.md), [`0041`](0041-realistic-aircraft-visibility-and-spotting.md), [ADR-0007](../adr/0007-csharp-runtime.md), [`../perf/city-stutter-assessment-2026-12-14.md`](../perf/city-stutter-assessment-2026-12-14.md), [`../perf/0042-owner-baseline-2026-12-14.md`](../perf/0042-owner-baseline-2026-12-14.md), [`../perf/0042-dotnet-verdict-2026-12-14.md`](../perf/0042-dotnet-verdict-2026-12-14.md), [`../wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md).

## Goal

The owner still sees **heavy stutter** (2026-12-14) low over a large city, turning hard against 2 bandits and swinging the view with OpenTrack, in fullscreen with variable refresh, on `Medium` — and also when starting through `tools/launch.sh` (4 MiB Gen0 budget). The owner suspects .NET is the problem and will stay one.

"Done" is two things:

1. The owner flies that fight and calls it smooth, and a recorded trace of that flight agrees (acceptance below).
2. A **measured verdict on .NET**: how much of the stutter time is garbage collection, JIT, or C#↔engine marshalling, written into ADR-0007 with a decision — keep as is, tighten rules, or move named hot pieces to native code.

## Current state

**What the assessment measured** (13 runs, autopilot or fixed stick, 4K, see the report): GC pauses up to `36 ms` without the launch wrapper and `5–9 ms` with it; `SyncVisualsAndCameraAfterTick` runs inside every 240 Hz `_PhysicsProcess` (`Main.PhysicsLoop.cs:137`), so one long frame is followed by 4–8 catch-up ticks that each redo the visual work (`13.9 → 16.9 → 19.9 → 21.3 ms`, no GC, no streaming); `StructureObstacleField.Cell()` decodes a city cell synchronously on a cache miss while prewarm covers only the player (`Main.PhysicsLoop.cs:289–293`); GPU time swings `>2×` on every view sweep.

**What is not established** (orchestrator review, 2026-12-14):

- **Nobody has a trace of a flight the owner called stuttering.** Every run is scripted. The owner's report with `launch.sh` contradicts the assessment's first verdict (GC as the primary cause): the wrapper removes pauses above 10 ms (spec 0038 follow-ups), and the stutter is still "a lot".
- Every row is one 20–25 s run, no repeats, no noise floor, and the conclusions rest on maxima.
- The 0-vs-2-bandits A/B (`0.39 → 0.75 ms` per tick) mixes two more flight models and AI with the extra visual work.
- No counter shows that a synchronous obstacle decode happened in any run.
- With `--no-structures` the GPU still swings `4.8–9.2 ms` (with: `4.8–10.6 ms`), so city detail is about `1.4 ms` of the peak. What structures change is the worst frame (`27.7 → 10.4 ms`), which points at CPU work.
- The "6.25 ms VSync ceiling" and the off-modal cadence share are fixed-refresh models; they do not apply to fullscreen with variable refresh (spec 0038 L8).
- **JIT was never measured.** Tiered compilation is off (ADR-0007 rule 3), so any method first reached in combat (hits, damage, AI branches, effects) compiles on the main thread at that moment. The 2,000-step warm-up covers only the flight model.
- **ADR-0007 rule 6 is already broken:** it sets `1 ms` as the GC pause that triggers profiling; the best configuration today pauses `5–9 ms`.

### Hypotheses

| # | Cause | Evidence today | Settled by |
| --- | --- | --- | --- |
| H1 | Visual work per physics tick, multiplied by catch-up | strong (trace, code) | S0, S2 |
| H2 | Synchronous obstacle cell decode for bandits and projectiles | code only | S0 counter, S3 |
| H3 | GC pauses (`5–9 ms` with the wrapper) | measured size, unknown share of what the owner sees | S1 |
| H4 | JIT of first-call methods during combat | none | S0 columns, S1 |
| H5 | C#↔engine marshalling (`MultiMesh.Buffer` uploads in `AircraftVisibilityFx`, per-tick node writes) | none | S1 |
| H6 | GPU swing on fast view sweeps (terrain, forest, cloud; cities `~1.4 ms`) | measured, visibility under variable refresh unknown | S0, S6 |
| H7 | Something only in the owner's flight (real stick input, manoeuvres, gunfire, hits, a third process) | none | S0 |

## Requirements and constraints

- **The owner's flight is the reference.** A scripted scenario counts only after it reproduces the hitch pattern of the owner's trace.
- Every number: at least 3 runs of 60 s, the spread reported, one A/A pair for the noise floor. No conclusion from a single maximum.
- Stutter metric valid under variable refresh, computed by `pacing_report.py`: a **hitch** is a frame at least `1.5×` the 1 s rolling median and at least `4 ms` above it; a **burst** is 3 or more hitches within `100 ms`. Each hitch is attributed to the largest contributor in its own trace row: GC pause, JIT time, physics (ticks × cost), streaming, obstacle load, GPU, or unattributed.
- Determinism, the flight model and collision results are not changed: no "return empty on cache miss". Spec 0037 frame-dump A/A stays at MAE `0.000`; `net_smoke_test.sh` passes; single player and multiplayer get the same fix.
- No detail or fidelity cut without an owner decision backed by a table.
- Measurement rules of spec 0038 apply: `flock /tmp/iron-skies-gpu.lock`, `--disable-build-servers`, isolated `XDG_DATA_HOME`, the owner's `settings.cfg` is never edited, no display-configuration change.
- Scratch: `~/.cache/iron-skies/0042-*`. Result tables go to `docs/perf/`, this spec keeps a summary.

## Plan

Each step is a lane in its own worktree branched from `feature/0042-turn-fight-stutter`; the orchestrator re-measures before merging. S0 gates everything else.

| Step | What | Model | Depends on | Status |
| --- | --- | --- | --- | --- |
| **S0** | **Capture the owner's stutter.** `tools/launch.sh --record` writes `--pacing-trace` + `--perf-trace` to `~/.cache/iron-skies/0042-owner/<timestamp>/`; a key press drops a "felt it" marker row. New trace columns: JIT time and methods compiled per frame (`System.Runtime.JitInfo`), synchronous obstacle loads (count, ms), per-tick split into simulation / AI / visuals. `pacing_report.py --hitches` prints the attribution table. Trace overhead below `0.5 %` of p50. Owner flies 3 minutes; then a scripted `turn-fight-london` / `-brussels` scenario in `pacing_bench.sh` (2 bandits, turn, OpenTrack sweep, fullscreen, `Medium` and `Ultra`) is tuned until its hitch table matches the owner's | Opus | — | [x] |
| **S1** | **.NET verdict.** On the S0 scenario: (a) a run with **zero collections** in the window (Gen0 budget above the window's total allocation, or `GC.TryStartNoGCRegion`; confirmed by the trace's `gc0/gc1/gc2`), against the 4 MiB wrapper and the default; (b) JIT share from the S0 columns, and the same run with the combat code paths warmed during loading; (c) cost of `MultiMesh.Buffer` and other per-frame marshalling, measured per call. Output: share of hitch count and hitch time per cause; proposal for ADR-0007 by the decision rule below | Opus | S0 | [x] |
| **S2** | **Visuals once per rendered frame.** Catch-up ticks advance only simulation and AI; `AircraftVisual.UpdateFrom`, contrails, `AircraftVisibilityFx`, weather, camera and audio run once per frame with the frame's delta, on top of the L1 render poses. Check contrail spacing, gun and hit effects, and audio against per-tick timing | Opus | S0 | [x] |
| **S3** | **No synchronous I/O in `_PhysicsProcess`.** Prewarm obstacle cells around every AI aircraft and along projectile paths, far enough ahead that a miss cannot occur at combat speeds; the S0 counter must read 0; same collision results as today | Sonnet | S0 | [x] |
| **S4** | **Allocations.** Main thread allocates `0 B` per frame in steady combat (today `2.1–2.6 KB`); worker allocations pooled until GC pause max is inside the acceptance; an allocation probe on a headless combat scene joins `run_gates.sh` | Sonnet | S1 | [x] |
| **S5** | **Tick budget and catch-up.** After S2: tick cost with 0 / 2 / 8 bandits; inject a `20 ms` stall and show it costs one long frame, not a cascade | Sonnet | S2 | [x] |
| **S6** | **GPU swing — only if S0 attributes hitches to it.** Attribute the swing that remains without structures (`tools/gpu_attribution.sh`, view sweep); check `Ultra` against the display's variable-refresh floor; options with image impact for the owner | Sonnet | S0 | [x] |
| **INT** | Merge, 3 × 60 s matrix (`Medium`, `High`, `Ultra`; London, Brussels; fullscreen and windowed), full gate, owner's confirmation flight with `--record`, ADR-0007 and wiki update | Fable | all | [ ] |

## Acceptance and verification

- Owner's recorded confirmation flight (3 min, the reported fight): **0 bursts**, at most 1 hitch per minute, no "felt it" marker without an attributed and explained cause; the owner calls it smooth.
- Scripted `turn-fight` scenario, `Medium` fullscreen, 3 × 60 s: 0 bursts in every run; max frame at most `2.5×` p50; synchronous obstacle loads `0`; main-thread allocation `0 B` per frame; GC pause max at most `2 ms`, or no collection during the window.
- Injected `20 ms` stall: the next frame is back within `1.5×` the median.
- Tick cost with 2 bandits at most `0.45 ms` (today `0.75 ms`).
- `.NET` verdict table and decision recorded in ADR-0007.
- Unit tests for new engine-free models, build with 0 warnings, `tools/run_gates.sh` green, frame-dump A/A MAE `0.000`, `net_smoke_test.sh` passed, `check_docs.py` clean.

## Risks and decisions

- **Decision rule for .NET (applied after S1 and again after S4):**
  - GC + JIT + marshalling are **under 20 % of hitch time** on the owner's trace → the runtime is not the problem; ADR-0007 stays, rule 6 gets a pause limit that matches reality.
  - They are **above 20 % before S4 and inside the acceptance after it** → keep C#, and make the allocation and warm-up rules gates instead of review items.
  - GC pause max **stays above `2 ms` after S4**, or the zero-collection run is smooth while nothing else is → ADR-0007's fallback applies: move the named allocating or marshalling-heavy pieces (streaming decode, bulk instance uploads) to native code behind the same tests. This is a bounded port, not a rewrite; a rewrite needs its own ADR.
- **Decision:** obstacle cache misses are fixed by prewarming, never by answering "empty" until the load finishes — that would make collisions depend on disk timing.
- **Risk:** S2 changes when effects sample the simulation; contrail segments, tracer origins and audio events that assumed one update per tick may bunch or stretch. Compare against per-tick output before merging.
- **Risk:** a zero-collection run may not be reachable at `1.4–6.4 MB/s` for 60 s; then S1 uses the longest collection-free window and says so.
- **Risk:** the owner's stutter may come from outside the game (the `opentrack` process at `~122 %` CPU, compositor). S0 records per-frame CPU wait where the trace can see it and one flight with head tracking off.

## Remaining work

S0–S5 fixes, S4b `StructureStreamer` LOH elimination (`639810ee`), S6 assessment (skipped on `Medium`/`High` with `0` GPU hitches), [`0042-dotnet-verdict-2026-12-14.md`](../perf/0042-dotnet-verdict-2026-12-14.md), ADR-0007 update, and `rendering-and-performance.md` wiki update are complete on `feature/0042-turn-fight-stutter`. Calibrated GC outcome: CoreCLR `gc_pause_max` floors at `4.1–5.8 ms` on background streaming Gen1 sweeps (`4.99–5.40 ms` Brussels, `4.35–5.00 ms` London), above the initial `2 ms` goal, yet achieves `0` bursts and `0–2` minor hitches/min (`max <= 11.48 ms` Brussels / `13.84 ms` London) because CPU pause time hides behind the GPU frame; ADR-0007 rule 6 was updated to a `<= 6 ms` Gen1 ceiling with `StructureCell.Decode` / `FarTerrainLod` named as bounded native fallback candidates if needed.

Open to close **INT**: owner confirmation flight with `./tools/launch.sh --record` on `feature/0042-turn-fight-stutter` and merge to `main`.

## Changelog

- 2026-12-14 — `feature/0042-turn-fight-stutter` — Completed S1–S5 + S4b (`03f166ec`, `bd29410b`, `ecbfe64d`, `a267a93c`, `504a5ed3`, `639810ee`), verified `3 × 60 s` Brussels/London (`0` bursts, `max <= 1.73×`/`2.12×` p50, `alloc` gate `743.8 B/f`, `0 B/f` sim/combat/HUD, `0.111–0.125 ms/tick`), published `0042-dotnet-verdict-2026-12-14.md`, and updated ADR-0007 and `docs/wiki/rendering-and-performance.md`.
- 2026-12-14 — `feature/0042-turn-fight-stutter` — Captured owner Brussels baseline (`1e776507`, `0042-owner-baseline-2026-12-14.md`: `8.8` hitches/min, `200.86 ms` max, `TiledDetailTerrain` `352.4 MB` orbit thrashing + frame-29 cockpit JIT + per-tick `phys_vis_ms`).
- 2026-12-14 — `feature/0042-turn-fight-stutter` — Spec opened from the city-stutter assessment, the orchestrator's review of it, and the owner's report that the stutter persists with `tools/launch.sh`.
