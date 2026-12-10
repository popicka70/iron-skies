#!/usr/bin/env bash
# Matched before/after cockpit captures for the armoured windscreen refraction
# (docs/research/armored-windscreen-refraction.md). "before" = --no-glass-refraction.
# Writes a stacked A/B crop (before top, after bottom) per aircraft and view to
# docs/media/cockpits/windscreen-refraction/; KEEP_FULL_FRAMES=1 also keeps the
# full 1280x720 before/after JPEGs. Holds the shared GPU lock per run and an
# isolated user-data dir so the user's settings.cfg is never touched.
#
# Usage: tools/capture_windscreen_refraction.sh [aircraft ...]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
out="docs/media/cockpits/windscreen-refraction"
tmp="$(mktemp -d /tmp/is-windscreen-capture.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$out"
export XDG_DATA_HOME="${XDG_DATA_HOME:-/tmp/is-windscreen-xdg}"

aircraft=("$@")
if [ ${#aircraft[@]} -eq 0 ]; then
  aircraft=(fw190-a8 spitfire-mk9 p51d-25 me262-a1a)
fi

# name | fov | look pitch (rad)
views=("wide|72|-0.10" "zoom|30|-0.02")

capture() {
  local id="$1" view="$2" fov="$3" pitch="$4" mode="$5" flag=""
  [ "$mode" = before ] && flag="--no-glass-refraction"
  flock /tmp/iron-skies-gpu.lock timeout 300 godot --path game --resolution 1280x720 scenes/Main.tscn -- \
    --no-fullscreen --theatre normandy-1944 --aircraft "$id" --air-start \
    --spawn-east 1000 --spawn-north 10400 --altitude 300 --heading 135 --sun-elevation 34 \
    --camera cockpit --look-yaw 0.0 --look-pitch "$pitch" --cockpit-fov "$fov" \
    --no-hud --no-cockpit-life --lock-cockpit-look $flag \
    --screenshot "$tmp/$id-$view-$mode.png" --screenshot-delay 1 >"$tmp/$id-$view-$mode.log" 2>&1
  grep -h "armoured windscreen" "$tmp/$id-$view-$mode.log" || true
}

for id in "${aircraft[@]}"; do
  for v in "${views[@]}"; do
    IFS='|' read -r view fov pitch <<<"$v"
    capture "$id" "$view" "$fov" "$pitch" before
    capture "$id" "$view" "$fov" "$pitch" after
    python3 - "$tmp" "$out" "$id" "$view" "${KEEP_FULL_FRAMES:-0}" <<'PY'
import sys
from PIL import Image, ImageDraw
tmp, out, aid, view, keep_full = sys.argv[1:6]
a = Image.open(f"{tmp}/{aid}-{view}-before.png").convert("RGB")
b = Image.open(f"{tmp}/{aid}-{view}-after.png").convert("RGB")
if keep_full == "1":
    a.save(f"{out}/{aid}-{view}-before.jpg", quality=88)
    b.save(f"{out}/{aid}-{view}-after.jpg", quality=88)
box = (320, 140, 960, 700)
w, h = box[2] - box[0], box[3] - box[1]
ab = Image.new("RGB", (w, 2 * h + 4), (200, 0, 0))
ab.paste(a.crop(box), (0, 0))
ab.paste(b.crop(box), (0, h + 4))
d = ImageDraw.Draw(ab)
d.text((6, 4), "before: --no-glass-refraction", fill=(255, 255, 0))
d.text((6, h + 8), "after: armoured glass refraction", fill=(255, 255, 0))
ab.save(f"{out}/{aid}-{view}-ab.jpg", quality=84)
PY
    echo "$id $view done"
  done
done
