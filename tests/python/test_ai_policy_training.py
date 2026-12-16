"""Unit and smoke tests for Spec 0036 Steps 4 & 5 ISPN policy I/O and PPO trainer."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "ai_training" / "py"))

from iron_skies_env import ACT_DIM, OBS_DIM, ensure_training_env_dll  # noqa: E402
from policy_io import ACT_LINEAR, ACT_TANH, PolicyData, PolicyLayerData, forward_ispn, load_ispn, save_ispn  # noqa: E402
from train_ppo import train_ppo  # noqa: E402


class AiPolicyTrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ensure_training_env_dll(REPO_ROOT)

    def test_ispn_roundtrip_and_checksum_tamper_detection(self) -> None:
        rng = np.random.default_rng(1234)
        mean = rng.normal(0.0, 0.2, size=OBS_DIM)
        inv_std = rng.uniform(0.5, 2.0, size=OBS_DIM)
        policy = PolicyData(
            obs_dim=OBS_DIM,
            act_dim=ACT_DIM,
            obs_mean=mean,
            obs_inv_std=inv_std,
            aircraft_data_hash=0x0036_0027,
            layers=[
                PolicyLayerData(OBS_DIM, 16, ACT_TANH, rng.normal(0.0, 0.1, (16, OBS_DIM)), np.zeros(16)),
                PolicyLayerData(16, ACT_DIM, ACT_TANH, rng.normal(0.0, 0.1, (ACT_DIM, 16)), np.zeros(ACT_DIM)),
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_policy.ispn"
            save_ispn(path, policy)
            loaded = load_ispn(path)

            self.assertEqual(loaded.obs_dim, OBS_DIM)
            self.assertEqual(loaded.act_dim, ACT_DIM)
            self.assertEqual(loaded.aircraft_data_hash, 0x0036_0027)
            x = rng.normal(0.0, 0.5, size=OBS_DIM)
            np.testing.assert_allclose(forward_ispn(policy, x), forward_ispn(loaded, x), atol=1e-12)

            corrupt = bytearray(path.read_bytes())
            corrupt[45] ^= 0x55
            corrupt_path = Path(tmp) / "corrupt.ispn"
            corrupt_path.write_bytes(bytes(corrupt))
            with self.assertRaises(ValueError):
                load_ispn(corrupt_path)

    def test_shipped_fighter_v1_policy_is_valid_and_bounded(self) -> None:
        policy_path = REPO_ROOT / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn"
        self.assertTrue(policy_path.is_file(), f"Missing {policy_path}")
        self.assertLessEqual(policy_path.stat().st_size, 2 * 1024 * 1024)
        policy = load_ispn(policy_path)
        self.assertEqual(policy.obs_dim, OBS_DIM)
        self.assertEqual(policy.act_dim, ACT_DIM)

        obs = np.zeros((4, OBS_DIM), dtype=np.float64)
        obs[:, 0] = 0.52
        obs[:, 1] = 0.30
        out = forward_ispn(policy, obs)
        self.assertEqual(out.shape, (4, ACT_DIM))
        self.assertTrue(np.all(np.isfinite(out)))
        self.assertTrue(np.all(np.abs(out) <= 1.0))

    def test_ppo_smoke_run_writes_valid_ispn(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "smoke.ispn"
            stats = train_ppo(
                out_path=out_path,
                bc_data_path=None,
                seed=9901,
                num_envs=5,
                threads=2,
                rollout_steps=16,
                total_updates=2,
                ppo_epochs=2,
                minibatch_size=40,
                bc_epochs=0,
                max_steps_per_ep=120,
            )
            self.assertTrue(out_path.is_file())
            self.assertTrue(np.isfinite(stats["best_return"]))
            loaded = load_ispn(out_path)
            self.assertEqual(len(loaded.layers), 3)
            self.assertEqual(loaded.layers[-1].activation, ACT_TANH)
            self.assertNotEqual(ACT_LINEAR, ACT_TANH)


if __name__ == "__main__":
    unittest.main()
