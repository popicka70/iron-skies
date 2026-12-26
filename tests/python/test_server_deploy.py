"""Tests for the dedicated-server container files in deploy/server/."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy" / "server"

STUB_SERVER = """#!/usr/bin/env python3
import json, os, sys
print(json.dumps({"argv": sys.argv[1:], "password_env": "IRON_SKIES_PASSWORD" in os.environ}))
"""


class EntrypointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.app = Path(self._tmp.name) / "app dir"
        self.packs = Path(self._tmp.name) / "packs"
        self.app.mkdir()
        self.packs.mkdir()
        shutil.copy(DEPLOY / "entrypoint.sh", self.app)
        stub = self.app / "iron-skies-server.x86_64"
        stub.write_text(STUB_SERVER, encoding="utf-8")
        stub.chmod(0o755)

    def run_entrypoint(self, *args: str, **settings: str) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("IRON_SKIES_")}
        env.update(IRON_SKIES_PACKS_DIR=str(self.packs), **settings)
        return subprocess.run(
            [str(self.app / "entrypoint.sh"), *args], env=env, capture_output=True, text=True, check=False)

    def test_globe_is_the_default_and_passes_all_settings(self) -> None:
        (self.packs / "world-geodetic-heights.pck").touch()
        result = self.run_entrypoint(
            "--no-aaa", IRON_SKIES_NAME="Brno 1944", IRON_SKIES_PASSWORD="secret", IRON_SKIES_PORT="7801")
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout)
        self.assertEqual(got["argv"], [
            "--headless", "--", "--server", "--port", "7801", "--discovery-port", "0",
            "--name", "Brno 1944", "--password", "secret", "--globe", "--no-aaa"])
        self.assertFalse(got["password_env"])

    def test_globe_without_packs_fails_with_the_reason(self) -> None:
        result = self.run_entrypoint()
        self.assertEqual(result.returncode, 2)
        self.assertIn("world packs", result.stderr)

    def test_flat_needs_no_packs_and_empty_settings_add_no_arguments(self) -> None:
        result = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_PASSWORD="", IRON_SKIES_WEATHER="")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        for flag in ("--globe", "--password", "--weather"):
            self.assertNotIn(flag, argv)

    def test_wrong_mode_and_port_are_rejected(self) -> None:
        self.assertEqual(self.run_entrypoint(IRON_SKIES_MODE="moon").returncode, 2)
        self.assertEqual(self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_PORT="77x").returncode, 2)

    def test_healthcheck_follows_the_bound_udp_port(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
            self.assertEqual(self.run_entrypoint("--healthcheck", IRON_SKIES_PORT=port).returncode, 0)
        self.assertNotEqual(self.run_entrypoint("--healthcheck", IRON_SKIES_PORT=port).returncode, 0)


class DeployFileTests(unittest.TestCase):
    def test_scripts_parse_and_are_executable(self) -> None:
        for name, shell in (("entrypoint.sh", "sh"), ("setup.sh", "bash")):
            path = DEPLOY / name
            self.assertTrue(os.access(path, os.X_OK), name)
            subprocess.run([shell, "-n", str(path)], check=True)

    def test_settings_file_is_ignored_and_the_example_has_no_password(self) -> None:
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("deploy/server/.env", ignored)
        self.assertIn("IRON_SKIES_PASSWORD=\n", (DEPLOY / "env.example").read_text(encoding="utf-8"))

    def test_container_runs_without_privileges(self) -> None:
        self.assertIn("\nUSER app\n", (ROOT / "Dockerfile").read_text(encoding="utf-8"))
        compose = (DEPLOY / "compose.yaml").read_text(encoding="utf-8")
        for line in ("read_only: true", "cap_drop: [ALL]", "no-new-privileges:true"):
            self.assertIn(line, compose)


if __name__ == "__main__":
    unittest.main()
