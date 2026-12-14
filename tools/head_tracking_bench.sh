#!/usr/bin/env bash
# head_tracking_bench.sh — spec 0038 L7: view judder from OpenTrack head tracking.
#
# Usage:
#   tools/head_tracking_bench.sh <out-dir> [--hz 30,60,120,250] [--jitter-ms 0,3]
#       [--preset high|ultra]... [--sampling latest,interpolate] [--seconds N] [--warmup N]
#       [--extra "<game flags>"] [--suffix <tag>]
#
# Every run flies the Spitfire cockpit over London (clear, 500 m, --autopilot, --no-hud) with head
# tracking on, fed by tools/opentrack_feed.py on UDP port $HT_BENCH_PORT (default 5247, never 4242):
# a +-20 deg yaw sweep at 0.25 Hz around OpenTrack yaw +90 deg (the view turned 90 deg to the
# right, the game's --look-yaw -1.5708) plus +-3 cm x/y/z translation, at the given packet rate,
# with and without +-3 ms delivery jitter. The look is NOT locked. Presets:
#   high   1600x900 window, VSync on (holds the 160 Hz refresh where the scene allows, ~160 fps)
#   ultra  3840x2160 window (renders ~3608x2030), VSync off (~57 fps)
# Each run takes the GPU lock itself (do not wrap this script in flock), isolated Godot profile
# from $XDG_DATA_HOME (set it to your lane's directory), writes <tag>.csv (pacing trace), <tag>.log,
# <tag>.feed.json (feed definition and send timing; pacing_report.py reads it for the lag) and ends
# with tools/pacing_report.py --head-table over all traces (head.txt, report.json).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$ROOT/tools/head_tracking_bench.sh"
LOCK=/tmp/iron-skies-gpu.lock
PORT="${HT_BENCH_PORT:-5247}"
RUN_TIMEOUT="${HT_BENCH_RUN_TIMEOUT:-300}"

usage() { sed -n '2,20p' "$SELF" | sed 's/^# \{0,1\}//' >&2; }

COMMON=(--no-fullscreen --air-start --autopilot --no-hud --theatre europe-1944 --bandits 0 --wingmen 0
  --aircraft spitfire-mk9 --start-location capital-london --altitude 500 --camera cockpit
  --head-tracking --opentrack-port "$PORT")

# --run-one <out> <preset> <hz> <jitter-ms> <sampling> <tag> <seconds> <warmup> [extra game flags...]
run_one() {
  local out="$1" preset="$2" hz="$3" jitter="$4" sampling="$5" tag="$6" seconds="$7" warmup="$8"
  shift 8
  local window quality vsync
  case "$preset" in
    high) window=(--windowed --resolution 1600x900); quality=high; vsync=on ;;
    ultra) window=(--windowed --resolution 3840x2160); quality=ultra; vsync=off ;;
    *) echo "unknown preset $preset" >&2; return 2 ;;
  esac
  python3 "$ROOT/tools/opentrack_feed.py" --hz "$hz" --port "$PORT" --seconds $((RUN_TIMEOUT + 30)) \
    --yaw 90 --pitch -10.31 --sweep-deg 20 --sweep-period 4 --translate-cm 3 --jitter-ms "$jitter" \
    --meta "$out/$tag.feed.json" >"$out/$tag.feed.log" 2>&1 &
  local feed_pid=$!
  cd "$ROOT" || return 2
  timeout "$RUN_TIMEOUT" godot --path game "${window[@]}" scenes/Main.tscn -- \
    "${COMMON[@]}" --quality "$quality" --head-tracking-sampling "$sampling" "$@" \
    --pacing-trace "$out/$tag.csv" --pacing-warmup "$warmup" --pacing-seconds "$seconds" \
    --pacing-vsync "$vsync" >"$out/$tag.log" 2>&1
  local rc=$?
  kill "$feed_pid" 2>/dev/null
  wait "$feed_pid" 2>/dev/null
  return "$rc"
}

if [ "${1:-}" = --run-one ]; then
  shift
  run_one "$@"
  exit $?
fi

OUT="${1:-}"
[ -n "$OUT" ] && [ "${OUT#--}" = "$OUT" ] || { usage; exit 2; }
shift
HZS=(30 60 120 250); JITTERS=(0 3); PRESETS=(); SAMPLINGS=(latest interpolate)
SECONDS_LEN=25; WARMUP=8; EXTRA=""; SUFFIX=""
while [ $# -gt 0 ]; do
  case "$1" in
    --hz) IFS=, read -r -a HZS <<< "$2"; shift 2 ;;
    --jitter-ms) IFS=, read -r -a JITTERS <<< "$2"; shift 2 ;;
    --preset) PRESETS+=("$2"); shift 2 ;;
    --sampling) IFS=, read -r -a SAMPLINGS <<< "$2"; shift 2 ;;
    --seconds) SECONDS_LEN="$2"; shift 2 ;;
    --warmup) WARMUP="$2"; shift 2 ;;
    --extra) EXTRA="$2"; shift 2 ;;
    --suffix) SUFFIX=".$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "head_tracking_bench.sh: unknown option '$1'" >&2; usage; exit 2 ;;
  esac
done
[ "${#PRESETS[@]}" -gt 0 ] || PRESETS=(high ultra)
if [ "$PORT" = 4242 ]; then echo "head_tracking_bench.sh: port 4242 is a real tracker's" >&2; exit 2; fi

source "$ROOT/tools/lib/godot_profile.sh"
isolate_godot_profile head_tracking_bench
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
echo "head_tracking_bench: out=$OUT XDG_DATA_HOME=$XDG_DATA_HOME port=$PORT commit=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null)"

read -r -a EXTRA_ARGS <<< "$EXTRA"
CSVS=()
for preset in "${PRESETS[@]}"; do
  for jitter in "${JITTERS[@]}"; do
    for hz in "${HZS[@]}"; do
      for sampling in "${SAMPLINGS[@]}"; do
        tag="ht.$preset.${hz}hz.j${jitter}.$sampling$SUFFIX"
        echo "== $tag"
        flock -w 3600 "$LOCK" "$SELF" --run-one "$OUT" "$preset" "$hz" "$jitter" "$sampling" "$tag" \
          "$SECONDS_LEN" "$WARMUP" "${EXTRA_ARGS[@]}" || echo "   run failed (exit $?) — see $OUT/$tag.log"
        [ -f "$OUT/$tag.csv" ] && CSVS+=("$OUT/$tag.csv")
        grep -m1 '^\[crash\]' "$OUT/$tag.log" | sed 's/^/   WARNING: /'
      done
    done
  done
done

if [ "${#CSVS[@]}" -gt 0 ]; then
  python3 "$ROOT/tools/pacing_report.py" "${CSVS[@]}" --json "$OUT/report.json" >"$OUT/report.txt"
  python3 "$ROOT/tools/pacing_report.py" "${CSVS[@]}" --head-table | tee "$OUT/head.txt"
  echo "full report: $OUT/report.txt"
fi
