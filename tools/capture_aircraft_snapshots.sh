#!/bin/bash
# Capture standardized snapshots of every shipped aircraft via the in-game
# gallery's batch mode (see scenes/Gallery.tscn): one run, all aircraft, all views.
#
# Usage: tools/capture_aircraft_snapshots.sh
# Output: docs/media/aircraft/snapshots/<aircraft>/<view>.jpg
#
# Requires a graphical session (the game renders for real). The gallery hides its
# UI before each capture, so the images show only the aircraft and the apron.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/docs/media/aircraft/snapshots"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# Isolated Godot user-data (build/tool-profiles/...): the import and the
# windowed gallery runs must not read or rewrite the developer's settings.cfg.
# The batch capture is driven entirely by --gallery/--gallery-shot-all, so it
# never needs saved settings (last aircraft, bindings).
source "$ROOT/tools/lib/godot_profile.sh"
isolate_godot_profile capture_aircraft_snapshots

# Godot caches imported GLBs under game/.godot/imported and a plain
# `godot --path game` run does not notice rebuilt sources. The hero passes
# rebuilt every GLB without refreshing that cache, so the game rendered the
# pre-pass models. Always reimport before taking review shots.
godot --headless --path "$ROOT/game" --import >/dev/null 2>&1 || true

godot --path "$ROOT/game" -- --gallery --gallery-shot-all "$TMP_DIR" >/dev/null 2>&1

python3 - "$TMP_DIR" "$OUT" <<'EOF'
import os, sys
from PIL import Image
src_root, dst_root = sys.argv[1], sys.argv[2]
for name in sorted(os.listdir(src_root)):
    if not name.endswith(".png"):
        continue
    aircraft, view = name[:-4].split("_", 1)
    out_dir = os.path.join(dst_root, aircraft)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, f"{view}.jpg")
    im = Image.open(os.path.join(src_root, name)).convert("RGB")
    if im.width > 1600:
        im = im.resize((1600, int(im.height * 1600 / im.width)), Image.LANCZOS)
    im.save(dst, quality=88)
    print("wrote", dst)
EOF
