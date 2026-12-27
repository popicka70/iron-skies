# ADR-0007: C# runtime, GC and determinism

- **Status:** Accepted
- **Date:** 2026-11-23
- **Refines:** ADR-0001, ADR-0002

## Context

C#/.NET was chosen for productivity, tooling and testability. Two objections recur:

1. **The GC causes stutter.** A garbage collector that pauses the world would be fatal
   at 240 Hz.
2. **The GC is non-deterministic.** Client prediction and replays need reproducible
   simulation results.

Both are real concerns, but they are engineering constraints to be met, not reasons the
runtime cannot be used. This ADR records how we meet them and when we would change our
minds.

## Analysis

**GC affects timing, not arithmetic.** The collector never rewrites user data or changes
the result of a floating-point operation. Numerical determinism depends on operation
order, FP precision, transcendental implementations and memory layout — all of which we
control. The actual determinism hazards in C# are:

- reference-type hash codes (`object.GetHashCode`, `RuntimeHelpers.GetHashCode`) are
  address-derived and vary between runs;
- iterating `Dictionary`/`HashSet` yields unstable order;
- `System.Random`, `Guid.NewGuid`, `DateTime.Now` are non-reproducible;
- `Math.Sin/Cos/Exp/Pow` differ across runtimes and platforms in the last ulp;
- JIT vectorisation/FMA can differ by CPU architecture.

`AircraftSimulator.Step` already avoids all of these: structs only, arrays only, no
strings, no dictionaries, deterministic `DeterministicMath`, an embedded ISA table, and
a 240 Hz fixed step. A unit test asserts zero managed allocations per step.

**Measured cost** (Ryzen 7 5800X3D, .NET 10, Release, `tools/sim_bench`, six aircraft types in
scripted manoeuvres, flat earth, one thread; corrected 2026-12-23):

| Metric | Value |
| --- | --- |
| Time per step | 1.3–1.75 µs |
| Managed allocations per step | 0 bytes |
| 240 Hz aircraft per core (linear) | ≈ 2 400–3 200 |
| 64 aircraft per 30 Hz server tick (8 steps) | ≈ 0.75 ms (2% of a 33 ms tick) |

The original table said 0.125 µs per step and 33 000 aircraft per core. That does not reproduce and
was about ten times too optimistic; the decision does not depend on it.

The simulation is nowhere near the runtime's limits; rendering and terrain are.

### Spec 0042 verdict (2026-12-14, city turning fight over Brussels and London)

Measured on `AMD Ryzen 7 5800X3D` / `RX 9060 XT` (`3840×2160` 160 Hz VRR fullscreen, `Medium`, OpenTrack `250 pkt/s`, 2 bandits) across `DOTNET_GCgen0size` sweeps (`0x100000`..`0x20000000`), loading warm-up A/B, and `--marshal-probe` (see [`../perf/0042-dotnet-verdict-2026-12-14.md`](../perf/0042-dotnet-verdict-2026-12-14.md)):

- **Main-thread sim/combat/visuals:** `0.0 B/frame` in physics, combat, and HUD (`alloc` merge gate: `743.8 B/frame` total headless including Godot interop; `0` GCs in `15 s`), with `MultiMesh.Buffer` marshalling at `1.39 µs` (`64` instances) / `82.4 µs` (`4,096` instances) and `Node3D.GlobalTransform` at `0.071 µs`.
- **GC Gen0 vs Gen1:** `0x20000000` (`512 MiB` "no-GC") still triggered a `35.9–41.4 ms` Gen1 pause (`43.5–49.3 ms` frames) during background structure decoding; `unset` paused `12.8–15.3 ms` (`16.2–20.4 ms` frames). With `0x400000` (`4 MiB`), pure Gen0 pauses at `0x100000` reach `<= 1.95 ms` while Gen1 pauses over dense cities floor at `4.1–5.8 ms` (`3–7 / min` from background `StructureCell.Decode` and `FarTerrainLod` heaps), yielding **`0–2` hitches/min** over Brussels (`max 10.80–11.48 ms`, `0` bursts) and **`1–3` hitches/min** over London (`max 10.70–13.84 ms`, `0` bursts) because `~5 ms` CPU pauses hide inside GPU slack.
- **Decision:** Keep C#/.NET with `DOTNET_GCgen0size=0x400000`; enforce allocation and loading warm-up as gates rather than increasing scope to a premature native rewrite.

### .NET 11 check (2026-12-27): stay on .NET 10

The same Release IL ran on .NET 10.0.16 and 11.0.1 (Ryzen 7 5800X3D, tiered compilation off). There is
no measurable speed or memory gain:

| Measurement | .NET 10 | .NET 11 |
| --- | --- | --- |
| `tools/sim_bench` steps/s, six aircraft, medians of 5 runs | baseline | -2.0% to +0.7% (noise) |
| `StructureCell.Decode`, low-countries cells | 0.96–1.01 ms | 0.97–1.02 ms |
| Gen0 pause, median | 1.24–1.27 ms | 1.27–1.28 ms |
| Gen1/Gen2 pause, median | 7.2–7.4 ms | 7.4–7.6 ms |
| Gen1/Gen2 pause, worst | 12.7–14.1 ms | 12.7–14.1 ms |
| Peak managed heap | 234–237 MB | 221–237 MB |

The pause rows come from a synthetic streaming load (4 × 40 s each, `DOTNET_GCgen0size=0x400000`, about
14 MB/s against about 3 MB/s in flight): compare the columns, do not read them as in-game pauses. Frame
times in the game and exports with `net11.0` were not measured.

- **It works:** a minimal `net11.0` project ran headless in Godot 4.7.2, and the flight-model tests gave
  the same result on both runtimes.
- **Risk:** .NET 11 changes `Math.Round` with digits and unchecked floating-point casts to
  `byte`/`sbyte`/`short`/`ushort`. The network code has such casts, so move client and server together.
- **Look again** with the move to Godot 4.8, or when a .NET 11 feature is needed. The remaining .NET cost
  is Gen1 pauses, and rule 6 below names the work for that.

## Decision

Keep C# for gameplay and the simulation core, with these rules:

1. **Zero allocations in the simulation loop.** Enforced by
   `AllocationTests.Step_DoesNotAllocate` and the headless `alloc` check in
   `tools/run_gates.sh` (`0 B/frame` physics, combat, and HUD; `0` collections over `15 s`).
   Object pools, worker-side quadrant pre-sizing (`BlockQuadCapacities`), and preallocated
   upload/zero buffers live at the engine boundaries.
2. **No runtime-supplied nondeterminism in the sim:** no reference hashing, no
   `Dictionary` iteration, no `Random`/`DateTime`/`Guid`, no `string`, no LINQ, no
   `async`, no finalizers. A seeded xoshiro PRNG is passed explicitly where randomness
   is needed (turbulence, damage variation).
3. **JIT policy:** tiered compilation is disabled in the game build
   (`System.Runtime.TieredCompilation=false`) so methods are fully optimised on first
   call instead of being re-jitted mid-flight. Loading prewarms both the `2,000`-step flight
   model and `AircraftVisual.PrewarmCockpit` + `WarmCombatAndVisualJit()` before
   `CompactHeapForFlight()` so cockpit panel creation and combat branches compile before
   handoff.
4. **GC policy:** concurrent workstation GC (`System.GC.Concurrent=true`), launch wrappers
   defaulting `DOTNET_GCgen0size=0x400000` (`4 MiB` Gen0 cap), `GCLatencyMode.SustainedLowLatency`
   during flight, preload/unload hysteresis + buffer pools in streamers (`TiledDetailTerrain`,
   `StructureStreamer`), and no explicit `GC.Collect` in flight (`CompactHeapForFlight` runs
   during loading handoff only).
5. **HUD/UI/audio are off the hot path:** visual, camera, contrail, visibility FX, weather,
   and audio updates run once per rendered `_Process` frame (never inside the `240 Hz` physics
   step); idle child `_Process` nodes call `SetProcess(false)`.
6. **Measurement & bounded native fallback:** maintain `0` bursts, `max <= 2.5× p50`, and a
   `<= 6.0 ms` Gen1 pause ceiling under `DOTNET_GCgen0size=0x400000` on `turn-fight-brussels` /
   `turn-fight-london` (`tools/pacing_bench.sh`). If Gen1 pauses from background streaming ever
   breach that ceiling or fail owner flight confirmation despite pooled streaming, the named
   bounded native-port candidates are `StructureCell.Decode` and `FarTerrainLod` ring assembly
   — not a rewrite of the simulation or engine layer.

## Determinism scope

Bit-exact equality is required **within a platform/architecture** for replays and
regression tests, not across architectures. Multiplayer does not require lockstep: the
server is authoritative and clients reconcile every 33 ms, so small prediction drift is
corrected rather than fatal. Official servers are x64, matching the x64 clients.

## Consequences

- C# stays, and the project keeps its productivity advantage.
- The allocation-free rule is part of code review, not an aspiration.
- The simulation core has no Godot or .NET-specific public surface, so it can be ported
  to C++ or Rust behind the same tests if the trigger conditions above are ever met.
  This is a bounded, measured fallback — not a rewrite of the game.
- NativeAOT on desktop is not assumed; if Godot adds support it is an easy win, not a
  dependency.
