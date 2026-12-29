#!/usr/bin/env python3
"""Offline unit tests for tools/colab/ and aircraft_common Cycles GPU configuration."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from colab import (  # noqa: E402
    blender_cycles_optix,
    colab_runner,
    gen_3d_mesh,
    gen_pbr_texture,
    gen_radio_voices,
    run_ai_training,
)


def _load_aircraft_common_with_mock_bpy(devices: list[types.SimpleNamespace], addon_present: bool = True):
    """Load tools/blender/aircraft_common.py with mocked bpy/bmesh/mathutils modules."""
    fake_bpy = types.ModuleType("bpy")
    fake_prefs = types.SimpleNamespace(compute_device_type="NONE", devices=devices)
    fake_prefs.get_devices = lambda: devices
    addons = {"cycles": types.SimpleNamespace(preferences=fake_prefs)} if addon_present else {}
    fake_bpy.context = types.SimpleNamespace(preferences=types.SimpleNamespace(addons=addons))
    fake_bpy.types = types.SimpleNamespace(
        Scene=object,
        Collection=object,
        Object=object,
        Material=object,
        Mesh=object,
        Image=object,
    )
    fake_bmesh = types.ModuleType("bmesh")
    fake_mathutils = types.ModuleType("mathutils")
    fake_mathutils.Matrix = object
    fake_mathutils.Vector = object

    spec = importlib.util.spec_from_file_location(
        "aircraft_common_mocked",
        REPO_ROOT / "tools" / "blender" / "aircraft_common.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(
        sys.modules,
        {"bpy": fake_bpy, "bmesh": fake_bmesh, "mathutils": fake_mathutils},
    ):
        spec.loader.exec_module(mod)
    return mod, fake_bpy, fake_prefs


class ColabRunnerTests(unittest.TestCase):
    def test_parse_usage_output(self) -> None:
        sample = (
            "Current balance: 2655.40 compute units\n"
            "Usage rate: 1.94/hr\n"
            "Active assignments: 1\n"
        )
        info = colab_runner.parse_usage_output(sample)
        self.assertAlmostEqual(info.balance, 2655.40)
        self.assertAlmostEqual(info.usage_rate, 1.94)
        self.assertEqual(info.active_assignments, 1)

    def test_check_usage_threshold_and_force(self) -> None:
        low = subprocess.CompletedProcess(
            args=["colab", "usage"],
            returncode=0,
            stdout="Current balance: 12.50 compute units\nUsage rate: 0.00/hr\nActive assignments: 0\n",
            stderr="",
        )
        with mock.patch("subprocess.run", return_value=low):
            with self.assertRaisesRegex(RuntimeError, "below threshold"):
                colab_runner.check_usage(min_balance=50.0, force=False)
            info = colab_runner.check_usage(min_balance=50.0, force=True)
            self.assertAlmostEqual(info.balance, 12.50)

    def test_choose_hardware_tiers_and_overrides(self) -> None:
        self.assertEqual(colab_runner.choose_hardware("blender-bake").gpu, "L4")
        self.assertEqual(colab_runner.choose_hardware("mesh3d").gpu, "A100")
        cpu = colab_runner.choose_hardware("rl-cpu")
        self.assertIsNone(cpu.gpu)
        self.assertTrue(cpu.high_mem)
        tpu = colab_runner.choose_hardware("smoke", tpu_override="v6e1")
        self.assertIsNone(tpu.gpu)
        self.assertEqual(tpu.tpu, "V6E1")

    def test_build_colab_cmd_places_config_before_subcommand(self) -> None:
        cfg = Path("/tmp/test-agent.json")
        cmd = colab_runner.build_colab_cmd(["new", "-s", "job1", "--gpu", "L4"], config_path=cfg, colab_bin="colab")
        self.assertEqual(cmd, ["colab", "--config", str(cfg), "new", "-s", "job1", "--gpu", "L4"])

    def test_colab_session_stops_even_when_exec_raises(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd, **_kwargs):
            calls.append(list(cmd))
            if "exec" in cmd:
                raise RuntimeError("boom")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "sess.json"
            with self.assertRaisesRegex(RuntimeError, "boom"):
                with colab_runner.ColabSession(
                    "unit-job",
                    colab_runner.choose_hardware("smoke"),
                    config_path=cfg,
                    runner=fake_run,
                ) as sess:
                    sess.exec_python("print('hi')")

        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][:4], [colab_runner.find_colab_bin(), "--config", str(cfg), "new"])
        self.assertIn("exec", calls[1])
        self.assertIn("stop", calls[2])

    def test_validate_model_license_allow_and_reject(self) -> None:
        for lic in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0", "CC-BY-4.0", "CC-BY-3.0", "PD"):
            self.assertEqual(colab_runner.validate_model_license(lic), lic)
        for bad in ("CC-BY-NC-4.0", "CC-BY-SA-4.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.1", "CC-BY-ND-4.0", "Custom-Unknown", ""):
            with self.assertRaises(ValueError):
                colab_runner.validate_model_license(bad, "test-model")

    def test_pack_inputs_tarball_blocks_forbidden_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok").mkdir(parents=True)
            (root / "ok" / "data.txt").write_text("hello", encoding="utf-8")
            (root / "reference-photos").mkdir(parents=True)
            (root / "reference-photos" / "photo.jpg").write_bytes(b"img")
            (root / "game" / "assets" / "terrain" / "europe-1944").mkdir(parents=True)
            (root / "game" / "assets" / "terrain" / "europe-1944" / "tile.bin").write_bytes(b"x")
            (root / "settings.cfg").write_text("a=1", encoding="utf-8")
            (root / ".git").mkdir(parents=True)
            (root / ".git" / "config").write_text("x", encoding="utf-8")

            tar_out = root / "out.tar.gz"
            packed = colab_runner.pack_inputs_tarball(root, ["ok"], tar_out)
            self.assertEqual(packed, ["ok/data.txt"])
            with tarfile.open(tar_out, "r:gz") as tf:
                self.assertEqual(tf.getnames(), ["ok/data.txt"])

            for forbidden in ("reference-photos", ".git/config", "settings.cfg", "game/assets/terrain/europe-1944"):
                with self.assertRaises(ValueError):
                    colab_runner.pack_inputs_tarball(root, [forbidden], tar_out)


class ColabTaskDryRunTests(unittest.TestCase):
    def test_radio_voice_parser_and_dry_run(self) -> None:
        cs_text = gen_radio_voices.RADIO_MODEL_CS.read_text(encoding="utf-8")
        enum_match = re.search(r"public\s+enum\s+RadioMessageId\s*\{(.*?)\}", cs_text, re.S)
        self.assertIsNotNone(enum_match, "RadioMessageId enum not found in RadioCommsModel.cs")
        assert enum_match is not None
        enum_body = re.sub(r"//.*", "", enum_match.group(1))
        enum_names = re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*=", enum_body)
        self.assertGreaterEqual(len(enum_names), 39)

        entries = gen_radio_voices.parse_radio_message_keys()
        parsed_names = [name for name, _, _ in entries]
        self.assertEqual(len(parsed_names), len(set(parsed_names)))
        self.assertEqual(set(parsed_names), set(enum_names))
        plan = gen_radio_voices.build_locale_plan("en")
        self.assertEqual(len(plan["clips"]), len(entries))
        self.assertTrue(
            all(
                c["rel_path"] == f"assets/audio/radio/en/{c['slug']}.ogg"
                for c in plan["clips"]
            )
        )
        self.assertEqual(len(gen_radio_voices.VOICE_CATALOG), 29)
        for loc, spec in gen_radio_voices.VOICE_CATALOG.items():
            colab_runner.validate_model_license(spec.license, f"{loc}:{spec.voice}")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gen_radio_voices.main(["--locales", "en", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertIn(f"total_clips={len(entries)}", buf.getvalue())

        # Verify generated remote Python script is syntactically valid.
        compile(gen_radio_voices.build_remote_script([plan]), "remote_radio.py", "exec")

    def test_blender_optix_dry_run_and_syntax(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = blender_cycles_optix.main([
                "--script", "tools/blender/build_spitfire.py",
                "--dry-run",
            ])
        self.assertEqual(rc, 0)
        self.assertIn("blender-bake", buf.getvalue())
        compile(
            blender_cycles_optix.build_remote_script("tools/blender/build_spitfire.py", ["--fast"], ["game/assets/aircraft/**"]),
            "remote_blender.py",
            "exec",
        )

    def test_mesh3d_and_pbr_dry_run_and_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "ref.png"
            img.write_bytes(b"png")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gen_3d_mesh.main(["--images", str(img), "--slug", "test-prop", "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertIn("license=MIT", buf.getvalue())
            compile(gen_3d_mesh.build_remote_script("trellis", "test-prop", 42, ["ref.png"]), "remote_3d.py", "exec")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gen_pbr_texture.main(["from-image", "--image", str(img), "--slug", "brick", "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertIn("Apache-2.0", buf.getvalue())
            compile(gen_pbr_texture.build_remote_script("from-image", "brick", "ref.png"), "remote_pbr.py", "exec")
            compile(gen_pbr_texture.build_remote_script("upscale", "brick", "ref.png", scale=4), "remote_up.py", "exec")

    def test_ai_training_dry_run_and_syntax(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = run_ai_training.main(["--mode", "autonomous", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertIn("ai-training", buf.getvalue())
        compile(run_ai_training.build_remote_script("autonomous", [], "unit-run"), "remote_ai.py", "exec")


class BlenderCyclesDeviceTests(unittest.TestCase):
    def _make_scene(self):
        return types.SimpleNamespace(
            render=types.SimpleNamespace(engine="BLENDER_EEVEE_NEXT"),
            cycles=types.SimpleNamespace(device="CPU"),
        )

    def test_default_cpu(self) -> None:
        mod, fake_bpy, _ = _load_aircraft_common_with_mock_bpy([])
        scene = self._make_scene()
        with mock.patch.object(mod, "bpy", fake_bpy), mock.patch.dict(os.environ, {}, clear=True):
            chosen = mod.configure_cycles_device(scene)
        self.assertEqual(chosen, "CPU")
        self.assertEqual(scene.render.engine, "CYCLES")
        self.assertEqual(scene.cycles.device, "CPU")

    def test_optix_enabled_when_available(self) -> None:
        optix_dev = types.SimpleNamespace(type="OPTIX", use=False)
        cpu_dev = types.SimpleNamespace(type="CPU", use=True)
        mod, fake_bpy, prefs = _load_aircraft_common_with_mock_bpy([optix_dev, cpu_dev])
        scene = self._make_scene()
        with mock.patch.object(mod, "bpy", fake_bpy), mock.patch.dict(os.environ, {"IRON_SKIES_CYCLES_DEVICE": "OPTIX"}):
            chosen = mod.configure_cycles_device(scene)
        self.assertEqual(chosen, "OPTIX")
        self.assertEqual(scene.cycles.device, "GPU")
        self.assertEqual(prefs.compute_device_type, "OPTIX")
        self.assertTrue(optix_dev.use)
        self.assertFalse(cpu_dev.use)

    def test_optix_falls_back_to_cuda_then_cpu(self) -> None:
        cuda_dev = types.SimpleNamespace(type="CUDA", use=False)
        mod, fake_bpy, prefs = _load_aircraft_common_with_mock_bpy([cuda_dev])
        scene = self._make_scene()
        with mock.patch.object(mod, "bpy", fake_bpy), mock.patch.dict(os.environ, {"IRON_SKIES_CYCLES_DEVICE": "OPTIX"}):
            chosen = mod.configure_cycles_device(scene)
        self.assertEqual(chosen, "CUDA")
        self.assertEqual(scene.cycles.device, "GPU")
        self.assertEqual(prefs.compute_device_type, "CUDA")
        self.assertTrue(cuda_dev.use)

        mod2, fake_bpy2, _ = _load_aircraft_common_with_mock_bpy([])
        scene2 = self._make_scene()
        with mock.patch.object(mod2, "bpy", fake_bpy2), mock.patch.dict(os.environ, {"IRON_SKIES_CYCLES_DEVICE": "OPTIX"}):
            chosen2 = mod2.configure_cycles_device(scene2)
        self.assertEqual(chosen2, "CPU")
        self.assertEqual(scene2.cycles.device, "CPU")


if __name__ == "__main__":
    unittest.main()
