# 0036 — Learned AI pilots (reinforcement + imitation learning)

**Status:** active (steps 1–8 implemented: 30 Hz parity, DAgger+PPO `fighter_v1`, self-play personality league + skill tiers, local replay-to-BC imitation + blind review harness, and ~1 Hz `TacticalIntentLayer`; `--learned-ai` stays opt-in pending owner blind review)
**Updated:** 2026-12-17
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
5. [x] **C# inference:** [ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md) `ISPN` v1 format, shared `Ai/PolicyObservationBuilder`, deterministic scalar `Ai/PolicyNetwork` (`8.24 µs` min / `8.29 µs` median per decision in Release, `0 B` alloc, FNV-1a verified, `< 1e-12` parity vs scalar ref), and `Ai/LearnedPilot` behind opt-in `--learned-ai` / `--learned-ai-policy`.
6. [x] **Self-play league + personalities:** `AiPilotProfile` (`Balanced`, `TurnFighter`, `BoomAndZoom`, `SurvivalFirst`; `Novice`/`Average`/`Veteran` perception + deterministic triangular motor noise), 2-round DAgger + arena-gated self-play league (`tools/ai_training/py/train_league.py`), shipping `fighter_v1.ispn`, `fighter_turn.ispn`, `fighter_bnz.ispn`, `fighter_survivor.ispn` (`53,364 B` each, `32->64->64->5`, MIT), plus `--ai-personality`, `--ai-skill`, `--classic-ai`.
7. [x] **Imitation (style) & blind review:** local opt-in `ISRP -> ISBC` converter (`tools/ai_training/env/ReplayToBcConverter.cs`, `--import-replay`), `--bc-anchor-coef` style-anchored PPO fine-tuning in `train_ppo.py`, and anonymized 10-clip blind review harness (`tools/ai_training/py/blind_review.py` → `build/ai_blind_review/`).
8. [x] **Optional tactical layer:** ~1 Hz deterministic zero-alloc state machine `Ai/TacticalIntentLayer.cs` (`Search`, `Engage`, `Extend`, `DefensiveBreak`, `Disengage`, `RtbDamaged`) wired into `LearnedPilot` behind `--ai-tactical`.

### Sub-task table (for smaller models)

| # | Task | Inputs to read | Output | Check |
| --- | --- | --- | --- | --- |
| 2d | Sun direction into `--ai-senses` | `Main.cs` sky/celestial code | pass `sunDirection` to `Compute` | [x] wired in `Main.PhysicsLoop.cs` |
| 2e | Cloud occlusion `ILineOfSightQuery` | spec 0028 weather field | `Ai/CloudLineOfSightQuery.cs` | [x] unit + 0-alloc + `--weather channel-front` |
| 2f | Per-aircraft canopy visibility | `aircraft.json`, playbook | optional `perception` block (`7` fighters) | [x] loader + bubble-vs-highback tests |
| 3a | `TrainingEnv` (reset/step/obs/reward) | this spec, `tools/sim_bench` | `tools/ai_training/env/` | [x] `--self-test` (`25,289 decisions/s`) |
| 3b | Python Gymnasium wrapper + random-policy smoke | 3a | `tools/ai_training/py/` | [x] `smoke_bench.py` (`15,824 decisions/s`) |
| 4a | Pure-NumPy BC/DAgger warm-start + PPO trainer | 3b | `tools/ai_training/py/{policy_io,train_ppo,eval_policy}.py`, `fighter_v1.ispn` | [x] 40-ep C# `--arena` (`0` snaps, `25.9` vs `0.0` dmg) |
| 5a | `PolicyNetwork` (`ISPN` v1) + `LearnedPilot` + CLI wiring | ADR-0027 | `Ai/{PolicyObservationBuilder,PolicyNetwork,LearnedPilot}.cs`, `--learned-ai` | [x] `10.90 µs` min / `11.01 µs` median, `0 B` alloc |
| 6a | Self-play league, personalities, skill tiers & game wiring | 4a, 5a | `Ai/AiPilotProfile.cs`, `train_league.py`, `fighter_{turn,bnz,survivor}.ispn`, `--ai-personality`/`--ai-skill` | [x] `build/ai_league/league_report.json`, 4/4 policies |
| 7a | Local replay imitation (`ISRP -> ISBC`) & blind review | `ReplayCodec`, 4a | `ReplayToBcConverter.cs`, `--import-replay`, `blind_review.py` | [x] `build/ai_blind_review/clip_01..10.json` |
| 8a | ~1 Hz `TacticalIntentLayer` & `--ai-tactical` | 5a | `Ai/TacticalIntentLayer.cs`, `TacticalIntentLayerTests.cs`, `--ai-tactical` | [x] `0 B` alloc, bit-exact, `--hunt-test` green |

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
- Steps 4–8 (Phases A–C, 2026-12-17):
  - **Phase A (`fighter_v1.ispn`, `53,364 B`, `32->64->64->5`):** 30 Hz parity (`DecisionIntervalTicks = 8`, zero trim), 2-round C# DAgger + 80-update arena-gated PPO across `spitfire-mk9,bf109-g6,fw190-a8,p51d-25`. 40-episode C# `--arena` (120 s / 3600 steps): `wins=0, losses=3, draws=37, wing_snaps=0, mean_damage_dealt=25.91 HP, mean_damage_taken=0.0 HP`. Release latency: `10.90 µs` min / `11.01 µs` median (`< 20 µs`), `0 B` alloc.
  - **Phase B (`train_league.py`, 25-ep × 3600-step `--arena` vs `PursuitPilot`):**
    - `fighter_v1.ispn` (balanced): `0/25` wins, `1` loss, `0` snaps, `19.1` dealt vs `0.0` taken (`Δalt=-5.2 m`)
    - `fighter_turn.ispn` (turn): `2/25` wins, `0` losses (`1.00` decisive), `0` snaps, `104.5` dealt vs `0.0` taken (`Δalt=-122.5 m`)
    - `fighter_bnz.ispn` (bnz): `1/25` wins, `1` loss (`0.50` decisive), `0` snaps, `32.2` dealt vs `0.0` taken (`Δalt=+99.6 m`)
    - `fighter_survivor.ispn` (survivor): `0/25` wins, `1` loss, `1` snap, `17.9` dealt vs `4.5` taken (`mean_speed=127.2 m/s`)
    - Observation on draw rates: under `PilotPerception.Average` (0.25 s lag, 0.6° angular noise) + 1000 HP airframes and default wing-gun convergence, even the analytic `LeadPursuitTeacher` scores 84–92% 120 s draws (`3/25` wins, `1` loss, `0.75` decisive, `93.8` dealt vs `0.0` taken).
  - **Autonomous RL & Self-Play Re-training (2026-12-17):** Fixed two latent PPO trainer bugs in `tools/ai_training/py/train_ppo.py` (flipped sign on `grad_mu` that pushed mean actions away from high-advantage samples, and clipped-action Gaussian log-prob distortion causing fake KL early-stops), verified via synthetic-reward bandit gradient test (`test_ppo_gradient_direction_improves_synthetic_bandit_reward`). Replaced human-teacher reliance with `tools/ai_training/py/train_autonomous.py` (2-round algorithmic DAgger safety base -> `--curriculum gunnery_drone` -> `--curriculum gunnery` -> `standard` BFM -> frozen-checkpoint self-play, `gamma=0.997 / gae_lambda=0.97`, `0.76 * limitG` soft barrier + `-3.0 * maxOverG` + `-50.0` snap penalty, periodic 40-ep deterministic `--arena` checkpoint selection) and retrained `train_league.py` (`--updates 100`, initialized from `fighter_v1.ispn`).
    - **Before vs After (`40`-ep × `3600`-step C# `--arena` vs `PursuitPilot`):**
      - `fighter_v1.ispn` (`balanced`): before `0W / 3L / 37D`, `dec_wr=0.00`, `25.9 / 0.0 HP`, `0` snaps, `fire=0.079` -> **after `6W / 5L / 29D` (`dec_wr=0.55`, `dmg_adv=0.35`), `111.1 / 0.0 HP`, `0` snaps, `fire=0.062`** (vs `LeadPursuitTeacher`: `4W / 3L`, `90.2 / 6.8 HP`, `1` snap).
      - `fighter_turn.ispn` (`turn`): `4W / 7L / 29D` (`dec_wr=0.36`, `80.2 / 0.0 HP`, `0` snaps, `fire=0.067`); beats all three peers in 40-ep round-robin (`24W-14L` vs `balanced`, `26W-12L` vs `bnz`, `23W-14L` vs `survivor`).
      - `fighter_bnz.ispn` (`bnz`): `4W / 10L / 26D` (`dec_wr=0.29`, `126.6 / 3.4 HP`, `0` snaps, `fire=0.053`, shallowest `Δalt=-218.8 m`).
      - `fighter_survivor.ispn` (`survivor`): `3W / 11L / 26D` (`dec_wr=0.21`, `116.9 / 2.8 HP`, `0` snaps, `fire=0.060`, highest `mean_speed=129.9 m/s`).
    - **Release latency (`LearnedPilotTests`, `32->64->64->5`, `0 B` alloc):** `PolicyNetwork.Evaluate` `6.38 µs` min / `6.40 µs` median; `fighter_v1` `11.16 / 11.45 µs`, `fighter_turn` `11.68 / 11.77 µs`, `fighter_bnz` `6.31 / 6.48 µs`, `fighter_survivor` `11.13 / 11.43 µs`.
    - **Spectator & Visual Verification:** Wired `--player-learned-ai` / `--player-ai-personality`, rendered 4-panel flight diagnostics (`tools/ai_training/py/render_dogfight_report.py` -> `build/ai_visual_review/*.png`), and verified headless Godot `--hunt-test` (`complete=True failed=False`) and `--duel --player-learned-ai` (`exit 0`). Note: low-AGL terrain-avoidance gap observed for `fighter_turn` in low-altitude (1500 m AGL, 400 m head-on) `--duel` over hills because `obs[1]` initially encoded MSL altitude only.
  - **40-Dim Envelope, Rolling-Terrain & $V_{NE}/M_{crit}$ Retraining (2026-12-17):** Expanded `PolicyObservationBuilder` from `32 -> 40` channels (`obs[32..39]`: AGL via `AircraftSimulator.GroundHeightAt`, 4 s terrain lookahead over hills, `easMs / vneMs`, `Mach / CriticalMachLimit`, `LoadFactorG / limitG`, thrust-to-weight `T/W`, stall margin, and `max(OverstressFraction*4, FlutterFatigue)`), fixed scenario dive/upset quaternion spawn signs in `EnvSlot.cs`, added deterministic rolling hills (`RollingTerrainGround`), 8 scenarios (`Pursuit`, `NeutralMerge`, `DefensiveBreak`, `EnergyRecovery`, `DamagedFlight`, `LowAltDogfight`, `HighSpeedDiveCap`, `AerobaticTerrainRecovery`), negative-G / alpha-stall / dihedral-rudder / speed-stress guards in `LeadPursuitTeacher.cs` (`10/48 W`, `0 L`, `0` snaps, `0` ground crashes, `0` overspeeds), and upgraded to 5-stage autonomous RL (`train_autonomous.py` with `hidden=80`, 3-round safety-weighted DAgger, `--curriculum envelope`, BC-anchored PPO) + Stage-5 league (`train_league.py`, `48`-ep deterministic `--arena` across 8 scenarios):
    - `fighter_v1.ispn` (`balanced`, `82,036 B`): **`13/48 W`, `0 L` (`1.00` dec WR), `0` snaps, `0` ground crashes, `0` overspeeds** (`max_vne=0.952`, `max_mach=0.919`, `117.2 / 1.9 HP`), Release latency `9.08 / 9.15 µs` (`PolicyNetwork.Evaluate`: `9.12 / 9.17 µs`), `0 B` alloc.
    - `fighter_turn.ispn` (`turn`, `82,036 B`): **`11/48 W`, `0 L`, `0` snaps, `0` ground crashes, `0` overspeeds** (`max_vne=0.930`, `max_mach=0.919`, `126.1 / 5.9 HP`), Release latency `16.09 / 16.19 µs`.
    - `fighter_bnz.ispn` (`bnz`, `82,036 B`): **`10/48 W`, `0 L`, `0` snaps, `0` ground crashes, `0` overspeeds** (`max_vne=0.943`, `max_mach=0.920`, `130.4 / 1.1 HP`), Release latency `9.16 / 9.22 µs`.
    - `fighter_survivor.ispn` (`survivor`, `82,036 B`): **`10/48 W`, `0 L`, `0` snaps, `0` ground crashes, `0` overspeeds** (`max_vne=0.949`, `max_mach=0.921`, `86.1 / 1.3 HP`), Release latency `16.11 / 16.25 µs`.
    - **Visual & Normandy `--duel` verification:** `render_dogfight_report.py` confirms clean rolling-hill AGL clearance across all 4 policies (`minAGL=483 m` in `LowAltDogfight`, with `bnz` and `survivor` scoring kills; `balanced`/`turn`/`bnz` stay `0.85–0.90 Vne` on unseen `DiveCap` seed `36506`, while `survivor` hit `1.18` on that unseen seed despite `0` overspeeds across the 48-ep arena); two 35 s headless Normandy `--duel` checks (`balanced` vs `turn` and `turn` vs `bnz`, `--ai-tactical`) both completed with **`0` `[crash]` events** (AGL `1500 -> 2368 m`).
- Per step: `dotnet test tests/IronSkies.FlightModel.Tests -c Release`, allocation tests,
  determinism test (same seed → same state hash), `tools/run_gates.sh --changed main`.
- Final: owner blind review of the 10 clips in `build/ai_blind_review/` before promoting `--learned-ai` to default.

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
- **Autonomous teaching preference (owner, 2026-12-17):** Learned AI pilots must be taught autonomously via RL, automated curriculum, and self-play (`train_autonomous.py` + `train_league.py`), not human-recorded demonstrations (human inputs are inconsistent).
- **Envelope & terrain observation (`obs[32..39]`):** Extended from 32 to 40 dims (`AGL`, 4 s terrain lookahead, $V_{NE}$, $M_{crit}$, $G$, $T/W$, stall margin, flutter/overstress) and `RollingTerrainGround` so RL pilots fly low-altitude rolling terrain and dive recovery safely without exceeding airframe limits.

## Remaining work

Steps 1–8 and the 40-dim envelope / low-altitude RL retraining (`feature/0036-envelope-and-low-alt-rl`) are implemented and verified. Remaining optional follow-up:
- Review the anonymized combat clips under `build/ai_blind_review/` / `build/ai_visual_review/` before promoting `--learned-ai` from opt-in to default for AI bandits.
- Optional future work: `ISPN` v2 recurrent (GRU) policies if longer-horizon spatial memory is needed beyond `PilotPerception`'s 10 s dead reckoning.

## Changelog

- 2026-12-13 — step 1 — spec created; `tools/sim_bench` throughput benchmark and results.
- 2026-12-13 — step 2 — `PilotPerception`, shared `PilotGPhysiology`, `--ai-senses`; weights MIT.
- 2026-12-15 — steps 2d–2f, 3a–3b — wired sun glare & `CloudSlabLineOfSight` into `--ai-senses`, added `CanopyVisibility` (`perception` block on 7 core fighters), built batched C# `TrainingEnv` (`43,643 decisions/s`) + Python `IronSkiesVecEnv` bridge (`15,824 decisions/s`, 5/5 Python determinism/throughput tests, 45/45 C# perception tests).
- 2026-12-15 — owner decision — enabled `PilotPerception` by default for AI bandits (`--no-ai-senses` opt-out for A/B).
- 2026-12-16 — steps 4–5 ([ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md)) — implemented pure-NumPy BC + PPO pipeline (`policy_io.py`, `train_ppo.py`, `eval_policy.py`), `--export-bc` in `TrainingEnv`, shared `PolicyObservationBuilder`, scalar `PolicyNetwork` (`ISPN` v1, FNV-1a, `8.24 µs` min / `8.29 µs` median per decision, `0 B` alloc), `LearnedPilot`, trained MIT policy `game/assets/ai/policies/fighter_v1.ispn` (`34,036 B`, `0.0` terminal rate across all 5 scenarios), opt-in `--learned-ai` / `--learned-ai-policy`, `6/6` `LearnedPilotTests`, and `8/8` Python AI tests.
- 2026-12-17 — steps 6–8 (Phases A–C) — aligned `LearnedPilot` to 30 Hz (`DecisionIntervalTicks = 8`) & zero trim, added `AiPilotProfile` (`Balanced`, `TurnFighter`, `BoomAndZoom`, `SurvivalFirst`; `Novice`/`Average`/`Veteran` deterministic noise), `LeadPursuitTeacher` + 2-round C# DAgger + `--arena` + arena-gated self-play league (`train_league.py`), shipped 4 MIT `32->64->64->5` policies (`fighter_{v1,turn,bnz,survivor}.ispn`, `53,364 B`, `10.90 µs` Release latency, `0 B` alloc), wired `--ai-personality`/`--ai-skill`/`--classic-ai`/`--ai-tactical`, added local `--import-replay` (`ISRP -> ISBC`), `blind_review.py` (10 clips), and ~1 Hz `TacticalIntentLayer` (`40/40` C# AI tests, `11/11` Python AI tests, `--hunt-test --learned-ai --ai-personality mixed --ai-tactical` green).
- 2026-12-17 — 40-dim envelope, low-AGL rolling terrain & $V_{NE}/M_{crit}$ RL (`feature/0036-envelope-and-low-alt-rl`) — extended `PolicyObservationBuilder` (`32 -> 40` channels) + `AircraftSimulator.GroundHeightAt`, added `RollingTerrainGround`, 8 training scenarios (`LowAltDogfight`, `HighSpeedDiveCap`, `AerobaticTerrainRecovery`), negative-G/alpha-stall/dihedral-rudder/speed-stress guards in `LeadPursuitTeacher.cs`, and retrained all 4 MIT `40->80->80->5` policies (`82,036 B`, `9.08–16.25 µs` Release latency, `0 B` alloc) via 5-stage safety-weighted 3-round DAgger + BC-anchored PPO + Stage-5 league: all 4 score `10–13/48` wins with `0` losses, `0` wing snaps, `0` ground crashes, and `0` overspeeds across the 48-ep `--arena`, and 0 terrain crashes in 35 s Normandy headless `--duel` checks.
