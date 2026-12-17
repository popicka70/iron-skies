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
    "Pursuit",
    "NeutralMerge",
    "DefensiveBreak",
    "EnergyRecovery",
    "DamagedFlight",
    "LowAltDogfight",
    "HighSpeedDiveCap",
    "AerobaticTerrainRecovery",
)


def evaluate_policy(
    policy_path: Path,
    episodes_per_scenario: int = 4,
    max_steps: int = 1800,
    seed: int = 77001,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
    aircraft_pool: str | None = None,
    opponent_pool: str | None = None,
    opponent_policies: str | None = None,
    threads: int = 4,
) -> dict[str, object]:
    policy = load_ispn(policy_path)
    num_envs = len(SCENARIO_NAMES) * episodes_per_scenario
    scenarios = np.array([i % len(SCENARIO_NAMES) for i in range(num_envs)], dtype=np.uint8)

    returns = np.zeros(num_envs, dtype=np.float64)
    active = np.ones(num_envs, dtype=bool)
    outcomes = np.zeros(num_envs, dtype=np.uint8)  # 0=trunc, 1=win, 2=loss, 3=mutual
    steps_taken = np.zeros(num_envs, dtype=np.int32)

    with IronSkiesVecEnv(
        num_envs=num_envs,
        threads=threads,
        max_steps=max_steps,
        aircraft=aircraft,
        opponent=opponent,
        scenario=0,
        aircraft_pool=aircraft_pool,
        opponent_pool=opponent_pool,
        opponent_policies=opponent_policies,
        opponent_policy_prob=1.0 if opponent_policies else 0.0,
    ) as env:
        obs, _ = env.reset(seed=seed, options={"scenarios": scenarios})
        for _ in range(max_steps):
            if not np.any(active):
                break
            act = forward_ispn(policy, obs).astype(np.float32)
            obs, rew, term, trunc, info = env.step(act)
            returns[active] += rew[active]
            steps_taken[active] += 1
            done = np.logical_or(term, trunc)
            newly_done = active & done
            if np.any(newly_done):
                outcomes[newly_done] = info["outcome"][newly_done]
            active &= ~done

    wins = int(np.sum(outcomes == 1))
    losses = int(np.sum(outcomes == 2))
    mutual = int(np.sum(outcomes == 3))
    draws = int(np.sum(outcomes == 0))
    decisive = wins + losses

    per_scenario: dict[str, dict[str, float | int]] = {}
    for sid, name in enumerate(SCENARIO_NAMES):
        mask = scenarios == sid
        s_out = outcomes[mask]
        s_wins = int(np.sum(s_out == 1))
        s_losses = int(np.sum(s_out == 2))
        s_draws = int(np.sum((s_out == 0) | (s_out == 3)))
        s_decisive = s_wins + s_losses
        per_scenario[name] = {
            "episodes": int(np.sum(mask)),
            "wins": s_wins,
            "losses": s_losses,
            "draws": s_draws,
            "win_rate": float(s_wins / max(1, int(np.sum(mask)))),
            "decisive_win_rate": float(s_wins / s_decisive) if s_decisive > 0 else 0.0,
            "mean_return": float(np.mean(returns[mask])),
            "mean_steps": float(np.mean(steps_taken[mask])),
            "terminal_rate": float(np.mean(s_out > 0)),
        }

    return {
        "policy": str(policy_path),
        "bytes": policy_path.stat().st_size,
        "episodes": num_envs,
        "wins": wins,
        "losses": losses,
        "mutual": mutual,
        "draws": draws,
        "win_rate": float(wins / num_envs),
        "loss_rate": float(losses / num_envs),
        "draw_rate": float((draws + mutual) / num_envs),
        "decisive_win_rate": float(wins / decisive) if decisive > 0 else 0.0,
        "mean_return": float(np.mean(returns)),
        "mean_steps": float(np.mean(steps_taken)),
        "terminal_rate": float(np.mean(outcomes > 0)),
        "per_scenario": per_scenario,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate an ISPN v1 learned AI policy")
    parser.add_argument("--policy", type=Path, default=find_repo_root() / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn")
    parser.add_argument("--episodes-per-scenario", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=77001)
    parser.add_argument("--aircraft", default="spitfire-mk9")
    parser.add_argument("--opponent", default="bf109-g6")
    parser.add_argument("--aircraft-pool", default=None)
    parser.add_argument("--opponent-pool", default=None)
    parser.add_argument("--opponent-policy", default=None)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    summary = evaluate_policy(
        args.policy,
        episodes_per_scenario=args.episodes_per_scenario,
        max_steps=args.max_steps,
        seed=args.seed,
        aircraft=args.aircraft,
        opponent=args.opponent,
        aircraft_pool=args.aircraft_pool,
        opponent_pool=args.opponent_pool,
        opponent_policies=args.opponent_policy,
        threads=args.threads,
    )
    print(json.dumps(summary, indent=2))
    if args.json_out is not None:
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
