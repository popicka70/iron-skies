# 0036 — Learned AI pilots (reinforcement + imitation learning)

**Status:** active (steps 1–5 done: throughput, perception 2d–2f, batched training env + Python bridge, BC+PPO training, and deterministic zero-alloc C# inference + `--learned-ai`)
**Updated:** 2026-12-16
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
- **Human-like senses (default for bandits):** `PursuitPilot()` reads the exact target
  `AircraftState` (kept via `--no-ai-senses` for A/B comparison). Step 2 added `PursuitPilot(PilotPerception)`,
  now **enabled by default** for AI bandits (owner decision, 2026-12-15; wingmen and bombers still use their formation/cruise pilots):
  - `Ai/PilotPerception.cs` — view limits (20° rear blind cone, 10° under the nose / 30°
    over the side), spotting hazard 1.5/s inside 800 m falling with range² to 0 at 6 km,
    ×0.5 behind the wing line, ×4 re-acquiring, sun glare 8°, `ILineOfSightQuery` hook,
    10 s memory with dead reckoning, Gauss–Markov estimate errors (0.6°, 12 % range,
    10 % closure, τ 1.5 s), 0.25 s reaction delay; fires only at a target in sight, searches
    (gentle level turn) when it has none.
  - `Ai/PerceptionProfile.cs` — `Average`, `Novice`, `Veteran` presets (reaction 0.40 /
    0.25 / 0.18 s, G tolerance −0.5 / 0 / +0.5 G, …).
  - `Ai/PilotGPhysiology.cs` — the player's grey-out/blackout/redout integrator moved into
    the core; `PilotGVisionModel` now delegates (bit-identical, tested). AI vision acuity and
    field of view shrink with the same curves; no G-LOC for either (matches the player).
  - Cost: ≈ 0.25 µs per AI aircraft per 240 Hz tick (1v1 env 1.81 → 2.34 µs/tick), zero
    allocation; 64 AI ≈ 0.4 % of one core.
- **Over-G failure (spec 0034, merged 2026-12-13):** wings snap at ultimate load
  = 1.5 × `limitLoadPositiveG` (Spitfire IX 8 G → 12 G; less with a combat-damaged spar).
  Between limit and ultimate load there is no structural cost: the benchmark Spitfire holds
  11.8 G intact. A human blacks out there; a policy without `PilotPerception` would not care.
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
  After merging spec 0034 a run under heavy load (load average 20) gave 1.25–1.5 µs/step;
  re-measure on a quiet machine before sizing step 3.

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

1. [x] **Measure `Step` throughput** — `tools/sim_bench`.
2. [x] **Perception layer (no ML)** — `PilotPerception`, `PerceptionProfile`, shared
   `PilotGPhysiology`, `PursuitPilot(PilotPerception)`, game flag `--ai-senses`.
   Deviation: G affects *vision* only, not control authority — the player keeps the stick
   in a blackout too, so the AI must as well (same rules).
3. [x] **Env host + bridge:** headless C# `TrainingEnv` (`tools/ai_training/env/`, `43,643 decisions/s` on 32 envs / 8 threads, `ISAI` v1 binary pipe), Gymnasium-compatible Python wrapper (`tools/ai_training/py/iron_skies_env.py`, `15,824 decisions/s` end-to-end in `smoke_bench.py`), 32-dim observation & 5-dim action spec documented in `tools/ai_training/README.md`, bit-exact determinism test (`threads=1` vs `threads=4`, `tests/python/test_ai_training_env.py`).
4. [x] **Single-skill PPO:** pure-NumPy BC warm-start (`--export-bc`, `75,000` samples) + PPO across all 5 scenarios (`NeutralMerge`, `Pursuit`, `DefensiveBreak`, `EnergyRecovery`, `DamagedFlight` with random damage injected at reset). Opponent: current `PursuitPilot`. Shipped baseline: `game/assets/ai/policies/fighter_v1.ispn` (`34,036 B`, `32->48->48->5`).
5. [x] **C# inference:** [ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md) `ISPN` v1 format, shared `Ai/PolicyObservationBuilder`, deterministic scalar `Ai/PolicyNetwork` (`14.32 µs` min / `14.36 µs` median per decision in Release, `0 B` alloc, FNV-1a verified, `< 1e-12` parity vs scalar ref), and `Ai/LearnedPilot` behind opt-in `--learned-ai` / `--learned-ai-policy`.
6. [ ] **Self-play league + personalities:** frozen past opponents, reward variants
   (turn-fighter, boom-and-zoom, survival-first), skill tiers via reaction time/noise.
7. [ ] **Imitation (style):** behavioural cloning / GAIL from opt-in recorded human
   sorties (replay format already exists); blind owner review.
8. [ ] **Optional tactical layer:** ~1 Hz intent (engage / extend / bait / disengage /
   RTB-damaged) — behaviour tree first, LLM only if it earns its cost.

### Sub-task table (for smaller models)

| # | Task | Inputs to read | Output | Check |
| --- | --- | --- | --- | --- |
| 2d | Sun direction into `--ai-senses` | `Main.cs` sky/celestial code | pass `sunDirection` to `Compute` | [x] wired in `Main.PhysicsLoop.cs` |
| 2e | Cloud occlusion `ILineOfSightQuery` | spec 0028 weather field | `Ai/CloudLineOfSightQuery.cs` | [x] unit + 0-alloc + `--weather channel-front` |
| 2f | Per-aircraft canopy visibility | `aircraft.json`, playbook | optional `perception` block (`7` fighters) | [x] loader + bubble-vs-highback tests |
| 3a | `TrainingEnv` (reset/step/obs/reward) | this spec, `tools/sim_bench` | `tools/ai_training/env/` | [x] `--self-test` (`46,671 decisions/s`) |
| 3b | Python Gymnasium wrapper + random-policy smoke | 3a | `tools/ai_training/py/` | [x] `smoke_bench.py` (`15,824 decisions/s`) |
| 4a | Pure-NumPy BC warm-start + PPO trainer | 3b | `tools/ai_training/py/{policy_io,train_ppo,eval_policy}.py`, `fighter_v1.ispn` | [x] `eval_policy.py` (`0.0` terminal rate across 5 scenarios) |
| 5a | `PolicyNetwork` (`ISPN` v1) + `LearnedPilot` + CLI wiring | ADR-0027 | `Ai/{PolicyObservationBuilder,PolicyNetwork,LearnedPilot}.cs`, `--learned-ai` | [x] `14.32 µs` min / `14.36 µs` median, `0 B` alloc, `6/6` `LearnedPilotTests` |

## Acceptance and verification

- `dotnet run -c Release --project tools/sim_bench -- --seconds 3` prints the tables
  above; numbers within ±30 % on the reference machine.
- Step 2 (2a–2f): `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter
  "FullyQualifiedName~PilotPerception|FullyQualifiedName~PilotGVision|FullyQualifiedName~AiCombat"`
  → 45/45 (blind sectors, sun, cloud-slab optical depth, per-aircraft canopy `perception`
  blocks, range falloff, 60-tick reaction lag, memory expiry, blackout, tunnel vision,
  noise σ, determinism, 0-byte allocation, bit-identical player physiology).
  `--hunt-test --ai-senses` completes (`complete=True landed=1`) and passes with `--weather channel-front`.
- Step 3 (3a–3b): `dotnet run -c Release --project tools/ai_training/env -- --self-test`
  (`envs=8 hash[0]=D7887985FD38A5BD hash[4]=F285039A36AFDAA3`, `46,671 decisions/s`),
  `python3 -m unittest tests/python/test_ai_training_env.py tests/python/test_ai_policy_training.py` (8/8), and
  `python3 tools/ai_training/py/smoke_bench.py --envs 32 --threads 8 --steps 400`
  (`15,824 decisions/s >= 10,000`).
- Steps 4–5 (ADR-0027): `TrainingEnv --export-bc` (`150` episodes, `75,000` transitions) → `train_ppo.py` (`hidden=48`, `bc_epochs=20`, `updates=20`, `game/assets/ai/policies/fighter_v1.ispn` `34,036 B`) → `eval_policy.py` (`600.0` mean steps, `0.0` terminal rate across all 5 scenarios, `4.375` mean return); `LearnedPilotTests` (`6/6`: FNV-1a checksum round-trip, `< 1e-12` ref parity, `0 B` alloc, `14.32 µs` min / `14.36 µs` median in Release, bit-exact determinism, 10 s flight in Merge/Pursuit/DamagedFlight); `--hunt-test --learned-ai` (`[learned-ai] Loaded ISPN policy (32->5)`, `complete=True failed=False`).
- Per step: `dotnet test tests/IronSkies.FlightModel.Tests -c Release`, allocation tests,
  determinism test (same seed → same state hash), `tools/run_gates.sh --changed main`.
- Final: learned fighter wins ≥ 70 % of 1v1s vs. `PursuitPilot` without over-G events
  once ADR-0020 is live; owner blind review of 10 clips.

## Risks and decisions

- **Reward hacking / physics exploits** — RL finds every flight-model gap, e.g. the free
  band between limit and ultimate load. Train with `PilotPerception` on (blackout blinds the
  policy) and a reward penalty above limit load; log exploits as flight-model bugs.
- **Flight-model churn** — every aero/damage change can invalidate policies. Keep a
  retrain + evaluation pipeline, version weights against an aircraft-data hash.
- **Network determinism** — sampling with `DeterministicRandom` on the server only;
  clients never run policies.
- **ADR-0027 accepted (2026-12-16):** shipped `ISPN` v1 binary weight format, FNV-1a integrity verification, scalar `double` + `DeterministicMath.Tanh` inference, and opt-in `--learned-ai`.
- **Weights licence: MIT** (owner, 2026-12-13). Weights are generated by MIT code from the
  simulation, so they follow the code side of ADR-0015. Exception to watch: a policy
  imitating recorded *players* (step 7) needs their consent for that use; the licence
  doesn't fix that.
- **Perception draws a fixed 25 randoms per update** so the stream position depends only
  on tick count — keeps replays stable when branches change.

## Remaining work

Next: **Step 6** (self-play league + personalities + skill tiers), followed by **Step 7** (imitation learning from opt-in human telemetry) and **Step 8** (optional ~1 Hz tactical intent layer).
Owner decision pending: whether to collect opt-in human telemetry (step 7).

## Changelog

- 2026-12-13 — step 1 — spec created; `tools/sim_bench` throughput benchmark and results.
- 2026-12-13 — step 2 — `PilotPerception`, shared `PilotGPhysiology`, `--ai-senses`; weights MIT.
- 2026-12-15 — steps 2d–2f, 3a–3b — wired sun glare & `CloudSlabLineOfSight` into `--ai-senses`, added `CanopyVisibility` (`perception` block on 7 core fighters), built batched C# `TrainingEnv` (`43,643 decisions/s`) + Python `IronSkiesVecEnv` bridge (`15,824 decisions/s`, 5/5 Python determinism/throughput tests, 45/45 C# perception tests).
- 2026-12-15 — owner decision — enabled `PilotPerception` by default for AI bandits (`--no-ai-senses` opt-out for A/B).
- 2026-12-16 — steps 4–5 ([ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md)) — implemented pure-NumPy BC + PPO pipeline (`policy_io.py`, `train_ppo.py`, `eval_policy.py`), `--export-bc` in `TrainingEnv`, shared `PolicyObservationBuilder`, scalar `PolicyNetwork` (`ISPN` v1, FNV-1a, `14.32 µs` min / `14.36 µs` median per decision, `0 B` alloc), `LearnedPilot`, trained MIT policy `game/assets/ai/policies/fighter_v1.ispn` (`34,036 B`, `0.0` terminal rate across all 5 scenarios), opt-in `--learned-ai` / `--learned-ai-policy`, `6/6` `LearnedPilotTests`, and `8/8` Python AI tests.
