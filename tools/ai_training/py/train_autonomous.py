#!/usr/bin/env python3
"""Autonomous 4-stage RL + self-play curriculum trainer for Iron Skies (Spec 0036).

Zero human-in-the-loop demonstrations:
  Stage 0: 2-round algorithmic DAgger flight-safety warm-start from LeadPursuitTeacher.
  Stage 1: Close-gunnery mastery vs S-turn drone (--curriculum gunnery_drone).
  Stage 2: Close-gunnery vs full PursuitPilot (--curriculum gunnery).
  Stage 3a: Full 5-scenario BFM RL mastery vs PursuitPilot (--curriculum standard).
  Stage 3b: Self-play refinement against frozen checkpoints -> fighter_v1.ispn.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import time

from iron_skies_env import ensure_training_env_dll, find_repo_root
from train_ppo import run_arena_eval, train_ppo

DEFAULT_POOL = "spitfire-mk9,bf109-g6,fw190-a8,p51d-25"


def _export_bc(
    dll: Path,
    root: Path,
    out_path: Path,
    episodes: int,
    max_steps: int,
    pool: str,
    dagger_policy: Path | None = None,
) -> None:
    cmd = [
        "dotnet",
        "exec",
        str(dll),
        "--export-bc",
        str(out_path),
        "--teacher",
        "lead",
        "--reward-profile",
        "balanced",
        "--bc-episodes",
        str(episodes),
        "--max-steps",
        str(max_steps),
        "--aircraft-pool",
        pool,
        "--opponent-pool",
        pool,
    ]
    if dagger_policy is not None:
        cmd.extend(["--dagger-policy", str(dagger_policy)])
    subprocess.run(cmd, cwd=str(root), check=True)


def _format_arena_line(label: str, summary: dict[str, object]) -> str:
    return (
        f"[stage-eval] {label:14s} wins={int(summary['wins']):2d}/{int(summary['episodes'])} "
        f"losses={int(summary['losses']):2d} dec_wr={float(summary['decisive_win_rate']):.2f} "
        f"dmg_adv={float(summary['damage_advantage_rate']):.2f} "
        f"dmg={float(summary['mean_damage_dealt']):5.1f}/{float(summary['mean_damage_taken']):5.1f} "
        f"snaps={int(summary['wing_snaps'])} fire={float(summary.get('mean_fire_ratio', 0.0)):.3f}"
    )


def run_autonomous_training(
    out_path: Path,
    work_dir: Path,
    pool: str = DEFAULT_POOL,
    envs: int = 32,
    threads: int = 8,
    hidden: int = 64,
    bc_episodes: int = 120,
    bc_max_steps: int = 900,
    stage1_updates: int = 160,
    stage2_updates: int = 160,
    stage3a_updates: int = 180,
    stage3b_updates: int = 120,
    arena_episodes: int = 40,
    seed: int = 36200,
) -> dict[str, object]:
    t0 = time.perf_counter()
    root = find_repo_root()
    dll = ensure_training_env_dll(root)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bc_r0 = work_dir / "stage0_r0.isbc"
    bc_r1 = work_dir / "stage0_r1.isbc"
    stage0_r0_path = work_dir / "stage0_r0.ispn"
    stage0_path = work_dir / "stage0_bc.ispn"
    stage1_path = work_dir / "stage1_drone.ispn"
    stage2_path = work_dir / "stage2_gunnery.ispn"
    stage3a_path = work_dir / "stage3a_bfm.ispn"

    print("=== Stage 0: 2-Round Algorithmic DAgger Flight-Safety Warm-Start ===", flush=True)
    _export_bc(dll, root, bc_r0, episodes=bc_episodes, max_steps=bc_max_steps, pool=pool)
    train_ppo(
        out_path=stage0_r0_path,
        bc_data_path=bc_r0,
        seed=seed,
        num_envs=envs,
        threads=threads,
        rollout_steps=128,
        total_updates=0,
        bc_epochs=25,
        aircraft_pool=pool,
        opponent_pool=pool,
        hidden=hidden,
    )
    _export_bc(dll, root, bc_r1, episodes=bc_episodes, max_steps=bc_max_steps, pool=pool, dagger_policy=stage0_r0_path)
    s0_stats = train_ppo(
        out_path=stage0_path,
        bc_data_path=f"{bc_r0},{bc_r1}",
        seed=seed + 1,
        num_envs=envs,
        threads=threads,
        rollout_steps=128,
        total_updates=0,
        bc_epochs=30,
        aircraft_pool=pool,
        opponent_pool=pool,
        hidden=hidden,
    )
    s0_eval = run_arena_eval(
        stage0_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage0_dagger", s0_eval), flush=True)

    print("\n=== Stage 1: Gunnery Mastery vs S-Turn Drone ===", flush=True)
    s1_stats = train_ppo(
        out_path=stage1_path,
        bc_data_path=None,
        init_policy_path=stage0_path,
        seed=seed + 2,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage1_updates,
        bc_epochs=0,
        actor_lr=1.5e-4,
        critic_lr=5e-4,
        target_kl=0.03,
        init_log_std=-1.4,
        max_steps_per_ep=600,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="gunnery_drone",
        arena_gate=True,
        eval_interval=40,
        hidden=hidden,
    )
    s1_eval = run_arena_eval(
        stage1_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage1_drone", s1_eval), flush=True)

    print("\n=== Stage 2: Close-Gunnery RL vs PursuitPilot ===", flush=True)
    s2_stats = train_ppo(
        out_path=stage2_path,
        bc_data_path=None,
        init_policy_path=stage1_path,
        seed=seed + 3,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage2_updates,
        bc_epochs=0,
        actor_lr=1e-4,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.5,
        max_steps_per_ep=900,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="gunnery",
        arena_gate=True,
        eval_interval=40,
        hidden=hidden,
    )
    s2_eval = run_arena_eval(
        stage2_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage2_gunnery", s2_eval), flush=True)

    print("\n=== Stage 3a: Full 5-Scenario BFM RL vs PursuitPilot ===", flush=True)
    s3a_stats = train_ppo(
        out_path=stage3a_path,
        bc_data_path=None,
        init_policy_path=stage2_path,
        seed=seed + 4,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage3a_updates,
        bc_epochs=0,
        actor_lr=8e-5,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.6,
        max_steps_per_ep=2400,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="standard",
        arena_gate=True,
        eval_interval=30,
        hidden=hidden,
    )
    s3a_eval = run_arena_eval(
        stage3a_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage3a_bfm", s3a_eval), flush=True)

    print("\n=== Stage 3b: Self-Play Refinement -> fighter_v1.ispn ===", flush=True)
    s3b_stats = train_ppo(
        out_path=out_path,
        bc_data_path=None,
        init_policy_path=stage3a_path,
        seed=seed + 5,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage3b_updates,
        bc_epochs=0,
        actor_lr=5e-5,
        critic_lr=3e-4,
        target_kl=0.03,
        init_log_std=-1.7,
        max_steps_per_ep=2400,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="standard",
        opponent_policies=[stage2_path, stage3a_path],
        opponent_policy_prob=0.5,
        arena_gate=True,
        eval_interval=30,
        hidden=hidden,
    )
    s3b_eval = run_arena_eval(
        out_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage3b_final", s3b_eval), flush=True)

    report = {
        "elapsed_s": time.perf_counter() - t0,
        "pool": pool,
        "stages": {
            "stage0_dagger": {"train": s0_stats, "arena": s0_eval},
            "stage1_drone": {"train": s1_stats, "arena": s1_eval},
            "stage2_gunnery": {"train": s2_stats, "arena": s2_eval},
            "stage3a_bfm": {"train": s3a_stats, "arena": s3a_eval},
            "stage3b_selfplay": {"train": s3b_stats, "arena": s3b_eval},
        },
    }
    report_path = work_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved autonomous training report to {report_path} in {report['elapsed_s']:.1f}s", flush=True)
    return report


def main() -> int:
    root = find_repo_root()
    parser = argparse.ArgumentParser(description="Autonomous 4-stage RL + self-play trainer (zero human teacher)")
    parser.add_argument("--out", type=Path, default=root / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn")
    parser.add_argument("--work-dir", type=Path, default=root / "build" / "ai_autonomous")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--envs", type=int, default=32)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--hidden", type=int, default=64)
    parser.add_argument("--bc-episodes", type=int, default=120)
    parser.add_argument("--bc-max-steps", type=int, default=900)
    parser.add_argument("--stage1-updates", type=int, default=160)
    parser.add_argument("--stage2-updates", type=int, default=160)
    parser.add_argument("--stage3a-updates", type=int, default=180)
    parser.add_argument("--stage3b-updates", type=int, default=120)
    parser.add_argument("--arena-episodes", type=int, default=40)
    parser.add_argument("--seed", type=int, default=36200)
    args = parser.parse_args()

    run_autonomous_training(
        out_path=args.out,
        work_dir=args.work_dir,
        pool=args.pool,
        envs=args.envs,
        threads=args.threads,
        hidden=args.hidden,
        bc_episodes=args.bc_episodes,
        bc_max_steps=args.bc_max_steps,
        stage1_updates=args.stage1_updates,
        stage2_updates=args.stage2_updates,
        stage3a_updates=args.stage3a_updates,
        stage3b_updates=args.stage3b_updates,
        arena_episodes=args.arena_episodes,
        seed=args.seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
