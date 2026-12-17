#!/usr/bin/env python3
"""Render visual 1v1 combat flight diagnostics (PNGs) for Iron Skies ISPN policies."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from iron_skies_env import IronSkiesVecEnv, SCENARIO_NAMES, find_repo_root
from policy_io import forward_ispn, load_ispn

DEFAULT_POLICIES: tuple[tuple[str, str], ...] = (
    ("balanced", "fighter_v1.ispn"),
    ("turn", "fighter_turn.ispn"),
    ("bnz", "fighter_bnz.ispn"),
    ("survivor", "fighter_survivor.ispn"),
)


def rollout_duel(
    pol_path: Path,
    scenario_id: int,
    max_steps: int = 1800,
    seed: int = 36500,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
) -> dict[str, object]:
    policy = load_ispn(pol_path)
    t_sec: list[float] = []
    speed: list[float] = []
    alt: list[float] = []
    agl_m: list[float] = []
    proj_agl4s_m: list[float] = []
    vne_ratio: list[float] = []
    mach_ratio: list[float] = []
    g_limit_ratio: list[float] = []
    twr: list[float] = []
    load_g: list[float] = []
    elev_cmd: list[float] = []
    ail_cmd: list[float] = []
    rng_m: list[float] = []
    align: list[float] = []
    fire: list[int] = []
    ammo_frac: list[float] = []
    rewards: list[float] = []
    outcome = 0

    with IronSkiesVecEnv(
        num_envs=1,
        threads=1,
        max_steps=max_steps,
        aircraft=aircraft,
        opponent=opponent,
        scenario=scenario_id,
    ) as env:
        obs, _ = env.reset(seed=seed, options={"scenario": scenario_id})
        for step in range(max_steps):
            act = forward_ispn(policy, obs).astype(np.float32)
            is_fire = int(act[0, 4] > 0.0 and obs[0, 14] > 0.0)
            pre_obs = obs
            obs, rew, term, trunc, info = env.step(act)
            done = bool(term[0] or trunc[0])
            rec = pre_obs if done else obs

            t_sec.append((step + 1) / 30.0)
            speed.append(float(rec[0, 0]) * 250.0)
            alt.append(float(rec[0, 1]) * 10000.0)
            agl_m.append(float(rec[0, 32]) * 2000.0)
            proj_agl4s_m.append(float(rec[0, 33]) * 1000.0)
            vne_ratio.append(float(rec[0, 34]))
            mach_ratio.append(float(rec[0, 35]))
            g_limit_ratio.append(float(rec[0, 36]))
            twr.append(float(rec[0, 37]))
            load_g.append(float(rec[0, 5]) * 8.0 + 1.0)
            elev_cmd.append(float(act[0, 0]))
            ail_cmd.append(float(act[0, 1]))
            known = bool(rec[0, 22] > 0.5)
            rng_m.append(float(rec[0, 27]) * 4000.0 if known else float("nan"))
            align.append(float(rec[0, 24]) if known else float("nan"))
            ammo_frac.append(float(rec[0, 14]))
            fire.append(is_fire)
            rewards.append(float(rew[0]))
            if done:
                outcome = int(info["outcome"][0])
                break

    outcome_str = {0: "DRAW", 1: "WIN", 2: "LOSS", 3: "MUTUAL"}.get(outcome, "UNK")
    return {
        "scenario": SCENARIO_NAMES[scenario_id],
        "outcome": outcome_str,
        "steps": len(t_sec),
        "t": np.asarray(t_sec, dtype=np.float64),
        "speed": np.asarray(speed, dtype=np.float64),
        "alt": np.asarray(alt, dtype=np.float64),
        "agl_m": np.asarray(agl_m, dtype=np.float64),
        "proj_agl4s_m": np.asarray(proj_agl4s_m, dtype=np.float64),
        "vne_ratio": np.asarray(vne_ratio, dtype=np.float64),
        "mach_ratio": np.asarray(mach_ratio, dtype=np.float64),
        "g_limit_ratio": np.asarray(g_limit_ratio, dtype=np.float64),
        "twr": np.asarray(twr, dtype=np.float64),
        "load_g": np.asarray(load_g, dtype=np.float64),
        "elev": np.asarray(elev_cmd, dtype=np.float64),
        "ail": np.asarray(ail_cmd, dtype=np.float64),
        "range_m": np.asarray(rng_m, dtype=np.float64),
        "align": np.asarray(align, dtype=np.float64),
        "fire": np.asarray(fire, dtype=np.int32),
        "ammo_frac": np.asarray(ammo_frac, dtype=np.float64),
        "total_reward": float(np.sum(rewards)),
        "fire_ratio": float(np.mean(fire)) if fire else 0.0,
    }


def render_policy_png(
    name: str,
    pol_path: Path,
    out_png: Path,
    max_steps: int = 1800,
    seed: int = 36500,
) -> dict[str, object]:
    pursuit = rollout_duel(pol_path, scenario_id=0, max_steps=max_steps, seed=seed)
    low_alt = rollout_duel(pol_path, scenario_id=5, max_steps=max_steps, seed=seed + 5)
    dive_cap = rollout_duel(pol_path, scenario_id=6, max_steps=max_steps, seed=seed + 6)

    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.0), dpi=120)
    fig.suptitle(
        f"Iron Skies Policy Envelope & BFM Review: {name} ({pol_path.name}) | Spitfire Mk IX vs Bf 109 G-6",
        fontsize=12.5,
        fontweight="bold",
    )

    # Panel 1: Low-Altitude AGL Clearance & Projected Terrain Horizon
    ax = axes[0, 0]
    ax.plot(low_alt["t"], low_alt["agl_m"], color="#1f77b4", label="AGL LowAltDogfight (m)")
    ax.plot(low_alt["t"], low_alt["proj_agl4s_m"], color="#17becf", linestyle="--", label="4s Ahead AGL (m)")
    ax.plot(pursuit["t"], pursuit["agl_m"], color="#7f7f7f", alpha=0.6, label="AGL Pursuit (m)")
    ax.axhline(80.0, color="#d62728", linestyle=":", linewidth=1.1, label="80 m AGL hard buffer")
    ax.set_title("Low-Altitude Rolling-Hill Clearance")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Height Above Terrain (m)")
    ax.set_ylim(bottom=0.0)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7.5, loc="best")

    # Panel 2: Vne / Mcrit Envelope Discipline & Load Factor
    ax = axes[0, 1]
    ax2 = ax.twinx()
    l1 = ax.plot(dive_cap["t"], dive_cap["vne_ratio"], color="#d62728", label="IAS / Vne (DiveCap)")
    l2 = ax.plot(dive_cap["t"], dive_cap["mach_ratio"], color="#ff7f0e", linestyle="--", label="Mach / Mcrit (DiveCap)")
    l3 = ax.plot(pursuit["t"], pursuit["vne_ratio"], color="#9467bd", alpha=0.65, label="IAS / Vne (Pursuit)")
    ax.axhline(1.00, color="#000000", linestyle=":", linewidth=1.2, label="1.00 Vne / Mcrit Limit")
    l4 = ax2.plot(low_alt["t"], low_alt["load_g"], color="#2ca02c", alpha=0.75, label="Load G (LowAlt)")
    ax.set_title("Dive Speed Cap (Vne / Mcrit) & G Load")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Normalized Limit Ratio (Vne / Mcrit)")
    ax2.set_ylabel("Load Factor (G)", color="#2ca02c")
    ax.grid(True, alpha=0.3)
    lines = l1 + l2 + l3 + l4
    ax.legend(lines, [l.get_label() for l in lines], fontsize=7.0, loc="best")

    # Panel 3: Slant Range & Firing Burst Timeline
    ax = axes[1, 0]
    ax.plot(pursuit["t"], pursuit["range_m"], color="#9467bd", label="Range Pursuit (m)")
    ax.plot(low_alt["t"], low_alt["range_m"], color="#1f77b4", linestyle="--", label="Range LowAlt (m)")
    p_fire = pursuit["fire"] > 0
    if np.any(p_fire):
        ax.scatter(
            pursuit["t"][p_fire],
            pursuit["range_m"][p_fire],
            color="#e31a1c",
            s=14,
            zorder=5,
            label="Guns Firing (Pursuit)",
        )
    l_fire = low_alt["fire"] > 0
    if np.any(l_fire):
        ax.scatter(
            low_alt["t"][l_fire],
            low_alt["range_m"][l_fire],
            color="#ff7f00",
            marker="^",
            s=14,
            zorder=5,
            label="Guns Firing (LowAlt)",
        )
    ax.axhline(380.0, color="#7f7f7f", linestyle=":", linewidth=1.0, label="Effective convergence <= 380 m")
    ax.set_title("Slant Range & Gun Burst Discipline")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Range (m)")
    ax.set_ylim(bottom=0.0)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7.5, loc="best")

    # Panel 4: Summary Metrics & Controls Trace
    ax = axes[1, 1]
    ax.plot(low_alt["t"], low_alt["elev"], color="#17becf", alpha=0.85, label="Elevator cmd (LowAlt)")
    ax.plot(low_alt["t"], low_alt["ail"], color="#bcbd22", alpha=0.85, label="Aileron cmd (LowAlt)")
    summary_text = (
        f"Pursuit:  {pursuit['outcome']} ({pursuit['steps']/30.0:.1f}s) | minAGL={float(np.min(pursuit['agl_m'])):.0f}m | maxVne={float(np.max(pursuit['vne_ratio'])):.2f}\n"
        f"LowAlt:   {low_alt['outcome']} ({low_alt['steps']/30.0:.1f}s) | minAGL={float(np.min(low_alt['agl_m'])):.0f}m | maxG={float(np.max(low_alt['load_g'])):.2f}\n"
        f"DiveCap:  {dive_cap['outcome']} ({dive_cap['steps']/30.0:.1f}s) | maxVne={float(np.max(dive_cap['vne_ratio'])):.2f} | maxM={float(np.max(dive_cap['mach_ratio'])):.2f}"
    )
    ax.set_title("Stick Commands & Safety Summary")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Normalized Command [-1, 1]")
    ax.set_ylim(-1.15, 1.15)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7.5, loc="upper right")
    ax.text(
        0.02,
        0.04,
        summary_text,
        transform=ax.transAxes,
        fontsize=7.5,
        family="monospace",
        bbox={"facecolor": "#f7f7f7", "edgecolor": "#cccccc", "alpha": 0.9},
    )

    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.95))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)
    return {
        "name": name,
        "png": str(out_png),
        "pursuit_outcome": pursuit["outcome"],
        "low_alt_outcome": low_alt["outcome"],
        "dive_cap_outcome": dive_cap["outcome"],
        "min_agl_m": float(np.min(low_alt["agl_m"])),
        "max_vne_ratio": float(np.max(dive_cap["vne_ratio"])),
    }


def main() -> int:
    root = find_repo_root()
    parser = argparse.ArgumentParser(description="Render visual 1v1 duel diagnostic PNGs for trained ISPN policies")
    parser.add_argument("--policies-dir", type=Path, default=root / "game" / "assets" / "ai" / "policies")
    parser.add_argument("--out-dir", type=Path, default=root / "build" / "ai_visual_review")
    parser.add_argument("--max-steps", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=36500)
    args = parser.parse_args()

    rendered: list[Path] = []
    for name, fname in DEFAULT_POLICIES:
        pol_path = args.policies_dir / fname
        if not pol_path.is_file():
            continue
        out_png = args.out_dir / f"{name}_duel.png"
        info = render_policy_png(name, pol_path, out_png, max_steps=args.max_steps, seed=args.seed)
        rendered.append(out_png)
        print(
            f"[visual] {name}: Pursuit={info['pursuit_outcome']}, LowAlt={info['low_alt_outcome']} "
            f"(minAGL={info['min_agl_m']:.0f}m), DiveCap={info['dive_cap_outcome']} "
            f"(maxVne={info['max_vne_ratio']:.2f}) -> {out_png}"
        )

    if len(rendered) >= 2:
        imgs = [Image.open(p).convert("RGB") for p in rendered[:4]]
        w, h = imgs[0].size
        grid = Image.new("RGB", (w * 2, h * 2), (255, 255, 255))
        for idx, img in enumerate(imgs):
            grid.paste(img, ((idx % 2) * w, (idx // 2) * h))
        grid_path = args.out_dir / "all_policies_summary.png"
        grid.save(grid_path)
        print(f"[visual] Saved 2x2 summary grid -> {grid_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
