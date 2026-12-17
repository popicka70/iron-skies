# ADR-0027: learned AI policy binary format (`ISPN`) and deterministic runtime inference

- **Status:** Accepted (2026-12-16; 40-dim envelope/terrain observation extension 2026-12-17)
- **Date:** 2026-12-16
- **Spec:** [0036 — Learned AI pilots](../specs/0036-learned-ai-pilots.md) (steps 4–5)

## Context

Spec 0036 requires learned fighter pilots (not LLMs) trained outside the engine in Python (`tools/ai_training/`) and executed inside `src/IronSkies.FlightModel/Ai/` on the fixed 60 Hz deterministic simulation loop:

- **Engine-free, zero-alloc, deterministic:** `IronSkies.FlightModel` cannot depend on PyTorch, ONNX Runtime, ML.NET, or SIMD intrinsics (`float32`, FMA) that drift across CPUs or allocate on the simulation thread.
- **Bit-exact reproducibility & budget:** inference must run in scalar IEEE 754 `double` with `DeterministicMath.Tanh` in fixed ascending loop order, complete in `<= 20 µs` per aircraft per decision, keep weights `<= 2 MB` per policy file, and run on the server only during multiplayer.
- **Training stack constraint & licensing (ADR-0015 / Spec 0036 owner decision 2026-12-13):** weights are MIT-licensed generated behaviour data trained via MIT/BSD Python tooling (`numpy` PPO + behavioural-cloning warm start).

## Alternatives considered

1. **ONNX Runtime (`Microsoft.ML.OnnxRuntime`)** — pulls native C++ binaries per platform into the game export, runs `float32` SIMD/FMA kernels whose reduction order varies by CPU/ISA, and allocates execution state unless heavily pooled. Rejected for breaking determinism and engine-free simplicity.
2. **JSON weight files** — human-readable, but slow to parse, ~5–10× larger on disk, and verbose to integrity-check cleanly without custom canonicalization. Rejected for runtime policy loading.
3. **Custom compact binary MLP format (`ISPN` v1) + scalar `double` evaluator** — ~40 lines of versioned binary parsing, 64-bit FNV-1a integrity verification, zero runtime dependencies, bit-exact IEEE 754 `double` inference (`~9–16 µs` for a `40 -> 80 -> 80 -> 5` MLP), and tiny `~82 KB` files. **Chosen.**

## Decision

1. **Binary policy container (`ISPN` v1, little-endian):**
   - Magic: 4 bytes ASCII `"ISPN"`
   - `uint32 version = 1`
   - `uint32 obsDim` (`40` for envelope/terrain-aware single-fighter v1; `32` prior baseline)
   - `uint32 actDim` (`5` for `[elev, ail, rud, throttle, fire]`)
   - `uint32 layerCount`
   - `uint32 flags` (bit `0` = normalized observations via `float64[obsDim] obsMean` and `float64[obsDim] obsInvStd`; reserved upper bits must be `0`)
   - `uint64 aircraftDataHash` (optional training aircraft-data version tag; `0` = generic)
   - If `(flags & 1) != 0`: `float64[obsDim] obsMean`, then `float64[obsDim] obsInvStd`
   - Repeated `layerCount` times:
     - `uint32 inDim`, `uint32 outDim`, `uint32 activation` (`0 = Linear`, `1 = Tanh`, `2 = ReLU`)
     - Row-major `float64[outDim * inDim] weights`, then `float64[outDim] biases`
   - Trailing `uint64 fnv1a64` checksum computed over all preceding bytes (`offset = 0xCBF29CE484222325`, prime `0x100000001B3`).

2. **Deterministic scalar C# inference (`src/IronSkies.FlightModel/Ai/`):**
   - `PolicyObservationBuilder` encodes the exact 40-dim observation vector shared with `tools/ai_training/env/EnvSlot.cs` (32 airframe/perception/contact channels + 8 AGL, 4 s terrain lookahead, $V_{NE}/M_{crit}/G$ limits, thrust-to-weight, stall margin, and overspeed stress channels).
   - `PolicyNetwork` loads, validates (magic, version, dimension chain, finite `double` values, FNV-1a checksum), and evaluates `ISPN` v1 files using fixed ascending index loops in scalar `double` and `DeterministicMath.Tanh`, with caller-supplied or instance pre-allocated ping-pong buffers (`0 B` step allocation, thread-safe when immutable `PolicyNetwork` is shared).
   - `LearnedPilot` wraps `PolicyNetwork` + optional `PilotPerception` + optional ~1 Hz `TacticalIntentLayer`, matches `PursuitPilot.Compute(...)` ergonomics, runs policy evaluation at `DecisionIntervalTicks = 8` (30 Hz matching `TrainingEnv`), supports `AiPilotProfile` skill-tier deterministic motor noise, and outputs only `Controls`.

3. **Game opt-in & authority:**
   - Default AI behaviour (`PursuitPilot` + `PilotPerception`) stays untouched (`--classic-ai` also explicitly forces classic AI).
   - Mission/CLI opt-in via `--learned-ai`, `--learned-ai-policy <path>`, `--ai-personality <balanced|turn|bnz|survivor|mixed>`, `--ai-skill <novice|average|veteran>`, and `--ai-tactical`.
   - Authoritative server executes AI inference in multiplayer; clients never run policies.

4. **Licensing & tracking:**
   - Shipped policies under `game/assets/ai/policies/` carry MIT licence metadata and entries in `docs/assets-and-licensing.md`.

## Consequences

- **Positive:** zero external ML runtime dependencies in the game binary, `0 B` allocation during simulation, sub-`10 µs` decision latency, bit-identical execution across Linux/Windows/x64/ARM64, and straightforward cross-language verification between `tools/ai_training/py/policy_io.py` and `PolicyNetwork.cs`.
- **Negative / limits:** assumes feedforward dense MLPs; recurrent architectures (GRU/LSTM) or convolutional visual inputs later require `ISPN` v2 with explicit recurrent state size in the header.
- **Maintenance:** every aero or damage model revision that alters the 40-dim observation kinematics triggers re-training and evaluation via `tools/ai_training/py/train_ppo.py` and `eval_policy.py`.
