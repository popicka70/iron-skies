"""Tests for the dedicated-server container files in deploy/server/."""

from __future__ import annotations

import json
import os
import pty
import select
import shutil
import socket
import stat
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


def _flag_value(argv: list[str], flag: str) -> str:
    idx = argv.index(flag)
    return argv[idx + 1]


class EntrypointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.app = Path(self._tmp.name) / "app dir"
        self.packs = Path(self._tmp.name) / "packs"
        self.app.mkdir()
        self.packs.mkdir()
        shutil.copy(DEPLOY / "entrypoint.sh", self.app)
        self.stub = self.app / "iron-skies-server.x86_64"
        self.stub.write_text(STUB_SERVER, encoding="utf-8")
        self.stub.chmod(0o755)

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
        result = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="", IRON_SKIES_PASSWORD="",
            IRON_SKIES_WEATHER="", IRON_SKIES_TRAFFIC_DENSITY="",
            IRON_SKIES_ACCESS_FILE="/data/oidc-access.json",
            IRON_SKIES_OPERATION="", IRON_SKIES_OPERATION_PLAYLIST="", IRON_SKIES_OPERATIONS_DIR="",
            IRON_SKIES_CAMPAIGN_MODE="", IRON_SKIES_CAMPAIGN_DB="/data/campaign.db",
            IRON_SKIES_LOGBOOK_DB="/data/pilot-logbook.db")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        for flag in (
            "--globe", "--password", "--weather", "--traffic-density", "--auth", "--access-file",
            "--oidc-client-id", "--operation", "--operation-playlist", "--operations-dir",
            "--campaign-mode", "--campaign-db", "--logbook-db",
        ):
            self.assertNotIn(flag, argv)

    def test_campaign_mode_rotating_dynamic_db_and_invalid_rejection(self) -> None:
        rotating = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
            IRON_SKIES_CAMPAIGN_MODE="rotating",
            IRON_SKIES_CAMPAIGN_DB="/data/campaign.db",
        )
        self.assertEqual(rotating.returncode, 0, rotating.stderr)
        rotating_argv = json.loads(rotating.stdout)["argv"]
        self.assertEqual(_flag_value(rotating_argv, "--campaign-mode"), "rotating")
        self.assertNotIn("--campaign-db", rotating_argv)
        self.assertEqual(_flag_value(rotating_argv, "--logbook-db"), "/data/pilot-logbook.db")
        self.assertEqual(rotating_argv[-1], "--no-aaa")

        dynamic_default = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
            IRON_SKIES_CAMPAIGN_MODE="dynamic",
        )
        self.assertEqual(dynamic_default.returncode, 0, dynamic_default.stderr)
        dynamic_default_argv = json.loads(dynamic_default.stdout)["argv"]
        self.assertEqual(_flag_value(dynamic_default_argv, "--campaign-mode"), "dynamic")
        self.assertEqual(_flag_value(dynamic_default_argv, "--campaign-db"), "/data/campaign.db")
        self.assertEqual(_flag_value(dynamic_default_argv, "--logbook-db"), "/data/pilot-logbook.db")

        dynamic_custom = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
            IRON_SKIES_CAMPAIGN_MODE="dynamic",
            IRON_SKIES_CAMPAIGN_DB="/data/normandy-campaign.db",
        )
        self.assertEqual(dynamic_custom.returncode, 0, dynamic_custom.stderr)
        dynamic_custom_argv = json.loads(dynamic_custom.stdout)["argv"]
        self.assertEqual(_flag_value(dynamic_custom_argv, "--campaign-mode"), "dynamic")
        self.assertEqual(_flag_value(dynamic_custom_argv, "--campaign-db"), "/data/normandy-campaign.db")
        self.assertEqual(_flag_value(dynamic_custom_argv, "--logbook-db"), "/data/pilot-logbook.db")
        self.assertEqual(dynamic_custom_argv[-1], "--no-aaa")

        bad_mode = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_CAMPAIGN_MODE="endless")
        self.assertEqual(bad_mode.returncode, 2)
        self.assertIn("IRON_SKIES_CAMPAIGN_MODE", bad_mode.stderr)

        blank_db = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_CAMPAIGN_MODE="dynamic",
            IRON_SKIES_CAMPAIGN_DB="   ",
        )
        self.assertEqual(blank_db.returncode, 2)
        self.assertIn("IRON_SKIES_CAMPAIGN_DB", blank_db.stderr)

    def test_logbook_db_forwarded_in_rotating_and_dynamic_modes(self) -> None:
        playlist_rotating = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION_PLAYLIST="default-playlist.json",
            IRON_SKIES_CAMPAIGN_MODE="rotating",
        )
        self.assertEqual(playlist_rotating.returncode, 0, playlist_rotating.stderr)
        pl_argv = json.loads(playlist_rotating.stdout)["argv"]
        self.assertEqual(_flag_value(pl_argv, "--operation-playlist"), "default-playlist.json")
        self.assertEqual(_flag_value(pl_argv, "--campaign-mode"), "rotating")
        self.assertNotIn("--campaign-db", pl_argv)
        self.assertEqual(_flag_value(pl_argv, "--logbook-db"), "/data/pilot-logbook.db")
        self.assertEqual(pl_argv[-1], "--no-aaa")

        rotating_custom = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="battle-of-britain-1940",
            IRON_SKIES_CAMPAIGN_MODE="rotating",
            IRON_SKIES_LOGBOOK_DB="/data/squadron-logbook.db",
        )
        self.assertEqual(rotating_custom.returncode, 0, rotating_custom.stderr)
        rot_custom_argv = json.loads(rotating_custom.stdout)["argv"]
        self.assertEqual(_flag_value(rot_custom_argv, "--logbook-db"), "/data/squadron-logbook.db")

        dynamic_custom = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION_PLAYLIST="default-playlist.json",
            IRON_SKIES_CAMPAIGN_MODE="dynamic",
            IRON_SKIES_CAMPAIGN_DB="/data/campaign.db",
            IRON_SKIES_LOGBOOK_DB="/data/custom-logbook.db",
        )
        self.assertEqual(dynamic_custom.returncode, 0, dynamic_custom.stderr)
        dyn_custom_argv = json.loads(dynamic_custom.stdout)["argv"]
        self.assertEqual(_flag_value(dyn_custom_argv, "--campaign-db"), "/data/campaign.db")
        self.assertEqual(_flag_value(dyn_custom_argv, "--logbook-db"), "/data/custom-logbook.db")
        self.assertEqual(dyn_custom_argv[-1], "--no-aaa")

        blank_logbook = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
            IRON_SKIES_CAMPAIGN_MODE="rotating",
            IRON_SKIES_LOGBOOK_DB="   ",
        )
        self.assertEqual(blank_logbook.returncode, 2)
        self.assertIn("IRON_SKIES_LOGBOOK_DB", blank_logbook.stderr)

    def test_traffic_density_valid_values_and_invalid_rejection(self) -> None:
        for density in ("off", "low", "medium", "high"):
            res = self.run_entrypoint(
                "--no-aaa",
                IRON_SKIES_MODE="flat",
                IRON_SKIES_TRAFFIC_DENSITY=density,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            argv = json.loads(res.stdout)["argv"]
            self.assertEqual(_flag_value(argv, "--traffic-density"), density)
            self.assertEqual(argv[-1], "--no-aaa")

        for bad in ("extreme", "2", "HIGH"):
            res = self.run_entrypoint(
                IRON_SKIES_MODE="flat",
                IRON_SKIES_TRAFFIC_DENSITY=bad,
            )
            self.assertEqual(res.returncode, 2)
            self.assertIn("IRON_SKIES_TRAFFIC_DENSITY", res.stderr)

    def test_online_operation_settings_pass_cli_flags(self) -> None:
        result = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="open",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
            IRON_SKIES_OPERATION_PLAYLIST="/data/playlist.json",
            IRON_SKIES_OPERATIONS_DIR="/data/operations",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        self.assertEqual(_flag_value(argv, "--auth"), "open")
        self.assertEqual(_flag_value(argv, "--operation"), "normandy-breakout-1944")
        self.assertEqual(_flag_value(argv, "--operation-playlist"), "/data/playlist.json")
        self.assertEqual(_flag_value(argv, "--operations-dir"), "/data/operations")
        self.assertEqual(argv[-1], "--no-aaa")

        single = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="normandy-breakout-1944",
        )
        self.assertEqual(single.returncode, 0, single.stderr)
        single_argv = json.loads(single.stdout)["argv"]
        self.assertEqual(_flag_value(single_argv, "--operation"), "normandy-breakout-1944")
        self.assertNotIn("--operation-playlist", single_argv)
        self.assertNotIn("--operations-dir", single_argv)

    def test_legacy_password_mode_without_auth_env(self) -> None:
        result = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_PASSWORD="secret",
            IRON_SKIES_ACCESS_FILE="/data/oidc-access.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout)
        argv = got["argv"]
        self.assertEqual(_flag_value(argv, "--password"), "secret")
        self.assertNotIn("--auth", argv)
        self.assertNotIn("--access-file", argv)
        self.assertFalse(got["password_env"])

    def test_explicit_auth_open_and_password(self) -> None:
        open_res = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="open", IRON_SKIES_PASSWORD="stale")
        self.assertEqual(open_res.returncode, 0, open_res.stderr)
        open_got = json.loads(open_res.stdout)
        self.assertEqual(_flag_value(open_got["argv"], "--auth"), "open")
        self.assertNotIn("--password", open_got["argv"])
        self.assertNotIn("--access-file", open_got["argv"])
        self.assertFalse(open_got["password_env"])

        pw_res = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="password", IRON_SKIES_PASSWORD="secret")
        self.assertEqual(pw_res.returncode, 0, pw_res.stderr)
        pw_got = json.loads(pw_res.stdout)
        self.assertEqual(_flag_value(pw_got["argv"], "--auth"), "password")
        self.assertEqual(_flag_value(pw_got["argv"], "--password"), "secret")
        self.assertNotIn("--access-file", pw_got["argv"])
        self.assertFalse(pw_got["password_env"])

    def test_oidc_mode_with_default_issuer_and_access_file(self) -> None:
        result = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="oidc",
            IRON_SKIES_OIDC_CLIENT_ID="12345.apps.googleusercontent.com",
            IRON_SKIES_PASSWORD="leftover")
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout)
        argv = got["argv"]
        self.assertEqual(_flag_value(argv, "--auth"), "oidc")
        self.assertEqual(_flag_value(argv, "--oidc-client-id"), "12345.apps.googleusercontent.com")
        self.assertEqual(_flag_value(argv, "--access-file"), "/data/oidc-access.json")
        for flag in ("--oidc-issuer", "--oidc-owner", "--password"):
            self.assertNotIn(flag, argv)
        self.assertFalse(got["password_env"])

    def test_oidc_mode_with_custom_issuer_owner_and_access_file(self) -> None:
        result = self.run_entrypoint(
            "--no-aaa",
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="oidc",
            IRON_SKIES_OIDC_CLIENT_ID="custom-client-id",
            IRON_SKIES_OIDC_ISSUER="https://idp.example.com",
            IRON_SKIES_OWNER="https://idp.example.com|user-42",
            IRON_SKIES_ACCESS_FILE="/data/custom-access.json",
            IRON_SKIES_WEATHER="clear")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        self.assertEqual(_flag_value(argv, "--auth"), "oidc")
        self.assertEqual(_flag_value(argv, "--oidc-client-id"), "custom-client-id")
        self.assertEqual(_flag_value(argv, "--oidc-issuer"), "https://idp.example.com")
        self.assertEqual(_flag_value(argv, "--oidc-owner"), "https://idp.example.com|user-42")
        self.assertEqual(_flag_value(argv, "--access-file"), "/data/custom-access.json")
        self.assertEqual(_flag_value(argv, "--weather"), "clear")
        self.assertEqual(argv[-1], "--no-aaa")

    def test_oidc_whitelist_mode(self) -> None:
        result = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="oidc-whitelist",
            IRON_SKIES_OIDC_CLIENT_ID="squad-client",
            IRON_SKIES_OWNER="owner@example.com",
            IRON_SKIES_ADMINS="wing1@example.com,wing2@example.com",
            IRON_SKIES_OIDC_ADMIN_CLAIM="realm_access.roles",
            IRON_SKIES_OIDC_ADMIN_ROLE="iron-skies-admin")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        self.assertEqual(_flag_value(argv, "--auth"), "oidc-whitelist")
        self.assertEqual(_flag_value(argv, "--oidc-client-id"), "squad-client")
        self.assertEqual(_flag_value(argv, "--oidc-owner"), "owner@example.com")
        self.assertEqual(_flag_value(argv, "--oidc-admin"), "wing1@example.com,wing2@example.com")
        self.assertEqual(_flag_value(argv, "--oidc-admin-claim"), "realm_access.roles")
        self.assertEqual(_flag_value(argv, "--oidc-admin-role"), "iron-skies-admin")
        self.assertEqual(_flag_value(argv, "--access-file"), "/data/oidc-access.json")
        self.assertNotIn("--oidc-issuer", argv)

    def test_oidc_admin_role_without_claim_exits_2(self) -> None:
        bad = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="oidc",
            IRON_SKIES_OIDC_CLIENT_ID="cid-1",
            IRON_SKIES_OIDC_ADMIN_ROLE="admin")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("IRON_SKIES_OIDC_ADMIN_CLAIM", bad.stderr)

    def test_invalid_auth_and_missing_oidc_client_id_exit_2(self) -> None:
        bad_auth = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="kerberos")
        self.assertEqual(bad_auth.returncode, 2)
        self.assertIn("IRON_SKIES_AUTH", bad_auth.stderr)

        missing_cid = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="oidc")
        self.assertEqual(missing_cid.returncode, 2)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID", missing_cid.stderr)

        blank_cid = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_AUTH="oidc-whitelist", IRON_SKIES_OIDC_CLIENT_ID="   ")
        self.assertEqual(blank_cid.returncode, 2)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID", blank_cid.stderr)

    def test_server_bin_override_runs_entrypoint_directly(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("IRON_SKIES_")}
        env.update(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_AUTH="oidc",
            IRON_SKIES_OIDC_CLIENT_ID="override-client",
            IRON_SKIES_SERVER_BIN=str(self.stub),
        )
        result = subprocess.run(
            [str(DEPLOY / "entrypoint.sh")], env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)["argv"]
        self.assertEqual(_flag_value(argv, "--auth"), "oidc")
        self.assertEqual(_flag_value(argv, "--oidc-client-id"), "override-client")

    def test_wrong_mode_and_port_are_rejected(self) -> None:
        self.assertEqual(self.run_entrypoint(IRON_SKIES_MODE="moon").returncode, 2)
        self.assertEqual(self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_PORT="77x").returncode, 2)

    def test_play_mode_and_coop_side_forwarding_and_validation(self) -> None:
        coop = self.run_entrypoint(
            IRON_SKIES_MODE="flat",
            IRON_SKIES_OPERATION="blitz-london-swarm-defense-1940",
            IRON_SKIES_PLAY_MODE="coop",
            IRON_SKIES_COOP_SIDE="allies",
        )
        self.assertEqual(coop.returncode, 0, coop.stderr)
        argv = json.loads(coop.stdout)["argv"]
        self.assertEqual(_flag_value(argv, "--play-mode"), "coop")
        self.assertEqual(_flag_value(argv, "--coop-side"), "allies")

        pvp = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_PLAY_MODE="pvp")
        self.assertEqual(pvp.returncode, 0, pvp.stderr)
        pvp_argv = json.loads(pvp.stdout)["argv"]
        self.assertEqual(_flag_value(pvp_argv, "--play-mode"), "pvp")
        self.assertNotIn("--coop-side", pvp_argv)

        bad_mode = self.run_entrypoint(IRON_SKIES_MODE="flat", IRON_SKIES_PLAY_MODE="arcade")
        self.assertEqual(bad_mode.returncode, 2)
        self.assertIn("IRON_SKIES_PLAY_MODE", bad_mode.stderr)

        bad_combo = self.run_entrypoint(
            IRON_SKIES_MODE="flat", IRON_SKIES_PLAY_MODE="pvp", IRON_SKIES_COOP_SIDE="allies"
        )
        self.assertEqual(bad_combo.returncode, 2)
        self.assertIn("IRON_SKIES_COOP_SIDE", bad_combo.stderr)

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
        self.assertIn("deploy/server/data/", ignored)
        env_example = (DEPLOY / "env.example").read_text(encoding="utf-8")
        for expected in (
            "IRON_SKIES_AUTH=\n",
            "IRON_SKIES_PASSWORD=\n",
            "IRON_SKIES_OIDC_CLIENT_ID=\n",
            "IRON_SKIES_OIDC_ISSUER=\n",
            "IRON_SKIES_OWNER=\n",
            "IRON_SKIES_ADMINS=\n",
            "IRON_SKIES_OIDC_ADMIN_CLAIM=\n",
            "IRON_SKIES_OIDC_ADMIN_ROLE=\n",
            "IRON_SKIES_DATA_DIR=./data\n",
            "IRON_SKIES_TRAFFIC_DENSITY=\n",
            "IRON_SKIES_OPERATION=\n",
            "IRON_SKIES_OPERATION_PLAYLIST=\n",
            "IRON_SKIES_OPERATIONS_DIR=\n",
            "IRON_SKIES_PLAY_MODE=\n",
            "IRON_SKIES_COOP_SIDE=\n",
            "IRON_SKIES_CAMPAIGN_MODE=rotating\n",
            "IRON_SKIES_CAMPAIGN_DB=/data/campaign.db\n",
            "IRON_SKIES_LOGBOOK_DB=/data/pilot-logbook.db\n",
            "https://accounts.google.com",
        ):
            self.assertIn(expected, env_example)

    def test_container_runs_without_privileges(self) -> None:
        self.assertIn("\nUSER app\n", (ROOT / "Dockerfile").read_text(encoding="utf-8"))
        compose = (DEPLOY / "compose.yaml").read_text(encoding="utf-8")
        for line in (
            "read_only: true",
            "cap_drop: [ALL]",
            "no-new-privileges:true",
            "network_mode: host",
            "/tmp:size=128m,mode=1777",
            "- ../../packs:/packs:ro",
            "- ${IRON_SKIES_DATA_DIR:-./data}:/data",
            "IRON_SKIES_AUTH: ${IRON_SKIES_AUTH:-}",
            "IRON_SKIES_OIDC_ISSUER: ${IRON_SKIES_OIDC_ISSUER:-}",
            "IRON_SKIES_OIDC_CLIENT_ID: ${IRON_SKIES_OIDC_CLIENT_ID:-}",
            "IRON_SKIES_OWNER: ${IRON_SKIES_OWNER:-}",
            "IRON_SKIES_ADMINS: ${IRON_SKIES_ADMINS:-}",
            "IRON_SKIES_OIDC_ADMIN_CLAIM: ${IRON_SKIES_OIDC_ADMIN_CLAIM:-}",
            "IRON_SKIES_OIDC_ADMIN_ROLE: ${IRON_SKIES_OIDC_ADMIN_ROLE:-}",
            "IRON_SKIES_ACCESS_FILE: ${IRON_SKIES_ACCESS_FILE:-/data/oidc-access.json}",
            "IRON_SKIES_TRAFFIC_DENSITY: ${IRON_SKIES_TRAFFIC_DENSITY:-}",
            "IRON_SKIES_OPERATION: ${IRON_SKIES_OPERATION:-}",
            "IRON_SKIES_OPERATION_PLAYLIST: ${IRON_SKIES_OPERATION_PLAYLIST:-}",
            "IRON_SKIES_OPERATIONS_DIR: ${IRON_SKIES_OPERATIONS_DIR:-}",
            "IRON_SKIES_PLAY_MODE: ${IRON_SKIES_PLAY_MODE:-}",
            "IRON_SKIES_COOP_SIDE: ${IRON_SKIES_COOP_SIDE:-}",
            "IRON_SKIES_CAMPAIGN_MODE: ${IRON_SKIES_CAMPAIGN_MODE:-rotating}",
            "IRON_SKIES_CAMPAIGN_DB: ${IRON_SKIES_CAMPAIGN_DB:-/data/campaign.db}",
            "IRON_SKIES_LOGBOOK_DB: ${IRON_SKIES_LOGBOOK_DB:-/data/pilot-logbook.db}",
        ):
            self.assertIn(line, compose)
        self.assertNotIn("${IRON_SKIES_DATA_DIR:-./data}:/data:ro", compose)


class SetupScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)
        shutil.copy(DEPLOY / "env.example", self.work / "env.example")

    def _run_setup_fn(self, script_snippet: str, **extra_env: str) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("IRON_SKIES_")}
        env.update(extra_env)
        cmd = (
            f'source "{DEPLOY / "setup.sh"}"\n'
            f'here="{self.work}"\n'
            f'env_file="{self.work / ".env"}"\n'
            f'{script_snippet}\n'
        )
        return subprocess.run(
            ["bash", "-c", cmd], env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, check=False)

    def test_noninteractive_default_creates_password_env_and_data_dir(self) -> None:
        res = self._run_setup_fn('configure_env\ndir="$(resolve_data_dir)"\nensure_data_dir "$dir"')
        self.assertEqual(res.returncode, 0, res.stderr)
        env_path = self.work / ".env"
        self.assertEqual(stat.S_IMODE(env_path.stat().st_mode), 0o600)
        text = env_path.read_text(encoding="utf-8")
        self.assertIn("IRON_SKIES_AUTH=\n", text)
        pw_line = next(line for line in text.splitlines() if line.startswith("IRON_SKIES_PASSWORD="))
        self.assertEqual(len(pw_line.split("=", 1)[1]), 16)
        data_dir = self.work / "data"
        self.assertTrue(data_dir.is_dir())
        self.assertEqual(stat.S_IMODE(data_dir.stat().st_mode), 0o700)
        self.assertIn("chown 1654:1654", (DEPLOY / "setup.sh").read_text(encoding="utf-8"))

    def test_noninteractive_oidc_and_existing_env_preservation(self) -> None:
        res = self._run_setup_fn(
            "configure_env",
            IRON_SKIES_AUTH="oidc",
            IRON_SKIES_OIDC_CLIENT_ID="cid-123.apps.googleusercontent.com",
            IRON_SKIES_OWNER="https://accounts.google.com|sub-99",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        env_path = self.work / ".env"
        text = env_path.read_text(encoding="utf-8")
        self.assertIn("IRON_SKIES_AUTH=oidc\n", text)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID=cid-123.apps.googleusercontent.com\n", text)
        self.assertIn("IRON_SKIES_OWNER=https://accounts.google.com|sub-99\n", text)
        self.assertIn("IRON_SKIES_PASSWORD=\n", text)

        # Second run preserves existing .env settings even with different environment variables.
        res2 = self._run_setup_fn(
            "configure_env",
            IRON_SKIES_AUTH="open",
            IRON_SKIES_OIDC_CLIENT_ID="other",
            IRON_SKIES_OWNER="other@example.com",
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        text2 = env_path.read_text(encoding="utf-8")
        self.assertIn("IRON_SKIES_AUTH=oidc\n", text2)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID=cid-123.apps.googleusercontent.com\n", text2)
        self.assertIn("IRON_SKIES_OWNER=https://accounts.google.com|sub-99\n", text2)

    def test_upgrade_of_legacy_env_preserves_password_and_adds_oidc_keys(self) -> None:
        env_path = self.work / ".env"
        env_path.write_text("IRON_SKIES_VERSION=1.3.2\nIRON_SKIES_PASSWORD=oldpass123\n", encoding="utf-8")
        res = self._run_setup_fn("configure_env")
        self.assertEqual(res.returncode, 0, res.stderr)
        text = env_path.read_text(encoding="utf-8")
        self.assertIn("IRON_SKIES_PASSWORD=oldpass123\n", text)
        self.assertIn("IRON_SKIES_AUTH=\n", text)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID=\n", text)
        self.assertIn("IRON_SKIES_OWNER=\n", text)
        self.assertIn("IRON_SKIES_ADMINS=\n", text)
        self.assertIn("IRON_SKIES_OIDC_ADMIN_CLAIM=\n", text)
        self.assertIn("IRON_SKIES_OIDC_ADMIN_ROLE=\n", text)
        self.assertIn("IRON_SKIES_DATA_DIR=./data\n", text)
        self.assertIn("IRON_SKIES_OPERATION=\n", text)
        self.assertIn("IRON_SKIES_OPERATION_PLAYLIST=\n", text)
        self.assertIn("IRON_SKIES_OPERATIONS_DIR=\n", text)
        self.assertIn("IRON_SKIES_CAMPAIGN_MODE=rotating\n", text)
        self.assertIn("IRON_SKIES_CAMPAIGN_DB=/data/campaign.db\n", text)
        self.assertIn("IRON_SKIES_LOGBOOK_DB=/data/pilot-logbook.db\n", text)
        self.assertIn("IRON_SKIES_TRAFFIC_DENSITY=\n", text)

    def test_upgrade_backfill_preserves_custom_adr0063_settings(self) -> None:
        env_path = self.work / ".env"
        env_path.write_text(
            "\n".join([
                "IRON_SKIES_VERSION=1.3.9",
                "IRON_SKIES_AUTH=oidc",
                "IRON_SKIES_OIDC_CLIENT_ID=custom-client.apps.googleusercontent.com",
                "IRON_SKIES_DATA_DIR=/srv/iron-skies-data",
                "IRON_SKIES_OPERATION=normandy-breakout-1944",
                "IRON_SKIES_CAMPAIGN_MODE=dynamic",
                "IRON_SKIES_CAMPAIGN_DB=/data/custom-campaign.db",
                "",
            ]),
            encoding="utf-8",
        )
        res = self._run_setup_fn("configure_env")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(stat.S_IMODE(env_path.stat().st_mode), 0o600)
        lines = env_path.read_text(encoding="utf-8").splitlines()
        self.assertIn("IRON_SKIES_OPERATION=normandy-breakout-1944", lines)
        self.assertIn("IRON_SKIES_CAMPAIGN_MODE=dynamic", lines)
        self.assertIn("IRON_SKIES_CAMPAIGN_DB=/data/custom-campaign.db", lines)
        self.assertIn("IRON_SKIES_DATA_DIR=/srv/iron-skies-data", lines)
        self.assertIn("IRON_SKIES_OPERATION_PLAYLIST=", lines)
        self.assertIn("IRON_SKIES_OPERATIONS_DIR=", lines)
        self.assertIn("IRON_SKIES_LOGBOOK_DB=/data/pilot-logbook.db", lines)
        self.assertIn("IRON_SKIES_TRAFFIC_DENSITY=", lines)
        keys = [line.split("=", 1)[0] for line in lines if "=" in line]
        self.assertEqual(len(keys), len(set(keys)), f"duplicate keys written: {keys}")

    def test_oidc_without_client_id_fails_in_setup(self) -> None:
        res = self._run_setup_fn("configure_env", IRON_SKIES_AUTH="oidc")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID", res.stderr)
        self.assertFalse((self.work / ".env").exists())

    def test_interactive_prompt_writes_oidc_settings(self) -> None:
        master_fd, slave_fd = pty.openpty()
        self.addCleanup(lambda: os.close(master_fd))
        env = {k: v for k, v in os.environ.items() if not k.startswith("IRON_SKIES_")}
        cmd = (
            f'source "{DEPLOY / "setup.sh"}"\n'
            f'here="{self.work}"\n'
            f'env_file="{self.work / ".env"}"\n'
            "configure_env\n"
        )
        proc = subprocess.Popen(
            ["bash", "-c", cmd], env=env, stdin=slave_fd, stdout=slave_fd, stderr=slave_fd, close_fds=True)
        os.close(slave_fd)
        prompts_and_answers = [
            (b"Access mode", b"oidc-whitelist\n"),
            (b"OIDC client ID", b"interactive-cid\n"),
            (b"OIDC issuer URL", b"\n"),
            (b"Server owner", b"leader@example.com\n"),
        ]
        output = bytearray()
        for expected_prompt, answer in prompts_and_answers:
            while expected_prompt not in output:
                ready, _, _ = select.select([master_fd], [], [], 5.0)
                if not ready:
                    break
                try:
                    chunk = os.read(master_fd, 4096)
                    if not chunk:
                        break
                    output.extend(chunk)
                except OSError:
                    break
            os.write(master_fd, answer)
        while True:
            ready, _, _ = select.select([master_fd], [], [], 5.0)
            if not ready:
                break
            try:
                chunk = os.read(master_fd, 4096)
                if not chunk:
                    break
                output.extend(chunk)
            except OSError:
                break
        rc = proc.wait(timeout=10)
        self.assertEqual(rc, 0, output.decode("utf-8", errors="replace"))
        text = (self.work / ".env").read_text(encoding="utf-8")
        self.assertIn("IRON_SKIES_AUTH=oidc-whitelist\n", text)
        self.assertIn("IRON_SKIES_OIDC_CLIENT_ID=interactive-cid\n", text)
        self.assertIn("IRON_SKIES_OIDC_ISSUER=\n", text)
        self.assertIn("IRON_SKIES_OWNER=leader@example.com\n", text)
        self.assertIn("IRON_SKIES_PASSWORD=\n", text)


if __name__ == "__main__":
    unittest.main()
