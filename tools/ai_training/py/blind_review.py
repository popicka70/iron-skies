#!/usr/bin/env python3
"""Generate anonymized 1v1 combat clips and a sealed answer key for blind owner review (Spec 0036 Step 7)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from iron_skies_env import ACT_DIM, IronSkiesVecEnv, SCENARIO_NAMES, find_repo_root
from policy_io import forward_ispn, load_ispn


def _classic_pursuit_step(obs: np.ndarray) -> np.ndarray:
    """Simple bank-to-turn pursuit baseline operating on the same 32-dim perception obs."""
    n = obs.shape[0]
    act = np.zeros((n, ACT_DIM), dtype=np.float32)
    for i in range(n):
        known = obs[i, 22] > 0.5
        visible = obs[i, 23] > 0.5
        speed = float(obs[i, 0]) * 250.0
        alt = float(obs[i, 1]) * 10000.0
        pitch_sin = float(obs[i, 9])
        bank_sin = float(obs[i, 10])
        p = float(obs[i, 6]) * 4.0
        q = float(obs[i, 7]) * 2.0
        r = float(obs[i, 8]) * 2.0

        if not known:
            ail = np.clip((0.45 - bank_sin) * 1.8 - p * 0.35, -1.0, 1.0)
            elev = np.clip((0.03 - pitch_sin) * 2.2 - q * 0.55, -1.0, 1.0)
            rud = np.clip(-r * 0.4, -0.5, 0.5)
            thr = 0.6
            fire = -0.8
        else:
            dx = float(obs[i, 24])
            dy = float(obs[i, 25])
            dz = float(obs[i, 26])
            rng_m = float(obs[i, 27]) * 4000.0
            desired_bank = np.clip(dy * 1.8, -0.85, 0.85)
            ail = np.clip((desired_bank - bank_sin) * 2.0 - p * 0.35, -1.0, 1.0)
            elev = np.clip(-dz * 2.6 - q * 0.55, -1.0, 1.0)
            rud = np.clip(dy * 0.4 - r * 0.4, -0.5, 0.5)
            thr = 1.0 if rng_m > 260.0 else 0.2
            fire = 0.8 if (visible and 90.0 < rng_m < 650.0 and dx > 0.992 and speed > 45.0) else -0.8

        if alt < 350.0:
            ail = np.clip(-bank_sin * 1.5 - p * 0.35, -1.0, 1.0)
            elev = np.clip((0.30 - pitch_sin) * 2.4 - q * 0.5, 0.1, 0.9)
            fire = -0.8
        act[i] = [elev, ail, rud, thr, fire]
    return act


def generate_blind_review(
    out_dir: Path,
    clips: int = 10,
    max_steps: int = 1800,
    seed: int = 36007,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
) -> dict[str, object]:
    root = find_repo_root()
    pol_dir = root / "game" / "assets" / "ai" / "policies"
    candidates: list[tuple[str, Path | None]] = [
        ("learned:balanced", pol_dir / "fighter_v1.ispn"),
        ("learned:turn", pol_dir / "fighter_turn.ispn"),
        ("learned:bnz", pol_dir / "fighter_bnz.ispn"),
        ("learned:survivor", pol_dir / "fighter_survivor.ispn"),
        ("classic:pursuit_baseline", None),
    ]
    available = [(label, p) for label, p in candidates if p is None or p.is_file()]
    if not available:
        raise FileNotFoundError("No candidate policies found for blind review.")

    rng = np.random.default_rng(seed)
    order = rng.permutation(clips)
    assignments = [available[int(idx) % len(available)] for idx in order]

    out_dir.mkdir(parents=True, exist_ok=True)
    answer_key: list[dict[str, object]] = []

    for clip_idx, (label, pol_path) in enumerate(assignments, start=1):
        scenario_id = (clip_idx - 1) % len(SCENARIO_NAMES)
        ep_seed = seed + clip_idx * 97
        policy = load_ispn(pol_path) if pol_path is not None else None

        keyframes: list[dict[str, float]] = []
        speeds: list[float] = []
        alts: list[float] = []
        ranges: list[float] = []
        max_g = 1.0
        min_g = 1.0
        fire_steps = 0
        total_reward = 0.0
        outcome = 0
        steps_run = 0

        with IronSkiesVecEnv(
            num_envs=1,
            threads=1,
            max_steps=max_steps,
            aircraft=aircraft,
            opponent=opponent,
            scenario=scenario_id,
            repo_root=root,
        ) as env:
            obs, _ = env.reset(seed=ep_seed, options={"scenario": scenario_id})
            for step in range(max_steps):
                act = (
                    forward_ispn(policy, obs).astype(np.float32)
                    if policy is not None
                    else _classic_pursuit_step(obs)
                )
                if act[0, 4] > 0.0:
                    fire_steps += 1
                obs, rew, term, trunc, info = env.step(act)
                total_reward += float(rew[0])
                steps_run = step + 1

                spd = float(obs[0, 0]) * 250.0
                alt = float(obs[0, 1]) * 10000.0
                g = float(obs[0, 5]) * 8.0 + 1.0
                known = bool(obs[0, 22] > 0.5)
                rng_m = float(obs[0, 27]) * 4000.0 if known else -1.0

                speeds.append(spd)
                alts.append(alt)
                if rng_m >= 0.0:
                    ranges.append(rng_m)
                max_g = max(max_g, g)
                min_g = min(min_g, g)

                if step % 60 == 0:
                    keyframes.append({
                        "t_sec": round(step / 30.0, 2),
                        "speed_ms": round(spd, 1),
                        "alt_m": round(alt, 1),
                        "load_g": round(g, 2),
                        "range_m": round(rng_m, 1),
                        "firing": bool(act[0, 4] > 0.0),
                    })

                if term[0] or trunc[0]:
                    outcome = int(info["outcome"][0])
                    break

        outcome_str = {0: "time_limit_draw", 1: "win", 2: "loss", 3: "mutual"}.get(outcome, "unknown")
        clip_name = f"clip_{clip_idx:02d}.json"
        clip_payload = {
            "clip_id": clip_idx,
            "scenario": SCENARIO_NAMES[scenario_id],
            "aircraft": aircraft,
            "opponent": opponent,
            "duration_s": round(steps_run / 30.0, 2),
            "outcome": outcome_str,
            "mean_speed_ms": round(float(np.mean(speeds)), 2),
            "min_speed_ms": round(float(np.min(speeds)), 2),
            "max_speed_ms": round(float(np.max(speeds)), 2),
            "min_alt_m": round(float(np.min(alts)), 1),
            "max_alt_m": round(float(np.max(alts)), 1),
            "max_g": round(max_g, 2),
            "min_g": round(min_g, 2),
            "mean_range_m": round(float(np.mean(ranges)), 1) if ranges else None,
            "fire_ticks": fire_steps,
            "keyframes": keyframes,
        }
        (out_dir / clip_name).write_text(json.dumps(clip_payload, indent=2), encoding="utf-8")
        answer_key.append({
            "clip_id": clip_idx,
            "file": clip_name,
            "controller": label,
            "policy_file": str(pol_path.name) if pol_path is not None else None,
            "scenario": SCENARIO_NAMES[scenario_id],
            "outcome": outcome_str,
            "total_reward": round(total_reward, 3),
        })

    key_path = out_dir / "answer_key.json"
    key_path.write_text(json.dumps({"seed": seed, "clips": answer_key}, indent=2), encoding="utf-8")
    print(f"Generated {clips} anonymized blind-review clips + {key_path.name} in {out_dir}")
    return {"out_dir": str(out_dir), "clips": clips, "answer_key": str(key_path)}


def main() -> int:
    root = find_repo_root()
    parser = argparse.ArgumentParser(description="Generate anonymized 1v1 clips for Spec 0036 Step 7 blind review")
    parser.add_argument("--out-dir", type=Path, default=root / "build" / "ai_blind_review")
    parser.add_argument("--clips", type=int, default=10)
    parser.add_argument("--max-steps", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=36007)
    parser.add_argument("--aircraft", default="spitfire-mk9")
    parser.add_argument("--opponent", default="bf109-g6")
    args = parser.parse_args()

    generate_blind_review(
        out_dir=args.out_dir,
        clips=args.clips,
        max_steps=args.max_steps,
        seed=args.seed,
        aircraft=args.aircraft,
        opponent=args.opponent,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
