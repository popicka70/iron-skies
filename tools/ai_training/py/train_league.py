#!/usr/bin/env python3
"""Self-play league trainer and round-robin tournament for Spec 0036 Step 6.

Trains three distinct fighter personalities (turn-fighter, boom-and-zoom, survival-first)
against a mixed league of frozen checkpoints and PursuitPilot, then evaluates all four
shipped ISPN policies in a round-robin C# --arena tournament.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time

from iron_skies_env import ensure_training_env_dll, find_repo_root
from train_ppo import run_arena_eval, train_ppo

DEFAULT_POOL = "spitfire-mk9,bf109-g6,fw190-a8,p51d-25"

PERSONALITY_SPECS: tuple[tuple[str, str, int], ...] = (
    ("turn", "fighter_turn.ispn", 36101),
    ("bnz", "fighter_bnz.ispn", 36202),
    ("survivor", "fighter_survivor.ispn", 36303),
)


def _export_bc(
    dll: Path,
    root: Path,
    out_path: Path,
    reward_profile: str,
    episodes: int,
    max_steps: int,
    pool: str,
    opponent_policies: list[Path],
    opponent_policy_prob: float,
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
        reward_profile,
        "--bc-episodes",
        str(episodes),
        "--max-steps",
        str(max_steps),
        "--aircraft-pool",
        pool,
        "--opponent-pool",
        pool,
    ]
    if opponent_policies:
        cmd.extend([
            "--opponent-policy",
            ",".join(str(p) for p in opponent_policies),
            "--opponent-policy-prob",
            str(opponent_policy_prob),
        ])
    if dagger_policy is not None:
        cmd.extend(["--dagger-policy", str(dagger_policy)])
    subprocess.run(cmd, cwd=str(root), check=True)


def run_league(
    policies_dir: Path,
    report_out: Path,
    bc_episodes: int = 100,
    bc_max_steps: int = 1000,
    ppo_updates: int = 20,
    bc_anchor_coef: float = 0.05,
    only_styles: set[str] | None = None,
    arena_episodes: int = 25,
    arena_max_steps: int = 3600,
    threads: int = 8,
    envs: int = 32,
    hidden: int = 64,
    pool: str = DEFAULT_POOL,
) -> dict[str, object]:
    t0 = time.perf_counter()
    root = find_repo_root()
    dll = ensure_training_env_dll(root)
    policies_dir.mkdir(parents=True, exist_ok=True)
    report_out.parent.mkdir(parents=True, exist_ok=True)

    balanced_path = policies_dir / "fighter_v1.ispn"
    if not balanced_path.is_file():
        raise FileNotFoundError(f"Anchor balanced policy not found at {balanced_path}")

    league_pool: list[Path] = [balanced_path]
    trained: dict[str, dict[str, object]] = {}

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for style, filename, seed in PERSONALITY_SPECS:
            out_path = policies_dir / filename
            if only_styles is not None and style not in only_styles:
                if out_path.is_file():
                    league_pool.append(out_path)
                continue
            bc_r0 = tmp_dir / f"{style}_r0.isbc"
            bc_r1 = tmp_dir / f"{style}_r1.isbc"
            mlp_r0 = tmp_dir / f"{style}_r0.ispn"

            print(f"\n=== League Personality: {style} -> {filename} ===", flush=True)
            _export_bc(
                dll=dll,
                root=root,
                out_path=bc_r0,
                reward_profile=style,
                episodes=bc_episodes,
                max_steps=bc_max_steps,
                pool=pool,
                opponent_policies=league_pool,
                opponent_policy_prob=0.5,
            )
            train_ppo(
                out_path=mlp_r0,
                bc_data_path=bc_r0,
                seed=seed,
                num_envs=envs,
                threads=threads,
                rollout_steps=128,
                total_updates=0,
                bc_epochs=30,
                hidden=hidden,
                aircraft_pool=pool,
                opponent_pool=pool,
                reward_profile=style,
            )
            _export_bc(
                dll=dll,
                root=root,
                out_path=bc_r1,
                reward_profile=style,
                episodes=bc_episodes,
                max_steps=bc_max_steps,
                pool=pool,
                opponent_policies=league_pool,
                opponent_policy_prob=0.5,
                dagger_policy=mlp_r0,
            )
            stats = train_ppo(
                out_path=out_path,
                bc_data_path=f"{bc_r0},{bc_r1}",
                seed=seed + 10,
                num_envs=envs,
                threads=threads,
                rollout_steps=256,
                total_updates=ppo_updates,
                bc_epochs=35,
                bc_anchor_coef=bc_anchor_coef,
                max_steps_per_ep=1200,
                aircraft_pool=pool,
                opponent_pool=pool,
                reward_profile=style,
                opponent_policies=league_pool,
                opponent_policy_prob=0.5,
                arena_gate=True,
                hidden=hidden,
            )
            trained[style] = {"policy": str(out_path), "stats": stats}
            league_pool.append(out_path)

    # Round-robin arena tournament across all 4 policies + PursuitPilot.
    all_policies: list[tuple[str, Path]] = [
        ("balanced", balanced_path),
        ("turn", policies_dir / "fighter_turn.ispn"),
        ("bnz", policies_dir / "fighter_bnz.ispn"),
        ("survivor", policies_dir / "fighter_survivor.ispn"),
    ]

    vs_pursuit: dict[str, dict[str, object]] = {}
    round_robin: dict[str, dict[str, dict[str, object]]] = {}

    print("\n=== Round-Robin Arena Tournament ===", flush=True)
    for name, pol_path in all_policies:
        vs_pursuit[name] = run_arena_eval(
            pol_path,
            episodes=arena_episodes,
            max_steps=arena_max_steps,
            threads=threads,
            aircraft_pool=pool,
            opponent_pool=pool,
        )
        round_robin[name] = {}
        for opp_name, opp_path in all_policies:
            if name == opp_name:
                continue
            cmd = [
                "dotnet",
                "exec",
                str(dll),
                "--arena",
                "--policy",
                str(pol_path),
                "--opponent-policy",
                str(opp_path),
                "--episodes",
                str(arena_episodes),
                "--max-steps",
                str(arena_max_steps),
                "--threads",
                str(threads),
                "--aircraft-pool",
                pool,
                "--opponent-pool",
                pool,
            ]
            proc = subprocess.run(cmd, cwd=str(root), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            round_robin[name][opp_name] = json.loads(proc.stdout)

    report = {
        "elapsed_s": time.perf_counter() - t0,
        "pool": pool,
        "arena_episodes": arena_episodes,
        "arena_max_steps": arena_max_steps,
        "trained": trained,
        "vs_pursuit": vs_pursuit,
        "round_robin": round_robin,
    }
    report_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved league report to {report_out} in {report['elapsed_s']:.1f}s", flush=True)
    return report


def main() -> int:
    root = find_repo_root()
    parser = argparse.ArgumentParser(description="Train Iron Skies self-play personality league (Spec 0036 Step 6)")
    parser.add_argument("--policies-dir", type=Path, default=root / "game" / "assets" / "ai" / "policies")
    parser.add_argument("--report-out", type=Path, default=root / "build" / "ai_league" / "league_report.json")
    parser.add_argument("--bc-episodes", type=int, default=100)
    parser.add_argument("--bc-max-steps", type=int, default=1000)
    parser.add_argument("--updates", type=int, default=20)
    parser.add_argument("--bc-anchor-coef", type=float, default=0.05)
    parser.add_argument("--only", default=None)
    parser.add_argument("--arena-episodes", type=int, default=25)
    parser.add_argument("--arena-max-steps", type=int, default=3600)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--envs", type=int, default=32)
    parser.add_argument("--hidden", type=int, default=64)
    parser.add_argument("--pool", default=DEFAULT_POOL)
    args = parser.parse_args()

    only_styles = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    run_league(
        policies_dir=args.policies_dir,
        report_out=args.report_out,
        bc_episodes=args.bc_episodes,
        bc_max_steps=args.bc_max_steps,
        ppo_updates=args.updates,
        bc_anchor_coef=args.bc_anchor_coef,
        only_styles=only_styles,
        arena_episodes=args.arena_episodes,
        arena_max_steps=args.arena_max_steps,
        threads=args.threads,
        envs=args.envs,
        hidden=args.hidden,
        pool=args.pool,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
