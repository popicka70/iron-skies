# 0036 — Learned AI pilots (reinforcement + imitation learning)

**Status:** proposed (step 1 done: Step throughput measured)
**Updated:** 2026-12-13
**Area:** flight-model (AI), tools, net, docs

## Goal

Replace the hand-tuned fighter AI with **small learned policies** that fly the real
flight and damage model through `Controls` only, see the world through a human-like
sensor model, and behave like people: varied, imperfect, sometimes cunning. "Done" means a
deterministic, zero-allocation C# policy runs server-side at 30 Hz for every AI fighter,
beats the current `PursuitPilot` in 1v1, survives flying a damaged airframe, and passes a
blind "bot or human?" review by the owner.

**Not an LLM.** Recorded on 2026-12-13: a language model as the pilot fails the 30 Hz ×
many-aircraft latency budget, cannot be bit-reproducible on GPUs (breaks ADR-0002/0004
determinism and authoritative replay), and is weak at continuous control. The pilot is a
small MLP/GRU (≈ 0.1–1 M parameters). An LLM may later drive only the ~1 Hz tactical-intent
layer or radio chatter (optional, Phase 6).

## Current state

- AI pilots (all output `Controls`, never set state — spec 0013 rule):
  `Combat/PursuitPilot.cs` (131 lines, bank-to-turn pursuit + attack/extend cycle; its own
  doc says "not a tactical AI"), `Combat/BomberPilot.cs`, `Combat/SteadyCruiseAutopilot.cs`,
  `Ai/FormationLeaderPilot.cs`, `Ai/FormationSlotPilot.cs`.
- **Information cheats:** `PursuitPilot.Compute(self, target, …)` receives the exact
  target `AircraftState` — no view cone, cloud occlusion, detection delay, reaction time or
  noise. AI has no G physiology; the player's `game/scripts/PilotGVisionModel.cs` is
  engine-free but lives in the game project and is visual-only.
- **No over-G structural failure yet:** the benchmark's scripted stick inputs reach
  **−4 to +13 G** on fighters with no damage or reset. Spec 0034 Phase 4 (ADR-0020) adds it.
  An RL policy trained before that will learn to pull impossible G — see Risks.
- **Step throughput (step 1, `tools/sim_bench`, 2026-12-13, Ryzen 7 5800X3D 8C/16T,
  .NET 10.0.15, flat earth, null environment, no guns, 240 Hz, median of 3 runs;
  other sessions were active so treat as ±30 %):**

| case | result |
| --- | --- |
| one fighter, 1 thread (Spitfire IX / Bf 109 G-6 / Fw 190 A-8 / P-51D) | 1.03 / 1.17 / 1.11 / 1.16 M steps/s (≈ 0.9 µs/step, ≈ 4,500 × real time) |
| Me 262 / B-17G, 1 thread | 1.01 / 0.94 M steps/s |
| 1v1 env (2 × `Step` + 2 × `PursuitPilot.Compute`), 1 thread | 0.57 M env ticks/s (1.75 µs/tick) |
| scaling, independent sims, 8 / 16 threads | 4.4–8.7 M / 5.4–10.3 M steps/s (SMT adds only 20–40 %) |
| RL budget, 1v1, 30 Hz decisions (8 ticks), all cores | 0.33–0.68 M decisions/s → **10⁹ decisions ≈ 25–50 min of physics** |

  **Conclusion:** physics is not the bottleneck. Training cost will be dominated by policy
  inference, the C#↔Python bridge and the learner; budget ~10–50 k decisions/s end to end,
  i.e. 10⁸ decisions in roughly 1–3 h, 10⁹ in about 1 day on this machine.
  Re-measure when guns/projectiles (spec 0034) and `--globe` environments are in the loop.

## Requirements and constraints

- **Engine-free, deterministic, zero-alloc runtime:** inference and the sensor model live
  under `src/IronSkies.FlightModel/Ai/`, use `double` + `DeterministicMath` + fixed loop
  order (no SIMD/FMA, no `float`), allocate only at construction, get an allocation test.
  Stochastic action sampling uses seeded `DeterministicRandom` so replays and the
  authoritative server reproduce bit-for-bit.
- **Physics is untouchable by AI:** policy output is `Controls` only; no AI-specific
  aero, damage or structural rules. Training never patches the flight model to make
  learning easier.
- **Training lives outside the core:** `tools/ai_training/` (Python + a C# env host). No
  training dependency in `IronSkies.FlightModel` or the game export.
- **Licensing (ADR-0015):** training stack must be MIT/BSD/Apache (PyTorch BSD-3,
  Gymnasium MIT, Stable-Baselines3 MIT / CleanRL MIT). Trained weights are project-original
  data; their licence (code-like MIT vs. asset all-rights-reserved) is an owner decision.
- **Human recordings (Phase 5)** are personal data of players under GDPR: opt-in,
  anonymised (no names/IPs), retention defined, before any are collected.
- **Budgets:** policy inference ≤ 20 µs per aircraft per decision on one core; ≤ 2 % of
  the 64-player server tick; weights ≤ 2 MB per personality, shipped as data.

## Plan

1. [x] **Measure `Step` throughput** — `tools/sim_bench` (this commit).
2. [ ] **Perception layer (no ML):** `Ai/PilotPerception` — view cone + rear blind
   sector, range-dependent detection, cloud/sun occlusion hook, 150–350 ms reaction delay
   ring buffer, seeded observation noise, engine-free G-tolerance (grey-out/blackout
   degrades control authority). Wire `PursuitPilot` through it. Immediately less robotic.
3. [ ] **Env host + bridge:** headless C# `TrainingEnv` (N envs per process, batched
   observations/actions over shared memory or a pipe), Gymnasium wrapper, observation and
   action spec documented, determinism test (same seed → same episode hash).
4. [ ] **Single-skill PPO:** tracking/pursuit, defensive break, energy recovery, damaged-
   airframe flight (random damage injected at reset). Opponent: current `PursuitPilot`.
5. [ ] **C# inference:** `Ai/PolicyNetwork` loads exported weights (versioned binary),
   bit-exact vs. a reference vector, allocation test, ≤ 20 µs/decision; `LearnedPilot` with
   the same `Compute(...) → Controls` shape as `PursuitPilot`; behind a mission flag.
6. [ ] **Self-play league + personalities:** frozen past opponents, reward variants
   (turn-fighter, boom-and-zoom, survival-first), skill tiers via reaction time/noise.
7. [ ] **Imitation (style):** behavioural cloning / GAIL from opt-in recorded human
   sorties (replay format already exists); blind owner review.
8. [ ] **Optional tactical layer:** ~1 Hz intent (engage / extend / bait / disengage /
   RTB-damaged) — behaviour tree first, LLM only if it earns its cost.

### Sub-task table (for smaller models)

| # | Task | Inputs to read | Output | Check |
| --- | --- | --- | --- | --- |
| 2a | `PilotPerception` struct, view cone + delay buffer | `PursuitPilot.cs`, `DeterministicRandom.cs` | `Ai/PilotPerception.cs` + tests | unit + `AllocationTests` pattern |
| 2b | Engine-free AI G-tolerance | `game/scripts/PilotGVisionModel.cs` | `Ai/PilotGTolerance.cs` (double) | unit tests at 3.6/6/9 G |
| 2c | `PursuitPilot` via perception | 2a, 2b | constructor option, default off | `AiCombatTests` unchanged |
| 3a | `TrainingEnv` (reset/step/obs/reward) | this spec, `tools/sim_bench` | `tools/ai_training/env/` | episode-hash determinism test |
| 3b | Python Gymnasium wrapper + random-policy smoke | 3a | `tools/ai_training/py/` | ≥ 10 k decisions/s |
| 5a | `PolicyNetwork` + weight format | 4 | `Ai/PolicyNetwork.cs` | bit-exact reference vector |

## Acceptance and verification

- `dotnet run -c Release --project tools/sim_bench -- --seconds 3` prints the tables
  above; numbers within ±30 % on the reference machine.
- Per step: `dotnet test tests/IronSkies.FlightModel.Tests -c Release`, allocation tests,
  determinism test (same seed → same state hash), `tools/run_gates.sh --changed main`.
- Final: learned fighter wins ≥ 70 % of 1v1s vs. `PursuitPilot` without over-G events
  once ADR-0020 is live; owner blind review of 10 clips.

## Risks and decisions

- **Reward hacking / physics exploits** — RL finds every flight-model gap (e.g. the
  missing over-G failure above). Gate Phase 4 training on spec 0034 Phase 4 or a temporary
  explicit G-limit penalty in the reward; log exploits as flight-model bugs.
- **Flight-model churn** — every aero/damage change can invalidate policies. Keep a
  retrain + evaluation pipeline, version weights against an aircraft-data hash.
- **Network determinism** — sampling with `DeterministicRandom` on the server only;
  clients never run policies.
- **ADR needed before step 5** (learned policies as shipped data, weight format, licence).

## Remaining work

Next: step 2 (perception layer, no ML) — independent of spec 0034 and immediately useful.
Owner decisions pending: weights licence; whether to collect opt-in human telemetry.

## Changelog

- 2026-12-13 — step 1 — spec created; `tools/sim_bench` throughput benchmark and results.
