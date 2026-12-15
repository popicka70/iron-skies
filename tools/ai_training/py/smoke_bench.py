#!/usr/bin/env python3
"""Random-policy throughput and determinism smoke test for IronSkiesVecEnv (Spec 0036 Step 3b)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iron_skies_env import ACT_DIM, SCENARIO_NAMES, IronSkiesVecEnv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--envs", type=int, default=32)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--steps", type=int, default=400)
    parser.add_argument("--max-steps", type=int, default=1800)
    parser.add_argument("--scenario", type=int, default=1, choices=sorted(SCENARIO_NAMES))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--min-rate",
        type=float,
        default=10_000.0,
        help="fail if throughput falls below this decisions/s rate (0 to disable)",
    )
    args = parser.parse_args(argv)

    rng = np.random.default_rng(args.seed)
    actions = rng.uniform(-1.0, 1.0, size=(args.steps, args.envs, ACT_DIM)).astype(np.float32)

    with IronSkiesVecEnv(
        num_envs=args.envs,
        threads=args.threads,
        max_steps=args.max_steps,
        scenario=args.scenario,
    ) as env:
        obs, info = env.reset(seed=1000)
        assert np.all(np.isfinite(obs)), "Non-finite initial observations"
        # Warm up JIT/pipe
        for i in range(min(10, args.steps)):
            env.step(actions[i])

        env.reset(seed=1000)
        t0 = time.perf_counter()
        last_hashes = info["state_hashes"]
        for i in range(args.steps):
            obs, rewards, term, trunc, info = env.step(actions[i])
            if not np.all(np.isfinite(obs)) or not np.all(np.isfinite(rewards)):
                raise RuntimeError(f"Non-finite output at step {i}")
            last_hashes = info["episode_hashes"]
        elapsed = time.perf_counter() - t0

    decisions = args.envs * args.steps
    rate = decisions / elapsed
    print(
        f"smoke_bench OK: scenario={SCENARIO_NAMES[args.scenario]} envs={args.envs} "
        f"threads={args.threads} steps={args.steps} ({decisions:,} decisions in {elapsed:.3f}s -> "
        f"{rate:,.0f} decisions/s, hash[0]={int(last_hashes[0]):016X})"
    )
    if args.min_rate > 0.0 and rate < args.min_rate:
        print(
            f"smoke_bench FAIL: measured {rate:,.0f} decisions/s < min-rate {args.min_rate:,.0f}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
