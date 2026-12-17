#!/usr/bin/env python3
"""Pure-NumPy PPO trainer with behavioral-cloning warm start, style anchoring, and self-play (Spec 0036 Steps 4, 6, 7).

Trains a compact 32 -> H (tanh) -> H (tanh) -> 5 (tanh) fighter policy inside the real
batched ``IronSkiesVecEnv`` across all five training scenarios (Pursuit, NeutralMerge,
DefensiveBreak, EnergyRecovery, DamagedFlight) and exports versioned ``ISPN`` v1 weights
loadable by ``PolicyNetwork.cs``.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np

from iron_skies_env import ACT_DIM, OBS_DIM, IronSkiesVecEnv, ensure_training_env_dll, find_repo_root
from policy_io import ACT_LINEAR, ACT_TANH, PolicyData, PolicyLayerData, load_bc_dataset, load_ispn, save_ispn


def load_bc_datasets(bc_data: Path | str | None) -> tuple[np.ndarray, np.ndarray]:
    if bc_data is None:
        return np.zeros((0, OBS_DIM), dtype=np.float32), np.zeros((0, ACT_DIM), dtype=np.float32)
    raw = str(bc_data)
    paths = [Path(p.strip()) for p in raw.split(",") if p.strip()]
    obs_list: list[np.ndarray] = []
    act_list: list[np.ndarray] = []
    for p in paths:
        if p.is_file():
            o, a = load_bc_dataset(p)
            obs_list.append(o)
            act_list.append(a)
    if not obs_list:
        return np.zeros((0, OBS_DIM), dtype=np.float32), np.zeros((0, ACT_DIM), dtype=np.float32)
    if len(obs_list) == 1:
        return obs_list[0], act_list[0]
    return np.concatenate(obs_list, axis=0), np.concatenate(act_list, axis=0)


def run_arena_eval(
    policy_path: Path,
    episodes: int = 25,
    max_steps: int = 3600,
    threads: int = 8,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
    aircraft_pool: str | None = None,
    opponent_pool: str | None = None,
    seed: int = 77001,
) -> dict[str, object]:
    root = find_repo_root()
    dll = ensure_training_env_dll(root)
    cmd = [
        "dotnet",
        "exec",
        str(dll),
        "--arena",
        "--policy",
        str(policy_path),
        "--episodes",
        str(episodes),
        "--max-steps",
        str(max_steps),
        "--threads",
        str(threads),
        "--seed",
        str(seed),
        "--aircraft",
        aircraft,
        "--opponent",
        opponent,
    ]
    if aircraft_pool:
        cmd.extend(["--aircraft-pool", aircraft_pool])
    if opponent_pool:
        cmd.extend(["--opponent-pool", opponent_pool])
    proc = subprocess.run(cmd, cwd=str(root), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return json.loads(proc.stdout)


def _arena_score_key(summary: dict[str, object]) -> tuple[int, float, float]:
    snaps = int(summary.get("wing_snaps", 0))
    wins = int(summary.get("wins", 0))
    losses = int(summary.get("losses", 0))
    dealt = float(summary.get("mean_damage_dealt", 0.0))
    taken = float(summary.get("mean_damage_taken", 0.0))
    return (1 if snaps == 0 else -snaps, float(wins - losses), dealt - taken)


def _orthogonal_init(rng: np.random.Generator, out_dim: int, in_dim: int, gain: float) -> np.ndarray:
    mat = rng.standard_normal((out_dim, in_dim))
    q, _ = np.linalg.qr(mat.T if out_dim < in_dim else mat, mode="reduced")
    q = q.T if out_dim < in_dim else q
    return (gain * q[:out_dim, :in_dim]).astype(np.float64)


class AdamOptimizer:
    def __init__(self, shapes: list[tuple[int, ...]], lr: float = 3e-4, beta1: float = 0.9, beta2: float = 0.999) -> None:
        self.base_lr = lr
        self.lr = lr
        self.beta1 = beta1
        self.beta2 = beta2
        self.eps = 1e-8
        self.t = 0
        self.m = [np.zeros(s, dtype=np.float64) for s in shapes]
        self.v = [np.zeros(s, dtype=np.float64) for s in shapes]

    def step(self, params: list[np.ndarray], grads: list[np.ndarray], max_grad_norm: float = 0.5) -> float:
        sq_sum = sum(float(np.sum(g * g)) for g in grads)
        norm = float(np.sqrt(sq_sum))
        scale = min(1.0, max_grad_norm / max(norm, 1e-12))

        self.t += 1
        bc1 = 1.0 - (self.beta1 ** self.t)
        bc2 = 1.0 - (self.beta2 ** self.t)
        for i, (p, g_raw) in enumerate(zip(params, grads)):
            g = g_raw * scale
            self.m[i] = self.beta1 * self.m[i] + (1.0 - self.beta1) * g
            self.v[i] = self.beta2 * self.v[i] + (1.0 - self.beta2) * (g * g)
            m_hat = self.m[i] / bc1
            v_hat = self.v[i] / bc2
            p -= self.lr * m_hat / (np.sqrt(v_hat) + self.eps)
        return norm


@dataclass
class ActorCriticMlp:
    obs_mean: np.ndarray
    obs_inv_std: np.ndarray
    actor_weights: list[np.ndarray]
    actor_biases: list[np.ndarray]
    critic_weights: list[np.ndarray]
    critic_biases: list[np.ndarray]
    log_std: np.ndarray

    @classmethod
    def create(
        cls,
        seed: int,
        hidden: int = 48,
        obs_mean: np.ndarray | None = None,
        obs_inv_std: np.ndarray | None = None,
        init_policy: PolicyData | None = None,
    ) -> ActorCriticMlp:
        rng = np.random.default_rng(seed)
        sqrt2 = float(np.sqrt(2.0))
        if init_policy is not None:
            if init_policy.obs_dim != OBS_DIM or init_policy.act_dim != ACT_DIM:
                raise ValueError(
                    f"Init policy dims {init_policy.obs_dim}->{init_policy.act_dim} != {OBS_DIM}->{ACT_DIM}"
                )
            actor_w = [layer.weights.astype(np.float64).copy() for layer in init_policy.layers]
            actor_b = [layer.biases.astype(np.float64).copy() for layer in init_policy.layers]
            critic_hidden = actor_w[0].shape[0]
            mean = (
                init_policy.obs_mean.astype(np.float64).copy()
                if init_policy.obs_mean is not None
                else np.zeros(OBS_DIM, dtype=np.float64)
            )
            inv_std = (
                init_policy.obs_inv_std.astype(np.float64).copy()
                if init_policy.obs_inv_std is not None
                else np.ones(OBS_DIM, dtype=np.float64)
            )
            log_std = np.full(ACT_DIM, -1.35, dtype=np.float64)
        else:
            critic_hidden = hidden
            actor_w = [
                _orthogonal_init(rng, hidden, OBS_DIM, sqrt2),
                _orthogonal_init(rng, hidden, hidden, sqrt2),
                _orthogonal_init(rng, ACT_DIM, hidden, 0.05),
            ]
            actor_b = [
                np.zeros(hidden, dtype=np.float64),
                np.zeros(hidden, dtype=np.float64),
                np.zeros(ACT_DIM, dtype=np.float64),
            ]
            mean = np.zeros(OBS_DIM, dtype=np.float64) if obs_mean is None else obs_mean.astype(np.float64).copy()
            inv_std = np.ones(OBS_DIM, dtype=np.float64) if obs_inv_std is None else obs_inv_std.astype(np.float64).copy()
            log_std = np.full(ACT_DIM, -1.2, dtype=np.float64)

        critic_w = [
            _orthogonal_init(rng, critic_hidden, OBS_DIM, sqrt2),
            _orthogonal_init(rng, critic_hidden, critic_hidden, sqrt2),
            _orthogonal_init(rng, 1, critic_hidden, 1.0),
        ]
        critic_b = [
            np.zeros(critic_hidden, dtype=np.float64),
            np.zeros(critic_hidden, dtype=np.float64),
            np.zeros(1, dtype=np.float64),
        ]
        return cls(mean, inv_std, actor_w, actor_b, critic_w, critic_b, log_std)

    def normalize(self, obs: np.ndarray) -> np.ndarray:
        x = np.asarray(obs, dtype=np.float64)
        x = np.where(np.isfinite(x), x, 0.0)
        return np.clip((x - self.obs_mean) * self.obs_inv_std, -10.0, 10.0)

    def forward_actor_cache(self, x_norm: np.ndarray) -> tuple[np.ndarray, list[np.ndarray]]:
        acts = [x_norm]
        h = x_norm
        for w, b in zip(self.actor_weights, self.actor_biases):
            h = np.tanh(h @ w.T + b)
            acts.append(h)
        return h, acts

    def forward_critic_cache(self, x_norm: np.ndarray) -> tuple[np.ndarray, list[np.ndarray]]:
        acts = [x_norm]
        h = x_norm
        for idx, (w, b) in enumerate(zip(self.critic_weights, self.critic_biases)):
            z = h @ w.T + b
            h = np.tanh(z) if idx < len(self.critic_weights) - 1 else z
            acts.append(h)
        return h[:, 0], acts

    def backward_actor(self, acts: list[np.ndarray], grad_mu: np.ndarray) -> tuple[list[np.ndarray], list[np.ndarray]]:
        gw = [np.empty_like(w) for w in self.actor_weights]
        gb = [np.empty_like(b) for b in self.actor_biases]
        delta = grad_mu * (1.0 - acts[-1] * acts[-1])
        for idx in range(len(self.actor_weights) - 1, -1, -1):
            a_prev = acts[idx]
            gw[idx] = delta.T @ a_prev
            gb[idx] = np.sum(delta, axis=0)
            if idx > 0:
                da = delta @ self.actor_weights[idx]
                delta = da * (1.0 - a_prev * a_prev)
        return gw, gb

    def backward_critic(self, acts: list[np.ndarray], grad_v: np.ndarray) -> tuple[list[np.ndarray], list[np.ndarray]]:
        gw = [np.empty_like(w) for w in self.critic_weights]
        gb = [np.empty_like(b) for b in self.critic_biases]
        delta = grad_v[:, None]
        for idx in range(len(self.critic_weights) - 1, -1, -1):
            a_prev = acts[idx]
            gw[idx] = delta.T @ a_prev
            gb[idx] = np.sum(delta, axis=0)
            if idx > 0:
                da = delta @ self.critic_weights[idx]
                delta = da * (1.0 - a_prev * a_prev)
        return gw, gb

    def actor_params(self) -> list[np.ndarray]:
        return [*self.actor_weights, *self.actor_biases, self.log_std]

    def critic_params(self) -> list[np.ndarray]:
        return [*self.critic_weights, *self.critic_biases]

    def to_policy_data(self, aircraft_data_hash: int = 0) -> PolicyData:
        layers = [
            PolicyLayerData(
                in_dim=w.shape[1],
                out_dim=w.shape[0],
                activation=ACT_TANH,
                weights=w.copy(),
                biases=b.copy(),
            )
            for w, b in zip(self.actor_weights, self.actor_biases)
        ]
        return PolicyData(
            obs_dim=OBS_DIM,
            act_dim=ACT_DIM,
            layers=layers,
            obs_mean=self.obs_mean.copy(),
            obs_inv_std=self.obs_inv_std.copy(),
            aircraft_data_hash=aircraft_data_hash,
        )


def run_bc_warmstart(
    model: ActorCriticMlp,
    obs_bc: np.ndarray,
    act_bc: np.ndarray,
    epochs: int,
    batch_size: int,
    lr: float,
    rng: np.random.Generator,
) -> float:
    if epochs <= 0 or len(obs_bc) == 0:
        return 0.0
    params = [*model.actor_weights, *model.actor_biases]
    opt = AdamOptimizer([p.shape for p in params], lr=lr)
    n = len(obs_bc)
    x_all = model.normalize(obs_bc)
    y_all = np.asarray(act_bc, dtype=np.float64)
    last_mse = 0.0
    for ep in range(epochs):
        frac = ep / max(1, epochs - 1) if epochs > 1 else 0.0
        opt.lr = lr * (0.15 + 0.85 * 0.5 * (1.0 + math.cos(math.pi * frac)))
        perm = rng.permutation(n)
        epoch_loss = 0.0
        batches = 0
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            xb = x_all[idx]
            yb = y_all[idx]
            mu, acts = model.forward_actor_cache(xb)
            diff = mu - yb
            mse = float(np.mean(diff * diff))
            # Up-weight rare positive firing frames on channel 4 so gun trigger learns crisply.
            fire_weights = np.ones((len(idx), ACT_DIM), dtype=np.float64)
            fire_weights[:, 4] = np.where(yb[:, 4] > 0.0, 6.0, 1.0)
            grad_mu = (2.0 / (len(idx) * ACT_DIM)) * diff * fire_weights
            gw, gb = model.backward_actor(acts, grad_mu)
            opt.step(params, [*gw, *gb], max_grad_norm=1.0)
            epoch_loss += mse
            batches += 1
        last_mse = epoch_loss / max(1, batches)
        if ep == 0 or ep == epochs - 1 or (ep + 1) % max(1, epochs // 4) == 0:
            print(f"[bc] epoch {ep + 1}/{epochs} mse={last_mse:.5f}", flush=True)
    return last_mse


def train_ppo(
    out_path: Path,
    bc_data_path: Path | str | None,
    seed: int = 36004,
    num_envs: int = 16,
    threads: int = 4,
    rollout_steps: int = 128,
    total_updates: int = 16,
    ppo_epochs: int = 4,
    minibatch_size: int = 256,
    bc_epochs: int = 12,
    bc_lr: float = 1e-3,
    actor_lr: float = 2e-5,
    critic_lr: float = 3e-4,
    gamma: float = 0.99,
    gae_lambda: float = 0.95,
    clip_eps: float = 0.2,
    entropy_coef: float = 0.001,
    target_kl: float = 0.03,
    critic_warmup_updates: int | None = None,
    max_steps_per_ep: int = 1800,
    aircraft: str = "spitfire-mk9",
    opponent: str = "bf109-g6",
    aircraft_pool: str | None = None,
    opponent_pool: str | None = None,
    reward_profile: str = "balanced",
    opponent_policies: str | list[str | Path] | None = None,
    opponent_policy_prob: float = 0.0,
    init_policy_path: Path | None = None,
    bc_anchor_coef: float = 0.0,
    arena_gate: bool = False,
    hidden: int = 48,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)

    init_policy = load_ispn(init_policy_path) if init_policy_path is not None and init_policy_path.is_file() else None

    obs_bc, act_bc = load_bc_datasets(bc_data_path)
    if len(obs_bc) > 0:
        obs_mean = np.mean(obs_bc.astype(np.float64), axis=0)
        obs_std = np.std(obs_bc.astype(np.float64), axis=0)
        obs_inv_std = np.where(obs_std > 1e-3, 1.0 / np.maximum(obs_std, 1e-2), 1.0)
    else:
        obs_mean = np.zeros(OBS_DIM, dtype=np.float64)
        obs_inv_std = np.ones(OBS_DIM, dtype=np.float64)

    model = ActorCriticMlp.create(
        seed=seed,
        hidden=hidden,
        obs_mean=obs_mean,
        obs_inv_std=obs_inv_std,
        init_policy=init_policy,
    )
    bc_mse = run_bc_warmstart(model, obs_bc, act_bc, epochs=bc_epochs, batch_size=256, lr=bc_lr, rng=rng)
    warmstarted = (bc_epochs > 0 and len(obs_bc) > 0) or init_policy is not None
    if warmstarted:
        model.log_std[:] = -2.1
    pre_ppo_policy = model.to_policy_data()
    log_std_max = -0.7 if warmstarted else 0.1
    log_std_min = -3.2 if warmstarted else -3.0
    warmup_updates = (
        critic_warmup_updates
        if critic_warmup_updates is not None
        else (min(4, max(0, total_updates // 4)) if (warmstarted and total_updates > 6) else 0)
    )
    bc_x_norm = model.normalize(obs_bc) if len(obs_bc) > 0 and bc_anchor_coef > 0.0 else None
    bc_y_all = np.asarray(act_bc, dtype=np.float64) if bc_x_norm is not None else None

    actor_params = model.actor_params()
    critic_params = model.critic_params()
    actor_opt = AdamOptimizer([p.shape for p in actor_params], lr=actor_lr)
    critic_opt = AdamOptimizer([p.shape for p in critic_params], lr=critic_lr)

    t0 = time.perf_counter()
    best_score = -1e9
    best_return = -1e9
    best_win_rate = 0.0
    best_policy = model.to_policy_data()
    last_mean_return = 0.0
    last_win_rate = 0.0

    scenarios = np.array([i % 5 for i in range(num_envs)], dtype=np.uint8)
    with IronSkiesVecEnv(
        num_envs=num_envs,
        threads=threads,
        max_steps=max_steps_per_ep,
        aircraft=aircraft,
        opponent=opponent,
        scenario=0,
        aircraft_pool=aircraft_pool,
        opponent_pool=opponent_pool,
        reward_profile=reward_profile,
        opponent_policies=opponent_policies,
        opponent_policy_prob=opponent_policy_prob,
    ) as env:
        obs, _ = env.reset(seed=seed, options={"scenarios": scenarios})
        ep_ret = np.zeros(num_envs, dtype=np.float64)
        completed_returns: list[float] = []
        completed_outcomes: list[int] = []

        buf_obs = np.zeros((rollout_steps, num_envs, OBS_DIM), dtype=np.float64)
        buf_act = np.zeros((rollout_steps, num_envs, ACT_DIM), dtype=np.float64)
        buf_logp = np.zeros((rollout_steps, num_envs), dtype=np.float64)
        buf_rew = np.zeros((rollout_steps, num_envs), dtype=np.float64)
        buf_done = np.zeros((rollout_steps, num_envs), dtype=np.float64)
        buf_val = np.zeros((rollout_steps, num_envs), dtype=np.float64)

        for upd in range(total_updates):
            is_warmup = upd < warmup_updates
            frac = upd / max(1, total_updates - 1) if total_updates > 1 else 0.0
            lr_mult = 0.25 + 0.75 * 0.5 * (1.0 + math.cos(math.pi * frac))
            actor_opt.lr = actor_lr * lr_mult
            critic_opt.lr = critic_lr * lr_mult

            log_std = np.clip(model.log_std, log_std_min, log_std_max)
            std = np.exp(log_std)
            inv_var = 1.0 / (std * std)
            logp_const = -0.5 * ACT_DIM * np.log(2.0 * np.pi) - float(np.sum(log_std))

            for step in range(rollout_steps):
                x_norm = model.normalize(obs)
                mu, _ = model.forward_actor_cache(x_norm)
                val, _ = model.forward_critic_cache(x_norm)
                noise = rng.standard_normal((num_envs, ACT_DIM))
                act_raw = np.clip(mu + noise * std, -1.0, 1.0)
                diff = act_raw - mu
                logp = -0.5 * np.sum((diff * diff) * inv_var, axis=1) + logp_const

                next_obs, rew, term, trunc, info = env.step(act_raw.astype(np.float32))
                done = np.logical_or(term, trunc)
                outcomes = info["outcome"]

                buf_obs[step] = x_norm
                buf_act[step] = act_raw
                buf_logp[step] = logp
                buf_rew[step] = rew
                buf_done[step] = done.astype(np.float64)
                buf_val[step] = val

                ep_ret += rew
                for i in np.flatnonzero(done):
                    completed_returns.append(float(ep_ret[i]))
                    completed_outcomes.append(int(outcomes[i]))
                    ep_ret[i] = 0.0
                obs = next_obs

            next_val, _ = model.forward_critic_cache(model.normalize(obs))
            adv = np.zeros((rollout_steps, num_envs), dtype=np.float64)
            gae = np.zeros(num_envs, dtype=np.float64)
            for t in range(rollout_steps - 1, -1, -1):
                non_term = 1.0 - buf_done[t]
                nv = next_val if t == rollout_steps - 1 else buf_val[t + 1]
                delta = buf_rew[t] + gamma * nv * non_term - buf_val[t]
                gae = delta + gamma * gae_lambda * non_term * gae
                adv[t] = gae
            ret = adv + buf_val

            b_x = buf_obs.reshape(-1, OBS_DIM)
            b_a = buf_act.reshape(-1, ACT_DIM)
            b_old_lp = buf_logp.reshape(-1)
            b_old_v = buf_val.reshape(-1)
            b_adv = adv.reshape(-1)
            b_ret = ret.reshape(-1)
            b_adv_norm = (b_adv - np.mean(b_adv)) / (np.std(b_adv) + 1e-8)

            total_samples = len(b_x)
            last_approx_kl = 0.0
            for _ in range(ppo_epochs):
                perm = rng.permutation(total_samples)
                kl_exceeded = False
                for start in range(0, total_samples, minibatch_size):
                    idx = perm[start : start + minibatch_size]
                    xb = b_x[idx]
                    ab = b_a[idx]
                    old_lpb = b_old_lp[idx]
                    old_vb = b_old_v[idx]
                    advb = b_adv_norm[idx]
                    retb = b_ret[idx]
                    bs = len(idx)

                    if not is_warmup:
                        mu, a_acts = model.forward_actor_cache(xb)
                        ls = np.clip(model.log_std, log_std_min, log_std_max)
                        s2 = np.exp(2.0 * ls)
                        inv_s2 = 1.0 / s2
                        lp_const = -0.5 * ACT_DIM * np.log(2.0 * np.pi) - float(np.sum(ls))
                        diff = ab - mu
                        lp = -0.5 * np.sum((diff * diff) * inv_s2, axis=1) + lp_const
                        log_ratio = np.clip(lp - old_lpb, -20.0, 20.0)
                        ratio = np.exp(log_ratio)
                        last_approx_kl = float(np.mean((ratio - 1.0) - log_ratio))

                        active = np.where(
                            ((advb >= 0.0) & (ratio <= 1.0 + clip_eps))
                            | ((advb < 0.0) & (ratio >= 1.0 - clip_eps)),
                            1.0,
                            0.0,
                        )
                        dloss_dl = -(active * ratio * advb) / bs
                        grad_mu = -(diff * inv_s2) * dloss_dl[:, None]
                        grad_ls = np.sum(
                            (((diff * diff) * inv_s2 - 1.0) * dloss_dl[:, None]), axis=0
                        ) - entropy_coef * np.ones(ACT_DIM, dtype=np.float64)

                        gw, gb = model.backward_actor(a_acts, grad_mu)
                        if bc_x_norm is not None and bc_y_all is not None:
                            bc_idx = rng.integers(0, len(bc_x_norm), size=min(bs, len(bc_x_norm)))
                            mu_bc, bc_acts = model.forward_actor_cache(bc_x_norm[bc_idx])
                            grad_mu_bc = (2.0 * bc_anchor_coef / (len(bc_idx) * ACT_DIM)) * (mu_bc - bc_y_all[bc_idx])
                            gw_bc, gb_bc = model.backward_actor(bc_acts, grad_mu_bc)
                            gw = [g1 + g2 for g1, g2 in zip(gw, gw_bc)]
                            gb = [g1 + g2 for g1, g2 in zip(gb, gb_bc)]

                        actor_opt.step(actor_params, [*gw, *gb, grad_ls], max_grad_norm=0.5)

                    v_pred, c_acts = model.forward_critic_cache(xb)
                    grad_v = (v_pred - retb) / bs
                    cgw, cgb = model.backward_critic(c_acts, grad_v)
                    critic_opt.step(critic_params, [*cgw, *cgb], max_grad_norm=0.5)

                    if not is_warmup and last_approx_kl > 1.5 * target_kl:
                        kl_exceeded = True
                        break
                if kl_exceeded:
                    break

            recent_ret = completed_returns[-64:] if completed_returns else [float(np.mean(ep_ret))]
            mean_ret = float(np.mean(recent_ret))
            last_mean_return = mean_ret

            if completed_outcomes:
                recent_out = np.asarray(completed_outcomes[-64:], dtype=np.int32)
                win_rate = float(np.mean(recent_out == 1))
                loss_rate = float(np.mean(recent_out == 2))
                draw_rate = float(np.mean((recent_out == 0) | (recent_out == 3)))
                score = (win_rate - loss_rate) * 60.0 + mean_ret
            else:
                win_rate = 0.0
                loss_rate = 0.0
                draw_rate = 1.0
                score = mean_ret

            last_win_rate = win_rate
            if not is_warmup:
                if mean_ret >= best_return:
                    best_return = mean_ret
                if win_rate >= best_win_rate:
                    best_win_rate = win_rate
                if score >= best_score:
                    best_score = score
                    best_policy = model.to_policy_data()

            phase_tag = "warmup" if is_warmup else "ppo"
            print(
                f"[{phase_tag}] upd={upd + 1}/{total_updates} ret={mean_ret:.2f} "
                f"win={win_rate:.2f} loss={loss_rate:.2f} draw={draw_rate:.2f} "
                f"kl={last_approx_kl:.4f} std={float(np.mean(np.exp(model.log_std))):.3f}",
                flush=True,
            )

    chosen_policy = best_policy
    if arena_gate and total_updates > 0 and warmstarted:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            pre_path = tmp_dir / "pre_ppo.ispn"
            ppo_path = tmp_dir / "ppo.ispn"
            save_ispn(pre_path, pre_ppo_policy)
            save_ispn(ppo_path, best_policy)
            pre_summary = run_arena_eval(
                pre_path,
                episodes=40,
                max_steps=3600,
                threads=max(1, threads),
                aircraft=aircraft,
                opponent=opponent,
                aircraft_pool=aircraft_pool,
                opponent_pool=opponent_pool,
            )
            ppo_summary = run_arena_eval(
                ppo_path,
                episodes=40,
                max_steps=3600,
                threads=max(1, threads),
                aircraft=aircraft,
                opponent=opponent,
                aircraft_pool=aircraft_pool,
                opponent_pool=opponent_pool,
            )
            pre_key = _arena_score_key(pre_summary)
            ppo_key = _arena_score_key(ppo_summary)
            print(
                f"[arena-gate] pre_ppo={pre_key} (wins={pre_summary['wins']}/40 snaps={pre_summary['wing_snaps']}) "
                f"vs ppo={ppo_key} (wins={ppo_summary['wins']}/40 snaps={ppo_summary['wing_snaps']})",
                flush=True,
            )
            if ppo_key > pre_key:
                chosen_policy = best_policy
            else:
                chosen_policy = pre_ppo_policy

    save_ispn(out_path, chosen_policy)
    elapsed = time.perf_counter() - t0
    stats = {
        "bc_mse": bc_mse,
        "best_return": best_return,
        "best_win_rate": best_win_rate,
        "last_mean_return": last_mean_return,
        "last_win_rate": last_win_rate,
        "elapsed_s": elapsed,
        "file_bytes": float(out_path.stat().st_size),
    }
    print(f"Saved ISPN policy to {out_path} ({int(stats['file_bytes'])} bytes) in {elapsed:.1f}s")
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Train Iron Skies learned fighter AI via BC + PPO")
    parser.add_argument("--out", type=Path, default=find_repo_root() / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn")
    parser.add_argument("--bc-data", type=str, default=None)
    parser.add_argument("--init-policy", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=36004)
    parser.add_argument("--envs", type=int, default=16)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--rollout-steps", type=int, default=128)
    parser.add_argument("--updates", type=int, default=16)
    parser.add_argument("--bc-epochs", type=int, default=12)
    parser.add_argument("--bc-anchor-coef", type=float, default=0.0)
    parser.add_argument("--max-steps", type=int, default=1800)
    parser.add_argument("--aircraft", default="spitfire-mk9")
    parser.add_argument("--opponent", default="bf109-g6")
    parser.add_argument("--aircraft-pool", default=None)
    parser.add_argument("--opponent-pool", default=None)
    parser.add_argument("--reward-profile", default="balanced")
    parser.add_argument("--opponent-policies", default=None)
    parser.add_argument("--opponent-policy-prob", type=float, default=0.0)
    parser.add_argument("--hidden", type=int, default=48)
    parser.add_argument("--actor-lr", type=float, default=2e-5)
    parser.add_argument("--critic-lr", type=float, default=3e-4)
    parser.add_argument("--arena-gate", action="store_true")
    parser.add_argument("--stats-json", type=Path, default=None)
    args = parser.parse_args()

    stats = train_ppo(
        out_path=args.out,
        bc_data_path=args.bc_data,
        init_policy_path=args.init_policy,
        seed=args.seed,
        num_envs=args.envs,
        threads=args.threads,
        rollout_steps=args.rollout_steps,
        total_updates=args.updates,
        bc_epochs=args.bc_epochs,
        bc_anchor_coef=args.bc_anchor_coef,
        max_steps_per_ep=args.max_steps,
        aircraft=args.aircraft,
        opponent=args.opponent,
        aircraft_pool=args.aircraft_pool,
        opponent_pool=args.opponent_pool,
        reward_profile=args.reward_profile,
        opponent_policies=args.opponent_policies,
        opponent_policy_prob=args.opponent_policy_prob,
        arena_gate=args.arena_gate,
        hidden=args.hidden,
        actor_lr=args.actor_lr,
        critic_lr=args.critic_lr,
    )
    if args.stats_json is not None:
        args.stats_json.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
