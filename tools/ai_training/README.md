# Iron Skies AI Training Environment (Spec 0036)

Headless, deterministic, batched 1v1 combat environment for training small learned fighter policies (MLP/GRU via PPO or imitation learning) against the real `IronSkies.FlightModel` 6-DOF physics, ballistics, 32-part structural damage, and `PilotPerception` human-sense model.

- **Engine-free & isolated:** Lives strictly under `tools/ai_training/` with zero training dependencies in `IronSkies.FlightModel` or `IronSkies.Game`.
- **Policy-via-Controls only:** Agent outputs map strictly to `Controls` (elevator, aileron, rudder, throttle, fire). No AI-specific aero, damage, or state cheats.
- **Bit-exact determinism:** Identical seeds and actions yield identical observations, rewards, termination flags, and `episode_hashes` regardless of thread count (`threads=1` vs `threads=N`).

---

## Observation Space (`float32[32]`, normalized)

Every contact observation comes strictly from `PilotPerception.Contact` (delayed by reaction time, subject to blind sectors, G blackout/tunnel vision, sun glare, cloud occlusion, wandering estimation noise, and 10 s dead-reckoned memory). When `!Known`, indices `22..31` are zero.

| Index | Field | Formula / Range |
| --- | --- | --- |
| `0` | Indicated/true speed | `clamp(speedMs / 250, 0, 2.5)` |
| `1` | Altitude MSL | `clamp(altM / 10000, 0, 2)` |
| `2` | Climb rate | `clamp(velZ / 50, -3, 3)` |
| `3` | Angle of attack | `clamp(alphaRad / 0.35, -3, 3)` |
| `4` | Sideslip | `clamp(betaRad / 0.35, -3, 3)` |
| `5` | Normal load factor | `clamp((loadFactorG - 1) / 8, -2, 3)` |
| `6..8` | Body angular rates | `clamp([p/4, q/2, r/2], -3, 3)` |
| `9..11` | Attitude vertical projections | `fwd.Z, right.Z, -up.Z` in `[-1, 1]` |
| `12` | Throttle position | `[0, 1]` |
| `13` | Airframe health fraction | `health / structuralHealth` in `[0, 1]` |
| `14` | Ammunition fraction | `totalAmmo / initialAmmo` in `[0, 1]` |
| `15` | Primary engine integrity | `[0, 1]` |
| `16` | Left/right wing integrity asymmetry | `0.5 * (leftWing - rightWing)` in `[-1, 1]` |
| `17` | Pre-stall buffet intensity | `clamp(buffet, 0, 2)` |
| `18..21` | G physiology (`PilotVision`) | `acuity, fovScale, blackout, redout` in `[0, 1]` |
| `22` | Target known | `1.0` if `Contact.Known`, else `0.0` |
| `23` | Target currently in sight | `1.0` if `Contact.Visible`, else `0.0` |
| `24..26` | Perceived target direction (body frame) | `relDirBody.{X, Y, Z}` in `[-1, 1]` |
| `27` | Perceived range | `clamp(rangeM / 4000, 0, 1)` |
| `28..30` | Perceived relative velocity (body frame) | `clamp(relVelBody.{X, Y, Z} / 200, -1, 1)` |
| `31` | Memory staleness | `clamp(secondsSinceSeen / memorySeconds, 0, 1)` |

---

## Action Space (`float32[5]`, `[-1, 1]`)

30 Hz decision rate (`8 × 1/240 s` physics ticks per decision):

| Index | Control | Mapping |
| --- | --- | --- |
| `0` | Elevator | `clamp(a[0], -1, 1)` |
| `1` | Aileron | `clamp(a[1], -1, 1)` |
| `2` | Rudder | `clamp(a[2], -1, 1)` |
| `3` | Throttle | `clamp((a[3] + 1) * 0.5, 0, 1)` |
| `4` | Guns trigger | `a[4] > 0.0` |

---

## Reset Scenarios (`0..4`)

| Id | Name | Setup |
| --- | --- | --- |
| `0` | `pursuit` | Agent astern of opponent (450–800 m), trimmed cruise |
| `1` | `neutral_merge` | Head-on/offset merge (1,400–2,200 m), trimmed cruise |
| `2` | `defensive_break` | Opponent 350–600 m astern and higher |
| `3` | `energy_recovery` | Low airspeed (72–90 m/s), banked/pitched upset attitude |
| `4` | `damaged_flight` | Seeded outer-wing damage, jammed aileron, or engine damage (non-fatal) |

---

## Reward Terms (Per 30 Hz Decision)

- Survival step: `+0.005`
- Nose alignment toward true opponent bearing: `+0.02 * max(0, cos_angle)` (training reward only; never leaked into observations)
- Closure progress: `clamp(deltaRangeM * 0.001, -0.05, +0.05)`
- Damage dealt / taken: `±0.02` per HP
- Over-G limit penalty: `-0.05 * maxOverG` above `limitLoadPositiveG` / below `limitLoadNegativeG`
- Low-altitude floor penalty (`< 300 m` MSL): `-0.05`
- Terminal win / loss: `+10.0` / `-10.0`

---

## Binary IPC Protocol (`ISAI` v1)

Raw little-endian framing over `stdin` / `stdout` (all diagnostics go to `stderr`):

- **Handshake (server → client, 12 B):** `magic=0x49415349 ("ISAI")`, `u8 version=1`, `u16 numEnvs`, `u8 obsDim=32`, `u8 actDim=5`, `3×u8 pad=0`.
- **Reset (client → server):** `u8 op=1`, `u64[N] seeds`, `u8[N] scenarioOverrides` (`255` = default scenario).
  - **Response:** `f32[N*32] obs`, `u64[N] stateHashes`.
- **Step (client → server):** `u8 op=2`, `f32[N*5] actions`.
  - **Response:** `f32[N*32] obs`, `f32[N] rewards`, `u8[N] terminated`, `u8[N] truncated`, `u64[N] episodeHashes`.
  - Slots automatically reset on `terminated || truncated`, returning the post-reset initial observation and the completed episode's final `episodeHash`.
- **Close (client → server):** `u8 op=3`.

---

## Quickstart

```bash
# Build & run C# self-test (determinism + throughput)
dotnet build -c Release --disable-build-servers tools/ai_training/env/TrainingEnv.csproj
dotnet run -c Release --no-build --project tools/ai_training/env -- --self-test

# Run Python random-policy throughput benchmark
python3 tools/ai_training/py/smoke_bench.py --envs 32 --threads 8 --steps 400

# Run Python tests (bridge + ISPN I/O + PPO smoke test)
python3 -m unittest tests/python/test_ai_training_env.py tests/python/test_ai_policy_training.py

# Export behavioral-cloning / DAgger dataset (ISBC v1) + train ISPN v1 policy with BC warm-start & arena-gated PPO
dotnet run -c Release --no-build --project tools/ai_training/env -- --export-bc /tmp/iron_skies_bc.isbc --teacher lead --bc-episodes 250 --max-steps 1200 --aircraft-pool spitfire-mk9,bf109-g6,fw190-a8,p51d-25 --opponent-pool spitfire-mk9,bf109-g6,fw190-a8,p51d-25
python3 tools/ai_training/py/train_ppo.py --bc-data /tmp/iron_skies_bc.isbc --out game/assets/ai/policies/fighter_v1.ispn --envs 32 --threads 8 --rollout-steps 256 --updates 25 --bc-epochs 40 --bc-anchor-coef 0.08 --arena-gate --hidden 64

# Evaluate in headless C# arena (wins/losses/draws/wing_snaps/damage) or Python vec env
dotnet run -c Release --no-build --project tools/ai_training/env -- --arena --policy game/assets/ai/policies/fighter_v1.ispn --episodes 40 --max-steps 3600 --threads 8
python3 tools/ai_training/py/eval_policy.py --policy game/assets/ai/policies/fighter_v1.ispn

# Self-play personality league (trains fighter_turn/bnz/survivor.ispn + round-robin report)
python3 tools/ai_training/py/train_league.py

# Local opt-in replay imitation (ISRP -> ISBC -> style-anchored PPO) & blind review clips
dotnet run -c Release --no-build --project tools/ai_training/env -- --import-replay path/to/sortie.isrp --out /tmp/human_style.isbc
python3 tools/ai_training/py/blind_review.py --clips 10 --max-steps 1800
```

## Policy Container (`ISPN` v1, ADR-0027)

`policy_io.py` and `src/IronSkies.FlightModel/Ai/PolicyNetwork.cs` share the little-endian
`ISPN` v1 binary format (`float64` weights, optional `(obsMean, obsInvStd)` input
normalization, and trailing 64-bit FNV-1a integrity checksum) so `eval_policy.py` and
runtime C# `LearnedPilot` (`--learned-ai`) execute identical scalar `double` math.
