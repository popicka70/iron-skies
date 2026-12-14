#!/usr/bin/env bash
# pacing_settings_bench.sh — spec 0038, lane L4: what do VSync modes, frame-rate caps and fullscreen buy?
#
# Usage:
#   tools/pacing_settings_bench.sh <out-dir> [--set windowed|fullscreen|probe]... [--scenario <name>]...
#                                  [--quality high|ultra]... [--only <mode>]... [--seconds N]
#   tools/pacing_settings_bench.sh --list
#
# Runs tools/pacing_bench.sh once per (scenario, quality, mode) — one run at a time under the GPU lock,
# it takes the lock itself — and prints tools/pacing_modes_table.py over the traces of every set.
# Sets (default: windowed + fullscreen; default scenarios spit-side-london-clear and -storm, high + ultra):
#   windowed    on-uncapped, on-half, on-third, adaptive, mailbox, off-half (High only), off-third (Ultra only)
#               (half/third = --pacing-cap half_refresh/third_refresh, i.e. the Frame-rate limit setting)
#   fullscreen  fs-on-uncapped, fs-on-cap157, xfs-on-uncapped, xfs-on-cap157 (borderless / exclusive
#               fullscreen, VSync on, without and with a cap 3 fps under the 160 Hz refresh); the
#               read-only DRM probe (tools/drm_vrr_probe.py) records the output's VRR state to <tag>.drm.log
#   probe       Sofia High (about 190 fps uncapped): off / on / adaptive / mailbox, then fullscreen with VSync
#               off / on / on + cap 157 — does the mode change the rate cap the compositor applies?
#               (scenario/quality options do not apply)
# Set XDG_DATA_HOME to an absolute isolated profile first (see tools/lib/godot_profile.sh).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$ROOT/tools/pacing_settings_bench.sh"

WINDOWED_MODES=(
  "on-uncapped|on|--pacing-cap off"
  "on-half|on|--pacing-cap half_refresh"
  "on-third|on|--pacing-cap third_refresh"
  "adaptive|adaptive|--pacing-cap off"
  "mailbox|mailbox|--pacing-cap off"
  "off-half|off|--pacing-cap half_refresh|high"
  "off-third|off|--pacing-cap third_refresh|ultra"
)
FULLSCREEN_MODES=(
  "fs-on-uncapped|on|--pacing-window-mode fullscreen --pacing-cap off"
  "fs-on-cap157|on|--pacing-window-mode fullscreen --pacing-max-fps 157"
  "xfs-on-uncapped|on|--pacing-window-mode exclusive --pacing-cap off"
  "xfs-on-cap157|on|--pacing-window-mode exclusive --pacing-max-fps 157"
)
PROBE_MODES=(
  "probe-off|off|--pacing-cap off"
  "probe-on|on|--pacing-cap off"
  "probe-adaptive|adaptive|--pacing-cap off"
  "probe-mailbox|mailbox|--pacing-cap off"
  "probe-fs-off|off|--pacing-window-mode fullscreen --pacing-cap off"
  "probe-fs-on|on|--pacing-window-mode fullscreen --pacing-cap off"
  "probe-fs-cap157|on|--pacing-window-mode fullscreen --pacing-max-fps 157"
)

usage() { sed -n '2,20p' "$SELF" | sed 's/^# \{0,1\}//' >&2; }

if [ "${1:-}" = --list ]; then
  printf '%s\n' "${WINDOWED_MODES[@]}" "${FULLSCREEN_MODES[@]}" "${PROBE_MODES[@]}" | cut -d'|' -f1,3,4 | tr '|' ' '
  exit 0
fi
OUT="${1:-}"
[ -n "$OUT" ] && [ "${OUT#--}" = "$OUT" ] || { usage; exit 2; }
shift
SETS=(); SCENARIOS=(); QUALITIES=(); ONLY=(); SECONDS_LEN=25
while [ $# -gt 0 ]; do
  case "$1" in
    --set) SETS+=("$2"); shift 2 ;;
    --scenario) SCENARIOS+=("$2"); shift 2 ;;
    --quality) QUALITIES+=("$2"); shift 2 ;;
    --only) ONLY+=("$2"); shift 2 ;;
    --seconds) SECONDS_LEN="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "pacing_settings_bench.sh: unknown option '$1'" >&2; usage; exit 2 ;;
  esac
done
[ "${#SETS[@]}" -gt 0 ] || SETS=(windowed fullscreen)
[ "${#SCENARIOS[@]}" -gt 0 ] || SCENARIOS=(spit-side-london-clear spit-side-london-storm)
[ "${#QUALITIES[@]}" -gt 0 ] || QUALITIES=(high ultra)
case "${XDG_DATA_HOME:-}" in
  /*) ;;
  *) echo "pacing_settings_bench.sh: set XDG_DATA_HOME to an absolute isolated profile first" >&2; exit 2 ;;
esac
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

wanted() {  # <mode-name>: true when no --only filter or the mode is listed
  [ "${#ONLY[@]}" -eq 0 ] && return 0
  local m
  for m in "${ONLY[@]}"; do [ "$m" = "$1" ] && return 0; done
  return 1
}

run_set() {  # <set-name> <scenario> <quality> <mode-spec>...
  local set="$1" scenario="$2" quality="$3"
  shift 3
  local spec name vsync extra only_quality
  for spec in "$@"; do
    IFS='|' read -r name vsync extra only_quality <<< "$spec"
    wanted "$name" || continue
    [ -z "$only_quality" ] || [ "$only_quality" = "$quality" ] || continue
    echo "== $set $scenario $quality $name"
    PACING_DRM_PROBE=$([[ "$extra" == *--pacing-window-mode* ]] && echo 1 || echo 0) \
      "$ROOT/tools/pacing_bench.sh" "$OUT/$set" --scenario "$scenario" --quality "$quality" \
      --vsync "$vsync" --extra "$extra" --suffix "$name" --seconds "$SECONDS_LEN" --no-repeat 2>&1 \
      | grep -E '^==|^   ' 
  done
}

for set in "${SETS[@]}"; do
  case "$set" in
    windowed|fullscreen)
      specs=("${WINDOWED_MODES[@]}"); [ "$set" = fullscreen ] && specs=("${FULLSCREEN_MODES[@]}")
      for s in "${SCENARIOS[@]}"; do
        for q in "${QUALITIES[@]}"; do run_set "$set" "$s" "$q" "${specs[@]}"; done
      done ;;
    probe) run_set probe spit-side-sofia-clear high "${PROBE_MODES[@]}" ;;
    *) echo "pacing_settings_bench.sh: unknown set '$set'" >&2; exit 2 ;;
  esac
  ls "$OUT/$set"/*.csv >/dev/null 2>&1 && python3 "$ROOT/tools/pacing_modes_table.py" "$OUT/$set"/*.csv
done
