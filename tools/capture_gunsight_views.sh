#!/usr/bin/env bash
# Gunsight review captures for hero cockpits (spec 0016): forward, look-down and a zoomed
# sight detail, refraction on (the default). Writes 1280x720 JPEGs to
# docs/media/cockpits/gunsight-geometry-pass/<aircraft>-{forward-after,lookdown-after,sight-detail}.jpg.
# Holds the shared GPU lock per run and uses an isolated user-data dir so the user's
# settings.cfg is never touched. Pair with tools/capture_windscreen_refraction.sh for A/B.
#
# Usage: tools/capture_gunsight_views.sh aircraft [aircraft ...]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
out="docs/media/cockpits/gunsight-geometry-pass"
tmp="$(mktemp -d /tmp/is-gunsight-capture.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$out"
export XDG_DATA_HOME="${XDG_DATA_HOME:-/tmp/is-gunsight-xdg}"

if [ "$#" -eq 0 ]; then
  echo "usage: $0 aircraft [aircraft ...]" >&2
  exit 2
fi

# name | fov | look pitch (rad)
views=("forward-after|75|-0.08" "lookdown-after|80|-0.30" "sight-detail|28|-0.05")

for id in "$@"; do
  for v in "${views[@]}"; do
    IFS='|' read -r view fov pitch <<<"$v"
    flock /tmp/iron-skies-gpu.lock timeout 300 godot --path game --resolution 1280x720 scenes/Main.tscn -- \
      --no-fullscreen --theatre normandy-1944 --aircraft "$id" --air-start \
      --spawn-east 1000 --spawn-north 10400 --altitude 300 --heading 135 --sun-elevation 34 \
      --camera cockpit --look-yaw 0.0 --look-pitch "$pitch" --cockpit-fov "$fov" \
      --no-hud --no-cockpit-life --lock-cockpit-look \
      --screenshot "$tmp/$id-$view.png" --screenshot-delay 1 >"$tmp/$id-$view.log" 2>&1
    grep -h "armoured windscreen" "$tmp/$id-$view.log" || true
    python3 -c 'import sys; from PIL import Image; Image.open(sys.argv[1]).convert("RGB").save(sys.argv[2], quality=88)' \
      "$tmp/$id-$view.png" "$out/$id-$view.jpg"
    echo "$id $view done"
  done
done
