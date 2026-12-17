"""Unit and smoke tests for Spec 0036 Steps 4 & 5 ISPN policy I/O and PPO trainer."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "ai_training" / "py"))

from blind_review import generate_blind_review  # noqa: E402
from iron_skies_env import ACT_DIM, OBS_DIM, ensure_training_env_dll  # noqa: E402
from policy_io import ACT_LINEAR, ACT_TANH, PolicyData, PolicyLayerData, forward_ispn, load_ispn, save_ispn  # noqa: E402
from train_ppo import run_arena_eval, train_ppo  # noqa: E402


def _build_synthetic_isrp_v3(aircraft_id: str = "spitfire-mk9", frames: int = 32) -> bytes:
    """Constructs a minimal valid ISRP v3 binary replay matching ReplayCodec.TryDecode."""
    buf = bytearray()
    buf.extend(b"ISRP")
    buf.append(3)  # Version3
    aid_bytes = aircraft_id.encode("utf-8")
    buf.append(len(aid_bytes))  # 7-bit length (< 128)
    buf.extend(aid_bytes)
    buf.extend(struct.pack("<dd", 1.0 / 240.0, 1000.0))  # Dt, InitialHealth
    # InitialState: Pos(3), Vel(3), Quat(4 north), AngVel(3), MassKg, FuelKg
    inv_sqrt2 = 0.7071067811865475
    buf.extend(
        struct.pack(
            "<15d",
            0.0, 0.0, 2500.0,
            0.0, 125.0, 0.0,
            inv_sqrt2, inv_sqrt2, 0.0, 0.0,
            0.0, 0.0, 0.0,
            3400.0, 380.0,
        )
    )
    buf.extend(struct.pack("<i", frames))
    for _ in range(frames):
        # 12 doubles + 2 bools
        buf.extend(
            struct.pack(
                "<12dBB",
                0.05, 0.02, 0.0, 0.85,  # elev, ail, rud, thr
                0.0, 0.0, 0.5, 0.0,     # flaps, gear, rad, brake
                0.0, 0.0, 0.0, 0.9,     # trims, mixture
                0, 0,                   # fire, extinguish
            )
        )
    return bytes(buf)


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

    def test_all_shipped_personality_policies_are_valid_and_bounded(self) -> None:
        for filename in (
            "fighter_v1.ispn",
            "fighter_turn.ispn",
            "fighter_bnz.ispn",
            "fighter_survivor.ispn",
        ):
            policy_path = REPO_ROOT / "game" / "assets" / "ai" / "policies" / filename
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

    def test_arena_evaluator_reports_valid_json(self) -> None:
        policy_path = REPO_ROOT / "game" / "assets" / "ai" / "policies" / "fighter_v1.ispn"
        summary = run_arena_eval(policy_path, episodes=5, max_steps=120, threads=2)
        self.assertEqual(summary["episodes"], 5)
        self.assertIn("win_rate", summary)
        self.assertIn("decisive_win_rate", summary)
        self.assertIn("damage_advantage_rate", summary)
        self.assertIn("wing_snaps", summary)
        self.assertIn("per_scenario", summary)

    def test_import_replay_roundtrip_bc_ppo_and_blind_review_smoke(self) -> None:
        dll = ensure_training_env_dll(REPO_ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            isrp_path = tmp_dir / "sample.isrp"
            isbc_path = tmp_dir / "sample.isbc"
            out_ispn = tmp_dir / "replayed.ispn"
            isrp_path.write_bytes(_build_synthetic_isrp_v3())

            subprocess.run(
                [
                    "dotnet",
                    "exec",
                    str(dll),
                    "--import-replay",
                    str(isrp_path),
                    "--out",
                    str(isbc_path),
                ],
                cwd=str(REPO_ROOT),
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.assertTrue(isbc_path.is_file())
            stats = train_ppo(
                out_path=out_ispn,
                bc_data_path=isbc_path,
                seed=36007,
                num_envs=2,
                threads=1,
                rollout_steps=8,
                total_updates=1,
                ppo_epochs=1,
                minibatch_size=8,
                bc_epochs=2,
                bc_anchor_coef=0.05,
                max_steps_per_ep=40,
                hidden=16,
            )
            self.assertTrue(out_ispn.is_file())
            self.assertTrue(np.isfinite(stats["bc_mse"]))

            review_dir = tmp_dir / "blind"
            res = generate_blind_review(review_dir, clips=2, max_steps=30, seed=36007)
            self.assertEqual(res["clips"], 2)
            self.assertTrue((review_dir / "clip_01.json").is_file())
            self.assertTrue((review_dir / "clip_02.json").is_file())
            key = json.loads((review_dir / "answer_key.json").read_text(encoding="utf-8"))
            self.assertEqual(len(key["clips"]), 2)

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
