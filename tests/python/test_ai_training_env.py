"""Unit tests for the Spec 0036 Step 3b Python Gymnasium wrapper and C# TrainingEnv bridge."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "ai_training" / "py"))

from iron_skies_env import (  # noqa: E402
    ACT_DIM,
    OBS_DIM,
    SCENARIO_NAMES,
    BoxSpace,
    IronSkiesVecEnv,
    ensure_training_env_dll,
)


class TrainingEnvBuildTests(unittest.TestCase):
    """The gate must not test an old flight model (8 errors on 2026-12-30 came from a stale build)."""

    def test_rebuilds_when_the_flight_model_is_newer_than_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_dir = root / "tools" / "ai_training" / "env"
            core = root / "src" / "IronSkies.FlightModel" / "Aircraft" / "Layout.cs"
            generated = root / "src" / "IronSkies.FlightModel" / "obj" / "Generated.cs"
            dll = env_dir / "bin" / "Release" / "net10.0" / "TrainingEnv.dll"
            for path in (env_dir / "TrainingEnv.csproj", env_dir / "Program.cs", core, generated, dll):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                os.utime(path, (1_000, 1_000))
            done = subprocess.CompletedProcess([], 0)
            with mock.patch("iron_skies_env.subprocess.run", return_value=done) as build:
                ensure_training_env_dll(root)
                self.assertEqual(build.call_count, 1, "a build of unknown age is not trusted")
                os.utime(generated, (9e9, 9e9))
                ensure_training_env_dll(root)
                self.assertEqual(build.call_count, 1, "nothing changed")
                os.utime(core, (9e9, 9e9))
                ensure_training_env_dll(root)
                self.assertEqual(build.call_count, 2, "the flight model changed")

    def test_a_failed_build_is_not_marked_as_current(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp) / "tools" / "ai_training" / "env"
            dll = env_dir / "bin" / "Release" / "net10.0" / "TrainingEnv.dll"
            for path in (env_dir / "TrainingEnv.csproj", dll):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            failed = subprocess.CalledProcessError(1, "dotnet")
            with mock.patch("iron_skies_env.subprocess.run", side_effect=failed):
                for _ in range(2):
                    with self.assertRaises(subprocess.CalledProcessError):
                        ensure_training_env_dll(Path(tmp))


class TrainingEnvBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ensure_training_env_dll(REPO_ROOT)

    def test_box_space_shim_contract(self) -> None:
        box = BoxSpace(
            low=np.full((ACT_DIM,), -1.0, dtype=np.float32),
            high=np.full((ACT_DIM,), 1.0, dtype=np.float32),
            shape=(ACT_DIM,),
            dtype=np.dtype(np.float32),
        )
        sample = box.sample(np.random.default_rng(7))
        self.assertEqual(sample.shape, (ACT_DIM,))
        self.assertEqual(sample.dtype, np.float32)
        self.assertTrue(box.contains(sample))
        self.assertFalse(box.contains(np.full((ACT_DIM,), 2.0, dtype=np.float32)))

    def test_all_scenarios_shapes_and_finiteness(self) -> None:
        n = 8
        rng = np.random.default_rng(123)
        with IronSkiesVecEnv(num_envs=n, threads=2, max_steps=40, repo_root=REPO_ROOT) as env:
            self.assertEqual(env.observation_space.shape, (n, OBS_DIM))
            self.assertEqual(env.action_space.shape, (n, ACT_DIM))

            scenarios = np.arange(n, dtype=np.uint8)
            obs, info = env.reset(seed=42, options={"scenarios": scenarios})
            self.assertEqual(obs.shape, (n, OBS_DIM))
            self.assertEqual(obs.dtype, np.float32)
            self.assertTrue(np.all(np.isfinite(obs)))
            self.assertEqual(info["state_hashes"].shape, (n,))

            for _ in range(12):
                act = rng.uniform(-1.0, 1.0, size=(n, ACT_DIM)).astype(np.float32)
                obs, rewards, term, trunc, info = env.step(act)
                self.assertEqual(obs.shape, (n, OBS_DIM))
                self.assertEqual(rewards.shape, (n,))
                self.assertEqual(rewards.dtype, np.float32)
                self.assertEqual(term.shape, (n,))
                self.assertEqual(term.dtype, np.bool_)
                self.assertEqual(trunc.shape, (n,))
                self.assertEqual(trunc.dtype, np.bool_)
                self.assertTrue(np.all(np.isfinite(obs)))
                self.assertTrue(np.all(np.isfinite(rewards)))

            self.assertEqual(len(SCENARIO_NAMES), 8)

    def test_determinism_single_and_multithreaded_and_seed_divergence(self) -> None:
        n = 8
        steps = 25
        rng = np.random.default_rng(999)
        actions = rng.uniform(-1.0, 1.0, size=(steps, n, ACT_DIM)).astype(np.float32)
        scenarios = np.array([0, 1, 2, 3, 4, 5, 6, 7], dtype=np.uint8)

        def run_trace(threads: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            with IronSkiesVecEnv(num_envs=n, threads=threads, max_steps=60, repo_root=REPO_ROOT) as env:
                obs, _ = env.reset(seed=seed, options={"scenarios": scenarios})
                rew_acc = np.zeros(n, dtype=np.float64)
                hashes = None
                for i in range(steps):
                    obs, rewards, _, _, info = env.step(actions[i])
                    rew_acc += rewards
                    hashes = info["episode_hashes"]
                assert hashes is not None
                return obs, rew_acc, hashes

        obs_a, rew_a, hash_a = run_trace(threads=1, seed=700)
        obs_b, rew_b, hash_b = run_trace(threads=1, seed=700)
        obs_mt, rew_mt, hash_mt = run_trace(threads=4, seed=700)
        obs_diff, _, hash_diff = run_trace(threads=1, seed=900)

        np.testing.assert_array_equal(obs_a, obs_b)
        np.testing.assert_array_equal(rew_a, rew_b)
        np.testing.assert_array_equal(hash_a, hash_b)

        np.testing.assert_array_equal(obs_a, obs_mt)
        np.testing.assert_array_equal(rew_a, rew_mt)
        np.testing.assert_array_equal(hash_a, hash_mt)

        self.assertFalse(np.array_equal(hash_a, hash_diff))
        self.assertFalse(np.array_equal(obs_a, obs_diff))

    def test_truncation_and_autoreset(self) -> None:
        n = 4
        max_steps = 12
        zero_actions = np.zeros((n, ACT_DIM), dtype=np.float32)
        with IronSkiesVecEnv(num_envs=n, threads=2, max_steps=max_steps, repo_root=REPO_ROOT) as env:
            obs0, _ = env.reset(seed=55)
            saw_trunc = False
            for step in range(max_steps):
                obs, _, term, trunc, _ = env.step(zero_actions)
                if step < max_steps - 1:
                    self.assertFalse(np.any(trunc))
                else:
                    saw_trunc = bool(np.all(trunc | term))
                    # After auto-reset, observations remain finite and non-empty.
                    self.assertTrue(np.all(np.isfinite(obs)))
                    self.assertEqual(obs.shape, obs0.shape)
            self.assertTrue(saw_trunc)

    def test_random_policy_rollout_and_smoke_contract(self) -> None:
        n = 8
        threads = 2
        steps = 60
        rng = np.random.default_rng(2026)
        actions = rng.uniform(-1.0, 1.0, size=(steps, n, ACT_DIM)).astype(np.float32)

        with IronSkiesVecEnv(num_envs=n, threads=threads, max_steps=600, repo_root=REPO_ROOT) as env:
            obs0, info0 = env.reset(seed=100)
            prev_hashes = info0["state_hashes"]
            self.assertTrue(np.all(np.isfinite(obs0)))

            for i in range(steps):
                obs, rewards, term, trunc, info = env.step(actions[i])
                self.assertTrue(np.all(np.isfinite(obs)))
                self.assertTrue(np.all(np.isfinite(rewards)))
                self.assertEqual(term.dtype, np.bool_)
                self.assertEqual(trunc.dtype, np.bool_)
                self.assertIn("outcome", info)
                self.assertEqual(info["outcome"].shape, (n,))
                self.assertEqual(info["outcome"].dtype, np.uint8)
                next_hashes = info["episode_hashes"]
                self.assertFalse(np.array_equal(prev_hashes, next_hashes))
                prev_hashes = next_hashes

    def test_self_play_opponent_policy_and_reward_profiles(self) -> None:
        pol_path = REPO_ROOT / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn"
        for profile in ("balanced", "turn", "bnz", "survivor"):
            with IronSkiesVecEnv(
                num_envs=2,
                threads=1,
                max_steps=30,
                reward_profile=profile,
                opponent_policies=[pol_path],
                opponent_policy_prob=1.0,
                repo_root=REPO_ROOT,
            ) as env:
                obs, _ = env.reset(seed=888)
                self.assertEqual(obs.shape, (2, OBS_DIM))
                act = np.zeros((2, ACT_DIM), dtype=np.float32)
                for _ in range(10):
                    obs, rew, term, trunc, info = env.step(act)
                    self.assertTrue(np.all(np.isfinite(obs)))
                    self.assertTrue(np.all(np.isfinite(rew)))
                    self.assertEqual(info["outcome"].dtype, np.uint8)


if __name__ == "__main__":
    unittest.main()
