#!/usr/bin/env python3
"""Evaluate a saved ISPN v1 policy across all 5 Spec 0036 training scenarios."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from iron_skies_env import IronSkiesVecEnv, find_repo_root
from policy_io import forward_ispn, load_ispn

SCENARIO_NAMES = (
    "NeutralMerge",
    "Pursuit",
    "DefensiveBreak",
    "EnergyRecovery",
    "DamagedFlight",
)


def evaluate_policy(
    policy_path: Path,
    episodes_per_scenario: int = 4,
    max_steps: int = 600,
    seed: int = 77001,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
) -> dict[str, object]:
    policy = load_ispn(policy_path)
    num_envs = 5 * episodes_per_scenario
    scenarios = np.array([i % 5 for i in range(num_envs)], dtype=np.uint8)

    returns = np.zeros(num_envs, dtype=np.float64)
    active = np.ones(num_envs, dtype=bool)
    terminated_flags = np.zeros(num_envs, dtype=bool)
    steps_taken = np.zeros(num_envs, dtype=np.int32)

    with IronSkiesVecEnv(
        num_envs=num_envs,
        threads=4,
        max_steps=max_steps,
        aircraft=aircraft,
        opponent=opponent,
        scenario=0,
    ) as env:
        obs, _ = env.reset(seed=seed, options={"scenarios": scenarios})
        for _ in range(max_steps):
            if not np.any(active):
                break
            act = forward_ispn(policy, obs).astype(np.float32)
            obs, rew, term, trunc, _ = env.step(act)
            returns[active] += rew[active]
            steps_taken[active] += 1
            done = np.logical_or(term > 0, trunc > 0)
            terminated_flags[active & (term > 0)] = True
            active &= ~done

    per_scenario: dict[str, dict[str, float]] = {}
    for sid, name in enumerate(SCENARIO_NAMES):
        mask = scenarios == sid
        per_scenario[name] = {
            "mean_return": float(np.mean(returns[mask])),
            "mean_steps": float(np.mean(steps_taken[mask])),
            "terminal_rate": float(np.mean(terminated_flags[mask])),
        }

    return {
        "policy": str(policy_path),
        "bytes": policy_path.stat().st_size,
        "mean_return": float(np.mean(returns)),
        "mean_steps": float(np.mean(steps_taken)),
        "terminal_rate": float(np.mean(terminated_flags)),
        "per_scenario": per_scenario,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate an ISPN v1 learned AI policy")
    parser.add_argument("--policy", type=Path, default=find_repo_root() / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn")
    parser.add_argument("--episodes-per-scenario", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=600)
    parser.add_argument("--seed", type=int, default=77001)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    summary = evaluate_policy(
        args.policy,
        episodes_per_scenario=args.episodes_per_scenario,
        max_steps=args.max_steps,
        seed=args.seed,
    )
    print(json.dumps(summary, indent=2))
    if args.json_out is not None:
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
