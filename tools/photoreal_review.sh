#!/usr/bin/env bash
# photoreal_review.sh — spec 0074: capture the fixed review views of data/photoreal/views.json.
#
#   tools/photoreal_review.sh capture <dir> [--set L|W] [--only <id>] [--quality high|ultra] [--res WxH]
#   tools/photoreal_review.sh repeat  <dir> [--only <id>] [--quality high|ultra]   # one view twice, must match
#
# Writes <dir>/<view>.png and <view>.log. Build the game first; after changes to assets, import too.
# About 80 seconds per view. Numbers, sheets and the blind vote: tools/photoreal_review.py.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CMD="${1:-}"; OUT="${2:-}"
case "$CMD" in capture|repeat) ;; *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2 ;; esac
[ -n "$OUT" ] || { echo "photoreal_review.sh: missing <dir>" >&2; exit 2; }
shift 2
QUALITY=ultra; RES=1920x1080; SELECT=()
while [ $# -gt 0 ]; do
  case "$1" in
    --quality) QUALITY="$2"; shift 2 ;;
    --res) RES="$2"; shift 2 ;;
    --set|--only) SELECT+=("$1" "$2"); shift 2 ;;
    *) echo "photoreal_review.sh: unknown option '$1'" >&2; exit 2 ;;
  esac
done
mkdir -p "$OUT/.frame"; OUT="$(cd "$OUT" && pwd)"
FRAME="${OUT:?}/.frame/f0001.png"   # the game writes one frame here; it is then moved to its name
cd "$ROOT"
source tools/lib/godot_profile.sh
isolate_godot_profile photoreal_review
WEATHER="$XDG_DATA_HOME/godot/app_userdata/Iron Skies/weather"
mkdir -p "$WEATHER"
cp data/photoreal/weather/*.json "$WEATHER/"

shoot() {  # <view> <name>
  local view="${1:?}" name="${2:?}" args
  mapfile -t args < <(python3 tools/photoreal_review.py args "$view")
  [ ! -f "$FRAME" ] || rm "$FRAME"   # left by a stopped run: never pass it off as this view
  flock /tmp/iron-skies-gpu.lock timeout 400 godot --path game --windowed --resolution "$RES" --fixed-fps 60 \
    scenes/Main.tscn -- --quality "$QUALITY" "${args[@]}" --frame-dump "$OUT/.frame" >"$OUT/$name.log" 2>&1 || true
  if [ ! -f "$FRAME" ]; then
    echo "FAILED $name, see $OUT/$name.log" >&2
    return 1
  fi
  mv "$FRAME" "$OUT/$name.png"
  echo "$name: $(grep -o 'gpu_ms p50.*' "$OUT/$name.log" || echo 'no GPU time')"
}

VIEWS="$(python3 tools/photoreal_review.py list "${SELECT[@]}")"
if [ "$CMD" = repeat ]; then
  view="$(head -1 <<<"$VIEWS")"
  shoot "$view" "$view.run1"
  shoot "$view" "$view.run2"
  exec python3 tools/photoreal_review.py diff "$OUT/$view.run1.png" "$OUT/$view.run2.png"
fi
failed=0
for view in $VIEWS; do shoot "$view" "$view" || failed=$((failed + 1)); done
[ "$failed" = 0 ] || { echo "$failed view(s) failed" >&2; exit 1; }
