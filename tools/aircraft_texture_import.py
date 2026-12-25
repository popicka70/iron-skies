#!/usr/bin/env python3
"""Set the import of the aircraft exterior textures to GPU compression (BC7).

Godot extracts the textures of a new GLB with its default settings, which is lossless: a 4096 x 4096 texture
then takes 89 MB of video memory instead of 22, half a second to decode, and its upload makes a frame of the
flight 6-8 ms longer (spec 0113). Run this after the first import of a new aircraft, then import again.

    python3 tools/aircraft_texture_import.py          # change the files
    python3 tools/aircraft_texture_import.py --check  # only report, exit 1 when a file is wrong
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WANTED = {"compress/mode": "2", "compress/high_quality": "true"}


def _with_wanted(text: str) -> str:
    for key, value in WANTED.items():
        text = re.sub(rf"^{re.escape(key)}=.*$", f"{key}={value}", text, flags=re.M)
    return text


def wrong_files(root: Path = ROOT) -> list[Path]:
    files = sorted((root / "game/assets/aircraft").glob("*/model/*_lod0_*.png.import"))
    if not files:
        raise SystemExit("no aircraft textures found")
    return [path for path in files if (text := path.read_text(encoding="utf-8")) != _with_wanted(text)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    wrong = wrong_files()
    for path in wrong:
        print(path.relative_to(ROOT))
        if not args.check:
            path.write_text(_with_wanted(path.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"{len(wrong)} file(s) {'wrong' if args.check else 'changed'}")
    return 1 if args.check and wrong else 0


if __name__ == "__main__":
    sys.exit(main())
