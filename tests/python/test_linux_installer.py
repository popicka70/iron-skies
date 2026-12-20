"""Unit and integration tests for the automated Linux installer (`tools/installer/linux/`)."""

from __future__ import annotations

import gzip
import hashlib
import http.server
import io
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LINUX_INSTALLER_DIR = ROOT / "tools" / "installer" / "linux"
if str(LINUX_INSTALLER_DIR) not in sys.path:
    sys.path.insert(0, str(LINUX_INSTALLER_DIR))

import installer_engine  # noqa: E402


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_tar_gz(dest: Path, entries: dict[str, bytes], symlinks: dict[str, str] | None = None) -> None:
    with tarfile.open(dest, "w:gz") as tf:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith((".sh", ".x86_64")) else 0o644
            tf.addfile(info, io.BytesIO(data))
        for link_name, target in (symlinks or {}).items():
            info = tarfile.TarInfo(name=link_name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tf.addfile(info)


class TestLinuxInstallerUnit(unittest.TestCase):
    def test_parse_sha256sums_and_tags(self) -> None:
        h1 = "a" * 64
        h2 = "B" * 64
        sums = installer_engine.parse_sha256sums(
            f"# comment\n{h1}  iron-skies-1.0.2-linux-x86_64.tar.gz\n{h2} *world-packs.json\n"
        )
        self.assertEqual(sums["iron-skies-1.0.2-linux-x86_64.tar.gz"], h1)
        self.assertEqual(sums["world-packs.json"], "b" * 64)

        self.assertTrue(installer_engine.is_app_release_tag("v1.0.2"))
        self.assertTrue(installer_engine.is_app_release_tag("v2.0.0-rc1"))
        self.assertFalse(installer_engine.is_app_release_tag("world-pck-2026.12.19"))
        self.assertFalse(installer_engine.is_app_release_tag("content-2026.12.03"))

    def test_extract_tar_safely_rejects_traversal_and_escaping_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            evil_tar = root / "evil.tar.gz"
            _make_tar_gz(evil_tar, {"iron-skies-1.0.2-linux-x86_64/../../escape.txt": b"bad"})
            with self.assertRaises(ValueError):
                installer_engine.extract_tar_safely(evil_tar, root / "out1")
            self.assertFalse((root / "escape.txt").exists())

            evil_sym = root / "evil-sym.tar.gz"
            _make_tar_gz(evil_sym, {}, symlinks={"iron-skies-1.0.2-linux-x86_64/badlink": "/etc/passwd"})
            with self.assertRaises(ValueError):
                installer_engine.extract_tar_safely(evil_sym, root / "out2")

    def test_resumable_http_range_download_and_redirect_strips_auth(self) -> None:
        payload = bytes((i * 31) & 0xFF for i in range(128 * 1024))
        expected_sha = _sha256_bytes(payload)
        state = {"saw_range": False, "redirect_had_auth": False}

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                if self.path == "/api/asset":
                    # Redirect to a distinct host string (localhost vs 127.0.0.1) to test header stripping.
                    port = self.server.server_address[1]
                    self.send_response(302)
                    self.send_header("Location", f"http://localhost:{port}/cdn/blob.bin")
                    self.end_headers()
                    return

                if self.path == "/cdn/blob.bin":
                    if self.headers.get("Authorization"):
                        state["redirect_had_auth"] = True
                    rng = self.headers.get("Range")
                    start = 0
                    if rng and rng.startswith("bytes="):
                        state["saw_range"] = True
                        start = int(rng.split("=", 1)[1].split("-", 1)[0])
                    body = payload[start:]
                    self.send_response(206 if start > 0 else 200)
                    self.send_header("Content-Length", str(len(body)))
                    if start > 0:
                        self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
                    self.end_headers()
                    self.wfile.write(body)
                    return

                self.send_response(404)
                self.end_headers()

        class ReusableTCPServer(socketserver.ThreadingTCPServer):
            allow_reuse_address = True

        with ReusableTCPServer(("127.0.0.1", 0), Handler) as srv:
            port = srv.server_address[1]
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                with tempfile.TemporaryDirectory() as td:
                    dest = Path(td) / "blob.bin"
                    # Pre-seed first 32 KiB so download must resume via Range.
                    dest.write_bytes(payload[: 32 * 1024])
                    ok = installer_engine.download_file_resumable(
                        url=f"http://127.0.0.1:{port}/cdn/blob.bin",
                        dest=dest,
                        expected_size=len(payload),
                        token="secret-token",
                        api_asset_url=f"http://127.0.0.1:{port}/api/asset",
                    )
                    self.assertTrue(ok)
                    self.assertEqual(installer_engine.sha256_file(dest), expected_sha)
                    self.assertTrue(state["saw_range"])
                    self.assertFalse(state["redirect_had_auth"])
            finally:
                srv.shutdown()


class TestLinuxInstallerEndToEnd(unittest.TestCase):
    def test_standalone_script_full_lifecycle_and_desktop_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            build_out = root / "built"
            env_build = dict(os.environ, OUT_DIR=str(build_out))
            res_build = subprocess.run(
                [str(ROOT / "tools" / "build_installers.sh"), "--linux-only"],
                env=env_build,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_build.returncode, 0, res_build.stdout + res_build.stderr)
            installer_sh = build_out / "iron-skies-setup-linux.sh"
            self.assertTrue(installer_sh.is_file())

            # Create mock release & world packs.
            rel_dir = root / "release-1.0.2"
            world_dir = root / "world-pck"
            rel_dir.mkdir()
            world_dir.mkdir()

            sim_pck = b"GDPC-SIM-" + b"S" * 8192
            sim_gz = gzip.compress(sim_pck, mtime=0)
            (world_dir / "world-sim-01.pck.gz").write_bytes(sim_gz)

            vis_pck = b"GDPC-VIS-" + b"V" * 8192
            (world_dir / "world-vis-01.pck").write_bytes(vis_pck)

            manifest = {
                "version": 1,
                "engine": "4.7.2",
                "release": {"repo": "popicka70/iron-skies", "tag": "world-pck-test"},
                "profiles": {
                    "full": {"description": "Full", "roles": ["sim", "visual"]},
                    "server": {"description": "Server", "roles": ["sim"]},
                },
                "packs": [
                    {
                        "id": "world-sim-01",
                        "group": "sim",
                        "role": "sim",
                        "description": "Sim pack",
                        "pckFile": "world-sim-01.pck",
                        "pckBytes": len(sim_pck),
                        "pckSha256": _sha256_bytes(sim_pck),
                        "asset": "world-sim-01.pck.gz",
                        "compression": "gzip",
                        "downloadBytes": len(sim_gz),
                        "downloadSha256": _sha256_bytes(sim_gz),
                        "tag": "world-pck-test",
                        "url": "https://example.invalid/world-sim-01.pck.gz",
                    },
                    {
                        "id": "world-vis-01",
                        "group": "vis",
                        "role": "visual",
                        "description": "Visual pack",
                        "pckFile": "world-vis-01.pck",
                        "pckBytes": len(vis_pck),
                        "pckSha256": _sha256_bytes(vis_pck),
                        "asset": "world-vis-01.pck",
                        "compression": "none",
                        "downloadBytes": len(vis_pck),
                        "downloadSha256": _sha256_bytes(vis_pck),
                        "tag": "world-pck-test",
                        "url": "https://example.invalid/world-vis-01.pck",
                    },
                ],
            }
            manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
            (rel_dir / "world-packs.json").write_bytes(manifest_bytes)
            (world_dir / "world-packs.json").write_bytes(manifest_bytes)

            client_tar = rel_dir / "iron-skies-1.0.2-linux-x86_64.tar.gz"
            _make_tar_gz(client_tar, {
                "iron-skies-1.0.2-linux-x86_64/iron-skies.sh": b"#!/usr/bin/env sh\necho LAUNCHED\n",
                "iron-skies-1.0.2-linux-x86_64/iron-skies.x86_64": b"FAKE-ELF-1.0.2",
                "iron-skies-1.0.2-linux-x86_64/world-packs.json": manifest_bytes,
                "iron-skies-1.0.2-linux-x86_64/packs/README.txt": b"packs",
                "iron-skies-1.0.2-linux-x86_64/data_IronSkies.Game_linuxbsd_x86_64/stale.dll": b"STALE",
            })

            server_tar = rel_dir / "iron-skies-1.0.2-server-linux-x86_64.tar.gz"
            _make_tar_gz(server_tar, {
                "iron-skies-1.0.2-server-linux-x86_64/iron-skies-server.sh": b"#!/usr/bin/env sh\necho SERVER\n",
                "iron-skies-1.0.2-server-linux-x86_64/iron-skies-server.x86_64": b"FAKE-SERVER-1.0.2",
                "iron-skies-1.0.2-server-linux-x86_64/world-packs.json": manifest_bytes,
            })

            (rel_dir / "SHA256SUMS").write_text(
                f"{installer_engine.sha256_file(client_tar)}  {client_tar.name}\n"
                f"{installer_engine.sha256_file(server_tar)}  {server_tar.name}\n",
                encoding="utf-8",
            )

            # Isolated HOME / XDG / Desktop / Bin environment.
            fake_home = root / "home"
            xdg_data = fake_home / ".local" / "share"
            desktop_dir = fake_home / "Desktop"
            bin_dir = fake_home / ".local" / "bin"
            for d in (fake_home, xdg_data, desktop_dir, bin_dir):
                d.mkdir(parents=True, exist_ok=True)

            user_data = xdg_data / "godot" / "app_userdata" / "Iron Skies"
            user_data.mkdir(parents=True, exist_ok=True)
            (user_data / "settings.cfg").write_text("saved_setting=1\n", encoding="utf-8")

            run_env = dict(
                os.environ,
                HOME=str(fake_home),
                XDG_DATA_HOME=str(xdg_data),
                XDG_DESKTOP_DIR=str(desktop_dir),
                IRON_SKIES_BIN_DIR=str(bin_dir),
            )
            run_env.pop("DISPLAY", None)
            run_env.pop("WAYLAND_DISPLAY", None)

            install_dir = xdg_data / "iron-skies"

            # 1. Starter install
            r1 = subprocess.run(
                [str(installer_sh), "--yes", "--edition", "starter", "--source-dir", str(rel_dir)],
                env=run_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertTrue((install_dir / "iron-skies.x86_64").is_file())
            self.assertTrue((install_dir / "iron-skies-setup.sh").is_file())
            self.assertTrue((xdg_data / "icons/hicolor/scalable/apps/iron-skies.svg").is_file())
            self.assertTrue((bin_dir / "iron-skies").is_file())
            self.assertTrue((bin_dir / "iron-skies-setup").is_file())
            self.assertTrue((desktop_dir / "iron-skies.desktop").is_file())

            # Validate generated .desktop files if desktop-file-validate is installed.
            if shutil.which("desktop-file-validate"):
                for df in (
                    xdg_data / "applications" / "iron-skies.desktop",
                    xdg_data / "applications" / "iron-skies-setup.desktop",
                    desktop_dir / "iron-skies.desktop",
                ):
                    v = subprocess.run(["desktop-file-validate", str(df)], text=True, capture_output=True, check=False)
                    self.assertEqual(v.returncode, 0, f"desktop-file-validate failed on {df}: {v.stdout}{v.stderr}")

            # 2. Upgrade Starter -> Full using the offline copy installed inside install_dir!
            r2 = subprocess.run(
                [
                    str(install_dir / "iron-skies-setup.sh"),
                    "--yes",
                    "--manage-packs",
                    "--edition", "full",
                    "--dir", str(install_dir),
                    "--world-source-dir", str(world_dir),
                ],
                env=run_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertTrue((install_dir / "packs" / "world-sim-01.pck").is_file())
            self.assertTrue((install_dir / "packs" / "world-vis-01.pck").is_file())

            # 3. Verify passes, corrupting one pack causes verify to fail, then repair fixes it.
            rv_ok = subprocess.run([str(installer_sh), "--verify", "--dir", str(install_dir)], env=run_env, text=True, capture_output=True)
            self.assertEqual(rv_ok.returncode, 0, rv_ok.stdout + rv_ok.stderr)

            (install_dir / "packs" / "world-vis-01.pck").write_bytes(b"CORRUPT")
            rv_bad = subprocess.run([str(installer_sh), "--verify", "--dir", str(install_dir)], env=run_env, text=True, capture_output=True)
            self.assertNotEqual(rv_bad.returncode, 0)
            self.assertIn("CORRUPT: world-vis-01.pck", rv_bad.stdout)

            r_rep = subprocess.run(
                [
                    str(installer_sh), "--yes", "--manage-packs", "--edition", "full",
                    "--dir", str(install_dir), "--world-source-dir", str(world_dir),
                ],
                env=run_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(r_rep.returncode, 0, r_rep.stdout + r_rep.stderr)
            rv_fixed = subprocess.run([str(installer_sh), "--verify", "--dir", str(install_dir)], env=run_env, text=True, capture_output=True)
            self.assertEqual(rv_fixed.returncode, 0, rv_fixed.stdout + rv_fixed.stderr)

            # 4. Uninstall preserves user settings by default.
            ru1 = subprocess.run(
                [str(installer_sh), "--yes", "--uninstall", "--dir", str(install_dir)],
                env=run_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(ru1.returncode, 0, ru1.stdout + ru1.stderr)
            self.assertFalse(install_dir.exists())
            self.assertFalse((xdg_data / "applications" / "iron-skies.desktop").exists())
            self.assertFalse((desktop_dir / "iron-skies.desktop").exists())
            self.assertFalse((bin_dir / "iron-skies").exists())
            self.assertTrue((user_data / "settings.cfg").is_file())  # Preserved!

            # 5. Server edition installs sim-only packs and skips visual packs.
            srv_dir = root / "server-install"
            rs = subprocess.run(
                [
                    str(installer_sh), "--yes", "--edition", "server",
                    "--dir", str(srv_dir),
                    "--source-dir", str(rel_dir),
                    "--world-source-dir", str(world_dir),
                ],
                env=run_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(rs.returncode, 0, rs.stdout + rs.stderr)
            self.assertTrue((srv_dir / "packs" / "world-sim-01.pck").is_file())
            self.assertFalse((srv_dir / "packs" / "world-vis-01.pck").exists())
            self.assertTrue((bin_dir / "iron-skies-server").is_file())

            # 6. Uninstall with --remove-user-data cleans up user settings too.
            ru2 = subprocess.run(
                [str(installer_sh), "--yes", "--uninstall", "--remove-user-data", "--dir", str(srv_dir)],
                env=run_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(ru2.returncode, 0, ru2.stdout + ru2.stderr)
            self.assertFalse(srv_dir.exists())
            self.assertFalse(user_data.exists())


if __name__ == "__main__":
    unittest.main()
