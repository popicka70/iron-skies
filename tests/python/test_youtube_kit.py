#!/usr/bin/env python3
"""Unit tests for the Iron Skies YouTube Channel Launch Kit tools."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "tools"
TEX_DIR = TOOLS_DIR / "textures"

for d in (str(TOOLS_DIR), str(TEX_DIR)):
    if d not in sys.path:
        sys.path.insert(0, d)

import gen_youtube_branding  # noqa: E402
import youtube_upload  # noqa: E402


class TestYoutubeBranding(unittest.TestCase):
    def test_generate_branding_assets_with_synthetic_backdrop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            backdrop = tmp_path / "backdrop-1920x1080.png"
            Image.new("RGB", (1920, 1080), (42, 74, 118)).save(backdrop)

            out_dir = tmp_path / "youtube"
            outputs = gen_youtube_branding.generate_youtube_branding(
                out_dir=out_dir,
                backdrop=backdrop,
            )

            expected_dims = {
                "avatar": (800, 800),
                "banner": (2560, 1440),
                "watermark": (150, 150),
                "preview": (1280, 720),
            }
            for key, dims in expected_dims.items():
                path = outputs[key]
                self.assertTrue(path.is_file(), f"missing {key} at {path}")
                with Image.open(path) as im:
                    self.assertEqual(im.size, dims, f"unexpected dimensions for {key}")

            with Image.open(outputs["watermark"]) as wm:
                self.assertEqual(wm.mode, "RGBA")
                self.assertEqual(wm.getpixel((0, 0))[3], 0)
                self.assertGreater(wm.getpixel((75, 75))[3], 150)

            self.assertLessEqual(outputs["avatar"].stat().st_size, gen_youtube_branding.MAX_AVATAR_BYTES)
            self.assertLessEqual(outputs["banner"].stat().st_size, gen_youtube_branding.MAX_BANNER_BYTES)
            self.assertLessEqual(outputs["watermark"].stat().st_size, gen_youtube_branding.MAX_WATERMARK_BYTES)

    def test_missing_backdrop_uses_deterministic_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "youtube-fallback"
            outputs = gen_youtube_branding.generate_youtube_branding(
                out_dir=out_dir,
                backdrop=tmp_path / "does-not-exist.png",
            )
            self.assertTrue(outputs["banner"].is_file())
            with Image.open(outputs["banner"]) as im:
                self.assertEqual(im.size, (2560, 1440))


class TestYoutubeUploadHelper(unittest.TestCase):
    def test_pkce_and_chunk_alignment(self) -> None:
        verifier, challenge = youtube_upload.compute_pkce_pair("test-verifier-0123456789")
        self.assertEqual(verifier, "test-verifier-0123456789")
        self.assertNotIn("=", challenge)
        self.assertGreater(len(challenge), 32)

        chunk = youtube_upload.align_chunk_bytes(8)
        self.assertEqual(chunk, 8 * 1024 * 1024)
        self.assertEqual(chunk % youtube_upload.CHUNK_ALIGN_BYTES, 0)
        with self.assertRaises(ValueError):
            youtube_upload.align_chunk_bytes(0)

    def test_rejects_secrets_inside_git_repo(self) -> None:
        with self.assertRaises(ValueError):
            youtube_upload.ensure_outside_repo(ROOT / "client_secrets.json")
        with self.assertRaises(ValueError):
            youtube_upload.ensure_outside_repo(ROOT / "docs" / "token.json")

        with tempfile.TemporaryDirectory() as tmp:
            safe = youtube_upload.ensure_outside_repo(Path(tmp) / "client_secrets.json")
            self.assertTrue(safe.is_absolute())

    def test_validation_and_dry_run_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 512)
            thumb = tmp_path / "thumb.jpg"
            Image.new("RGB", (1280, 720), (30, 50, 70)).save(thumb, format="JPEG")

            req = youtube_upload.validate_upload_request(
                video_path=video,
                title="Iron Skies 4K Normandy Showcase",
                description="Captured at 4K 60fps.",
                tags=("Iron Skies", "WW2"),
                category_id="20",
                privacy_status="private",
                made_for_kids=False,
                thumbnail_path=thumb,
                playlist_id="PL123",
                chunk_mb=4,
            )
            self.assertEqual(req.chunk_bytes, 4 * 1024 * 1024)

            with self.assertRaises(ValueError):
                youtube_upload.validate_upload_request(
                    video_path=video,
                    title="x" * 101,
                    description="ok",
                    tags=(),
                    category_id="20",
                    privacy_status="private",
                    made_for_kids=False,
                )

            with self.assertRaises(ValueError):
                youtube_upload.validate_upload_request(
                    video_path=video,
                    title="ok",
                    description="a" * 5001,
                    tags=(),
                    category_id="20",
                    privacy_status="private",
                    made_for_kids=False,
                )

            big_thumb = tmp_path / "big.jpg"
            big_thumb.write_bytes(b"0" * (youtube_upload.MAX_THUMB_BYTES + 1))
            with self.assertRaises(ValueError):
                youtube_upload.validate_upload_request(
                    video_path=video,
                    title="ok",
                    description="ok",
                    tags=(),
                    category_id="20",
                    privacy_status="private",
                    made_for_kids=False,
                    thumbnail_path=big_thumb,
                )

            dry = subprocess.run(
                [
                    sys.executable,
                    str(TOOLS_DIR / "youtube_upload.py"),
                    "--client-secrets", str(tmp_path / "client_secrets.json"),
                    "--token", str(tmp_path / "token.json"),
                    "--video", str(video),
                    "--title", "Iron Skies Dry Run",
                    "--description", "Showcase clip",
                    "--tags", "Iron Skies,WW2,WW2",
                    "--thumbnail", str(thumb),
                    "--privacy", "private",
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            payload = json.loads(dry.stdout)
            self.assertEqual(payload["body"]["snippet"]["tags"], ["Iron Skies", "WW2"])
            self.assertEqual(payload["body"]["status"]["privacyStatus"], "private")

            repo_secret = subprocess.run(
                [
                    sys.executable,
                    str(TOOLS_DIR / "youtube_upload.py"),
                    "--client-secrets", str(ROOT / "client_secrets.json"),
                    "--dry-run",
                    "--video", str(video),
                    "--title", "Should Fail",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(repo_secret.returncode, 2)


class TestCaptureShowcaseClip(unittest.TestCase):
    def test_list_presets_and_dry_run_flag_order(self) -> None:
        script = TOOLS_DIR / "capture_showcase_clip.sh"
        listed = subprocess.run([str(script), "--list-presets"], capture_output=True, text=True, check=True)
        for preset in (
            "normandy-p51d",
            "carpathians-clouds",
            "paris-b17g",
            "spitfire-cockpit-alps",
            "bf110-night-caen",
            "giza-he111",
            "custom",
        ):
            self.assertIn(preset, listed.stdout)

        dry = subprocess.run(
            [
                str(script),
                "--preset", "custom",
                "--resolution", "3840x2160",
                "--fps", "60",
                "--seconds", "12",
                "--codec", "libsvtav1",
                "--dry-run",
                "--",
                "--aircraft", "me262-a1a",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        cmd_line = dry.stdout.splitlines()[0]
        self.assertIn("scenes/Main.tscn --", cmd_line)
        before, after = cmd_line.split("scenes/Main.tscn --", 1)
        self.assertIn("--windowed", before)
        self.assertIn("--write-movie", before)
        self.assertIn("--fixed-fps 60", before)
        self.assertIn("--quit-after 720", before)
        self.assertIn("--no-fullscreen", after)
        self.assertIn("--air-start", after)
        self.assertIn("--aircraft me262-a1a", after)
        self.assertIn("CODEC: libsvtav1", dry.stdout)

    def test_promo_presets_listed_and_only_spitfire_uses_cockpit_camera(self) -> None:
        script = TOOLS_DIR / "capture_showcase_clip.sh"
        listed = subprocess.run([str(script), "--list-presets"], capture_output=True, text=True, check=True)
        promo_presets = (
            "promo-paris-p38j",
            "promo-prague-me262",
            "promo-rome-p51d",
            "promo-alps-spitfire-cockpit",
            "promo-tatras-fw190d",
            "promo-malta-mosquito",
            "promo-giza-b17g",
            "promo-caen-lancaster-bombing",
            "promo-hi-venice-b24j",
            "promo-hi-berlin-ar234",
            "promo-hi-athens-p47d",
            "promo-hi-vienna-halifax",
            "promo-hi-dresden-he111",
            "promo-hi-edinburgh-spitfire14",
            "promo-hi-cologne-ju88",
            "promo-hi-marseille-tempest",
            "promo-dam-breach-flood",
            "promo-bridge-collapse",
        )
        for preset in promo_presets:
            self.assertIn(preset, listed.stdout)
            dry = subprocess.run(
                [str(script), "--preset", preset, "--resolution", "1920x1080", "--fps", "60", "--seconds", "16", "--dry-run"],
                capture_output=True,
                text=True,
                check=True,
            )
            cmd_line = dry.stdout.splitlines()[0]
            self.assertIn("--lock-cockpit-look", cmd_line)
            if "--camera cockpit" in cmd_line:
                self.assertIn(
                    "--aircraft spitfire-mk9",
                    cmd_line,
                    f"Non-Spitfire cockpit found in promo preset {preset}: {cmd_line}",
                )


if __name__ == "__main__":
    unittest.main()
