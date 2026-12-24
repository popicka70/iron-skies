#!/usr/bin/env bash
# pacing_bench.sh — spec 0038: frame-pacing scenario matrix with --pacing-trace.
#
# Usage:
#   tools/pacing_bench.sh <out-dir> [--scenario <name>]... [--quality high|ultra]...
#                         [--vsync off|on]... [--seconds N] [--warmup N]
#                         [--extra "<game flags>"] [--suffix <tag>] [--no-repeat]
#   tools/pacing_bench.sh <out-dir> --overhead     # [globe-profile] with and without the trace
#   tools/pacing_bench.sh --list                   # scenario names
#
# Every run: 3840x2160 window (renders ~3608x2030 on a 4K desktop), europe-1944, air start,
# --autopilot, --no-hud, 500 m AGL, no bandits or wingmen; isolated Godot profile; one run at a
# time under /tmp/iron-skies-gpu.lock. Each run writes <tag>.csv (the trace), <tag>.log and
# <tag>.png (end-of-window screenshot, <= 1200 px wide) and prints one summary line; the
# matrix ends with tools/pacing_report.py over all traces (report.txt, report.json).
#
# Default matrix (no --scenario/--quality/--vsync): every scenario x high,ultra with VSync
# off; the three spit-side-* scenarios and spit-headtrack-london-clear x high,ultra with
# VSync on; plus an A/A repeat of spit-side-london-clear ultra VSync off (noise floor).
# With any of those options the matrix is their cross product (defaults: all scenarios,
# high+ultra, off). spit-headtrack-london-clear runs tools/opentrack_feed.py (60 Hz, yaw
# +90 deg with a +-10 deg sweep) on UDP port $PACING_HT_PORT (default 5242, never 4242)
# and enables head tracking by flag (--head-tracking --opentrack-port), without look lock.
# PACING_DRM_PROBE=1 additionally records tools/drm_vrr_probe.py (read-only DRM VRR state) to <tag>.drm.log.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$ROOT/tools/pacing_bench.sh"
LOCK=/tmp/iron-skies-gpu.lock
HT_PORT="${PACING_HT_PORT:-5242}"
RUN_TIMEOUT="${PACING_RUN_TIMEOUT:-300}"

ALL_SCENARIOS=(spit-side-london-clear spit-side-london-storm spit-side-sofia-clear
  spit-fwd-london-clear spit-fwd-kent-low spit-chase-london-clear p47-side-london-clear
  spit-side-london-clear-nomirror spit-headtrack-london-clear)
TURN_FIGHT_SCENARIOS=(turn-fight-london turn-fight-brussels)
VSYNC_ON_SCENARIOS=(spit-side-london-clear spit-side-london-storm spit-side-sofia-clear
  spit-headtrack-london-clear)

usage() { sed -n '2,25p' "$SELF" | sed 's/^# \{0,1\}//' >&2; }

scenario_flags() {  # <name> -> game flags (after the scene)
  # --altitude is metres MSL: 500 over London (ground ~10-30 m). The Sofia spawn ground is
  # 606 m, so --altitude 500 there spawns 106 m underground and crashes; 1106 m = 500 m AGL.
  local london=(--start-location capital-london --altitude 500)
  local side=(--camera cockpit --look-yaw -1.5708 --look-pitch -0.18 --lock-cockpit-look)
  local spit=(--aircraft spitfire-mk9)
  case "$1" in
    spit-side-london-clear) echo "${spit[*]} ${london[*]} ${side[*]}" ;;
    spit-side-london-storm) echo "${spit[*]} ${london[*]} ${side[*]} --weather 11-channel-november-storm" ;;
    spit-side-sofia-clear) echo "${spit[*]} --start-location landmark-alexander-nevsky-sofia --altitude 1106 ${side[*]}" ;;
    spit-fwd-london-clear) echo "${spit[*]} ${london[*]} --camera cockpit --lock-cockpit-look" ;;
    spit-chase-london-clear) echo "${spit[*]} ${london[*]} --camera chase --lock-cockpit-look" ;;
    spit-fwd-kent-low) echo "${spit[*]} --spawn-lat 51.2 --spawn-lon 0.60 --altitude-agl 120 --heading 60 --weather review-clear --camera cockpit --lock-cockpit-look" ;;
    p47-side-london-clear) echo "--aircraft p47d-25 ${london[*]} ${side[*]}" ;;
    spit-side-london-clear-nomirror) echo "${spit[*]} ${london[*]} ${side[*]} --no-cockpit-mirror" ;;
    spit-headtrack-london-clear) echo "${spit[*]} ${london[*]} --camera cockpit --head-tracking --opentrack-port $HT_PORT" ;;
    turn-fight-london) echo "${spit[*]} --start-location capital-london --altitude 450 --camera cockpit --bandits 2 --wingmen 0 --autopilot --autopilot-bank-deg 55 --head-tracking --opentrack-port $HT_PORT --pacing-window-mode fullscreen" ;;
    turn-fight-brussels) echo "${spit[*]} --start-location capital-brussels --altitude 600 --weather 06-azores-summer-fair --camera cockpit --bandits 2 --wingmen 0 --autopilot --autopilot-bank-deg 55 --head-tracking --opentrack-port $HT_PORT --pacing-window-mode fullscreen" ;;
    *) return 1 ;;
  esac
}

COMMON=(--no-fullscreen --air-start --autopilot --no-hud --theatre europe-1944 --bandits 0 --wingmen 0)
# PACING_RESOLUTION=WxH changes the window (default 3840x2160); PACING_ENGINE_ARGS="--gpu-profile"
# adds engine arguments (spec 0038 L3, tools/gpu_attribution.sh).
WINDOW=(--windowed --resolution "${PACING_RESOLUTION:-3840x2160}")
read -r -a ENGINE_ARGS <<< "${PACING_ENGINE_ARGS:-}"

summary_line() {  # <tag> <log>
  python3 - "$1" "$2" <<'PY'
import json, sys
tag, log = sys.argv[1], sys.argv[2]
line = None
for raw in open(log, encoding="utf-8", errors="replace"):
    if raw.startswith("[pacing] {"):
        line = raw[len("[pacing] "):]
if line is None:
    print(f"   {tag}: no [pacing] summary — see {log}")
    sys.exit(0)
s = json.loads(line)
ticks = " ".join(f"{k}:{v}" for k, v in s.get("ticks", {}).items())
print(f"   {tag}: frames={s['frames']} p50/p95/p99/max={s['p50_ms']:.2f}/{s['p95_ms']:.2f}/"
      f"{s['p99_ms']:.2f}/{s['max_ms']:.2f} ms spike={s['spike_ms']:.2f} judder={s['judder_rms_ms']:.2f} "
      f"fps={s['fps']:.1f} vsync={s.get('vsync')} size={s.get('render_size', s.get('size'))} ticks[{ticks}] "
      f"gc0/1/2={s['gc0']}/{s['gc1']}/{s['gc2']} subviewports={s['subviewports']} ht={s['ht_packets']}")
PY
}

# --run-one <out> <scenario> <quality> <vsync> <tag> <seconds> <warmup> [extra flags...]
# (runs inside the GPU lock; starts and stops the OpenTrack feed for the head-tracking run).
run_one() {
  local out="$1" scenario="$2" quality="$3" vsync="$4" tag="$5" seconds="$6" warmup="$7"
  shift 7
  local scen_args
  read -r -a scen_args <<< "$(scenario_flags "$scenario")"
  local common=("${COMMON[@]}")
  local window=("${WINDOW[@]}")
  local feed_pid="" probe_pid=""
  if [ "$scenario" = spit-headtrack-london-clear ]; then
    python3 "$ROOT/tools/opentrack_feed.py" --hz 60 --port "$HT_PORT" --seconds $((RUN_TIMEOUT + 30)) \
      >"$out/$tag.feed.log" 2>&1 &
    feed_pid=$!
  elif [[ "$scenario" == turn-fight-* ]]; then
    common=(--air-start --no-hud --theatre europe-1944)
    window=(--fullscreen)
    python3 "$ROOT/tools/opentrack_feed.py" --hz 250 --port "$HT_PORT" --seconds $((RUN_TIMEOUT + 30)) \
      --yaw 0 --pitch -8 --sweep-deg 115 --sweep-period 3.5 --translate-cm 3 \
      --meta "$out/$tag.feed.json" >"$out/$tag.feed.log" 2>&1 &
    feed_pid=$!
  fi
  if [ "${PACING_DRM_PROBE:-0}" = 1 ]; then  # read-only: is the output in variable refresh? (spec 0038, L4)
    python3 "$ROOT/tools/drm_vrr_probe.py" --watch "$RUN_TIMEOUT" --interval 2 >"$out/$tag.drm.log" 2>&1 &
    probe_pid=$!
  fi
  cd "$ROOT" || return 2
  timeout "$RUN_TIMEOUT" godot --path game "${window[@]}" "${ENGINE_ARGS[@]}" scenes/Main.tscn -- \
    "${common[@]}" --quality "$quality" "${scen_args[@]}" "$@" \
    --pacing-trace "$out/$tag.csv" --pacing-warmup "$warmup" --pacing-seconds "$seconds" \
    --pacing-vsync "$vsync" --pacing-screenshot "$out/$tag.png" >"$out/$tag.log" 2>&1
  local rc=$?
  if [ -n "$feed_pid" ]; then
    kill "$feed_pid" 2>/dev/null
    wait "$feed_pid" 2>/dev/null
  fi
  if [ -n "$probe_pid" ]; then
    kill "$probe_pid" 2>/dev/null
    wait "$probe_pid" 2>/dev/null
  fi
  return "$rc"
}

# --run-overhead <out>: the same scenario with --globe-profile, without and with the trace.
run_overhead() {
  local out="$1" scen_args
  read -r -a scen_args <<< "$(scenario_flags spit-side-london-clear)"
  cd "$ROOT" || return 2
  timeout "$RUN_TIMEOUT" godot --path game "${WINDOW[@]}" scenes/Main.tscn -- \
    "${COMMON[@]}" --quality ultra "${scen_args[@]}" --globe-profile --globe-profile-stages \
    --quit-after 26 >"$out/overhead.untraced.log" 2>&1
  timeout "$RUN_TIMEOUT" godot --path game "${WINDOW[@]}" scenes/Main.tscn -- \
    "${COMMON[@]}" --quality ultra "${scen_args[@]}" --globe-profile --globe-profile-stages \
    --pacing-trace "$out/overhead.traced.csv" --pacing-warmup 1 --pacing-seconds 25 \
    >"$out/overhead.traced.log" 2>&1
}

if [ "${1:-}" = --run-one ]; then
  shift
  run_one "$@"
  exit $?
fi
if [ "${1:-}" = --run-overhead ]; then
  run_overhead "$2"
  exit $?
fi
if [ "${1:-}" = --list ]; then
  printf '%s\n' "${ALL_SCENARIOS[@]}" "${TURN_FIGHT_SCENARIOS[@]}"
  exit 0
fi

OUT="${1:-}"
[ -n "$OUT" ] && [ "${OUT#--}" = "$OUT" ] || { usage; exit 2; }
shift
SCENARIOS=(); QUALITIES=(); VSYNCS=(); SECONDS_LEN=25; WARMUP=8; EXTRA=""; SUFFIX=""; REPEAT=1; OVERHEAD=0
while [ $# -gt 0 ]; do
  case "$1" in
    --scenario) SCENARIOS+=("$2"); shift 2 ;;
    --quality) QUALITIES+=("$2"); shift 2 ;;
    --vsync) VSYNCS+=("$2"); shift 2 ;;
    --seconds) SECONDS_LEN="$2"; shift 2 ;;
    --warmup) WARMUP="$2"; shift 2 ;;
    --extra) EXTRA="$2"; shift 2 ;;
    --suffix) SUFFIX=".$2"; shift 2 ;;
    --no-repeat) REPEAT=0; shift ;;
    --overhead) OVERHEAD=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "pacing_bench.sh: unknown option '$1'" >&2; usage; exit 2 ;;
  esac
done
for s in "${SCENARIOS[@]}"; do
  scenario_flags "$s" >/dev/null || { echo "pacing_bench.sh: unknown scenario '$s' (see --list)" >&2; exit 2; }
done

source "$ROOT/tools/lib/godot_profile.sh"
isolate_godot_profile pacing_bench
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
echo "pacing_bench: out=$OUT XDG_DATA_HOME=$XDG_DATA_HOME commit=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null)"

if [ "$OVERHEAD" -eq 1 ]; then
  flock -w 3600 "$LOCK" "$SELF" --run-overhead "$OUT" || echo "   overhead run failed (exit $?)"
  for t in untraced traced; do
    echo "== overhead.$t"
    grep -E '^\[globe-profile\]|^\[globe-stages\] (render-gpu|process)' "$OUT/overhead.$t.log" | cut -c1-200 | sed 's/^/   /'
  done
  exit 0
fi

RUNS=()  # "scenario quality vsync tag"
if [ "${#SCENARIOS[@]}" -eq 0 ] && [ "${#QUALITIES[@]}" -eq 0 ] && [ "${#VSYNCS[@]}" -eq 0 ]; then
  for s in "${ALL_SCENARIOS[@]}"; do
    for q in high ultra; do RUNS+=("$s $q off $s.$q.vsync-off$SUFFIX"); done
  done
  for s in "${VSYNC_ON_SCENARIOS[@]}"; do
    for q in high ultra; do RUNS+=("$s $q on $s.$q.vsync-on$SUFFIX"); done
  done
  [ "$REPEAT" -eq 1 ] && RUNS+=("spit-side-london-clear ultra off spit-side-london-clear.ultra.vsync-off$SUFFIX.rep2")
else
  [ "${#SCENARIOS[@]}" -gt 0 ] || SCENARIOS=("${ALL_SCENARIOS[@]}")
  [ "${#QUALITIES[@]}" -gt 0 ] || QUALITIES=(high ultra)
  [ "${#VSYNCS[@]}" -gt 0 ] || VSYNCS=(off)
  for s in "${SCENARIOS[@]}"; do
    for q in "${QUALITIES[@]}"; do
      for v in "${VSYNCS[@]}"; do RUNS+=("$s $q $v $s.$q.vsync-$v$SUFFIX"); done
    done
  done
fi

read -r -a EXTRA_ARGS <<< "$EXTRA"
CSVS=()
HAS_TURN_FIGHT=0
for run in "${RUNS[@]}"; do
  read -r scenario quality vsync tag <<< "$run"
  [[ "$scenario" == turn-fight-* ]] && HAS_TURN_FIGHT=1
  echo "== $tag"
  flock -w 3600 "$LOCK" "$SELF" --run-one "$OUT" "$scenario" "$quality" "$vsync" "$tag" \
    "$SECONDS_LEN" "$WARMUP" "${EXTRA_ARGS[@]}" || echo "   run failed (exit $?) — see $OUT/$tag.log"
  summary_line "$tag" "$OUT/$tag.log"
  grep -m1 '^\[crash\]' "$OUT/$tag.log" | sed 's/^/   WARNING: /' 
  [ -f "$OUT/$tag.csv" ] && CSVS+=("$OUT/$tag.csv")
done

if [ "${#CSVS[@]}" -gt 0 ]; then
  python3 "$ROOT/tools/pacing_report.py" "${CSVS[@]}" --json "$OUT/report.json" >"$OUT/report.txt"
  python3 "$ROOT/tools/pacing_report.py" "${CSVS[@]}" --table
  if [ "$HAS_TURN_FIGHT" -eq 1 ]; then
    python3 "$ROOT/tools/pacing_report.py" "${CSVS[@]}" --hitches | tee "$OUT/hitches.txt"
  fi
  echo "full report: $OUT/report.txt"
fi
