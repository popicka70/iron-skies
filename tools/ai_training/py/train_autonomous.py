#!/usr/bin/env python3
"""Autonomous 5-stage RL + self-play curriculum trainer for Iron Skies (Spec 0036).

Zero human-in-the-loop demonstrations:
  Stage 0: 2-round algorithmic DAgger warm-start across all 8 scenarios + rolling hills.
  Stage 1: Low-altitude, terrain-clearance & Vne/Mcrit envelope mastery (--curriculum envelope).
  Stage 2: Close-gunnery mastery vs S-turn drone (--curriculum gunnery_drone).
  Stage 3: Close-gunnery vs full PursuitPilot (--curriculum gunnery).
  Stage 4a: Full 8-scenario BFM & envelope RL mastery vs PursuitPilot (--curriculum standard).
  Stage 4b: Self-play refinement against frozen checkpoints -> fighter_v1.ispn.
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
        f"[stage-eval] {label:16s} wins={int(summary['wins']):2d}/{int(summary['episodes'])} "
        f"losses={int(summary['losses']):2d} dec_wr={float(summary['decisive_win_rate']):.2f} "
        f"dmg={float(summary['mean_damage_dealt']):5.1f}/{float(summary['mean_damage_taken']):5.1f} "
        f"snaps={int(summary['wing_snaps'])} gcrash={int(summary.get('ground_crashes', 0))} "
        f"osped={int(summary.get('overspeed_episodes', 0))} "
        f"vne={float(summary.get('max_vne_ratio', 0.0)):.2f} "
        f"fire={float(summary.get('mean_fire_ratio', 0.0)):.3f}"
    )


def run_autonomous_training(
    out_path: Path,
    work_dir: Path,
    pool: str = DEFAULT_POOL,
    envs: int = 32,
    threads: int = 8,
    hidden: int = 80,
    bc_episodes: int = 180,
    bc_max_steps: int = 1200,
    stage1_updates: int = 100,
    stage2_updates: int = 60,
    stage3_updates: int = 100,
    stage4a_updates: int = 140,
    stage4b_updates: int = 100,
    arena_episodes: int = 48,
    seed: int = 36300,
) -> dict[str, object]:
    t0 = time.perf_counter()
    root = find_repo_root()
    dll = ensure_training_env_dll(root)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bc_r0 = work_dir / "stage0_r0.isbc"
    bc_r1 = work_dir / "stage0_r1.isbc"
    bc_r2 = work_dir / "stage0_r2.isbc"
    bc_all = f"{bc_r0},{bc_r1},{bc_r2}"
    stage0_r0_path = work_dir / "stage0_r0.ispn"
    stage0_r1_path = work_dir / "stage0_r1.ispn"
    stage0_path = work_dir / "stage0_bc.ispn"
    stage1_path = work_dir / "stage1_envelope.ispn"
    stage2_path = work_dir / "stage2_drone.ispn"
    stage3_path = work_dir / "stage3_gunnery.ispn"
    stage4a_path = work_dir / "stage4a_bfm.ispn"

    print("=== Stage 0: 3-Round Algorithmic DAgger 8-Scenario Warm-Start ===", flush=True)
    _export_bc(dll, root, bc_r0, episodes=bc_episodes, max_steps=bc_max_steps, pool=pool)
    train_ppo(
        out_path=stage0_r0_path,
        bc_data_path=bc_r0,
        seed=seed,
        num_envs=envs,
        threads=threads,
        rollout_steps=128,
        total_updates=0,
        bc_epochs=30,
        aircraft_pool=pool,
        opponent_pool=pool,
        hidden=hidden,
    )
    _export_bc(dll, root, bc_r1, episodes=bc_episodes, max_steps=bc_max_steps, pool=pool, dagger_policy=stage0_r0_path)
    train_ppo(
        out_path=stage0_r1_path,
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
    _export_bc(dll, root, bc_r2, episodes=bc_episodes, max_steps=bc_max_steps, pool=pool, dagger_policy=stage0_r1_path)
    s0_stats = train_ppo(
        out_path=stage0_path,
        bc_data_path=bc_all,
        seed=seed + 2,
        num_envs=envs,
        threads=threads,
        rollout_steps=128,
        total_updates=0,
        bc_epochs=35,
        aircraft_pool=pool,
        opponent_pool=pool,
        hidden=hidden,
    )
    s0_eval = run_arena_eval(
        stage0_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage0_dagger", s0_eval), flush=True)

    print("\n=== Stage 1: Low-Alt, Terrain Clearance & Vne/Mcrit Envelope RL ===", flush=True)
    s1_stats = train_ppo(
        out_path=stage1_path,
        bc_data_path=bc_all,
        init_policy_path=stage0_path,
        seed=seed + 3,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage1_updates,
        bc_epochs=0,
        bc_anchor_coef=0.10,
        actor_lr=8e-5,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.6,
        max_steps_per_ep=2400,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="envelope",
        arena_gate=True,
        eval_interval=25,
        hidden=hidden,
    )
    s1_eval = run_arena_eval(
        stage1_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage1_envelope", s1_eval), flush=True)

    print("\n=== Stage 2: Gunnery Mastery vs S-Turn Drone ===", flush=True)
    s2_stats = train_ppo(
        out_path=stage2_path,
        bc_data_path=bc_all,
        init_policy_path=stage1_path,
        seed=seed + 4,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage2_updates,
        bc_epochs=0,
        bc_anchor_coef=0.10,
        actor_lr=7e-5,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.65,
        max_steps_per_ep=600,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="gunnery_drone",
        arena_gate=True,
        eval_interval=30,
        hidden=hidden,
    )
    s2_eval = run_arena_eval(
        stage2_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage2_drone", s2_eval), flush=True)

    print("\n=== Stage 3: Close-Gunnery RL vs PursuitPilot ===", flush=True)
    s3_stats = train_ppo(
        out_path=stage3_path,
        bc_data_path=bc_all,
        init_policy_path=stage2_path,
        seed=seed + 5,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage3_updates,
        bc_epochs=0,
        bc_anchor_coef=0.10,
        actor_lr=7e-5,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.65,
        max_steps_per_ep=900,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="gunnery",
        arena_gate=True,
        eval_interval=25,
        hidden=hidden,
    )
    s3_eval = run_arena_eval(
        stage3_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage3_gunnery", s3_eval), flush=True)

    print("\n=== Stage 4a: Full 8-Scenario BFM & Envelope RL vs PursuitPilot ===", flush=True)
    s4a_stats = train_ppo(
        out_path=stage4a_path,
        bc_data_path=bc_all,
        init_policy_path=stage3_path,
        seed=seed + 6,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage4a_updates,
        bc_epochs=0,
        bc_anchor_coef=0.10,
        actor_lr=6e-5,
        critic_lr=4e-4,
        target_kl=0.03,
        init_log_std=-1.65,
        max_steps_per_ep=2400,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="standard",
        arena_gate=True,
        eval_interval=35,
        hidden=hidden,
    )
    s4a_eval = run_arena_eval(
        stage4a_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage4a_bfm", s4a_eval), flush=True)

    print("\n=== Stage 4b: Self-Play Refinement -> fighter_v1.ispn ===", flush=True)
    s4b_stats = train_ppo(
        out_path=out_path,
        bc_data_path=bc_all,
        init_policy_path=stage4a_path,
        seed=seed + 7,
        num_envs=envs,
        threads=threads,
        rollout_steps=256,
        total_updates=stage4b_updates,
        bc_epochs=0,
        bc_anchor_coef=0.06,
        actor_lr=4e-5,
        critic_lr=3e-4,
        target_kl=0.03,
        init_log_std=-1.75,
        max_steps_per_ep=2400,
        aircraft_pool=pool,
        opponent_pool=pool,
        reward_profile="balanced",
        curriculum="standard",
        opponent_policies=[stage3_path, stage4a_path],
        opponent_policy_prob=0.5,
        arena_gate=True,
        eval_interval=25,
        hidden=hidden,
    )
    s4b_eval = run_arena_eval(
        out_path, episodes=arena_episodes, max_steps=3600, threads=threads,
        aircraft_pool=pool, opponent_pool=pool,
    )
    print(_format_arena_line("stage4b_final", s4b_eval), flush=True)

    report = {
        "elapsed_s": time.perf_counter() - t0,
        "pool": pool,
        "stages": {
            "stage0_dagger": {"train": s0_stats, "arena": s0_eval},
            "stage1_envelope": {"train": s1_stats, "arena": s1_eval},
            "stage2_drone": {"train": s2_stats, "arena": s2_eval},
            "stage3_gunnery": {"train": s3_stats, "arena": s3_eval},
            "stage4a_bfm": {"train": s4a_stats, "arena": s4a_eval},
            "stage4b_selfplay": {"train": s4b_stats, "arena": s4b_eval},
        },
    }
    report_path = work_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved autonomous training report to {report_path} in {report['elapsed_s']:.1f}s", flush=True)
    return report


def main() -> int:
    root = find_repo_root()
    parser = argparse.ArgumentParser(description="Autonomous 5-stage RL + self-play trainer (zero human teacher)")
    parser.add_argument("--out", type=Path, default=root / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn")
    parser.add_argument("--work-dir", type=Path, default=root / "build" / "ai_autonomous")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--envs", type=int, default=32)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--hidden", type=int, default=80)
    parser.add_argument("--bc-episodes", type=int, default=180)
    parser.add_argument("--bc-max-steps", type=int, default=1200)
    parser.add_argument("--stage1-updates", type=int, default=100)
    parser.add_argument("--stage2-updates", type=int, default=60)
    parser.add_argument("--stage3-updates", type=int, default=100)
    parser.add_argument("--stage4a-updates", type=int, default=140)
    parser.add_argument("--stage4b-updates", type=int, default=100)
    parser.add_argument("--arena-episodes", type=int, default=48)
    parser.add_argument("--seed", type=int, default=36300)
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
        stage3_updates=args.stage3_updates,
        stage4a_updates=args.stage4a_updates,
        stage4b_updates=args.stage4b_updates,
        arena_episodes=args.arena_episodes,
        seed=args.seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
