"""Unit and integration tests for Linux/Windows GC launch wrappers and exports."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
LAUNCH_SH = TOOLS / "launch.sh"
LAUNCH_CMD = TOOLS / "launch.cmd"
EXPORT_SH = TOOLS / "export_builds.sh"
PUBLISH_SH = TOOLS / "publish_pck_release.sh"
DOCKERFILE = ROOT / "Dockerfile"
GITATTRIBUTES = ROOT / ".gitattributes"
EXPORTED_LINUX_SH = TOOLS / "launchers" / "iron-skies.sh"
EXPORTED_WINDOWS_CMD = TOOLS / "launchers" / "iron-skies.cmd"
EXPORTED_SERVER_SH = TOOLS / "launchers" / "iron-skies-server.sh"

STUB_ENV_DUMPER = """#!/usr/bin/env python3
import json, os, sys
print(json.dumps({
    "env": os.environ.get("DOTNET_GCgen0size"),
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
}))
sys.exit(int(os.environ.get("STUB_EXIT_CODE", "0")))
"""


def _write_executable(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class LaunchWrapperTests(unittest.TestCase):
    def test_sh_wrappers_syntax_permissions_and_lf(self) -> None:
        for script in (LAUNCH_SH, EXPORTED_LINUX_SH, EXPORTED_SERVER_SH):
            self.assertTrue(script.is_file(), f"missing {script}")
            self.assertTrue(os.access(script, os.X_OK), f"not executable: {script}")
            raw = script.read_bytes()
            self.assertNotIn(b"\r", raw, f"CR found in POSIX script {script}")
            proc = subprocess.run(["sh", "-n", str(script)], text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_cmd_wrappers_strict_crlf_and_contract(self) -> None:
        for script in (LAUNCH_CMD, EXPORTED_WINDOWS_CMD):
            self.assertTrue(script.is_file(), f"missing {script}")
            raw = script.read_bytes()
            self.assertIn(b"\r\n", raw, f"expected CRLF in {script}")
            self.assertEqual(raw.replace(b"\r\n", b"").count(b"\n"), 0, f"bare LF in {script}")
            text = raw.decode("utf-8")
            self.assertIn("setlocal", text)
            self.assertIn('if not defined DOTNET_GCgen0size set "DOTNET_GCgen0size=0x400000"', text)
            self.assertIn('start "" /D', text)
            self.assertIn("%*", text)
            self.assertIn("exit /b %ERRORLEVEL%", text)

        launch_cmd_text = LAUNCH_CMD.read_text(encoding="utf-8")
        self.assertIn('if not defined GODOT_BIN set "GODOT_BIN=godot"', launch_cmd_text)
        self.assertIn(r'--path "%ROOT%\game"', launch_cmd_text)

        exported_cmd_text = EXPORTED_WINDOWS_CMD.read_text(encoding="utf-8")
        self.assertIn(r'"%~dp0iron-skies.exe"', exported_cmd_text)

    def test_dev_launch_sh_env_args_symlink_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            stub = base / "bin with space" / "godot"
            stub.parent.mkdir(parents=True)
            _write_executable(stub, STUB_ENV_DUMPER)

            env_default = {k: v for k, v in os.environ.items() if k != "DOTNET_GCgen0size"}
            env_default["PATH"] = f"{stub.parent}:{env_default.get('PATH', '')}"
            proc = subprocess.run(
                [str(LAUNCH_SH), "--", "--aircraft", "b17g", "--label", "two words"],
                cwd=str(base),
                env=env_default,
                text=True,
                capture_output=True,
                check=True,
            )
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["env"], "0x400000")
            self.assertEqual(
                payload["argv"],
                ["--path", str(ROOT / "game"), "--", "--aircraft", "b17g", "--label", "two words"],
            )

            # Respects caller override + GODOT_BIN + exit code propagation.
            custom_stub = base / "custom-godot"
            _write_executable(custom_stub, STUB_ENV_DUMPER)
            env_override = dict(env_default)
            env_override["DOTNET_GCgen0size"] = "0x1000000"
            env_override["GODOT_BIN"] = str(custom_stub)
            env_override["STUB_EXIT_CODE"] = "7"
            proc_override = subprocess.run(
                [str(LAUNCH_SH)],
                cwd=str(base),
                env=env_override,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc_override.returncode, 7)
            payload_override = json.loads(proc_override.stdout)
            self.assertEqual(payload_override["env"], "0x1000000")
            self.assertEqual(payload_override["argv"], ["--path", str(ROOT / "game")])

            # Works when invoked through a symlink in another directory.
            link = base / "launch-link.sh"
            link.symlink_to(LAUNCH_SH)
            proc_link = subprocess.run(
                [str(link), "--headless"],
                cwd=str(base),
                env=env_default,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(proc_link.stdout)["argv"], ["--path", str(ROOT / "game"), "--headless"])

    def test_exported_sh_wrappers_spaces_symlink_and_override(self) -> None:
        pairs = [
            (EXPORTED_LINUX_SH, "iron-skies.x86_64"),
            (EXPORTED_SERVER_SH, "iron-skies-server.x86_64"),
        ]
        with tempfile.TemporaryDirectory() as td:
            for src_wrapper, target_name in pairs:
                pkg_dir = Path(td) / f"pkg {target_name}"
                pkg_dir.mkdir(parents=True)
                wrapper = pkg_dir / src_wrapper.name
                shutil.copy2(src_wrapper, wrapper)
                target = pkg_dir / target_name
                _write_executable(target, STUB_ENV_DUMPER)

                env_default = {k: v for k, v in os.environ.items() if k != "DOTNET_GCgen0size"}
                proc = subprocess.run(
                    [str(wrapper), "--port", "7777", "--name", "Channel Patrol"],
                    cwd=str(Path(td)),
                    env=env_default,
                    text=True,
                    capture_output=True,
                    check=True,
                )
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["env"], "0x400000")
                self.assertEqual(payload["argv"], ["--port", "7777", "--name", "Channel Patrol"])

                link = Path(td) / f"link-{src_wrapper.name}"
                link.symlink_to(wrapper)
                env_override = dict(env_default)
                env_override["DOTNET_GCgen0size"] = "0x800000"
                env_override["STUB_EXIT_CODE"] = "3"
                proc_override = subprocess.run(
                    [str(link), "--headless"],
                    cwd=str(Path(td)),
                    env=env_override,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(proc_override.returncode, 3)
                payload_override = json.loads(proc_override.stdout)
                self.assertEqual(payload_override["env"], "0x800000")
                self.assertEqual(payload_override["argv"], ["--headless"])

    def test_export_builds_ships_wrappers_and_licences(self) -> None:
        bash_syntax = subprocess.run(["bash", "-n", str(EXPORT_SH)], text=True, capture_output=True)
        self.assertEqual(bash_syntax.returncode, 0, bash_syntax.stderr)

        stub_godot = """#!/usr/bin/env python3
import pathlib, sys
out = pathlib.Path(sys.argv[-1])
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("stub binary", encoding="utf-8")
"""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bin_dir = base / "bin"
            bin_dir.mkdir()
            _write_executable(bin_dir / "godot", stub_godot)

            oidc_cfg = base / "oidc-client.local.json"
            oidc_cfg.write_text(
                json.dumps({"installed": {"client_id": "test-cid.apps.googleusercontent.com", "client_secret": "test-sec"}}),
                encoding="utf-8",
            )
            oidc_cfg.chmod(0o600)

            cases = [
                ("--minimal", [("minimal/linux", "iron-skies.sh", True, True), ("minimal/windows", "iron-skies.cmd", False, True), ("minimal/server", "iron-skies-server.sh", True, False)]),
                ("--minimal-linux", [("minimal/linux", "iron-skies.sh", True, True)]),
                ("--minimal-windows", [("minimal/windows", "iron-skies.cmd", False, True)]),
                (
                    "--full",
                    [
                        ("linux", "iron-skies.sh", True, True),
                        ("windows", "iron-skies.cmd", False, True),
                        ("server", "iron-skies-server.sh", True, False),
                    ],
                ),
            ]
            for flag, expected in cases:
                out_root = base / f"build-{flag.lstrip('-')}"
                env = dict(os.environ)
                env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
                env["BUILD_DIR"] = str(out_root)
                env["OIDC_CLIENT_CONFIG"] = str(oidc_cfg)
                env.pop("IRON_SKIES_ALLOW_MISSING_OIDC", None)
                proc = subprocess.run(
                    ["bash", str(EXPORT_SH), flag],
                    cwd=str(ROOT),
                    env=env,
                    text=True,
                    capture_output=True,
                    check=True,
                )
                self.assertEqual(proc.returncode, 0)
                for subdir, wrapper_name, is_posix, expects_oidc in expected:
                    pkg = out_root / subdir
                    wrapper = pkg / wrapper_name
                    self.assertTrue(wrapper.is_file(), f"missing {wrapper} in {flag}")
                    self.assertTrue((pkg / "LICENSE").is_file())
                    self.assertTrue((pkg / "LICENSE-ASSETS.md").is_file())
                    oidc_out = pkg / "oidc-client.json"
                    if expects_oidc:
                        self.assertTrue(oidc_out.is_file(), f"missing {oidc_out} in {flag}")
                        self.assertEqual(stat.S_IMODE(oidc_out.stat().st_mode), 0o600)
                    else:
                        self.assertFalse(oidc_out.exists(), f"server export must not ship {oidc_out}")
                    raw = wrapper.read_bytes()
                    if is_posix:
                        self.assertTrue(os.access(wrapper, os.X_OK), f"not executable: {wrapper}")
                        self.assertNotIn(b"\r", raw)
                    else:
                        self.assertIn(b"\r\n", raw)
                        self.assertEqual(raw.replace(b"\r\n", b"").count(b"\n"), 0)

    def test_export_builds_oidc_guard_and_publish_archive_verification(self) -> None:
        bash_syntax = subprocess.run(["bash", "-n", str(PUBLISH_SH)], text=True, capture_output=True)
        self.assertEqual(bash_syntax.returncode, 0, bash_syntax.stderr)

        stub_godot = """#!/usr/bin/env python3
import pathlib, sys
marker = pathlib.Path(sys.argv[-1]).parent / ".godot-called"
marker.parent.mkdir(parents=True, exist_ok=True)
marker.write_text("called", encoding="utf-8")
pathlib.Path(sys.argv[-1]).write_text("stub binary", encoding="utf-8")
"""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bin_dir = base / "bin"
            bin_dir.mkdir()
            _write_executable(bin_dir / "godot", stub_godot)

            base_env = dict(os.environ)
            base_env["PATH"] = f"{bin_dir}:{base_env.get('PATH', '')}"
            base_env.pop("IRON_SKIES_ALLOW_MISSING_OIDC", None)

            # 1. Missing OIDC config fails closed before calling godot on client exports.
            missing_cfg = base / "does-not-exist.json"
            for flag in ("--minimal", "--minimal-linux", "--minimal-windows", "--full"):
                out_root = base / f"missing-{flag.lstrip('-')}"
                env = dict(base_env, BUILD_DIR=str(out_root), OIDC_CLIENT_CONFIG=str(missing_cfg))
                proc = subprocess.run(
                    ["bash", str(EXPORT_SH), flag], cwd=str(ROOT), env=env, text=True, capture_output=True
                )
                self.assertEqual(proc.returncode, 2, f"{flag} should fail without oidc config: {proc.stderr}")
                self.assertIn("missing OIDC client config", proc.stderr)
                self.assertFalse(out_root.exists(), f"{flag} should fail before creating build dir or calling godot")

            # 2. Malformed or incomplete OIDC JSON also fails closed.
            bad_cfg = base / "bad-oidc.json"
            bad_cfg.write_text(json.dumps({"client_id": "cid-only"}), encoding="utf-8")
            env_bad = dict(base_env, BUILD_DIR=str(base / "bad-out"), OIDC_CLIENT_CONFIG=str(bad_cfg))
            proc_bad = subprocess.run(
                ["bash", str(EXPORT_SH), "--minimal-linux"], cwd=str(ROOT), env=env_bad, text=True, capture_output=True
            )
            self.assertEqual(proc_bad.returncode, 2)
            self.assertIn("client_id and client_secret", proc_bad.stderr)

            # 3. Server-only export succeeds without OIDC config and never ships oidc-client.json.
            srv_out = base / "srv-only"
            env_srv = dict(base_env, BUILD_DIR=str(srv_out), OIDC_CLIENT_CONFIG=str(missing_cfg))
            proc_srv = subprocess.run(
                ["bash", str(EXPORT_SH), "--minimal-server"],
                cwd=str(ROOT),
                env=env_srv,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(proc_srv.returncode, 0)
            self.assertFalse((srv_out / "minimal/server/oidc-client.json").exists())

            # 4. Explicit opt-out allows client export without OIDC config (warns on stderr).
            opt_out = base / "opt-out"
            env_opt = dict(
                base_env,
                BUILD_DIR=str(opt_out),
                OIDC_CLIENT_CONFIG=str(missing_cfg),
                IRON_SKIES_ALLOW_MISSING_OIDC="1",
            )
            proc_opt = subprocess.run(
                ["bash", str(EXPORT_SH), "--minimal-linux"],
                cwd=str(ROOT),
                env=env_opt,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(proc_opt.returncode, 0)
            self.assertIn("WITHOUT oidc-client.json", proc_opt.stderr)
            self.assertFalse((opt_out / "minimal/linux/oidc-client.json").exists())

            # 5. publish_pck_release.sh --verify-only enforces oidc-client.json in client archives and forbids it in server.
            valid_json = json.dumps({"client_id": "cid-1", "client_secret": "sec-1"}).encode("utf-8")

            def _make_stage(stage_dir: Path, linux_oidc: bytes | None, win_oidc: bytes | None, srv_oidc: bytes | None) -> None:
                stage_dir.mkdir(parents=True, exist_ok=True)
                linux_tgz = stage_dir / "iron-skies-1.4.1-linux-x86_64.tar.gz"
                with tarfile.open(linux_tgz, "w:gz") as tf:
                    stub = stage_dir / "_stub"
                    stub.write_bytes(b"bin")
                    tf.add(stub, arcname="iron-skies-1.4.1-linux-x86_64/iron-skies.x86_64")
                    if linux_oidc is not None:
                        oj = stage_dir / "_oidc_l.json"
                        oj.write_bytes(linux_oidc)
                        tf.add(oj, arcname="iron-skies-1.4.1-linux-x86_64/oidc-client.json")
                srv_tgz = stage_dir / "iron-skies-1.4.1-server-linux-x86_64.tar.gz"
                with tarfile.open(srv_tgz, "w:gz") as tf:
                    stub = stage_dir / "_stub"
                    tf.add(stub, arcname="iron-skies-1.4.1-server-linux-x86_64/iron-skies-server.x86_64")
                    if srv_oidc is not None:
                        oj = stage_dir / "_oidc_s.json"
                        oj.write_bytes(srv_oidc)
                        tf.add(oj, arcname="iron-skies-1.4.1-server-linux-x86_64/oidc-client.json")
                win_zip = stage_dir / "iron-skies-1.4.1-windows-x86_64.zip"
                with zipfile.ZipFile(win_zip, "w") as zf:
                    zf.writestr("iron-skies-1.4.1-windows-x86_64/iron-skies.exe", b"exe")
                    if win_oidc is not None:
                        zf.writestr("iron-skies-1.4.1-windows-x86_64/oidc-client.json", win_oidc)

            good_stage = base / "stage-good"
            _make_stage(good_stage, valid_json, valid_json, None)
            p_good = subprocess.run(
                ["bash", str(PUBLISH_SH), "--verify-only", "--app-dir", str(good_stage)],
                cwd=str(ROOT),
                env=base_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_good.returncode, 0, p_good.stderr)

            missing_stage = base / "stage-missing-client-oidc"
            _make_stage(missing_stage, None, valid_json, None)
            p_miss = subprocess.run(
                ["bash", str(PUBLISH_SH), "--verify-only", "--app-dir", str(missing_stage)],
                cwd=str(ROOT),
                env=base_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_miss.returncode, 2)
            self.assertIn("missing oidc-client.json", p_miss.stderr)

            leak_stage = base / "stage-server-leak"
            _make_stage(leak_stage, valid_json, valid_json, valid_json)
            p_leak = subprocess.run(
                ["bash", str(PUBLISH_SH), "--verify-only", "--app-dir", str(leak_stage)],
                cwd=str(ROOT),
                env=dict(base_env, IRON_SKIES_ALLOW_MISSING_OIDC="1"),
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_leak.returncode, 2)
            self.assertIn("must NOT contain", p_leak.stderr)

    def test_dockerfile_and_gitattributes_configured(self) -> None:
        docker_text = DOCKERFILE.read_text(encoding="utf-8")
        self.assertIn("ENV DOTNET_GCgen0size=0x400000", docker_text)

        gitattr_text = GITATTRIBUTES.read_text(encoding="utf-8")
        self.assertIn("*.cmd     text eol=crlf", gitattr_text)
        self.assertIn("*.bat     text eol=crlf", gitattr_text)

    def test_launch_sh_record_mode_and_passthrough(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            stub = base / "bin with space" / "godot"
            stub.parent.mkdir(parents=True)
            _write_executable(stub, STUB_ENV_DUMPER)

            rec_dir = base / "record out"
            env = {k: v for k, v in os.environ.items() if k != "DOTNET_GCgen0size"}
            env["PATH"] = f"{stub.parent}:{env.get('PATH', '')}"
            env["IRON_SKIES_RECORD_DIR"] = str(rec_dir)
            proc = subprocess.run(
                [str(LAUNCH_SH), "--record", "--", "--aircraft", "spitfire-mk9", "--label", "two words"],
                cwd=str(base),
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["env"], "0x400000")
            self.assertEqual(
                payload["argv"],
                [
                    "--path", str(ROOT / "game"),
                    "--",
                    "--pacing-trace", str(rec_dir / "pacing.csv"),
                    "--pacing-interactive",
                    "--pacing-warmup", "2",
                    "--pacing-seconds", "600",
                    "--perf-trace",
                    "--aircraft", "spitfire-mk9",
                    "--label", "two words",
                ],
            )
            self.assertIn("[record] output=", proc.stderr)
            self.assertIn("F7", proc.stderr)
            self.assertEqual(json.loads((rec_dir / "perf.log").read_text(encoding="utf-8")), payload)

            # Exit code is propagated through the tee pipeline.
            env_fail = dict(env)
            env_fail["STUB_EXIT_CODE"] = "7"
            proc_fail = subprocess.run(
                [str(LAUNCH_SH), "--record"],
                cwd=str(base),
                env=env_fail,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc_fail.returncode, 7)

            # `--record` after `--` belongs to the game (replay recording), not the wrapper.
            proc_replay = subprocess.run(
                [str(LAUNCH_SH), "--", "--record", "flight.isrp"],
                cwd=str(base),
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(
                json.loads(proc_replay.stdout)["argv"],
                ["--path", str(ROOT / "game"), "--", "--record", "flight.isrp"],
            )


if __name__ == "__main__":
    unittest.main()
